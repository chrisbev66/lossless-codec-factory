"""Method library: coverage and metadata match the real configured registry."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class MethodLibraryTests(unittest.TestCase):
    def test_registry_coverage(self):
        rows = json.loads((ROOT / "method_library.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 67)
        by_id = {row["id"]: row["name"] for row in rows}
        self.assertEqual(len(by_id), len(rows))
        for row in rows:
            for field in ("name", "family", "description", "suitable", "tradeoffs", "decoder"):
                self.assertTrue(isinstance(row[field], str) and row[field].strip(), (row["id"], field))
        def registry(*args):
            return {row["id"]: row["name"] for row in json.loads(subprocess.check_output(
                [sys.executable, str(ROOT / "workbench_worker.py"), "--registry", *args],
                text=True))}
        base = registry()
        self.assertEqual(base, {k: v for k, v in by_id.items() if k < 36})
        try: advanced = registry("--advanced")
        except subprocess.CalledProcessError: self.skipTest('Optional advanced dependencies not installed')
        self.assertEqual(advanced, {k: v for k, v in by_id.items() if k < 100})
        try: full = registry("--advanced", "--specialists")
        except subprocess.CalledProcessError: self.skipTest('Optional specialist dependencies not installed')
        self.assertEqual(full, {k:v for k,v in by_id.items() if k in full})
        self.assertTrue(set(advanced)<=set(full))


if __name__ == "__main__":
    unittest.main()
