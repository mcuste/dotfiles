import json
import os
import re
import shutil
import subprocess
from itertools import batched
from pathlib import Path

MANAGERS = (
    "bun",
    "cargo",
    "dotnet",
    "gem",
    "go",
    "luarocks",
    "mas",
    "npm",
    "pip",
    "pipx",
    "pnpm",
    "uv",
)
_BREW = (Path("/opt/homebrew"), Path("/usr/local"))
_JS_NAME = r"(?:@[\w.-]+/)?[\w][\w.-]*"


def _paths(manager):
    # PATH may contain project scripts, virtual environments and version shims.
    home = Path.home()
    if manager == "npm":
        return [
            root / "lib/node_modules"
            for root in (*_BREW, home / ".npm-global", home / ".local")
        ]
    extra = {
        "bun": [home / ".bun/bin"],
        "cargo": [home / ".cargo/bin", *(root / "opt/rustup/bin" for root in _BREW)],
        "dotnet": [root / "opt/dotnet@8/bin" for root in _BREW],
        "gem": [*(root / "opt/ruby/bin" for root in _BREW), Path("/usr/bin")],
        "go": [Path("/usr/local/go/bin")],
        "pipx": [home / ".local/bin"],
        "pnpm": [home / "Library/pnpm", home / "Library/pnpm/bin"],
        "uv": [home / ".local/bin"],
    }
    return [*(root / "bin" for root in _BREW), *extra.get(manager, ())]


def _safe_directory(path):
    if not path.is_absolute() or any(
        p in ("..", ".secrets", ".ssh") or p.startswith(".env") for p in path.parts
    ):
        return False
    return (
        not any(p.is_symlink() for p in reversed(path.parents))
        and not path.is_symlink()
    )


def _sources(manager):
    seen = set()
    names = ("python3", "python") if manager == "pip" else (manager,)
    for directory in _paths(manager):
        if manager == "npm":
            if _safe_directory(directory) and directory.is_dir():
                yield directory
            continue
        for name in names:
            path = shutil.which(name, path=str(directory))
            if not path:
                continue
            target = Path(path).resolve()
            if target in seen or not target.is_relative_to(directory.parent.resolve()):
                continue
            if manager == "pip" and any(
                (p.parent.parent / "pyvenv.cfg").exists() for p in (Path(path), target)
            ):
                continue
            seen.add(target)
            yield path


def _modules(directory, notes, scope=""):
    for entry in directory.iterdir():
        if entry.name.startswith("."):
            continue
        if not entry.is_dir(follow_symlinks=False):
            notes.add("npm: skipped links or non-package entries")
            continue
        if not scope and re.fullmatch(r"@[\w.-]+", entry.name):
            yield from _modules(entry, notes, entry.name + "/")
            continue
        manifest = entry / "package.json"
        name = scope + entry.name
        try:
            if not re.fullmatch(_JS_NAME, name) or not manifest.is_file(
                follow_symlinks=False
            ):
                raise ValueError
            data = json.loads(manifest.read_bytes())
            if not isinstance(data, dict) or data.get("name") != name:
                raise ValueError
            yield name, data.get("version"), str(entry)
        except (OSError, ValueError):
            notes.add("npm: skipped unreadable or unmatched metadata")


def _go(tool, run, notes):
    env = json.loads(run(tool, "env", "-json", "GOBIN", "GOPATH"))
    directory = (
        Path(env["GOBIN"])
        if env["GOBIN"]
        else Path(env["GOPATH"].split(os.pathsep)[0]) / "bin"
    )
    if not _safe_directory(directory):
        raise ValueError
    if not directory.exists():
        return
    files = (
        str(p)
        for p in directory.iterdir()
        if not p.name.startswith(".")
        and p.is_file(follow_symlinks=False)
        and os.access(p, os.X_OK)
    )
    for batch in batched(files, 100):
        unknown = set(batch)
        path = None
        package = None
        for line in run(tool, "version", "-m", *batch).splitlines():
            if not line.startswith("\t"):
                path = line.rpartition(": ")[0]
                package = None
            elif line.startswith("\tpath\t"):
                package = line.removeprefix("\tpath\t")
            elif path in unknown and line.startswith("\tmod\t"):
                _, _, module, version, *_ = line.split("\t")
                name = package or module
                if (name == module or name.startswith(module + "/")) and re.fullmatch(
                    r"[\w.-]+(?:/[\w.+-]+)*", name
                ):
                    unknown.remove(path)
                    yield name, version, path
        if unknown:
            notes.add("go: some executables lack recognized module metadata")


