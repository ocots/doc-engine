"""The environments that run the practical works: the Julia of Quarto and the Julia projects, the
virtual environments of Python and their locks (./build lock)."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import host
from host import BuildError, say, tr

# The virtual environments of the practical works in Python (#123), one per Python and set of
# requirements, shared like the Lean packages. OCOTS_PYTHON_STORE overrides the place.
PYTHON_STORE = Path(os.environ.get("OCOTS_PYTHON_STORE", "~/.cache/ocots/python")).expanduser()
# what Quarto's Jupyter engine needs, in every environment (besides requirements.txt)
PYTHON_BASE = ["jupyter", "ipykernel"]


def stop_stale_julia_server() -> None:
    """Quarto's Julia server (QuartoNotebookRunner) outlives the builds, one per machine, in
    the folder of the build that started it. Once that folder is gone (a removed worktree),
    every notebook fails ("`startpath` must be non-empty"): stop it, Quarto starts another."""
    r = subprocess.run(["pgrep", "-f", "quarto/julia"], capture_output=True, text=True, check=False)
    for pid in r.stdout.split():
        proc = Path(f"/proc/{pid}/cwd")
        if proc.exists():  # Linux
            cwd = os.readlink(proc)
        else:  # macOS
            out = subprocess.run(["lsof", "-a", "-p", pid, "-d", "cwd", "-Fn"],
                                 capture_output=True, text=True, check=False).stdout
            cwd = next((l[1:] for l in out.splitlines() if l.startswith("n")), "")
        if cwd and (cwd.endswith(" (deleted)") or not Path(cwd).exists()):
            subprocess.run(["kill", pid], check=False)
            say(tr("stopped Quarto's Julia server, started in {path} (removed)", path=cwd))


def quarto_julia() -> None:
    """The Julia of Quarto's engine (QUARTO_JULIA), for the practical works.

    The version is content/metadata.toml's `julia` (a juliaup channel, such as "1.10.11"),
    unless QUARTO_JULIA is already set. Quarto 1.11 runs notebooks on Julia 1.10 and 1.12; the
    QuartoNotebookRunner of Quarto 1.6 does not load on Julia 1.12 or later.
    """
    stop_stale_julia_server()
    if "QUARTO_JULIA" in host.ENV:
        return
    meta = tomllib.loads((host.ROOT / "content/metadata.toml").read_text())
    channel = meta.get("julia")
    if not channel or shutil.which("julia") is None:
        return
    r = subprocess.run(["julia", f"+{channel}", "-e", "print(Sys.BINDIR)"],
                       capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise BuildError(f"Julia {channel} (content/metadata.toml) is not installed: "
                         f"juliaup add {channel}")
    host.ENV["QUARTO_JULIA"] = str(Path(r.stdout.strip()) / "julia")


def julia_projects(edition: str, language: str | None) -> list[Path]:
    """The folders of the practical works of one assembly that have Julia (#47: a
    practical work declares its programming languages; a Python-only one has no project)."""
    return sorted({host.ROOT / "content" / d["folder"]
                   for d in host.documents(edition, language)
                   if d.get("folder") and d.get("proglang", "julia") == "julia"})


def python_requirements(folder: Path) -> list[str]:
    """The lines of the requirements.txt of a practical work, without comments, blank lines
    and spaces around (none when it has no such file)."""
    f = folder / "requirements.txt"
    lines = (l.split("#", 1)[0].strip() for l in f.read_text().splitlines()) if f.exists() else ()
    return [l for l in lines if l]


def python_env_key(requirements: list[str], python: str) -> str:
    """The key of an environment: the same Python (version) and the same requirements give
    the same key, a line more or less another one."""
    return hashlib.sha1(json.dumps([python, PYTHON_BASE, requirements]).encode()).hexdigest()[:12]


def python_version(python: str) -> str:
    r = subprocess.run([python, "-c", "import sys; print(*sys.version_info[:3], sep='.')"],
                       capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise BuildError(f"python: cannot run {python}")
    return r.stdout.strip()


# A practical work with a pyproject.toml has the exact versions of its packages, indirect ones
# included, in uv.lock (#125), as Manifest.toml does for Julia. Its environment is made from
# the lock by uv; a requirements.txt alone is still accepted (above).
PYTHON_LOCK = ("pyproject.toml", "uv.lock")
# the environment files of each language, that the archives of the other one do not hold
PYTHON_FILES = {*PYTHON_LOCK, "requirements.txt"}
JULIA_FILES = {"Project.toml", "Manifest.toml"}
_checked_locks: set[Path] = set()  # checked once per run


def python_locked(folder: Path) -> bool:
    """Whether a practical work locks its packages; two sources of them are refused."""
    if not (folder / "pyproject.toml").exists():
        return False
    if (folder / "requirements.txt").exists():
        raise BuildError(f"{folder.relative_to(host.ROOT)}: pyproject.toml and requirements.txt: "
                         "keep pyproject.toml (the archive gets a requirements.txt made from uv.lock)")
    return True


def need_uv(folder: Path) -> None:
    """No fallback without uv: pip would not install the versions of the lock."""
    if shutil.which("uv") is None:
        raise BuildError(f"{folder.relative_to(host.ROOT)} has a uv.lock and uv is not installed: "
                         "curl -LsSf https://astral.sh/uv/install.sh | sh (or: brew install uv)")


def check_python_lock(folder: Path) -> None:
    """The lock exists, follows pyproject.toml, and has what Quarto needs."""
    if folder in _checked_locks:
        return
    need_uv(folder)
    where = folder.relative_to(host.ROOT)
    lock = folder / "uv.lock"
    if not lock.exists():
        raise BuildError(f"{where}: no uv.lock: ./build lock")
    try:
        host.run(["uv", "lock", "--check", "-q", "--project", str(folder)])
    except BuildError as e:
        raise BuildError(f"{where}: uv.lock does not follow pyproject.toml (or uv cannot check "
                         f"it, see above): ./build lock ({e})") from e
    names = {p["name"] for p in tomllib.loads(lock.read_text()).get("package", [])}
    missing = [p for p in PYTHON_BASE if p not in names]
    if missing:
        raise BuildError(f"{where}: pyproject.toml has no {', '.join(missing)}, which Quarto needs: "
                         f"uv add --dev --project {where} {' '.join(missing)}")
    _checked_locks.add(folder)


def lock_python(upgrade: bool = False) -> None:
    """./build lock: write the uv.lock of every practical work that has a pyproject.toml. The
    versions already locked stay, unless --upgrade."""
    folders = [f.parent for f in sorted((host.ROOT / "content").rglob("pyproject.toml"))
               if ".venv" not in f.parts]
    if not folders:
        say(tr("no practical work with a pyproject.toml"))
    for folder in folders:
        need_uv(folder)
        host.run(["uv", "lock", "-q", *(["--upgrade"] if upgrade else []),
                  "--project", str(folder)])
        host.REPORT.result(str((folder / "uv.lock").relative_to(host.ROOT)))


def export_requirements(folder: Path, target: Path) -> None:
    """The requirements.txt of the archive, for those who do not have uv: the versions of the
    lock, without the tools of the author (the group dev: Jupyter)."""
    r = subprocess.run(["uv", "export", "-q", "--frozen", "--no-dev", "--no-emit-project",
                        "--no-hashes", "--no-annotate", "--no-header", "--project", str(folder)],
                       env=host.ENV, capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise BuildError(f"{folder.relative_to(host.ROOT)}: uv export failed: {r.stderr.strip()}")
    target.write_text("# Généré depuis uv.lock : ne pas modifier.\n" + r.stdout)


def python_env(folder: Path) -> str:
    """The Python of the environment of a practical work (Jupyter, ipykernel and its
    requirements.txt), created in the store on the first use and shared afterwards.

    Nothing is installed in the Python of the machine (it may be managed by the system,
    PEP 668). With a uv.lock, uv installs exactly its versions; otherwise the tool is uv
    when it is there, `python -m venv` if not. The folder's
    .used is touched at every build: `./build prune` removes what is not used any more.
    """
    base = host.ENV.get("OCOTS_PYTHON", host.ENV.get("QUARTO_PYTHON", sys.executable))
    locked = python_locked(folder)
    if locked:
        check_python_lock(folder)
        requirements = ["uv.lock", (folder / "uv.lock").read_text()]
    else:
        requirements = python_requirements(folder)
    env = PYTHON_STORE / python_env_key(requirements, python_version(base))
    python = env / "bin" / "python"
    if not (env / ".ready").exists():
        shutil.rmtree(env, ignore_errors=True)  # an installation that did not end
        env.parent.mkdir(parents=True, exist_ok=True)
        packages = [f"{folder.relative_to(host.ROOT)}/uv.lock"] if locked \
            else [*PYTHON_BASE, *requirements]
        host.REPORT.note(tr("Python: creating the environment {name} ({packages})", name=env.name,
                       packages=", ".join(packages)))
        reqfile = folder / "requirements.txt"
        try:
            if locked:
                host.run(["uv", "sync", "-q", "--frozen", "--no-install-project", "--python", base,
                     "--project", str(folder)], env={"UV_PROJECT_ENVIRONMENT": str(env)})
            elif shutil.which("uv"):
                host.run(["uv", "venv", "-q", "--python", base, str(env)])
                host.run(["uv", "pip", "install", "-q", "--python", str(python), *PYTHON_BASE,
                     *(["-r", str(reqfile)] if requirements else [])])
            else:
                host.run([base, "-m", "venv", str(env)])
                host.run([str(python), "-m", "pip", "install", "-q", *PYTHON_BASE,
                     *(["-r", str(reqfile)] if requirements else [])])
        except BuildError as e:
            shutil.rmtree(env, ignore_errors=True)
            raise BuildError(f"python: the environment of {folder.relative_to(host.ROOT)} cannot "
                             f"be created, check its {'uv.lock' if locked else 'requirements.txt'} "
                             f"({e})") from e
        (env / ".ready").write_text("\n".join(packages) + "\n")
    (env / ".used").touch()
    return str(python)


def python_docs(edition: str, language: str | None) -> list[dict]:
    """The documents of one assembly that are practical works in Python."""
    return [d for d in host.documents(edition, language)
            if d.get("folder") and d.get("proglang") == "python"]


def in_python(doc: dict | None) -> bool:
    """Whether a document is a practical work in Python."""
    return bool(doc and doc.get("folder") and doc.get("proglang") == "python")


def quarto_options(doc: dict | None) -> list[str]:
    """The options of `quarto render` for one document. Quarto keeps the Jupyter kernel of a
    file for some minutes, and the next render takes it as it was started, by hand or by an
    older engine: a practical work in Python always gets a new one (#172)."""
    return ["--no-execute-daemon"] if in_python(doc) else []


def quarto_env(doc: dict | None) -> dict:
    """The environment of Quarto for one document: QUARTO_PYTHON is the environment of its
    practical work when it is in Python (#123). Jupyter takes the kernel python3 of that
    environment before one installed for the user, which may be another Python. To be given
    with quarto_options: a kernel that Quarto kept ignores these variables. The path of the
    kernel that Quarto writes in a notebook does not say which one ran."""
    if in_python(doc):
        return {"QUARTO_PYTHON": python_env(host.ROOT / "content" / doc["folder"]),
                "JUPYTER_PREFER_ENV_PATH": "1"}
    return {}


def page_doc(page: str, docs: list[dict]) -> dict | None:
    """The document of a page of a practical work (tp-1-python.qmd: the notebook tp-1-python)."""
    return next((d for d in docs if d.get("notebook") == page.removesuffix(".qmd")), None)


def instantiate(edition: str, language: str | None) -> None:
    """Install the packages of every practical work (its Project.toml for Julia, a virtual
    environment for Python), once."""
    quarto_julia()
    julia = host.ENV.get("QUARTO_JULIA", "julia")
    for folder in julia_projects(edition, language):
        if (folder / "Project.toml").exists():
            host.run([julia, f"--project={folder}", "-e", "using Pkg; Pkg.instantiate()"])
    for doc in python_docs(edition, language):
        python_env(host.ROOT / "content" / doc["folder"])
