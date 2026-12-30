"""Read macOS cache allocation and app ownership hints without opening user data."""

import os
import plistlib
import re
import stat
from contextlib import ExitStack, contextmanager
from pathlib import Path
from xml.parsers.expat import ExpatError

_SYSTEM = Path("/")
_HOME = Path.home()
_DEVELOPER = (
    ".npm/_cacache",
    ".bun/install/cache",
    ".cargo/registry/cache",
    ".gradle/caches",
    ".go/pkg/mod/cache/download",
    "go/pkg/mod/cache/download",
    "Library/pnpm/store",
)
_DEEP = (
    "Application Support",
    "Preferences",
    "Saved Application State",
    "Containers",
    "Group Containers",
    "LaunchAgents",
)
_SUFFIX = {
    "app": ".app",
    "Preferences": ".plist",
    "Saved Application State": ".savedState",
    "LaunchAgents": ".plist",
    "LaunchDaemons": ".plist",
}
_SKIP = re.compile(
    r"^\.|^com\.apple(?:\.|$)|^apple(?:\.|$)|[\x00-\x1f\x7f]|"
    r"keychain|credential|password|secret|token|\.pem$|\.key$|^id_[a-z]+|"
    r"icloud|cloudstorage|clouddocs|mobile documents|mobilesync|dropbox|onedrive|google drive|backup|snapshot|"
    r"^(?:system|private|trash|documents|downloads|desktop|projects?|source|src|build|target|node_modules|"
    r"venv|deriveddata|diagnosticreports|crashreporter|safari|history|login data|cookies|"
    r"addressbook|mail|messages|calendars|photos|cloudkit|fileprovider|tcc)$",
    re.IGNORECASE,
)
_MAX_ENTRIES = 250_000
_MAX_ROOT_ENTRIES = 8_000
_MAX_PLIST = 1 << 20


def _locations(deep):
    user = _HOME / "Library"
    system = _SYSTEM / "Library"
    yield _HOME / ".cache", "cache"
    for library in (user, system):
        yield library / "Caches", "cache"
        yield library / "Logs", "log"
    for name in _DEVELOPER:
        yield _HOME / name, "developer cache"
    if deep:
        for name in _DEEP:
            yield user / name, name
        for name in ("Application Support", "LaunchAgents", "LaunchDaemons"):
            yield system / name, name


@contextmanager
def _directories(fd, device, *parts):
    with ExitStack() as stack:
        for part in parts:
            fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            stack.callback(os.close, fd)
            current = os.fstat(fd).st_dev
            if current != device:
                raise ValueError("different volume")
        yield fd, device


def _root(path):
    # macOS places Users, Applications and Library on the data volume, not the system volume.
    first, *parts = path.relative_to(_SYSTEM).parts
    if ".." in parts or (
        path.is_relative_to(_HOME) and _HOME.parent != _SYSTEM / "Users"
    ):
        raise ValueError("outside audit roots")
    device = os.stat(_SYSTEM / "Users", follow_symlinks=False).st_dev
    return _directories(None, device, _SYSTEM / first, *parts)


def _metadata(fd, device, name, kind=""):
    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    if info.st_dev != device or not (
        stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)
    ):
        raise ValueError("link, mount or special file")
    if kind in (
        "Application Support",
        "Containers",
        "Group Containers",
        "Saved Application State",
        "developer cache",
        "app",
    ) and not stat.S_ISDIR(info.st_mode):
        raise ValueError("expected a directory")
    if _SUFFIX.get(kind) == ".plist" and not stat.S_ISREG(info.st_mode):
        raise ValueError("expected a file")
    return info


def _identity(info):
    return [info.st_dev, info.st_ino, info.st_ctime_ns]


def _candidate(name, kind):
    return not _SKIP.search(name) and name.endswith(_SUFFIX.get(kind, ""))


def identity(path: Path) -> list[int]:
    for root, kind in _locations(True):
        location = path if kind == "developer cache" else path.parent
        if location == root and _candidate(path.name, kind):
            with _root(path.parent) as (fd, device):
                return _identity(_metadata(fd, device, path.name, kind))
    raise ValueError("not an audit candidate")


