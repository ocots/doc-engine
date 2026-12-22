"""The settings of a repository that uses the engine: build.toml, at its root.

    schema = 1

    [steps]
    lean = false            # lean/: proofs checked by every build
    julia = false           # code/: its tests in ./build test, its experiments in ./build data

    [checks]
    personal-data = true    # ./build test and the publication refuse personal data

Every key is required: a step or a check is off because the file says so, never because a
key or a folder is missing. What the document is (title, language, main PDF, chapters or
sections) stays in content/metadata.toml.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

FILE = "build.toml"
SCHEMA = 1
KEYS = {"steps": ("lean", "julia"), "checks": ("personal-data",)}
# the folder that a step works on
FOLDERS = {"lean": "lean", "julia": "code"}


class SettingsError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    lean: bool
    julia: bool
    personal_data: bool


def load(root: Path) -> Settings:
    """The settings of the repository ROOT. SettingsError says what to write in the file."""
    path = root / FILE
    if not path.is_file():
        raise SettingsError(f"no file {FILE} at the root of the repository: see tools/settings.py")
    try:
        data = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as e:
        raise SettingsError(f"{FILE}: {e}") from e
    schema = data.pop("schema", None)
    if type(schema) is not int or schema != SCHEMA:
        raise SettingsError(f"{FILE}: schema = {schema!r}, but this version of the engine "
                            f"reads schema = {SCHEMA}")
    unknown = sorted(set(data) - set(KEYS))
    if unknown:
        raise SettingsError(f"{FILE}: unknown: {', '.join(unknown)}")
    values = {}
    for table, keys in KEYS.items():
        given = data.get(table, {})
        if not isinstance(given, dict):
            raise SettingsError(f"{FILE}: {table} must be a table, [{table}]")
        unknown = sorted(set(given) - set(keys))
        if unknown:
            raise SettingsError(f"{FILE}: [{table}] unknown: {', '.join(unknown)}")
        for key in keys:
            if not isinstance(given.get(key), bool):
                raise SettingsError(f"{FILE}: [{table}] {key} must be true or false")
            values[key.replace("-", "_")] = given[key]
    for step, folder in FOLDERS.items():
        if values[step] and not (root / folder).is_dir():
            raise SettingsError(f"{FILE}: [steps] {step} = true, but there is no folder {folder}/")
    return Settings(**values)
