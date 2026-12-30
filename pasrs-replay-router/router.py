#!/usr/bin/env python3
"""Local replay intake and optional Google Sheets router for PASRS."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlparse


APP_DIR = Path(__file__).resolve().parent
ALLOWED_REPLAY_HOSTS = {"replay.pokemonshowdown.com", "replay.psim.us"}
ALLOWED_COLUMNS = {"replay_url", "player", "team_id", "received_at"}


def load_config(path: Path) -> dict:
    config = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(config.get("teams"), list):
        raise ValueError("Config must include a 'teams' list.")
    ids = set()
    for team in config["teams"]:
        if not team.get("id") or not team.get("name"):
            raise ValueError("Every team needs a non-empty id and name.")
        if team["id"] in ids:
            raise ValueError(f"Duplicate team id: {team['id']}")
        ids.add(team["id"])
        columns = team.get("columns", ["replay_url"])
        if not columns or any(column not in ALLOWED_COLUMNS for column in columns):
            raise ValueError(
                f"Team {team['id']} has unsupported columns. Allowed: {', '.join(sorted(ALLOWED_COLUMNS))}."
            )
    config["_config_dir"] = str(path.resolve().parent)
    return config


def resolve_config_path(config: dict, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else Path(config["_config_dir"]) / path


def valid_replay_url(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Replay URL must be text.")
    url = value.strip()
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_REPLAY_HOSTS:
        raise ValueError("Use an HTTPS replay URL from replay.pokemonshowdown.com.")
    if not re.fullmatch(r"/[A-Za-z0-9_-]+(?:\.html)?/?", parsed.path):
        raise ValueError("That does not look like a Showdown replay URL.")
    return url


class ReplayStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.lock = threading.Lock()
        with self.connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS replays (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    replay_url TEXT NOT NULL UNIQUE,
                    team_id TEXT NOT NULL,
                    player TEXT NOT NULL,
                    received_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    message TEXT NOT NULL DEFAULT ''
                )
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        return db

    def get(self, replay_url: str):
        with self.lock, self.connect() as db:
            return db.execute("SELECT * FROM replays WHERE replay_url = ?", (replay_url,)).fetchone()

    def insert(self, replay_url: str, team_id: str, player: str, received_at: str):
        with self.lock, self.connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO replays (replay_url, team_id, player, received_at, status) "
                "VALUES (?, ?, ?, ?, 'queued')",
                (replay_url, team_id, player, received_at),
            )
            return db.execute("SELECT * FROM replays WHERE replay_url = ?", (replay_url,)).fetchone()

    def update(self, replay_url: str, status: str, message: str = ""):
        with self.lock, self.connect() as db:
            db.execute(
                "UPDATE replays SET status = ?, message = ? WHERE replay_url = ?",
                (status, message[:1000], replay_url),
            )

    def recent(self, limit: int = 50):
        with self.lock, self.connect() as db:
            rows = db.execute(
                "SELECT * FROM replays ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(row) for row in rows]


class SheetsWriter:
    def __init__(self, config: dict):
        self.config = config
        self._session = None
        self._lock = threading.Lock()

    def ready_for(self, team: dict) -> bool:
        return bool(team.get("spreadsheet_id") and team.get("range"))

    def append(self, team: dict, replay: dict) -> None:
        if not self.ready_for(team):
            raise RuntimeError("No spreadsheet_id and range are configured for this team.")
        with self._lock:
            if self._session is None:
                try:
                    from google.auth.transport.requests import AuthorizedSession
                    from google.oauth2 import service_account
                except ImportError as error:
                    raise RuntimeError(
                        "Google auth is not installed. Run pip install -r pasrs-replay-router/requirements.txt."
                    ) from error
                credentials_path = resolve_config_path(
                    self.config, self.config.get("service_account_file", "service-account.json")
                )
                if not credentials_path.exists():
                    raise RuntimeError(f"Google service-account file not found: {credentials_path}")
                credentials = service_account.Credentials.from_service_account_file(
                    str(credentials_path),
                    scopes=["https://www.googleapis.com/auth/spreadsheets"],
                )
                self._session = AuthorizedSession(credentials)

            columns = team.get("columns", ["replay_url"])
            values = [[replay.get(column, "") for column in columns]]
            spreadsheet_id = team["spreadsheet_id"]
            cell_range = quote(team["range"], safe="!:$'")
            endpoint = (
                f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}"
                f"/values/{cell_range}:append"
            )
            response = self._session.post(
                endpoint,
                params={"valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"},
                json={"values": values},
                timeout=30,
            )
            response.raise_for_status()


class Router:
    def __init__(self, config: dict):
        self.config = config
        db_path = resolve_config_path(config, config.get("database", "router.sqlite3"))
        self.store = ReplayStore(db_path)
        self.writer = SheetsWriter(config)
        self.teams = {team["id"]: team for team in config["teams"]}

    def status(self) -> dict:
        return {
            "ok": True,
            "local_only": self.config.get("host", "127.0.0.1") in {"127.0.0.1", "localhost"},
            "teams": len(self.teams),
            "configured_sheets": sum(self.writer.ready_for(team) for team in self.teams.values()),
            "recent_replays": self.store.recent(),
        }

    def teams_response(self) -> dict:
        return {
            "player_username": self.config.get("player_username", ""),
            "teams": [
                {"id": team["id"], "name": team["name"], "sheet_configured": self.writer.ready_for(team)}
                for team in self.teams.values()
            ],
        }

    def receive(self, body: dict) -> tuple[int, dict]:
        replay_url = valid_replay_url(body.get("replay_url"))
        team_id = body.get("team_id")
        if not isinstance(team_id, str):
            raise ValueError("Choose a team configured in config.json.")
        team = self.teams.get(team_id)
        if not team:
            raise ValueError("Choose a team configured in config.json.")
        player = str(body.get("player") or self.config.get("player_username", "")).strip()
        if not player:
            raise ValueError("Add a Showdown username in config.json or the extension popup.")
        received_at = datetime.now(timezone.utc).isoformat()
        existing = self.store.get(replay_url)
        if existing and existing["status"] == "sent":
            return 200, {"status": "sent", "duplicate": True, "message": "Replay was already routed."}
        if existing and existing["team_id"] != team_id:
            raise ValueError("This replay URL is already assigned to a different team.")

        replay = self.store.insert(replay_url, team_id, player, received_at)
        try:
            self.writer.append(team, dict(replay))
        except RuntimeError as error:
            if self.writer.ready_for(team):
                self.store.update(replay_url, "error", str(error))
                return 202, {
                    "status": "error",
                    "message": f"Saved in the local queue, but not sent to PASRS: {error}",
                }
            self.store.update(replay_url, "queued", "No PASRS spreadsheet configured yet.")
            return 202, {"status": "queued", "message": "Saved locally; this team has no PASRS destination configured yet."}
        except Exception as error:  # API and network errors are kept in the queue for review.
            self.store.update(replay_url, "error", str(error))
            return 202, {"status": "error", "message": f"Saved in the local queue, but the Sheets write failed: {error}"}
        self.store.update(replay_url, "sent", "Appended to PASRS.")
        return 201, {"status": "sent", "message": f"Replay routed to {team['name']}'s PASRS sheet."}


class Handler(BaseHTTPRequestHandler):
    server_version = "PASRSReplayRouter/0.1"

    @property
    def router(self) -> Router:
        return self.server.router  # type: ignore[attr-defined]

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_cors_headers()
        self.end_headers()

    def do_GET(self) -> None:
        if self.path == "/api/health":
            return self.send_json(self.router.status())
        if self.path == "/api/teams":
            return self.send_json(self.router.teams_response())
        if self.path == "/api/replays":
            return self.send_json({"replays": self.router.store.recent()})
        self.send_json({"error": "Not found."}, status=404)

    def do_POST(self) -> None:
        if self.path != "/api/replays":
            return self.send_json({"error": "Not found."}, status=404)
        token = self.router.config.get("api_token", "")
        if token and self.headers.get("Authorization") != f"Bearer {token}":
            return self.send_json({"error": "Invalid router token."}, status=401)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 65536:
                raise ValueError("Request body must be between 1 and 65536 bytes.")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("Request body must be a JSON object.")
            status, result = self.router.receive(body)
            return self.send_json(result, status=status)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as error:
            return self.send_json({"error": str(error)}, status=400)

    def send_json(self, value: dict, status: int = 200) -> None:
        payload = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_cors_headers()
        self.end_headers()
        self.wfile.write(payload)

    def send_cors_headers(self) -> None:
        origin = self.headers.get("Origin", "")
        if origin.startswith("chrome-extension://"):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def log_message(self, format_string: str, *args) -> None:
        print(f"{self.address_string()} - {format_string % args}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=APP_DIR / "config.json",
        help="Router config JSON (default: pasrs-replay-router/config.json)",
    )
    args = parser.parse_args()
    if not args.config.exists():
        print(
            f"Config not found: {args.config}\n"
            "Copy config.example.json to config.json and edit the team entries first.",
            file=sys.stderr,
        )
        return 2
    try:
        config = load_config(args.config)
        router = Router(config)
        host = config.get("host", "127.0.0.1")
        port = int(config.get("port", 8765))
        server = ThreadingHTTPServer((host, port), Handler)
        server.router = router  # type: ignore[attr-defined]
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Could not start router: {error}", file=sys.stderr)
        return 2

    print(f"PASRS replay router listening at http://{host}:{port}")
    print(f"Configured teams: {len(router.teams)}; Sheets destinations: "
          f"{sum(router.writer.ready_for(team) for team in router.teams.values())}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping router.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
