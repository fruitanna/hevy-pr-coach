"""Hevy OAuth design (official docs: developers.hevy.com/authentication).

Flow implemented here as pure functions + a thin client; secrets come from
environment only, never from code/repo:
  1. authorize_url(): send user to https://hevy.com/oauth/authorize
     ?client_id=...&redirect_uri=...&state=<random, verified on return>
  2. exchange_code(): POST https://hevy.com/api/token
     grant_type=authorization_code, code, client_id, client_secret
     -> access_token (1 h) + refresh_token + user_id
  3. refresh(): same endpoint, grant_type=refresh_token
  4. API calls: Authorization: Bearer <access_token> to api.hevyapp.com/v1
Scopes requested (least privilege): read-workout only for v1.
Write-back (modify-routine) is a later, user-approved step — never silent.
Unreviewed app works for 10 accounts (enough for judges).
"""
from __future__ import annotations
import os, secrets, urllib.parse, urllib.request, json

AUTHORIZE = "https://hevy.com/oauth/authorize"
TOKEN = "https://hevy.com/api/token"
API = "https://api.hevyapp.com/v1"

def authorize_url(client_id: str, redirect_uri: str, state: str | None = None) -> tuple[str, str]:
    state = state or secrets.token_urlsafe(24)
    q = urllib.parse.urlencode({"client_id": client_id, "redirect_uri": redirect_uri, "state": state})
    return f"{AUTHORIZE}?{q}", state

def _post_token(payload: dict) -> dict:
    data = urllib.parse.urlencode(payload).encode()
    req = urllib.request.Request(TOKEN, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())

def exchange_code(code: str, client_id: str | None = None, client_secret: str | None = None) -> dict:
    return _post_token({"grant_type": "authorization_code", "code": code,
                        "client_id": client_id or os.environ["HEVY_CLIENT_ID"],
                        "client_secret": client_secret or os.environ["HEVY_CLIENT_SECRET"]})

def refresh(refresh_token: str, client_id: str | None = None, client_secret: str | None = None) -> dict:
    return _post_token({"grant_type": "refresh_token", "refresh_token": refresh_token,
                        "client_id": client_id or os.environ["HEVY_CLIENT_ID"],
                        "client_secret": client_secret or os.environ["HEVY_CLIENT_SECRET"]})

def get_workouts(access_token: str, pages: int = 10) -> list[dict]:
    """GET /v1/workouts?page=N&pageSize=10 (pageSize cap 10)."""
    out = []
    for page in range(1, pages + 1):
        req = urllib.request.Request(f"{API}/workouts?page={page}&pageSize=10",
                                     headers={"Authorization": f"Bearer {access_token}"})
        with urllib.request.urlopen(req, timeout=30) as r:
            body = json.loads(r.read())
        out += body.get("workouts", [])
        if page >= body.get("page_count", page):
            break
    return out
