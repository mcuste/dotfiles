import re
import shlex
from collections import defaultdict
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

import disk


def size(count):
    if count is None:
        return "unmeasured"
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if count < 1024 or unit == "TiB":
            return f"{count:.1f} {unit}"
        count /= 1024


def label(row):
    if "path" in row:
        return f"{row['id']} {size(row['bytes'])} {row['path']} ({row['kind']})"
    manager = row["manager"]
    if manager == "brew":
        manager += " " + row["kind"]
    name = row.get("token", row["name"])
    if manager == "gem" and row.get("duplicate") and row.get("version"):
        name += " " + row["version"]
    return f"{row['id']} {manager} {name} at {row['location']}"


def show(report, limit, scope="all", managers=None, find=""):
    query = find.casefold()
    if scope != "disk" and report["managers"]:
        rows = [
            r for r in report["packages"] if not managers or r["manager"] in managers
        ]
        if find:
            rows = [r for r in rows if query in label(r).casefold()]
        else:
            rows = [r for r in rows if not r.get("required_by")]
            if limit:
                rows.sort(
                    key=lambda r: (
                        not r["duplicate"],
                        not r.get("automatic"),
                        r["status"] == "managed",
                    )
                )
        print(f"Packages ({len(rows)} matches): {', '.join(report['managers'])}")
        for row in rows[: limit or None]:
            flags = [row["status"]]
            if row["duplicate"]:
                flags.append("multiple installs")
            if row.get("automatic"):
                flags.append("automatic")
            if row.get("required_by"):
                flags.append("required by " + ", ".join(row["required_by"]))
            print(
                f"{label(row)} [{'; '.join(flags)}] {row.get('purpose') or 'purpose unknown'}"
            )
    if scope != "packages" and not managers and report["disk"]:
        files = [r for r in report["disk"] if query in label(r).casefold()]
        print(f"Disk ({len(files)} matches, allocated bytes, not a savings estimate):")
        for row in files[: limit or None]:
            print(f"{label(row)}: {row['evidence']}")
    unavailable = []
    for note in report["notes"]:
        if note.endswith(": unavailable"):
            unavailable.append(note.removesuffix(": unavailable"))
        else:
            print(f"Coverage: {note}")
    if unavailable:
        print(f"Unavailable: {', '.join(unavailable)}")


def preview(row):
    manager = row["manager"]
    name = row.get("token", row["name"])
    if not re.fullmatch(r"[\w@][\w@+./-]*", name) or ".." in name:
        return "Check the exact native removal command manually."
    if manager == "brew":
        command = shlex.join([row["executable"], "uninstall", "--" + row["kind"], name])
        return "HOMEBREW_NO_AUTOREMOVE=1 HOMEBREW_NO_AUTO_UPDATE=1 " + command
    if manager == "gem" and row.get("version"):
        return shlex.join(
            [row["executable"], "uninstall", name, "--version", row["version"]]
        )
    commands = {
        "bun": ["remove", "--global"],
        "cargo": ["uninstall"],
        "dotnet": ["tool", "uninstall", "--global"],
        "pip": ["-E", "-P", "-m", "pip", "--isolated", "uninstall"],
        "pipx": ["uninstall"],
        "pnpm": ["remove", "--global"],
        "uv": ["tool", "uninstall"],
    }
    if manager in commands:
        return shlex.join([row["executable"], *commands[manager], name])
    if manager == "go":
        return "Confirm the standalone executable and its owner before removing this exact file."
    return "Check the manager's version, scope and native removal command manually."


def key(row):
    return (
        row["manager"],
        row["location"],
        row.get("kind"),
        row["name"],
        row.get("version") if row["manager"] == "gem" else None,
    )


def path_status(row):
    try:
        current = disk.identity(Path(row["path"]))
    except FileNotFoundError:
        return "absent"
    except (OSError, ValueError):
        return "inaccessible or unsafe"
    return "present" if current == row["identity"] else "changed"


def check(report, ids, collect, *, verify):
    selected = set(ids)
    packages = [r for r in report["packages"] if r["id"] in selected]
    files = [r for r in report["disk"] if r["id"] in selected]
    if len(packages) + len(files) != len(selected) or not selected:
        print("Use only exact IDs from this report.")
        return False
    results = (
        collect({r["manager"] for r in packages}, selected=packages, verify=verify)
        if packages
        else {}
    )
    live = defaultdict(list)
    for rows, notes in results.values():
        for row in rows:
            live[key(row)].append(row)
        for note in notes:
            print(f"Coverage: {note}")

    ok = True
    ordered = TopologicalSorter()
    commands = {}
    brew_ids = {
        (r["location"], f"{r['kind']}:{r['token']}"): r["id"]
        for r in packages
        if r["manager"] == "brew"
    }
    for row in packages:
        matches = live[key(row)]
        if not matches:
            state = "unknown" if results[row["manager"]][1] else "absent"
        elif len(matches) != 1 or any(
            row.get(k) != matches[0].get(k) for k in ("version", "executable", "token")
        ):
            state = "changed or ambiguous"
        else:
            state = "present"
        if verify or state != "present":
            print(f"{label(row)}: {state}")
            ok &= verify and state == "absent"
            continue
        current = matches[0]
        ordered.add(row["id"])
        for dependent in current.get("required_by", []):
            other = brew_ids.get((row["location"], dependent))
            if other:
                ordered.add(row["id"], other)
            else:
                print(f"{label(row)}: blocked by {dependent}")
                ok = False
        warning = f"; {row['role']} may reinstall" if row.get("role") else ""
        commands[row["id"]] = (
            f"{label(row)} [{row['status']}{warning}]\n  {preview(current)}"
        )

    for row in files:
        state = path_status(row)
        print(f"{label(row)}: {state}")
        ok &= state == ("absent" if verify else "present")
    if verify or not ok:
        return ok
    try:
        order = list(ordered.static_order())
    except CycleError:
        print("Blocked: dependency cycle.")
        return False
    print(
        "Preview only. Check ownership, cross-manager dependencies and side effects before approval."
    )
    for item in order:
        print(commands[item])
    return True
