"""Demo entrypoint: mock data -> PR prediction report (JSON + text).
Run: python3 src/app.py [data/mock_workouts.json]
Live mode (after OAuth app credentials exist): set HEVY_ACCESS_TOKEN and
pass --live; fetches real workouts via oauth.get_workouts."""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from engine import predict

def main() -> int:
    if "--live" in sys.argv:
        from oauth import get_workouts
        workouts = get_workouts(os.environ["HEVY_ACCESS_TOKEN"])
    else:
        path = next((a for a in sys.argv[1:] if not a.startswith("-")),
                    os.path.join(os.path.dirname(__file__), "..", "data", "mock_workouts.json"))
        workouts = json.load(open(path))["workouts"]
    titles = sorted({ex["title"] for w in workouts for ex in w.get("exercises", [])})
    report = []
    for t in titles:
        try:
            p = predict(workouts, t)
        except ValueError as e:
            print(f"{t}: skipped ({e})"); continue
        report.append(p.__dict__)
        print(f"{t}: e1RM {p.current_e1rm}kg trend {p.trend_kg_per_week:+.2f}kg/wk "
              f"-> 4wk {p.predicted_e1rm_4w}kg, PR target {p.pr_target_kg}kg "
              f"[{p.confidence}/{p.fatigue}] next={p.next_session}")
        for r in p.reasoning: print(f"   - {r}")
    print(json.dumps(report, indent=1))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
