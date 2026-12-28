"""Hevy PR Coach live-link web app (pure stdlib, zero dependencies).

Routes:
  /              landing + demo forecast cards (mock data, judges need no account)
  /connect       start Hevy OAuth (needs HEVY_CLIENT_ID + PUBLIC_BASE_URL env)
  /oauth/callback  code -> token (secret env-only) -> live forecast cards
  /privacy       privacy page (hackathon rules: no training/selling user data)
  /health        {"ok": true} for uptime checks / keep-warm pings

Deploy: python3 src/web.py   (PORT env, default 8000; binds 0.0.0.0)
Secrets only from env: HEVY_CLIENT_ID, HEVY_CLIENT_SECRET, PUBLIC_BASE_URL.
Access tokens are used in-memory for one request and never stored/logged.
"""
import html
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, os.path.dirname(__file__))
from engine import predict

MOCK = os.path.join(os.path.dirname(__file__), "..", "data", "mock_workouts.json")
# OAuth state kept in-memory only (single-instance free tier); value -> True
_STATES: set[str] = set()

CSS = """
body{font-family:system-ui,-apple-system,sans-serif;margin:0;background:#0f1115;color:#e8eaed}
main{max-width:880px;margin:0 auto;padding:32px 20px 64px}
h1{font-size:2rem;margin:.2em 0}.sub{color:#9aa3af;max-width:640px;line-height:1.5}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px;margin-top:24px}
.card{background:#1a1e26;border:1px solid #2a303c;border-radius:14px;padding:20px}
.card h2{margin:0 0 4px;font-size:1.15rem}.badge{font-size:.75rem;padding:2px 8px;border-radius:99px;background:#243b2a;color:#7ee2a0}
.badge.fatigued{background:#3d2626;color:#ff9c9c}.badge.normal{background:#2c3350;color:#a9b8ff}
.big{font-size:1.9rem;font-weight:700;margin:10px 0 2px}.muted{color:#9aa3af;font-size:.9rem;line-height:1.55}
ul{margin:10px 0 0;padding-left:18px;color:#c6ccd6;font-size:.9rem;line-height:1.55}
a.btn{display:inline-block;background:#4c8dff;color:#fff;text-decoration:none;padding:12px 20px;border-radius:10px;font-weight:600;margin-top:18px}
a{color:#8ab4ff}footer{margin-top:40px;color:#6b7280;font-size:.85rem}
"""


def cards_html(workouts, source_label):
    titles = sorted({ex["title"] for w in workouts for ex in w.get("exercises", [])})
    out = []
    for t in titles:
        try:
            p = predict(workouts, t)
        except ValueError as e:
            out.append(f'<div class="card"><h2>{html.escape(t)}</h2>'
                       f'<p class="muted">Not enough history yet ({html.escape(str(e))}).</p></div>')
            continue
        nxt = p.next_session
        reasons = "".join(f"<li>{html.escape(r)}</li>" for r in p.reasoning)
        out.append(f"""
<div class="card"><h2>{html.escape(p.exercise)} <span class="badge {p.fatigue}">{p.fatigue}</span></h2>
<div class="big">{p.current_e1rm} kg <span class="muted">est. 1RM</span></div>
<p class="muted">Trend {p.trend_kg_per_week:+.2f} kg/week &middot; 4-week forecast
<b>{p.predicted_e1rm_4w} kg</b> &middot; next PR target <b>{p.pr_target_kg} kg</b>
&middot; confidence {p.confidence} &middot; {p.sessions} sessions</p>
<p class="muted">Next session: <b>{html.escape(str(nxt.get('action')))}</b>
{nxt.get('top_set_kg')} kg &times; {html.escape(str(nxt.get('sets_x_reps')))}
(RPE cap {nxt.get('rpe_cap')}) — read-only suggestion, nothing is written
back without your approval.</p><ul>{reasons}</ul></div>""")
    return (f'<p class="muted">Showing: {html.escape(source_label)}</p>'
            f'<div class="cards">{"".join(out)}</div>')


def page(title, body):
    return (f"<!doctype html><html lang=en><head><meta charset=utf-8>"
            f"<meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(title)}</title><style>{CSS}</style></head>"
            f"<body><main>{body}<footer>Hevy PR Coach — built for the Hevy Labs "
            f"Hackathon (AI and agents). Deterministic formulas, no model training "
            f"on user data. <a href=/privacy>Privacy</a></footer></main></body></html>")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # never log query strings (OAuth codes)
        sys.stderr.write("%s %s\n" % (self.command, urlparse(self.path).path))

    def _send(self, code, body, ctype="text/html; charset=utf-8"):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/health":
            return self._send(200, '{"ok": true}', "application/json")
        if u.path == "/privacy":
            return self._send(200, page("Privacy — Hevy PR Coach", """
<h1>Privacy</h1><p class=sub>Hevy PR Coach requests read-only workout access
(scope: read-workout) to compute PR forecasts. Workout data is processed in
memory for the single request that renders your forecast; it is not stored,
not sold, and never used to train models. Access tokens are not persisted.
Nothing is written back to your Hevy account without explicit approval.
Revoke access any time from your Hevy account settings.</p>
<p><a href=/>Back</a></p>"""))
        if u.path == "/connect":
            cid, base = os.environ.get("HEVY_CLIENT_ID"), os.environ.get("PUBLIC_BASE_URL")
            if not cid or not base:
                return self._send(503, page("Not configured",
                    "<h1>OAuth not configured yet</h1><p class=sub>The demo below "
                    "works without an account.</p><p><a href=/>Back to demo</a></p>"))
            from oauth import authorize_url
            url, state = authorize_url(cid, base.rstrip("/") + "/oauth/callback")
            _STATES.add(state)
            self.send_response(302)
            self.send_header("Location", url)
            self.end_headers()
            return
        if u.path == "/oauth/callback":
            q = parse_qs(u.query)
            code, state = (q.get("code") or [None])[0], (q.get("state") or [None])[0]
            if not code or state not in _STATES:
                return self._send(400, page("OAuth error",
                    "<h1>Invalid or expired sign-in link</h1><p><a href=/>Back</a></p>"))
            _STATES.discard(state)
            try:
                from oauth import exchange_code, get_workouts
                tok = exchange_code(code)
                workouts = get_workouts(tok["access_token"], pages=5)
            except Exception:
                return self._send(502, page("Hevy API error",
                    "<h1>Could not load your workouts</h1><p class=sub>Please retry "
                    "from the home page.</p><p><a href=/>Back</a></p>"))
            return self._send(200, page("Your forecast — Hevy PR Coach",
                "<h1>Your PR forecast</h1>" + cards_html(workouts, "your live Hevy workouts")))
        if u.path == "/":
            workouts = json.load(open(MOCK))["workouts"]
            body = f"""
<h1>Hevy PR Coach</h1>
<p class=sub>Predicts your next PR from Hevy workout history — 4-week e1RM
forecast, fatigue detection, and a next-session prescription with visible
reasoning for every call. Read-only by default; write-back only with your
approval.</p>
<a class=btn href=/connect>Connect Hevy</a>
{cards_html(workouts, "demo data (10 weeks) — connect Hevy for your own forecast")}"""
            return self._send(200, page("Hevy PR Coach", body))
        return self._send(404, page("Not found", "<h1>Not found</h1><p><a href=/>Back</a></p>"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
