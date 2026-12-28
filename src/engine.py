"""PR prediction + next-session adjustment engine (pure stdlib, no I/O).

Input shape mirrors Hevy API workouts: exercises[] -> sets[] with
weight_kg / reps / rpe / set_type. Works identically on mock data and,
once OAuth is wired, on GET /v1/workouts responses.
"""
from __future__ import annotations
import math, statistics
from dataclasses import dataclass, field
from datetime import date

def e1rm(weight_kg: float, reps: int, rpe: float | None = None) -> float:
    """Estimated 1RM. Epley, with RPE converted to reps-in-reserve.
    A set at RPE 8 has ~2 reps left, so effective reps = reps + (10 - rpe)."""
    if weight_kg <= 0 or reps <= 0:
        return 0.0
    eff = reps + max(0.0, 10.0 - rpe) if rpe else float(reps)
    if eff <= 1:
        return weight_kg
    return weight_kg * (1.0 + eff / 30.0)

@dataclass
class SessionBest:
    day: date
    best_e1rm: float
    top_weight: float
    top_reps: int
    volume_kg: float          # sum(weight*reps) working sets
    mean_rpe: float | None

def session_bests(workouts: list[dict], exercise_title: str) -> list[SessionBest]:
    out = []
    for w in workouts:
        day = date.fromisoformat(w["start_time"][:10])
        for ex in w.get("exercises", []):
            if ex.get("title") != exercise_title:
                continue
            sets = [s for s in ex.get("sets", [])
                    if s.get("set_type", "normal") == "normal"
                    and s.get("weight_kg") and s.get("reps")]
            if not sets:
                continue
            best = max(sets, key=lambda s: e1rm(s["weight_kg"], s["reps"], s.get("rpe")))
            top = max(sets, key=lambda s: (s["weight_kg"], s["reps"]))
            rpes = [s["rpe"] for s in sets if s.get("rpe")]
            out.append(SessionBest(
                day=day,
                best_e1rm=round(e1rm(best["weight_kg"], best["reps"], best.get("rpe")), 2),
                top_weight=top["weight_kg"], top_reps=top["reps"],
                volume_kg=round(sum(s["weight_kg"] * s["reps"] for s in sets), 1),
                mean_rpe=round(statistics.mean(rpes), 2) if rpes else None))
    return sorted(out, key=lambda s: s.day)

def _linreg(xs: list[float], ys: list[float]) -> tuple[float, float]:
    n = len(xs); mx, my = statistics.mean(xs), statistics.mean(ys)
    den = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0
    return slope, my - slope * mx

@dataclass
class Prediction:
    exercise: str
    sessions: int
    current_e1rm: float
    trend_kg_per_week: float
    predicted_e1rm_4w: float
    pr_target_kg: float          # next plate-loadable PR attempt (2.5 kg steps)
    confidence: str              # low | medium | high
    fatigue: str                 # fresh | normal | fatigued
    next_session: dict = field(default_factory=dict)
    reasoning: list[str] = field(default_factory=list)

def predict(workouts: list[dict], exercise_title: str) -> Prediction:
    hist = session_bests(workouts, exercise_title)
    if len(hist) < 3:
        raise ValueError(f"need >=3 sessions of {exercise_title}, got {len(hist)}")
    recent = hist[-8:]
    xs = [(s.day - recent[0].day).days / 7.0 for s in recent]
    ys = [s.best_e1rm for s in recent]
    slope, intercept = _linreg(xs, ys)
    # damp trend: cap at +-1.5 kg/week to avoid fantasy projections
    slope_c = max(-1.5, min(1.5, slope))
    current = round(statistics.mean(ys[-3:]), 1)
    pred4 = round(current + slope_c * 4, 1)
    # fatigue: last session e1RM vs 4-session mean + mean RPE creep
    base = statistics.mean(ys[-5:-1]) if len(ys) >= 5 else statistics.mean(ys[:-1])
    drop = (base - ys[-1]) / base if base else 0.0
    rpe_last = recent[-1].mean_rpe or 8.0
    if drop > 0.04 or rpe_last >= 9.5:
        fatigue = "fatigued"
    elif drop < -0.02 and rpe_last <= 8.0:
        fatigue = "fresh"
    else:
        fatigue = "normal"
    # next session prescription (double progression, RPE-capped)
    top = recent[-1]
    if fatigue == "fatigued":
        nxt = {"action": "deload", "top_set_kg": round(top.top_weight * 0.9 / 2.5) * 2.5,
               "sets_x_reps": "3x5", "rpe_cap": 7.0}
        why = f"last e1RM {ys[-1]} is {drop:.1%} below recent mean / RPE {rpe_last}: deload 10%"
    elif fatigue == "fresh" and slope_c > 0:
        nxt = {"action": "add_weight", "top_set_kg": top.top_weight + 2.5,
               "sets_x_reps": f"4x{top.top_reps}", "rpe_cap": 8.5}
        why = f"e1RM trending +{slope_c:.2f} kg/wk and last session fresh: +2.5 kg"
    else:
        nxt = {"action": "add_rep", "top_set_kg": top.top_weight,
               "sets_x_reps": f"4x{top.top_reps + 1}", "rpe_cap": 9.0}
        why = "steady state: same load, +1 rep (double progression)"
    pr = math.ceil(max(current, pred4) / 2.5) * 2.5
    resid = statistics.pstdev([y - (intercept + slope * x) for x, y in zip(xs, ys)]) if len(ys) > 2 else 99
    conf = "high" if len(recent) >= 6 and resid < 2.0 else "medium" if resid < 4.0 else "low"
    return Prediction(exercise_title, len(hist), current, round(slope_c, 3), pred4,
                      pr, conf, fatigue, nxt,
                      [why, f"trend {slope_c:+.2f} kg/week over {len(recent)} sessions",
                       f"residual sd {resid:.1f} kg -> confidence {conf}"])
