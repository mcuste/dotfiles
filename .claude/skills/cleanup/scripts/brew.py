import json
import subprocess
from collections import defaultdict
from pathlib import Path

BREWS = (Path("/opt/homebrew/bin/brew"), Path("/usr/local/bin/brew"))


def inventory(data, executable):
    prefix = str(executable.parent.parent)
    rows = []
    providers = defaultdict(list)
    edges = set()
    for kind, items in [("formula", data["formulae"]), ("cask", data["casks"])]:
        for item in items:
            if kind == "formula":
                name = item["name"]
                token = item.get("full_name", name)
                aliases = item.get("aliases", []) + item.get("oldnames", [])
                installed = item["installed"]
                version = ", ".join(keg["version"] for keg in installed)
                automatic = bool(installed) and all(
                    keg.get("installed_as_dependency")
                    and not keg.get("installed_on_request")
                    for keg in installed
                )
                dependencies = set(item.get("dependencies", []))
                for keg in installed:
                    dependencies.update(
                        dep["full_name"] for dep in keg.get("runtime_dependencies", [])
                    )
                needs = {"formula": dependencies}
            else:
                name = item["token"]
                token = item.get("full_token", name)
                aliases = item.get("old_tokens", [])
                version = item["installed"]
                automatic = False
                needs = item.get("depends_on") or {}

            row = {
                "manager": "brew",
                "name": name,
                "token": token,
                "kind": kind,
                "location": prefix,
                "executable": str(executable),
                "version": version,
                "purpose": " ".join((item.get("desc") or "").split()),
                "automatic": automatic,
                "required_by": [],
            }
            rows.append(row)
            for alias in {token, name, *aliases}:
                providers[kind, alias].append(row)
            for dep_kind in ("formula", "cask"):
                deps = needs.get(dep_kind, [])
                for dep in [deps] if isinstance(deps, str) else deps:
                    edges.add((dep_kind, dep, f"{kind}:{token}"))

    for kind, name, dependent in sorted(edges):
        for provider in providers.get((kind, name)) or providers.get(
            (kind, name.split("/")[-1]), []
        ):
            provider["required_by"].append(dependent)
    return rows


def scan(run, sources=()):
    rows, notes = [], []
    found = set()
    for executable in BREWS:
        if sources and str(executable) not in sources:
            continue
        if not executable.is_file():
            continue
        found.add(str(executable))
        try:
            data = json.loads(run(str(executable), "info", "--json=v2", "--installed"))
            rows.extend(inventory(data, executable))
        except (
            OSError,
            subprocess.SubprocessError,
            AttributeError,
            KeyError,
            TypeError,
            ValueError,
        ) as error:
            notes.append(f"{executable}: incomplete ({type(error).__name__})")
    if not found or set(sources) - found:
        notes.append("brew: unavailable")
    return rows, notes
