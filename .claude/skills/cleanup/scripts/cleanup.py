import argparse
import json
import os
import subprocess
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic

import brew
import declarations
import disk
import review
import tools

ROOT = Path(__file__).resolve().parents[4]
SCRATCH = ROOT / ".scratch"
MANAGERS = ("brew", *tools.MANAGERS)


def run(*args):
    env = dict(
        os.environ,
        HOMEBREW_NO_AUTO_UPDATE="1",
        HOMEBREW_NO_ANALYTICS="1",
        GOTOOLCHAIN="local",
        RUSTUP_AUTO_INSTALL="0",
        UV_OFFLINE="1",
        PIP_DISABLE_PIP_VERSION_CHECK="1",
        COREPACK_ENABLE_NETWORK="0",
        DOTNET_CLI_TELEMETRY_OPTOUT="1",
        DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE="true",
    )
    return subprocess.run(
        args,
        check=True,
        cwd="/",
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        timeout=15,
    ).stdout


def collect(managers, *, include_disk=False, deep=False, selected=(), verify=False):
    results = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        jobs = {}
        if include_disk:
            jobs["disk"] = pool.submit(disk.scan, deep=deep)
        for manager in sorted(set(managers)):
            if manager not in MANAGERS:
                raise ValueError("Unknown manager")
            sources = {
                item["executable"]
                for item in selected
                if item["manager"] == manager and "executable" in item
            }
            jobs[manager] = (
                pool.submit(brew.scan, run, sources)
                if manager == "brew"
                else pool.submit(tools.scan, manager, run, sources, verify=verify)
            )
        for source, job in jobs.items():
            try:
                results[source] = job.result()
            except (
                OSError,
                subprocess.SubprocessError,
                KeyError,
                TypeError,
                ValueError,
            ) as error:
                results[source] = [], [f"{source}: incomplete ({type(error).__name__})"]
    return results


def scan(args):
    start = monotonic()
    managers = [] if args.scope == "disk" else args.manager or MANAGERS
    results = collect(managers, include_disk=args.scope != "packages", deep=args.deep)
    files, notes = results.pop("disk", ([], []))
    packages = []
    for items, issues in results.values():
        packages.extend(items)
        notes.extend(issues)
    if set(managers) - {"brew"}:
        notes.append(
            "Standard tool prefixes only. Non-Homebrew dependencies need review."
        )
    if packages:
        notes.extend(
            declarations.annotate(
                packages,
                ROOT / "ansible",
                profile=args.profile,
                category=args.category,
                interactive=args.interactive,
                host=args.host,
                groups=args.group,
            )
        )
    counts = Counter(item["name"].casefold() for item in packages)
    packages.sort(
        key=lambda item: (item["manager"], item["name"].casefold(), item["location"])
    )
    files.sort(key=lambda item: (-(item["bytes"] or 0), item["path"]))
    for i, item in enumerate(packages, 1):
        item["id"] = f"P{i}"
        item["duplicate"] = counts[item["name"].casefold()] > 1
    for i, item in enumerate(files, 1):
        item["id"] = f"D{i}"
    report = {
        "packages": packages,
        "disk": files,
        "notes": notes,
        "managers": sorted(results),
    }
    SCRATCH.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", dir=SCRATCH, prefix="cleanup-", suffix=".json", delete=False
    ) as out:
        json.dump(report, out)
    print(f"Report: .scratch/{Path(out.name).name} ({monotonic() - start:.2f}s)")
    review.show(report, limit=args.limit)


def main():
    parser = argparse.ArgumentParser(
        description="Read-only macOS cleanup review. No uninstall or delete actions."
    )
    actions = parser.add_subparsers(dest="action", required=True)
    audit = actions.add_parser("scan", help="save a new private report in .scratch")
    audit.add_argument(
        "scope", choices=["all", "packages", "disk"], nargs="?", default="all"
    )
    audit.add_argument("--profile", choices=["personal", "work"])
    audit.add_argument("--category", choices=["headless", "desktop"])
    audit.add_argument(
        "--interactive", action="store_true", help="include attended desktop roles"
    )
    audit.add_argument("--host", default="localhost")
    audit.add_argument("--group", action="append", default=[])
    audit.add_argument(
        "--deep", action="store_true", help="include application remnant metadata"
    )
    show = actions.add_parser(
        "show", help="filter the report without reading live inventories"
    )
    show.add_argument(
        "--find", default="", help="include matching dependencies, names and paths"
    )
    show.add_argument("--scope", choices=["all", "packages", "disk"], default="all")
    for command in (audit, show):
        command.add_argument("--manager", choices=MANAGERS, action="append")
        command.add_argument(
            "--limit", type=int, default=8, help="rows per section, 0 for all"
        )
    plan = actions.add_parser(
        "plan", help="recheck selection and preview native commands only"
    )
    verify = actions.add_parser(
        "verify", help="check whether selected items are now absent"
    )
    for command in (show, plan, verify):
        command.add_argument("report", type=Path)
    for command in (plan, verify):
        command.add_argument("ids", nargs="+", help="exact report IDs, e.g. P5 D3")
    args = parser.parse_args()
    if SCRATCH.is_symlink():
        parser.error("Refusing a linked scratch directory")
    if getattr(args, "limit", 0) < 0:
        parser.error("Use a nonnegative limit")
    if args.action == "scan":
        if args.scope != "disk" and not (args.profile and args.category):
            parser.error("Package scans need --profile and --category")
        if args.interactive and args.category != "desktop":
            parser.error("--interactive requires --category desktop")
        if (args.manager and args.scope == "disk") or (
            args.deep and args.scope == "packages"
        ):
            parser.error("Use --manager for packages and --deep for disk")
        scan(args)
        return
    path = args.report.absolute()
    if path.parent != SCRATCH or not path.match("cleanup-*.json") or path.is_symlink():
        parser.error("Use the original .scratch/cleanup-*.json report")
    try:
        report = json.loads(path.read_text())
        if args.action == "show":
            review.show(report, args.limit, args.scope, args.manager, args.find)
        elif not review.check(
            report, args.ids, collect, verify=args.action == "verify"
        ):
            raise SystemExit(1)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"Cannot use this report or selection ({type(error).__name__})")


if __name__ == "__main__":
    main()
