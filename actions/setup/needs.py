#!/usr/bin/env python3
"""Say which tools the CI of a repository must install (actions/setup/action.yml).

    needs.py ROOT [--practical-works true|false]

ROOT is the root of the repository: its build.toml says whether Lean and Julia are used
(settings.py). With --practical-works true, Julia is also needed when a practical work has a
Project.toml. Its version is the one of the build, `julia` in content/metadata.toml.

Writes in the file $GITHUB_OUTPUT: `lean` (true or false), `lean-status` (the key of the cache that
keeps the status of the Lean library between two runs, or nothing) and `julia` (a version, or
nothing).
Exit 0, or 1 when the repository does not say what it needs.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
import tomllib
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ENGINE))
import settings  # noqa: E402


def julia_version(root: Path) -> str:
    version = tomllib.loads((root / "content/metadata.toml").read_text()).get("julia")
    if not isinstance(version, str) or not version:
        raise settings.SettingsError('content/metadata.toml: no julia = "<version>", but this '
                                     "repository runs Julia")
    return version


def lean_status_key(root: Path) -> str:
    """The same for two runs only when the status of one is right for the other: it has the
    sources of the library, as lean_status() reads them, and the program that writes the status."""
    import host
    import lean_library
    host.ROOT = root.resolve()  # the CI of the engine runs this from outside the repository
    sources = host.fingerprint(lean_library.lean_sources())
    writer = (ENGINE / "lean_library.py").read_bytes()
    return "lean-status-" + hashlib.sha256(sources.encode() + writer).hexdigest()


def needs(root: Path, practical_works: bool) -> dict[str, str]:
    on = settings.load(root)
    julia = on.julia or (practical_works and any((root / "content").rglob("Project.toml")))
    return {"lean": str(on.lean).lower(),
            "lean-status": lean_status_key(root) if on.lean else "",
            "julia": julia_version(root) if julia else ""}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", maxsplit=1)[0])
    parser.add_argument("root", type=Path)
    parser.add_argument("--practical-works", choices=["true", "false"], default="false")
    args = parser.parse_args()
    try:
        found = needs(args.root, args.practical_works == "true")
    except (settings.SettingsError, OSError, tomllib.TOMLDecodeError) as e:
        print(f"::error::{e}")
        return 1
    lines = "".join(f"{name}={value}\n" for name, value in found.items())
    print(lines, end="")
    with open(os.environ["GITHUB_OUTPUT"], "a") as f:
        f.write(lines)
    return 0


if __name__ == "__main__":
    sys.exit(main())
