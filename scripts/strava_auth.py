#!/usr/bin/env python3
"""One-time local Strava authorization for MileCheck. Run it yourself, on your own machine, for your own account.

    python scripts/strava_auth.py

Needs STRAVA_CLIENT_ID and STRAVA_CLIENT_SECRET in config.env (gitignored) or the environment.
In your Strava API application settings, set "Authorization Callback Domain" to: localhost
Tokens are written to .secrets/strava_tokens.json (gitignored, mode 600). Nothing secret is printed.
"""
from __future__ import annotations

import secrets
import sys
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.need.strava import TOKEN_PATH, TOKEN_URL, load_config_env, save_tokens  # noqa: E402

PORT = 8765
REDIRECT_URI = f"http://localhost:{PORT}/callback"
SCOPES = "read,activity:read_all,profile:read_all"


def main() -> int:
    cfg = load_config_env()
    client_id, client_secret = cfg.get("STRAVA_CLIENT_ID"), cfg.get("STRAVA_CLIENT_SECRET")
    if not client_id or not client_secret:
        print("Missing STRAVA_CLIENT_ID / STRAVA_CLIENT_SECRET. Add them to config.env (it is gitignored).")
        return 2

    state = secrets.token_urlsafe(16)
    result: dict = {}
    done = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep the code and state out of the terminal
            pass

        def do_GET(self):
            url = urllib.parse.urlparse(self.path)
            if url.path != "/callback":
                self.send_response(404)
                self.end_headers()
                return
            q = urllib.parse.parse_qs(url.query)
            if q.get("state", [""])[0] != state:
                result["error"] = "state mismatch"
            elif "error" in q:
                result["error"] = q["error"][0]
            else:
                result["code"] = q.get("code", [""])[0]
                result["scope"] = q.get("scope", [""])[0]
            ok = "code" in result and result["code"]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(("<h2>MileCheck: Strava connected. You can close this tab.</h2>" if ok
                              else "<h2>MileCheck: authorization failed. Check the terminal.</h2>").encode())
            done.set()

    server = HTTPServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    auth_url = "https://www.strava.com/oauth/authorize?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": REDIRECT_URI, "response_type": "code",
        "approval_prompt": "auto", "scope": SCOPES, "state": state})
    print("Opening Strava in your browser. If it does not open, paste this URL:\n" + auth_url)
    webbrowser.open(auth_url)
    if not done.wait(timeout=300):
        print("Timed out after 5 minutes waiting for Strava.")
        return 1
    server.shutdown()
    if not result.get("code"):
        print("Authorization failed: " + str(result.get("error", "no code returned")))
        return 1
    granted = set(result.get("scope", "").split(","))
    missing = [s for s in SCOPES.split(",") if s not in granted]
    if missing:
        print("Warning: these scopes were not granted, shoe or run data may be missing: " + ", ".join(missing))

    resp = httpx.post(TOKEN_URL, data={"client_id": client_id, "client_secret": client_secret,
                                       "code": result["code"], "grant_type": "authorization_code"}, timeout=10)
    if resp.status_code != 200:
        print(f"Token exchange failed: HTTP {resp.status_code}")
        return 1
    save_tokens(resp.json())
    print(f"Done. Tokens saved to {TOKEN_PATH.relative_to(Path.cwd()) if TOKEN_PATH.is_relative_to(Path.cwd()) else TOKEN_PATH} (not printed).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
