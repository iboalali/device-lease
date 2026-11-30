/**
 * devicelease for Pi: the same guards and claim lifetime as the Claude Code hooks.
 *
 * Every handler runs `devicelease hook <name>` with Claude Code's hook JSON on stdin and
 * PI_SESSION_ID in the environment, so the Pi session owns its claims. A hook that fails,
 * times out or prints nothing lets the tool call through, as in Claude Code.
 */

import { spawn } from "node:child_process";
import { homedir } from "node:os";
import { join } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";

const DEVICELEASE =
	process.env.DEVICELEASE_BIN ?? join(homedir(), ".local", "bin", "devicelease");
const HOOK_TIMEOUT_MS = 30_000;
// Handing over a pool emulator boots it, which takes up to the 240 s boot timeout.
const HANDOFF_TIMEOUT_MS = 300_000;
const POLL_MS = 15_000;

interface HookOutput {
	hookSpecificOutput?: {
		permissionDecision?: "allow" | "deny" | "ask";
		permissionDecisionReason?: string;
		additionalContext?: string;
	};
	message?: string;
}

function runHook(
	name: string,
	ctx: ExtensionContext,
	toolInput: Record<string, unknown> = {},
	timeoutMs = HOOK_TIMEOUT_MS,
): Promise<HookOutput | undefined> {
	return new Promise((resolve) => {
		let output = "";
		let settled = false;
		const finish = (value: HookOutput | undefined) => {
			if (!settled) {
				settled = true;
				clearTimeout(timer);
				resolve(value);
			}
		};
		const child = spawn(DEVICELEASE, ["hook", name], {
			cwd: ctx.cwd,
			env: { ...process.env, PI_SESSION_ID: ctx.sessionManager.getSessionId() },
			stdio: ["pipe", "pipe", "ignore"],
		});
		const timer = setTimeout(() => {
			child.kill();
			finish(undefined);
		}, timeoutMs);
		child.stdout.on("data", (chunk) => {
			output += chunk;
		});
		child.on("error", () => finish(undefined));
		child.on("close", () => {
			try {
				finish(output.trim() ? (JSON.parse(output) as HookOutput) : undefined);
			} catch {
				finish(undefined);
			}
		});
		child.stdin.on("error", () => {});
		child.stdin.end(JSON.stringify({ cwd: ctx.cwd, tool_input: toolInput }));
	});
}

export default function (pi: ExtensionAPI) {
	// devicelease prefers a Claude Code session ID over PI_SESSION_ID, because a `claude` started
	// from Pi's shell is the inner session. A Pi started from Claude Code's shell inherits that
	// ID, and its commands would act as the Claude Code session.
	delete process.env.CLAUDE_CODE_SESSION_ID;

	let poller: ReturnType<typeof setInterval> | undefined;
	let polling = false;

	// Pi has no way for another process to message a session, so the session asks devicelease
	// whether the queue handed it a device, and starts a turn when it did.
	const pollHandoffs = async (ctx: ExtensionContext) => {
		if (polling) return;
		polling = true;
		try {
			const result = await runHook("pi-handoffs", ctx, {}, HANDOFF_TIMEOUT_MS);
			if (result?.message) {
				pi.sendMessage(
					{ customType: "devicelease", content: result.message, display: true },
					{ triggerTurn: true, deliverAs: "followUp" },
				);
			}
		} finally {
			polling = false;
		}
	};

	pi.on("session_start", async (_event, ctx) => {
		clearInterval(poller);
		poller = setInterval(() => void pollHandoffs(ctx), POLL_MS);
		poller.unref?.();
	});

	pi.on("session_shutdown", async (event, ctx) => {
		clearInterval(poller);
		poller = undefined;
		// A reload keeps the same session going, so its claims stay.
		if (event.reason !== "reload") await runHook("session-end", ctx);
	});

	pi.on("tool_call", async (event, ctx) => {
		let result: HookOutput | undefined;
		if (event.toolName === "bash") {
			result = await runHook("pre-bash", ctx, { command: event.input.command });
		} else if (event.toolName === "write" || event.toolName === "edit") {
			result = await runHook("pre-write", ctx, { file_path: event.input.path });
		} else {
			return undefined;
		}
		const decision = result?.hookSpecificOutput?.permissionDecision;
		const reason = result?.hookSpecificOutput?.permissionDecisionReason ?? "devicelease";
		if (decision === "deny") return { block: true, reason };
		if (decision === "ask") {
			if (ctx.hasUI && (await ctx.ui.confirm("devicelease", reason))) return undefined;
			return { block: true, reason: `The user did not approve this command. ${reason}` };
		}
		return undefined;
	});

	pi.on("tool_result", async (event, ctx) => {
		if (event.toolName !== "bash") return undefined;
		const result = await runHook("heartbeat", ctx);
		const notice = result?.hookSpecificOutput?.additionalContext;
		if (!notice) return undefined;
		return { content: [...event.content, { type: "text" as const, text: notice }] };
	});
}
