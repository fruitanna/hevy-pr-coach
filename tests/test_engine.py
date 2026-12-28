import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from engine import e1rm, predict, session_bests
from oauth import authorize_url

MOCK = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "mock_workouts.json")))["workouts"]

class TestEngine(unittest.TestCase):
    def test_e1rm_epley_and_rpe(self):
        self.assertAlmostEqual(e1rm(100, 5), 116.67, places=1)
        self.assertGreater(e1rm(100, 5, rpe=8), e1rm(100, 5, rpe=10))  # RIR adds effective reps
        self.assertEqual(e1rm(0, 5), 0.0)
    def test_warmup_excluded(self):
        hist = session_bests(MOCK, "Bench Press (Barbell)")
        self.assertEqual(len(hist), 10)
        self.assertGreater(hist[-1].best_e1rm, hist[0].best_e1rm)
    def test_bench_progressing(self):
        p = predict(MOCK, "Bench Press (Barbell)")
        self.assertGreater(p.trend_kg_per_week, 0)
        self.assertGreater(p.predicted_e1rm_4w, p.current_e1rm)
        self.assertEqual(p.pr_target_kg % 2.5, 0)
        self.assertIn(p.next_session["action"], ("add_weight", "add_rep"))
    def test_squat_fatigued_deload(self):
        p = predict(MOCK, "Squat (Barbell)")
        self.assertEqual(p.fatigue, "fatigued")
        self.assertEqual(p.next_session["action"], "deload")
    def test_too_few_sessions(self):
        with self.assertRaises(ValueError):
            predict(MOCK[:2], "Bench Press (Barbell)")
    def test_authorize_url_state(self):
        url, state = authorize_url("cid", "https://example.com/cb")
        self.assertIn("client_id=cid", url); self.assertIn(f"state={state}", url)

if __name__ == "__main__":
    unittest.main(verbosity=2)
