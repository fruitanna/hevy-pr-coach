# Hevy PR Coach — prototype (Hevy Labs Hackathon, AI and agents)

Predicts your next PR from Hevy workout history and prescribes the next
session (add weight / add rep / deload), with visible reasoning for every
call. Differentiator vs. deload-only tools: forward PR forecast (4-week
e1RM trend) + fatigue-aware prescription, read-only by default.

## Run (mock data, zero dependencies, Python 3.10+)
```bash
python3 src/app.py                 # demo report on data/mock_workouts.json
python3 -m unittest discover -s tests -v
```

## How it works
- `src/engine.py` — e1RM (Epley + RPE→reps-in-reserve), per-exercise session
  bests, damped linear trend (cap ±1.5 kg/wk), fatigue detection
  (e1RM drop vs recent mean + RPE creep), double-progression prescription,
  plate-loadable PR target (2.5 kg steps), confidence from residual sd.
- `src/oauth.py` — Hevy OAuth per developers.hevy.com/authentication:
  authorize at hevy.com/oauth/authorize (random `state`, verified on
  return) → code exchange at hevy.com/api/token (secret server-side only,
  from env) → Bearer calls to api.hevyapp.com/v1/workouts (pageSize≤10),
  refresh on 1-hour expiry. Scope: `read-workout` only (least privilege);
  any write-back needs explicit user approval first.
- `data/mock_workouts.json` — 10 weeks, Hevy API shape (bench progressing,
  squat fatiguing) so judges can evaluate without connecting an account;
  live mode: `HEVY_ACCESS_TOKEN=... python3 src/app.py --live`.

## Status / next steps to submission (deadline 2027-01-16 23:59 PST, target submit by Jan 14)
- [x] Engine + tests + mock demo (this repo)
- [ ] Deploy live link (free tier) with OAuth callback; register redirect URI
      on the existing OAuth app (account pepper_builds)
- [ ] Web UI: connect button → per-exercise forecast cards + reasoning
- [ ] Privacy page (no training on user data, no selling data — per rules)
- [ ] 3 screenshots + Typeform submission (form.typeform.com/to/CEbSAyiA)
