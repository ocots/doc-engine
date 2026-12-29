"""One build at a time in a checkout: two of them write the same generated files in render/, and
stop on a missing file or, worse, mix their pages. The second one says so, and waits."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from host import say, tr

try:
    import fcntl
except ImportError:  # Windows: no lock
    fcntl = None  # type: ignore[assignment]


def _take(path: Path) -> int | None:
    """The open file, locked; None if another process has it. The system frees the lock of a
    process that stops, however it does."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return None
    # ./build clean may have removed the file since it was opened: this lock guards nothing
    if not path.exists() or os.stat(path).st_ino != os.fstat(fd).st_ino:
        os.close(fd)
        return None
    return fd


def _holder(path: Path) -> str:
    """The command that builds now, and since when; empty if it has not said it yet."""
    try:
        said = json.loads(path.read_text())
        return f" (./build {said['command']}, {said['since']})"
    except (OSError, ValueError, KeyError):
        return ""


@contextmanager
def one_build(path: Path, command: str, pause: float = 0.5) -> Iterator[None]:
    """Hold the lock file PATH during the build made by COMMAND, after the build in progress."""
    if fcntl is None:
        yield
        return
    waiting = False
    while (fd := _take(path)) is None:
        if not waiting:
            say(tr("another build is running in this folder{which}: waiting for its end",
                   which=_holder(path)))
            waiting = True
        time.sleep(pause)
    try:
        os.ftruncate(fd, 0)
        os.write(fd, json.dumps({"command": command,
                                 "since": time.strftime("%H:%M:%S")}).encode())
        yield
    finally:
        os.ftruncate(fd, 0)
        os.close(fd)  # frees it