def _listing(manager, tool, run, notes, verify):
    if manager == "npm":
        yield from _modules(tool, notes)
    elif manager == "go":
        yield from _go(tool, run, notes)
    elif manager == "pnpm":
        for root in json.loads(run(tool, "list", "-g", "--depth=0", "--json")):
            for name, package in root.get("dependencies", {}).items():
                if re.fullmatch(_JS_NAME, name):
                    yield name, package.get("version"), root["path"]
                else:
                    notes.add("pnpm: skipped unrecognized names")
    elif manager == "pipx":
        for name, venv in json.loads(run(tool, "list", "--json"))["venvs"].items():
            yield name, venv["metadata"]["main_package"].get("package_version"), tool
    elif manager == "pip":
        output = run(
            tool,
            "-B",
            "-E",
            "-P",
            "-m",
            "pip",
            "--isolated",
            "--disable-pip-version-check",
            "list",
            *([] if verify else ["--not-required"]),
            "--format=json",
            "--verbose",
        )
        for package in json.loads(output):
            yield package["name"], package.get("version"), package["location"]
    elif manager == "gem":
        for line in run(tool, "list", "--local").splitlines():
            if match := re.fullmatch(r"([\w.-]+) \(([^()]+)\)", line):
                name, versions = match.groups()
                for version in versions.split(", "):
                    if not version.startswith("default:"):
                        yield name, version.partition(" ")[0], tool
            elif line.strip() and line != "*** LOCAL GEMS ***":
                notes.add("gem: skipped unrecognized output")
    elif manager == "luarocks":
        for line in run(tool, "list", "--porcelain").splitlines():
            name, version, status, tree = line.split("\t")
            if status == "installed":
                yield name, version, tree
    else:
        args, pattern, skip = {
            "bun": (
                ("pm", "ls", "-g"),
                rf"[├└]── ({_JS_NAME})@(\S+)",
                r".* node_modules \(\d+\)",
            ),
            "cargo": (
                ("install", "--list"),
                r"([\w-]+) v(\d\S*?)(?: \(.+\))?:",
                r"\s+.+",
            ),
            "dotnet": (
                ("tool", "list", "--global"),
                r"([\w.-]+)\s+(\d\S*)\s+.+",
                r"Package Id.*|-+",
            ),
            "mas": (("list",), r"\s*(\d+\s+.+?)\s+\(([^()]+)\)", r""),
            "uv": (("tool", "list"), r"([\w.-]+) v(\S+)(?: \(.+\))?", r"- .+"),
        }[manager]
        for line in run(tool, *args).splitlines():
            if match := re.fullmatch(pattern, line.rstrip()):
                name, version = match.groups()
                yield " ".join(name.split()), version, tool
            elif line.strip() and not re.fullmatch(skip, line.rstrip()):
                notes.add(f"{manager}: skipped unrecognized output")


def scan(
    manager: str, run, sources=(), *, verify=False
) -> tuple[list[dict], list[str]]:
    if manager not in MANAGERS:
        raise ValueError("Unknown package manager")
    notes = set()
    rows = {}
    found = set()
    for source in _sources(manager):
        if sources and source not in sources:
            continue
        found.add(source)
        try:
            for name, version, location in _listing(
                manager, source, run, notes, verify
            ):
                if (
                    not name.isprintable()
                    or not location.isprintable()
                    or not os.path.isabs(location)
                ):
                    notes.add(f"{manager}: skipped invalid package identity")
                    continue
                if manager in ("pip", "pipx", "luarocks") and not re.fullmatch(
                    r"[\w.-]+", name
                ):
                    notes.add(f"{manager}: skipped unrecognized names")
                    continue
                row = {"manager": manager, "name": name, "location": location}
                if manager != "npm":
                    row["executable"] = source
                if isinstance(version, str) and re.fullmatch(r"[\w.+-]+", version):
                    row["version"] = version
                rows.setdefault((name, location, row.get("version")), row)
        except (
            OSError,
            subprocess.SubprocessError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ):
            notes.add(f"{manager}: failed or incomplete inventory")
            continue
        # These managers share one user or system inventory across launchers.
        if manager in ("bun", "cargo", "dotnet", "go", "mas", "pipx", "uv"):
            break
    if not found or set(sources) - found:
        notes.add(f"{manager}: unavailable")
    if manager == "npm":
        notes.add("npm: standard global metadata only, custom prefixes not checked")
    return list(rows.values()), sorted(notes)
