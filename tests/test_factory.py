import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("FACTORY_DB", tempfile.mktemp(suffix=".db"))
os.environ.setdefault("FACTORY_STAGE_SECONDS", "0.01")

import app  # noqa: E402
from yamlmini import parse  # noqa: E402


class DefinitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.defn = app.load_definition()
        app.DEFN = cls.defn

    def test_definition_is_valid(self):
        result = app.validate(self.defn)
        self.assertEqual(result["errors"], [])
        self.assertTrue(result["valid"])

    def test_exactly_one_foreman(self):
        foremen = [n for n, w in self.defn["workers"].items()
                   if w.get("workerRole") == "foreman"]
        self.assertEqual(foremen, ["foreman"])

    def test_blueprint_stages_and_gates(self):
        stages = self.defn["stages"]
        for name in ("intake", "triage", "spec", "implement", "security-check",
                     "review", "merge-gate", "handoff", "qa-explore"):
            self.assertIn(name, stages)
        self.assertIn("human_merge", stages["merge-gate"]["gates"])
        self.assertTrue(stages["triage"]["promptText"])

    def test_all_resource_types_loaded(self):
        self.assertGreaterEqual(len(self.defn["workers"]), 4)
        self.assertGreaterEqual(len(self.defn["automations"]), 3)
        self.assertGreaterEqual(len(self.defn["runners"]), 2)
        self.assertGreaterEqual(len(self.defn["webhooks"]), 1)
        self.assertGreaterEqual(len(self.defn["scorers"]), 1)
        self.assertGreaterEqual(len(self.defn["benchmarks"]), 1)
        self.assertGreaterEqual(len(self.defn["skills"]), 1)

    def test_yamlmini_subset(self):
        parsed = parse("a: 1\nb:\n  - x\n  - y: 2\n    z: true\nc: \"0.2.0\"\n")
        self.assertEqual(parsed, {"a": 1, "b": ["x", {"y": 2, "z": True}], "c": "0.2.0"})


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.DEFN = app.load_definition()
        app.seed_demo()

    def test_run_completes_through_stages(self):
        run_id = app.create_run("Fix a small bug", "well-defined", source="test",
                                start_stage="implement")
        for _ in range(100):
            run = app.run_row(app.db(), run_id)
            if run["status"] in ("complete", "failed", "blocked"):
                break
            import time; time.sleep(0.05)
        # implement -> security-check -> review -> merge-gate (gate blocks)
        self.assertIn(run["status"], ("blocked", "complete"))
        done = [r["stage"] for r in run["data"].get("stageResults", [])]
        self.assertIn("implement", done)

    def test_approved_spec_gate_moves_to_implement(self):
        # Regression: a prompt mentioning "spec" must not loop spec -> spec
        # after the spec_signoff gate is approved.
        run = {"title": "Add rate limiting to the public API",
               "prompt": "Large change: spec first, then implement with tests."}
        stage = app.DEFN["stages"]["spec"]
        self.assertEqual(app.choose_transition(run, stage, "approved"), "implement")
        self.assertEqual(app.choose_transition(run, stage, "revise"), "spec")

    def test_gate_approval_resumes(self):
        run_id = app.create_run("Gate test", "", source="test", start_stage="merge-gate")
        import time
        for _ in range(100):
            run = app.run_row(app.db(), run_id)
            if run["status"] == "blocked":
                break
            time.sleep(0.05)
        self.assertEqual(run["status"], "blocked")
        app.GATE_DECISIONS[run_id] = {"decision": "approved", "note": ""}
        app.GATE_WAITERS[run_id].set()
        for _ in range(100):
            run = app.run_row(app.db(), run_id)
            if run["status"] == "complete":
                break
            time.sleep(0.05)
        self.assertEqual(run["status"], "complete")


if __name__ == "__main__":
    unittest.main()
