import os
from dataclasses import dataclass

from devicelease import t3

HUMAN = "me"
AGENT_NAMES = ("claude", "codex", "opencode", "pi", "agy")

SESSION_VARIABLES = {"pi": "PI_SESSION_ID", "agy": "ANTIGRAVITY_CONVERSATION_ID"}
"""The variable each harness sets to name its session in the commands it runs."""


@dataclass(frozen=True)
class Owner:
    id: str
    pid: int | None = None
    pid_start: int | None = None
    t3_thread: str | None = None
    aliases: tuple[str, ...] = ()
    claude_session: str | None = None
    pi_session: str | None = None
    agy_conversation: str | None = None

    @property
    def human(self) -> bool:
        return self.id == HUMAN

    @property
    def ids(self) -> tuple[str, ...]:
        return (self.id,) + self.aliases


def resolve_owner(explicit: str | None = None, env=None) -> Owner:
    env = os.environ if env is None else env
    if explicit:
        return Owner(explicit)
    # A Claude Code session outlives its process: the harness restarts `claude` and resumes the
    # same session, so the claim is never tied to a PID. Inside T3 Code the thread owns the claim,
    # and the claim ends when the thread is settled. The session ID stays an alias so claims made
    # before T3 Code recorded the session still count as this owner's.
    # A harness started from another harness's shell inherits its session variable, so the
    # nearest harness process decides which variable names the session.
    if any(env.get(v) for v in SESSION_VARIABLES.values()):
        nearest = agent_name(find_agent_ancestor())
        if nearest in SESSION_VARIABLES and env.get(SESSION_VARIABLES[nearest]):
            return _session_owner(nearest, env[SESSION_VARIABLES[nearest]])
    session = env.get("CLAUDE_CODE_SESSION_ID")
    if session:
        thread = t3.thread_for_session(session)
        if thread:
            return Owner(f"t3:{thread}", t3_thread=thread, aliases=(session,),
                         claude_session=session)
        return Owner(session, claude_session=session)
    for harness, variable in SESSION_VARIABLES.items():
        if env.get(variable):
            return _session_owner(harness, env[variable])
    named = env.get("DEVICELEASE_OWNER")
    if named:
        return Owner(named)
    pid = find_agent_ancestor()
    if pid is not None:
        return Owner(f"pid:{pid}", pid, process_start(pid))
    sid = os.getsid(0)
    return Owner(f"sid:{sid}", sid, process_start(sid))


def _session_owner(harness: str, session: str) -> Owner:
    """Pi and Antigravity resume a session in a new process, so the session ID names the owner.
    The harness process still ends the claim: when it exits, its PID is dead."""
    pid = find_agent_ancestor()
    start = process_start(pid) if pid else None
    if harness == "pi":
        return Owner(f"pi:{session}", pid, start, pi_session=session)
    return Owner(f"agy:{session}", pid, start, agy_conversation=session)


def find_agent_ancestor() -> int | None:
    pid = os.getppid()
    while pid > 1:
        if _is_agent(pid):
            return pid
        parent = _parent(pid)
        if parent is None or parent == pid:
            return None
        pid = parent
    return None


def agent_name(pid: int | None) -> str | None:
    """Which of AGENT_NAMES the process is, or None."""
    if pid is None:
        return None
    names = set()
    try:
        with open(f"/proc/{pid}/comm") as f:
            names.add(f.read().strip())
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            argv = f.read().split(b"\0")
    except OSError:
        return None
    # Node-based agents run as `node /path/to/codex ...`, so the script name counts too.
    for arg in argv[:2]:
        if arg:
            names.add(os.path.basename(arg.decode(errors="replace")))
    return next((name for name in AGENT_NAMES if name in names), None)


def _is_agent(pid: int) -> bool:
    return agent_name(pid) is not None


def _stat_fields(pid: int) -> list[str] | None:
    try:
        with open(f"/proc/{pid}/stat") as f:
            data = f.read()
    except OSError:
        return None
    # Field 2 (comm) may contain spaces and parentheses; everything after the last ")" is safe.
    return data.rsplit(")", 1)[1].split()


def _parent(pid: int) -> int | None:
    fields = _stat_fields(pid)
    return int(fields[1]) if fields else None


def process_start(pid: int) -> int | None:
    fields = _stat_fields(pid)
    return int(fields[19]) if fields else None


def process_alive(pid: int, start: int | None) -> bool:
    current = process_start(pid)
    if current is None:
        return False
    return start is None or current == start
