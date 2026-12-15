"""Keeps Google's `android-cli` agent skill in line with the CLI it describes.

The skill's `references/interact.md` documents `android screen resolve --screen`, which the CLI
rejects: the flag is `--screenshot`. `android update` and `android skills update` reinstall the
skill into every agent's skill folder, so the wrong flag comes back after each update.
"""

import os
from pathlib import Path

SKILL_HOMES = (".claude", ".gemini", ".gemini/antigravity", ".android-studio", ".agents",
               ".copilot")
SKILL_FILE = Path("skills") / "android-cli" / "references" / "interact.md"
WRONG = "screen resolve --screen "
RIGHT = "screen resolve --screenshot "


def fix_android_cli_skill() -> list[Path]:
    """Corrects every installed copy that has the wrong flag, and returns the files it changed."""
    fixed = []
    for home in SKILL_HOMES:
        path = Path.home() / home / SKILL_FILE
        try:
            text = path.read_text()
        except FileNotFoundError:
            continue
        if WRONG not in text:
            continue
        temp = path.with_name(path.name + ".devicelease-tmp")
        temp.write_text(text.replace(WRONG, RIGHT))
        os.replace(temp, path)
        fixed.append(path)
    return fixed
