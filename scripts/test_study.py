"""Regression tests with invented records only. No research datasets or network access."""

import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import study


class RecordTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "示例"
        study.initialize(self.root)
        self.review = json.loads((self.root / "review.json").read_text(encoding="utf-8"))

    def add(self, table, *values):
        with (self.root / (table + ".csv")).open("a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(values)

    def fact(self, key, kind):
        self.add("evidence", key, kind, "fictional", "row " + key, "仅供测试")

    def save(self):
        (self.root / "review.json").write_text(json.dumps(self.review), encoding="utf-8")

    def status(self):
        self.save()
        return study.assess(self.root, study.evidence_index(self.root))["status"]

    def process(self, *args):
        return subprocess.run(
            [sys.executable, "-X", "utf8", str(Path(study.__file__)), args[0],
             str(self.root), *args[1:]],
            capture_output=True, encoding="utf-8", check=False
        )

    def prepare(self, changes=None, omit=()):
        self.review["question"] = "演示目标"
        self.review["plan"] = {"blocks": ["x", "y"], "simple": ["S"],
                               "mature": ["M"], "fixes": ["F"]}
        self.fact("P1", "paper")
        self.fact("P2", "paper")
        self.add("boundaries", "B", "c1", "限制", "works", "范围", "P1")
        self.add("boundaries", "A", "c2", "限制", "untested", "未测", "P2")
        for key, kinds in study.CHECKS.items():
            self.fact(key, kinds[0])
            self.review["checks"][key] = {"result": "pass", "refs": [key], "reason": "演示"}
        for family in study.FAMILIES:
            for block in ("x", "y"):
                if family in omit:
                    continue
                method = self.review["plan"][family][0]
                ref = method + block
                self.fact(ref, "run")
                self.add("trials", family, method, block,
                         (changes or {}).get(ref, "gap"), "模拟估计", ref)
        self.save()

    def test_blank_study_and_no_overwrite(self):
        self.assertEqual(self.status(), "pending")
        self.assertEqual(self.process("init").returncode, 2)
        self.assertEqual(json.loads(self.process("assess").stdout)["status"], "pending")

    def test_missing_is_unknown_and_not_a_failure(self):
        self.prepare(omit=study.FAMILIES)
        self.assertEqual(study.boundary_table(self.root, study.evidence_index(self.root)),
                         [["paper", "c1", "c2"], ["A", "?", "untested [P2]"],
                          ["B", "works [P1]", "?"]])
        self.assertEqual(self.status(), "pending")
        target = self.root / "should-not-exist.csv"
        self.assertEqual(self.process("pairs", "--out", str(target)).returncode, 2)
        self.assertFalse(target.exists())

    def test_simple_solves_before_other_methods(self):
        self.prepare({"Sx": "met", "Sy": "met"}, omit=("fixes", "mature"))
        self.assertEqual(self.status(), "deprioritize")

    def test_mature_solves(self):
        self.prepare({"Mx": "met", "My": "met"})
        self.assertEqual(self.status(), "deprioritize")

    def test_fix_solves(self):
        self.prepare({"Fx": "met", "Fy": "met"})
        self.assertEqual(self.status(), "deprioritize")

    def test_mixed_outcomes(self):
        self.prepare({"My": "met"})
        self.assertEqual(self.status(), "revisit")

    def test_unclear_fix(self):
        self.prepare({"Fy": "unclear"})
        self.assertEqual(self.status(), "revisit")

    def test_missing_block_and_single_block(self):
        self.prepare()
        self.review["plan"]["blocks"].append("z")
        self.assertEqual(self.status(), "pending")
        plan = dict(self.review["plan"], blocks=["x"])
        result = study.assess_methods(plan, {("simple", "S", "x"): "gap"}, ("simple",))
        self.assertEqual(result["status"], "pending")

    def test_unsupported_checks(self):
        self.prepare()
        for key, check in self.review["checks"].items():
            for result in ("pending", "mixed", "stop"):
                with self.subTest(key=key, result=result):
                    check["result"] = result
                    self.assertNotEqual(self.status(), "ready_for_mechanisms")
            check["result"] = "pass"
        self.review["checks"]["diagnosis"]["refs"] = ["P1"]
        with self.assertRaises(ValueError):
            self.status()

    def test_baseline_observation_is_not_a_diagnostic_intervention(self):
        self.prepare()
        self.review["checks"]["diagnosis"]["refs"] = ["Mx", "My"]
        self.assertEqual(self.status(), "pending")
        self.review["checks"]["diagnosis"]["refs"].append("diagnosis")
        self.assertEqual(self.status(), "ready_for_mechanisms")

    def test_mechanism_search_needs_a_separate_record(self):
        self.prepare()
        self.review["checks"]["mechanism_search"]["refs"] = ["problem_search"]
        self.assertEqual(self.status(), "pending")

    def test_reused_run_rejected(self):
        self.prepare()
        self.review["plan"]["fixes"].append("additional")
        self.add("trials", "fixes", "additional", "x", "gap", "模拟估计", "Fx")
        with self.assertRaises(ValueError):
            self.status()

    def test_duplicate_cell_rejected(self):
        self.prepare()
        self.add("boundaries", "A", "c2", "限制", "fails", "范围", "P1")
        with self.assertRaises(ValueError):
            self.status()

    def test_broken_reference_rejected(self):
        self.prepare()
        self.add("boundaries", "A", "c3", "限制", "fails", "范围", "missing")
        self.assertEqual(self.process("assess").returncode, 2)

    def test_pair_both_directions_and_preserve_output(self):
        self.prepare()
        self.assertEqual(self.status(), "ready_for_mechanisms")
        for mechanism in ("C", "A", "B"):
            self.add("mechanisms", mechanism, "机制", "前提", "残余", "P1")
        target = self.root / "矩阵.csv"
        run = self.process("pairs", "--out", str(target))
        self.assertEqual(run.returncode, 0, run.stderr)
        with target.open(encoding="utf-8", newline="") as f:
            pairs = list(csv.DictReader(f))
        self.assertEqual([(r["donor"], r["target"]) for r in pairs],
                         [("A", "B"), ("B", "A"), ("A", "C"), ("C", "A"), ("B", "C"), ("C", "B")])
        self.assertTrue(all(r["A"] < r["B"] for r in pairs))
        before = target.read_bytes()
        self.assertEqual(self.process("pairs", "--out", str(target)).returncode, 2)
        self.assertEqual(target.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