def _bundle(fd, device, name):
    with _directories(fd, device, name, "Contents") as (contents, _):
        info = _metadata(contents, device, "Info.plist")
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_size > _MAX_PLIST
        ):
            raise ValueError("invalid app metadata")
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open("Info.plist", flags, dir_fd=contents), "rb") as stream:
            if _identity(os.fstat(stream.fileno())) != _identity(info):
                raise ValueError("app metadata changed")
            data = plistlib.loads(stream.read(_MAX_PLIST))
    bundle = data.get("CFBundleIdentifier") if isinstance(data, dict) else None
    if not isinstance(bundle, str) or not re.fullmatch(r"[A-Za-z0-9.-]+", bundle):
        raise ValueError("missing bundle ID")
    return bundle


class _Allocation:
    def __init__(self):
        self.links = set()
        self.remaining = _MAX_ENTRIES
        self.incomplete = 0

    def size(self, fd, name, info, depth=0):
        size = info.st_blocks * 512
        if stat.S_ISREG(info.st_mode):
            if info.st_nlink > 1:
                key = info.st_dev, info.st_ino
                if key in self.links:
                    return 0
                self.links.add(key)
            return size
        if not self.remaining or depth >= 32:
            self.incomplete += 1
            return None
        try:
            with (
                _directories(fd, info.st_dev, name) as (child, device),
                os.scandir(child) as entries,
            ):
                for entry in entries:
                    if not self.remaining:
                        self.incomplete += 1
                        break
                    self.remaining -= 1
                    if _SKIP.search(entry.name):
                        continue
                    try:
                        item = _metadata(child, device, entry.name)
                    except ValueError:
                        continue
                    except OSError:
                        self.incomplete += 1
                        continue
                    size += self.size(child, entry.name, item, depth + 1) or 0
        except (OSError, ValueError):
            self.incomplete += 1
            return None
        return size


def _entries(root, kind, notes):
    single = kind == "developer cache"
    skipped = 0
    try:
        with (
            _root(root.parent if single else root) as (fd, device),
            ExitStack() as stack,
        ):
            if single:
                names = (root.name,)
            else:
                names = (entry.name for entry in stack.enter_context(os.scandir(fd)))
            for number, name in enumerate(names):
                if number >= _MAX_ROOT_ENTRIES:
                    notes.append(f"{root}: entry limit reached")
                    break
                if not _candidate(name, kind):
                    continue
                try:
                    info = _metadata(fd, device, name, kind)
                except FileNotFoundError:
                    if not single:
                        skipped += 1
                    continue
                except (OSError, ValueError):
                    skipped += 1
                    continue
                yield fd, name, info
    except FileNotFoundError:
        return
    except (OSError, ValueError):
        notes.append(f"{root}: inaccessible, linked or on another volume")
    if skipped:
        notes.append(
            f"{root}: skipped {skipped} inaccessible, linked or invalid entries"
        )


def _bundles(notes):
    bundles = set()
    for root in (_SYSTEM / "Applications", _HOME / "Applications"):
        skipped = 0
        for fd, name, info in _entries(root, "app", notes):
            try:
                bundles.add(_bundle(fd, info.st_dev, name))
            except (
                OSError,
                ValueError,
                plistlib.InvalidFileException,
                ExpatError,
                TypeError,
                RecursionError,
                OverflowError,
            ):
                skipped += 1
        if skipped:
            notes.append(f"{root}: skipped {skipped} unreadable app manifests")
    return bundles


def scan(*, deep=False):
    rows, notes = [], []
    allocation = _Allocation()
    bundles = _bundles(notes)
    for root, kind in _locations(deep):
        for fd, name, info in _entries(root, kind, notes):
            path = root if kind == "developer cache" else root / name
            owner = name.removesuffix(_SUFFIX.get(kind, ""))
            evidence = (
                f"Installed bundle ID: {owner}" if owner in bundles else "Owner unknown"
            )
            size = None
            if kind in ("cache", "log", "developer cache"):
                before = allocation.incomplete
                size = allocation.size(fd, name, info)
                if before != allocation.incomplete:
                    evidence += "; incomplete measurement"
            rows.append(
                {
                    "path": str(path),
                    "kind": kind,
                    "bytes": size,
                    "identity": _identity(info),
                    "evidence": evidence,
                }
            )
    notes.append(
        f"{len(bundles)} bundle IDs from top-level apps. A match does not prove ownership."
    )
    notes.append(
        "Allocated bytes exclude symlinks, other volumes and sensitive or protected names. "
        "Hard links count once. Allocation is not reclaimable space."
    )
    if allocation.incomplete:
        notes.append("Some sizes are partial or unknown due to access or scan limits.")
    if deep:
        notes.append(
            "App data and service locations: top-level metadata only, no sizes."
        )
    return rows, notes
