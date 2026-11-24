"""Verify explicit, read-only catalog inputs for My PMC audits."""

import hashlib
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools import audit_pmc_catalog, audit_pmc_full_progression


class PMCAuditInputTests(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.inputs = root / "catalog snapshots"
        self.inputs.mkdir()
        self.output = root / "reports"
        self.pvp = {"id": "1" * 24, "name": "PvP fixture"}
        self.pve = {"id": "2" * 24, "name": "PvE fixture"}
        (self.inputs / "tasks_regular.json").write_text(json.dumps([self.pvp]), encoding="utf-8")
        (self.inputs / "tasks_pve.json").write_text(json.dumps([self.pve]), encoding="utf-8")
        self.supplement = self.inputs / "pmc_requirements.json"
        self.supplement.write_text(json.dumps([{"id": str(i)} for i in range(400)]), encoding="utf-8")

    def test_catalog_reads_explicit_inputs_and_writes_separate_reports(self):
        before = {path.name: path.read_bytes() for path in self.inputs.iterdir()}
        with patch("sys.argv", ["audit", "--cache-dir", str(self.inputs), "--output", str(self.output)]):
            with redirect_stdout(io.StringIO()):
                audit_pmc_catalog.main()
        report = json.loads((self.output / "pmc_regular_audit.json").read_bytes())
        self.assertEqual(report["quests"][0]["id"], self.pvp["id"])
        self.assertTrue((self.output / "pmc_regular_audit.md").exists())
        self.assertEqual({path.name: path.read_bytes() for path in self.inputs.iterdir()}, before)

    def test_missing_supplement_reports_the_selected_path(self):
        self.supplement.unlink()
        stderr = io.StringIO()
        with patch("sys.argv", ["audit", "--cache-dir", str(self.inputs), "--output", str(self.output)]):
            with redirect_stderr(stderr), self.assertRaises(SystemExit) as error:
                audit_pmc_catalog.main()
        self.assertEqual(error.exception.code, 2)
        self.assertIn(str(self.supplement), stderr.getvalue())
        self.assertIn("--cache-dir", stderr.getvalue())
        self.assertFalse(self.output.exists())

    def test_full_progression_uses_explicit_inputs_and_hashes(self):
        report = audit_pmc_full_progression.build_report(cache_dir=self.inputs, max_events=1)
        self.assertEqual(report["modeDifferences"]["onlyPvP"], [self.pvp["id"]])
        self.assertEqual(report["modeDifferences"]["onlyPvE"], [self.pve["id"]])
        for path in self.inputs.iterdir():
            self.assertEqual(report["inputSha256"]["cache/" + path.name],
                             hashlib.sha256(path.read_bytes()).hexdigest())
