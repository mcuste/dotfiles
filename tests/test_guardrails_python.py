import subprocess
import sys
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "ansible/roles/agents/files/guardrails/python_read.py"


class PythonReadTests(unittest.TestCase):
    def check_cases(self, sources, expected):
        for source in sources:
            with self.subTest(source=source):
                result = subprocess.run(
                    [sys.executable, "-I", "-S", str(SCRIPT)],
                    input=source, text=True, capture_output=True, timeout=5,
                )
                self.assertEqual((result.returncode, result.stdout, result.stderr), (expected, "", ""))

    def test_reads(self):
        self.check_cases([
            'print(2 + 3 * (4 - 1), end="!")',
            'xs = sorted(set([3, 1, 3]), reverse=True); print(f"{xs[0]} {sum(xs[1:])}")',
            'import math; print(math.sqrt(sum(range(5))))',
            'import re; print(re.findall("[a-z]+", "A b c"))',
            'import json; d = json.loads(\'{"a": 1}\'); print(json.dumps(d, indent=2, sort_keys=True))',
            'import sys, json; data = json.load(sys.stdin); print(data.get("items", [])[0])',
            'import json; print(json.load(open("project/data.json"))["items"])',
            'print(open("a", "r").read().strip().replace("a", "b").splitlines())',
            'print(len(open("a", mode="rb").read(32)))',
            'import pathlib; print(pathlib.Path("./src/a.py").read_text(encoding="utf-8").split()[0])',
            'from pathlib import Path; print(Path("data.bin").read_bytes()[:8])',
        ], 0)

    def test_unknown_or_effectful_code(self):
        self.check_cases([
            '', 'print(', 'print("bad")\x00', '# coding: utf-7\nprint(1)',
            'import requests; requests.get("https://example.org")',
            'import subprocess; subprocess.run(["true"])',
            '__import__("os").system("true")', 'exec("print(1)")', 'eval("1")',
            'run()', 'f = print; f(1)', 'print((lambda: 1)())',
            'print(getattr(1, "real"))', 'print((1).__class__)', 'print("{0.__class__}".format(1))',
            'import sys; print(1, file=sys.stdout)', 'print(1, **{})',
            'import json as math; math.loads("1")', 'from pathlib import *',
            'from .pathlib import Path', 'from pathlib import Path as open',
            'import json; json.loads = print', 'json = 1; import json',
            'print = 1; print(2)', 'from pathlib import Path; Path = 1',
            'print(f"{eval(\'1\')}")', 'print([1][exec("print(2)"):])',
            'print(open("a", "w").write("x"))', 'open("a", mode="r+").read()',
            'open("a", "r", opener=print).read()', 'open("a", encoding="unknown").read()',
            'import json; json.load(open("a", "w"))', 'import json; json.dump(1, open("a", "w"))',
            'from pathlib import Path; Path("a").unlink()',
            'from pathlib import Path; Path("a").replace("b")',
            'import pathlib; pathlib.Path("a").write_text("b")',
            'name = "a"; print(open(name).read())', 'open("a" + "b").read()',
        ], 1)

    def test_non_project_and_sensitive_paths(self):
        self.check_cases([
            f'print(open({path!r}).read())' for path in (
                '/tmp/a', '../a', 'src/../a', '~/a', 'C:\\data', '.env', 'src/.env.local',
                '.ssh/id_rsa', 'cert.pem', 'private.key', 'config/credentials.json', 'SECRETS/data',
            )
        ] + ['from pathlib import Path; print(Path("../a").read_text())'], 1)
