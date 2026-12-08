import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def item(id_, priority=2, after=None):
    return {"id": id_, "cm": [0, 0], "tolerance_cm": 5,
            "priority": priority, "after": after or []}


def seen(id_, point):
    return {"id": id_, "state": "located", "cm": point}


def demo():
    return [ROOT / "examples" / f"interview-{kind}.json"
            for kind in ("baseline", "snapshot")]


class CLI(unittest.TestCase):
    def invoke(self, a, b):
        return subprocess.run([sys.executable, str(ROOT / "studio_reset.py"), str(a), str(b)],
                              capture_output=True, text=True, check=False)

    def run_data(self, items, observations, raw_baseline=None, snapshot_set="set-a"):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = (Path(tmp) / name for name in ("baseline.json", "snapshot.json"))
            a.write_text(raw_baseline if raw_baseline is not None else json.dumps(
                {"set": "set-a", "props": items}), encoding="utf-8")
            b.write_text(json.dumps({"set": snapshot_set, "observations": observations}), encoding="utf-8")
            return self.invoke(a, b)

    def assert_invalid(self, r, hint):
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, "")
        self.assertIn(hint, r.stderr)

    def test_demo_reconstructs_order_and_evidence(self):
        r = self.invoke(*demo())
        self.assertEqual(r.returncode, 1)
        p = json.loads(r.stdout)
        self.assertEqual(p["verified_count"], 2)
        self.assertEqual([(x["id"], x["status"]) for x in p["steps"]], [
            ("floor-rug", "shifted"), ("guest-chair", "missing"),
            ("glass-coaster", "undetermined"), ("cue-card", "undetermined")])
        self.assertEqual(p["steps"][1]["blocked_by"], ["floor-rug"])
        self.assertEqual(p["steps"][2]["observation"], "unobserved")
        self.assertEqual(p["steps"][3]["observation"], "omitted")
        self.assertEqual(p["unexpected"][0]["id"], "spare-clapper")

    def test_exact_radial_boundary(self):
        r = self.run_data([item("chair")], [seen("chair", [3, 4])])
        self.assertEqual(r.returncode, 0)
        self.assertEqual(json.loads(r.stdout)["verified_count"], 1)
        r = self.run_data([item("chair")], [seen("chair", [3, 4.001])])
        self.assertEqual(json.loads(r.stdout)["steps"][0]["status"], "shifted")

    def test_verify_dependents_again_after_unknown_dependency(self):
        r = self.run_data([item("base"), item("top", after=["base"]),
                           item("card", after=["top"])],
                          [seen("top", [0, 0]), seen("card", [0, 0])])
        steps = json.loads(r.stdout)["steps"]
        self.assertEqual(steps[0]["status"], "undetermined")
        self.assertEqual(steps[1]["blocked_by"], ["base"])
        self.assertEqual(steps[2]["blocked_by"], ["top"])

    def test_stable_order_regardless_of_record_order(self):
        items = [item("b"), item("z", priority=1), item("a")]
        first = self.run_data(items, [])
        second = self.run_data(items[::-1], [])
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual([r["id"] for r in json.loads(first.stdout)["steps"]], ["z", "a", "b"])

    def test_independent_priority_respects_prerequisite(self):
        r = self.run_data([item("child", priority=1, after=["base"]),
                           item("base", priority=5), item("free", priority=3)], [])
        self.assertEqual([x["id"] for x in json.loads(r.stdout)["steps"]],
                         ["free", "base", "child"])

    def test_cycle_and_unknown_dependency(self):
        self.assert_invalid(self.run_data([item("a", after=["b"]), item("b", after=["a"])], []),
                            "cycle")
        self.assert_invalid(self.run_data([item("a", after=["b"])], []), "unknown prerequisite")

    def test_duplicate_records_and_fields(self):
        self.assert_invalid(self.run_data([item("a"), item("a")], []), "duplicate ID")
        self.assert_invalid(self.run_data([], [], raw_baseline='{"set":"x","set":"y","props":[]}'),
                            "duplicate field")

    def test_wrong_set_and_invalid_observation(self):
        self.assert_invalid(self.run_data([], [], snapshot_set="set-b"), "different sets")
        self.assert_invalid(self.run_data([item("a")], [{"id": "a", "state": "absent", "cm": [0, 0]}]),
                            "expected fields")
        self.assert_invalid(self.run_data([item("a")], [seen("a", [True, 0])]), "expected a number")


if __name__ == "__main__":
    unittest.main()
