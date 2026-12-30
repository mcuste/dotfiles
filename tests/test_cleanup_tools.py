import json
import subprocess
import sys
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(
    sys, "path", [str(ROOT / ".claude/skills/cleanup/scripts"), *sys.path]
):
    tools = import_module("tools")


class ToolInventoryTests(unittest.TestCase):
    def setUp(self):
        scratch = ROOT / ".scratch"
        scratch.mkdir(exist_ok=True)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=scratch)))
        self.paths = []
        self.enterContext(patch.object(tools, "_paths", return_value=self.paths))

    def launcher(self, name, prefix="first"):
        directory = self.root / prefix / "bin"
        directory.mkdir(parents=True, exist_ok=True)
        self.paths.append(directory)
        path = directory / name
        path.touch(mode=0o700)
        return str(path)

    def test_pnpm_shared_prefix_is_counted_once_but_other_installs_survive(self):
        roots = {
            self.launcher("pnpm"): "/global/one",
            self.launcher("pnpm", "second"): "/global/one",
            self.launcher("pnpm", "third"): "/global/two",
        }

        def run(tool, *_args):
            return json.dumps(
                [
                    {
                        "path": roots[tool],
                        "dependencies": {"@scope/cli": {"version": "1.0"}},
                    }
                ]
            )

        rows, notes = tools.scan("pnpm", run)

        self.assertEqual(
            [(r["name"], r["location"]) for r in rows],
            [("@scope/cli", "/global/one"), ("@scope/cli", "/global/two")],
        )
        self.assertFalse(notes)

    def test_global_pip_survives_a_failed_prefix_and_excludes_virtual_environments(
        self,
    ):
        venv = self.launcher("python3", "venv")
        (Path(venv).parent.parent / "pyvenv.cfg").touch()
        broken = self.launcher("python3", "broken")
        good = self.launcher("python3")

        def run(tool, *args):
            if tool == broken:
                raise subprocess.CalledProcessError(
                    1, args, stderr="private diagnostic"
                )
            return json.dumps(
                [{"name": "local" if tool == venv else "global", "location": "/site"}]
            )

        rows, notes = tools.scan("pip", run)

        self.assertEqual(
            rows,
            [
                {
                    "name": "global",
                    "location": "/site",
                    "manager": "pip",
                    "executable": good,
                }
            ],
        )
        self.assertTrue(notes)
        self.assertNotIn("private diagnostic", str(notes))

    def test_verification_still_finds_pip_packages_that_became_dependencies(self):
        self.launcher("python3")

        def run(_tool, *args):
            if "--not-required" in args:
                return "[]"
            return json.dumps([{"name": "required", "location": "/site"}])

        self.assertEqual(tools.scan("pip", run)[0], [])
        rows, _ = tools.scan("pip", run, verify=True)
        self.assertEqual([r["name"] for r in rows], ["required"])

    def test_go_associates_modules_only_with_their_own_executable(self):
        self.launcher("go")
        bin_dir = self.root / "go space/bin"
        bin_dir.mkdir(parents=True)
        for name in ("one", "two", "other"):
            (bin_dir / name).touch(mode=0o700)

        def run(_tool, command, *args):
            if command == "env":
                return json.dumps({"GOBIN": "", "GOPATH": f"{bin_dir.parent}:/ignored"})
            if command != "version" or args[0] != "-m":
                self.fail("Go metadata must not execute installed commands")
            self.assertCountEqual(
                args[1:], [str(bin_dir / n) for n in ("one", "two", "other")]
            )
            return (
                f"{bin_dir}/one: go1.24\n\tpath\texample.org/one/cmd/cli\n\tmod\texample.org/one\tv1.0.0\n"
                "\tdep\texample.org/dependency\tv2.0.0\n"
                f"{bin_dir}/other: go1.24\n\tpath\tcommand-line-arguments\n"
                f"{bin_dir}/two: go1.24\n\tmod\texample.org/two\tv1.1.0\n"
            )

        rows, notes = tools.scan("go", run)

        self.assertEqual(
            {r["name"]: r["location"] for r in rows},
            {
                "example.org/one/cmd/cli": str(bin_dir / "one"),
                "example.org/two": str(bin_dir / "two"),
            },
        )
        self.assertTrue(notes)

    def test_npm_reads_scoped_global_metadata_without_following_links_or_running_commands(
        self,
    ):
        modules = self.root / "lib/node_modules"
        self.paths.append(modules)
        package = modules / "@scope/cli"
        package.mkdir(parents=True)
        (package / "package.json").write_text(
            '{"name":"@scope/cli","version":"2.0","author":"private"}'
        )
        (modules / "linked").symlink_to(package)
        (modules / "bad").mkdir()
        (modules / "bad/package.json").write_text("{")

        rows, notes = tools.scan(
            "npm", lambda *_args: self.fail("No package manager should run")
        )

        self.assertEqual(
            rows,
            [
                {
                    "manager": "npm",
                    "name": "@scope/cli",
                    "version": "2.0",
                    "location": str(package),
                }
            ],
        )
        self.assertNotIn("private", str(notes))

    def test_default_gem_does_not_hide_an_independently_installed_version(self):
        self.launcher("gem")
        output = "abbrev (default: 0.1.0)\nbundler (2.5.0, default: 2.4.0)\n"

        rows, _ = tools.scan("gem", lambda *_args: output)

        self.assertEqual(
            [(r["name"], r["version"]) for r in rows], [("bundler", "2.5.0")]
        )
