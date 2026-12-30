import plistlib
import sys
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).absolute().parents[1]
with patch.object(
    sys, "path", [str(ROOT / ".claude/skills/cleanup/scripts"), *sys.path]
):
    sut = import_module("disk")


class DiskTests(unittest.TestCase):
    def setUp(self):
        scratch = ROOT / ".scratch"
        scratch.mkdir(exist_ok=True)
        self.system = Path(self.enterContext(tempfile.TemporaryDirectory(dir=scratch)))
        self.home = self.system / "Users/test"
        self.caches = self.home / "Library/Caches"
        self.caches.mkdir(parents=True)
        self.enterContext(patch.object(sut, "_SYSTEM", self.system))
        self.enterContext(patch.object(sut, "_HOME", self.home))

    def test_counts_allocated_blocks_once_across_roots_and_skips_links(self):
        cache = self.caches / "tool"
        cache.mkdir()
        archive = cache / "archive"
        with archive.open("wb") as stream:
            stream.seek(1 << 20)
            stream.write(b"data")
        developer = self.home / ".npm/_cacache"
        developer.mkdir(parents=True)
        (developer / "copy").hardlink_to(archive)
        (cache / "loop").symlink_to(cache)
        (self.caches / "alias").symlink_to(developer)
        project = cache / "node_modules"
        project.mkdir()
        (project / "package").write_bytes(b"not a cache")
        log = self.system / "Library/Logs/tool.log"
        log.parent.mkdir(parents=True)
        log.write_bytes(b"log")
        (self.home / "Library/Preferences").mkdir()
        (self.home / "Library/Preferences/org.example.plist").touch()

        rows, _ = sut.scan()

        self.assertEqual({Path(row["path"]) for row in rows}, {cache, developer, log})
        expected = sum(
            path.stat().st_blocks * 512 for path in (cache, developer, archive, log)
        )
        self.assertEqual(sum(row["bytes"] for row in rows), expected)
        for row in rows:
            self.assertEqual(row["identity"], sut.identity(Path(row["path"])))

    def test_only_exact_ids_from_real_app_metadata_match_shallow_app_data(self):
        app = self.system / "Applications/Example.app/Contents"
        app.mkdir(parents=True)
        bundle = "org.example.Editor"
        (app / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": bundle}))
        invalid = self.home / "Applications/Broken.app/Contents"
        invalid.mkdir(parents=True)
        (invalid / "Info.plist").write_bytes(b"invalid")
        linked = self.home / "Applications/Alias.app"
        linked.mkdir()
        (linked / "Contents").symlink_to(self.home)
        (self.home / "Info.plist").write_bytes(
            plistlib.dumps({"CFBundleIdentifier": "org.link"})
        )
        for name in (
            bundle,
            bundle + ".preview",
            "Example",
            "org.link",
            "com.apple.protected",
        ):
            (self.caches / name).mkdir()
        prefs = self.home / f"Library/Preferences/{bundle}.plist"
        prefs.parent.mkdir()
        prefs.touch()
        support = self.home / "Library/Application Support/Example"
        support.mkdir(parents=True)
        (support / "nested").mkdir()

        rows, notes = sut.scan(deep=True)

        results = {Path(row["path"]): row for row in rows}
        unknown = {
            self.caches / name for name in (bundle + ".preview", "Example", "org.link")
        }
        self.assertEqual(set(results), {self.caches / bundle, prefs, support, *unknown})
        self.assertIn(bundle, results[self.caches / bundle]["evidence"])
        self.assertIn(bundle, results[prefs]["evidence"])
        self.assertIsNone(results[prefs]["bytes"])
        self.assertIsNone(results[support]["bytes"])
        for path in unknown:
            self.assertIn("unknown", results[path]["evidence"].lower())
        self.assertTrue(any("skipped" in note for note in notes))

    def test_recheck_refuses_links_out_of_scope_and_protected_entries(self):
        file = self.caches / "artifact"
        file.touch()
        alias = self.caches / "alias"
        alias.symlink_to(file)
        ancestor = self.home / ".cache"
        ancestor.symlink_to(self.caches)
        for path in (
            alias,
            ancestor / file.name,
            self.caches,
            self.home / "Documents/report",
            self.caches / "com.apple.protected",
            self.caches / "../Logs/example",
        ):
            with (
                self.subTest(path=path),
                self.assertRaises((ValueError, OSError)) as caught,
            ):
                sut.identity(path)
            self.assertNotIsInstance(caught.exception, FileNotFoundError)
        with self.assertRaises(FileNotFoundError):
            sut.identity(self.caches / "missing")

    def test_budget_exhaustion_marks_partial_sizes_without_losing_other_roots(self):
        cache = self.caches / "large"
        cache.mkdir()
        for name in ("one", "two"):
            (cache / name).write_bytes(b"entry")
        log = self.home / "Library/Logs/tool.log"
        log.parent.mkdir()
        log.write_bytes(b"log")

        with patch.object(sut, "_MAX_ENTRIES", 1):
            rows, notes = sut.scan()

        results = {row["path"]: row for row in rows}
        self.assertIn("incomplete", results[str(cache)]["evidence"])
        self.assertEqual(results[str(log)]["bytes"], log.stat().st_blocks * 512)
        self.assertTrue(any("limit" in note for note in notes))
