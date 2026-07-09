"""Local helper for generating a Gmail OAuth refresh token.

Usage:
  GMAIL_CLIENT_ID=... GMAIL_CLIENT_SECRET=... uv run python scripts/get_refresh_token.py
"""

import json
import os
import secrets
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx

SCOPE = "https://www.googleapis.com/auth/gmail.send"
REDIRECT_URI = "http://127.0.0.1:8089/callback"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"


class CallbackHandler(BaseHTTPRequestHandler):
    code: str | None = None
    expected_state: str | None = None

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        state = query.get("state", [""])[0]
        if parsed.path != "/callback" or state != self.expected_state:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b"Invalid OAuth callback.")
            return
        self.__class__.code = query.get("code", [""])[0]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OAuth complete. You can close this tab.")

    def log_message(self, *_: object) -> None:
        return


def main() -> None:
    client_id = os.environ["GMAIL_CLIENT_ID"]
    client_secret = os.environ["GMAIL_CLIENT_SECRET"]
    state = secrets.token_urlsafe(24)
    CallbackHandler.expected_state = state

    params = {
        "client_id": client_id,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    auth_url = f"{AUTH_URL}?{urllib.parse.urlencode(params)}"
    print("Opening OAuth URL...")
    print(auth_url)
    webbrowser.open(auth_url)

    with HTTPServer(("127.0.0.1", 8089), CallbackHandler) as server:
        while CallbackHandler.code is None:
            server.handle_request()

    response = httpx.post(
        TOKEN_URL,
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "code": CallbackHandler.code,
            "grant_type": "authorization_code",
            "redirect_uri": REDIRECT_URI,
        },
        timeout=15.0,
    )
    response.raise_for_status()
    token = response.json()
    print(json.dumps(token, indent=2))
    print("\nPut this in .env:")
    print(f"GMAIL_REFRESH_TOKEN={token.get('refresh_token', '')}")


if __name__ == "__main__":
    main()
