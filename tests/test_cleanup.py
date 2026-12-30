import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(
    sys, "path", [str(ROOT / ".claude/skills/cleanup/scripts"), *sys.path]
):
    cleanup = import_module("cleanup")
    disk = cleanup.disk
    brew = cleanup.brew


class CleanupTests(unittest.TestCase):
    def setUp(self):
        scratch = ROOT / ".scratch"
        scratch.mkdir(exist_ok=True)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=scratch)))
        self.enterContext(patch.object(cleanup, "ROOT", self.root))
        self.enterContext(patch.object(cleanup, "SCRATCH", self.root / ".scratch"))
        self.enterContext(patch.object(disk, "_SYSTEM", self.root))
        self.home = self.root / "Users/example"
        self.enterContext(patch.object(disk, "_HOME", self.home))
        self.home.mkdir(parents=True)
        self.arm = self.root / "arm/bin/brew"
        self.intel = self.root / "intel/bin/brew"
        self.enterContext(patch.object(brew, "BREWS", (self.arm, self.intel)))
        self.inventories = {}
        self.enterContext(patch.object(cleanup, "run", self.manager))
        self.config(
            "playbooks/configure.yml",
            "- hosts: headless:desktop\n  roles: [{role: app}]",
        )
        self.config(
            "roles/app/defaults/main.yml",
            """
app_packages: "{{ ['first'] if dotfiles_profile == 'work' else ['second'] }}"
app_casks: [example]
""",
        )

    def config(self, path, text):
        file = self.root / "ansible" / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)

    def install(self, path, *names):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        self.inventories[path] = {
            "formulae": [
                {"name": name, "installed": [{"version": "1"}]} for name in names
            ],
            "casks": [],
        }
        return self.inventories[path]

    def manager(self, executable, *args):
        if args != ("info", "--json=v2", "--installed"):
            self.fail(f"Unexpected package action: {args}")
        data = self.inventories[Path(executable)]
        if data is None:
            raise subprocess.TimeoutExpired(executable, 15, stderr="private diagnostic")
        return json.dumps(data)

    def cli(self, *args, blocked=False):
        output = io.StringIO()
        with (
            redirect_stdout(output),
            patch.object(sys, "argv", ["cleanup", *map(str, args)]),
        ):
            if blocked:
                with self.assertRaises(SystemExit) as caught:
                    cleanup.main()
                self.assertEqual(caught.exception.code, 1)
            else:
                cleanup.main()
        return output.getvalue()

    def scan(self, scope="packages"):
        output = self.cli(
            "scan",
            scope,
            "--profile",
            "work",
            "--category",
            "desktop",
            "--manager",
            "brew",
        )
        (self.path,) = cleanup.SCRATCH.glob("cleanup-*.json")
        return output

    def test_report_keeps_prefixes_separate_and_can_be_filtered_offline(self):
        arm = self.install(self.arm, "first", "second", "orphan")
        arm["formulae"][2]["installed"][0]["installed_as_dependency"] = True
        self.install(self.intel, "first")
        self.config("inventory/host_vars/localhost.yml", "app_packages: [second]")
        self.scan()
        self.assertEqual(self.path.stat().st_mode & 0o077, 0)
        self.inventories.clear()
        output = self.cli("show", self.path, "--find", "first")
        self.assertIn(
            f"first at {self.arm.parent.parent} [unmanaged; multiple installs]", output
        )
        self.assertIn(f"first at {self.intel.parent.parent}", output)
        self.assertNotIn("second", output)
        output = self.cli("show", self.path, "--limit", 0)
        self.assertIn(f"second at {self.arm.parent.parent} [managed]", output)
        self.assertIn("[unmanaged; automatic]", output)
        self.assertNotIn("uninstall", output)

    def test_selected_dependents_must_precede_their_providers(self):
        data = self.install(self.arm, "base", "first")
        data["formulae"][1]["installed"][0]["runtime_dependencies"] = [
            {"full_name": "base"}
        ]
        data["casks"] = [
            {
                "token": "example",
                "installed": "1",
                "depends_on": {"formula": ["first"]},
            },
            {"token": "helper", "installed": "1", "depends_on": {"cask": "example"}},
        ]
        output = self.scan()
        self.assertIn("helper at", output)
        self.assertNotIn("base at", output)
        self.assertNotIn("example at", output)
        self.assertIn(
            "required by cask:example", self.cli("show", self.path, "--find", "first")
        )
        blocked = self.cli("plan", self.path, "P1", "P3", blocked=True)
        self.assertIn("blocked by cask:example", blocked)
        self.assertNotIn("uninstall", blocked)
        preview = self.cli("plan", self.path, "P1", "P2", "P3", "P4")
        commands = [
            s.split("uninstall ")[1] for s in preview.splitlines() if "uninstall " in s
        ]
        self.assertEqual(
            commands,
            ["--cask helper", "--cask example", "--formula first", "--formula base"],
        )
        self.assertIn("may reinstall", preview)

    def test_recheck_blocks_new_dependency_changed_version_and_unknown_selection(self):
        data = self.install(self.arm, "first")
        self.scan()
        data["casks"].append(
            {"token": "editor", "installed": "2", "depends_on": {"formula": "first"}}
        )
        self.assertIn(
            "blocked by cask:editor", self.cli("plan", self.path, "P1", blocked=True)
        )
        data["formulae"][0]["installed"][0]["version"] = "2"
        self.assertIn("changed", self.cli("plan", self.path, "P1", blocked=True))
        self.assertNotIn(
            "uninstall", self.cli("plan", self.path, "P1", "P999", blocked=True)
        )

    def test_failed_inventory_is_not_proof_of_removal(self):
        self.install(self.arm, "first")
        self.install(self.intel, "second")
        self.inventories[self.intel] = None
        output = self.scan()
        self.assertIn("first at", output)
        self.assertIn("incomplete", output)
        self.assertNotIn("private diagnostic", output)
        self.inventories[self.arm] = None
        self.assertIn("unknown", self.cli("verify", self.path, "P1", blocked=True))
        self.install(self.arm)
        self.assertIn("absent", self.cli("verify", self.path, "P1"))

    def test_replaced_disk_item_blocks_whole_plan_without_rescanning(self):
        self.install(self.arm, "first")
        cache = self.home / "Library/Caches/tool"
        cache.mkdir(parents=True)
        self.scan("all")
        cache.rename(cache.with_name("old"))
        cache.mkdir()
        output = self.cli("plan", self.path, "P1", "D1", blocked=True)
        self.assertIn("changed", output)
        self.assertNotIn("uninstall", output)
        cache.rmdir()
        self.assertIn("absent", self.cli("verify", self.path, "D1"))
