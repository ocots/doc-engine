"""How the engine runs Quarto and its pandoc, despite the crashes of Deno at its start.

`quarto` starts Deno, and `quarto pandoc` too, only to call pandoc. The Deno of Quarto 1.6 (1.46.3)
sometimes dies as it starts: SIGSEGV in sqlite3_initialize, on a thread that opens one of its
caches, before Quarto has done anything (14 identical reports of macOS in five days, December 2026).
So:

- pandoc is called directly, the one Quarto brings: no Deno, and several times faster;
- a rendering, which needs Quarto, is run again when it ends on that signal, and only then.
"""

from __future__ import annotations

import os
import platform
import shutil
import signal
import subprocess
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

ATTEMPTS = 3
# the signal itself (-11), or as the shell script `quarto` reports it (128 + 11)
CRASHED = {-signal.SIGSEGV, 128 + signal.SIGSEGV}
FOLDERS = {"arm64": "aarch64", "AMD64": "x86_64"}  # platform.machine() -> the folder of Quarto


def find_pandoc(quarto: str | None, machine: str) -> list[str]:
    """The command of the pandoc of Quarto: its program next to `quarto`, or `quarto pandoc` when
    it is not where Quarto puts it (another installation)."""
    if quarto:
        tools = Path(quarto).resolve().parent / "tools"
        for file in (tools / FOLDERS.get(machine, machine) / "pandoc", tools / "pandoc"):
            if file.is_file() and os.access(file, os.X_OK):
                return [str(file)]
    return ["quarto", "pandoc"]


@lru_cache(maxsize=None)
def pandoc() -> tuple[str, ...]:
    """The command to run pandoc, before its arguments. QUARTO_PANDOC, which Quarto reads too,
    gives another one."""
    given = os.environ.get("QUARTO_PANDOC")
    return (given,) if given else tuple(find_pandoc(shutil.which("quarto"), platform.machine()))


def again(command: Callable[[], subprocess.CompletedProcess],
          say: Callable[[str], None]) -> subprocess.CompletedProcess:
    """Run a command of Quarto, and again when Deno crashed, ATTEMPTS times at most. Any other
    failure is returned at once."""
    r = command()
    for attempt in range(2, ATTEMPTS + 1):
        if r.returncode not in CRASHED:
            break
        say(f"quarto: Deno crashed, run again ({attempt} of {ATTEMPTS})")
        r = command()
    return r
