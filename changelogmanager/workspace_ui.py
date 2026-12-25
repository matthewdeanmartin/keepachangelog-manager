# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Loopback-only browser for the cached working-copy snapshot."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import webbrowser
from contextlib import closing
from functools import lru_cache
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from changelogmanager import workspace, workspace_views
from changelogmanager.file_updates import atomic_write_text
from changelogmanager.workspace_editor import Editor

_HOST = "127.0.0.1"
_FILES = {
    "/": ("index.html", "text/html"),
    "/app.css": ("app.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
    "/provider.js": ("provider.js", "text/javascript"),
}
_LIMIT = 60


def query(database: Path, params: dict[str, str]) -> dict[str, Any]:
    """Read cached fields only. No request parameter is ever opened as a file."""
    roots = set(workspace.registered())

    @lru_cache(maxsize=4096)
    def visible(folder: Path) -> bool:
        return folder in roots or any(parent in roots for parent in folder.parents)

    def allowed(path: str) -> bool:
        return visible(Path(path).parent)

    with closing(
        sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    ) as conn:
        conn.row_factory = sqlite3.Row
        conn.create_function("visible", 1, allowed)
        conn.execute("BEGIN")
        conn.execute("""CREATE TEMP VIEW scoped AS
            SELECT * FROM locations JOIN tickets USING(path) WHERE visible(path)""")
        if "path" in params:
            row = conn.execute(
                "SELECT * FROM scoped WHERE path=?", (params["path"],)
            ).fetchone()
            if row is None:
                raise LookupError("Ticket unavailable. Refresh the list.")
            return {
                **json.loads(row["detail"]),
                "lint": json.loads(row["lint"]),
                "stable_id": row["stable_id"],
                "title": row["title"],
                "task_id": row["task_id"],
                "status": row["status"],
                "path": row["path"],
                "branch": row["branch"],
                "priority": row["priority"],
                "archived": row["archived"],
                "created": row["created"],
            }
        if "summary" in params:
            targets = conn.execute("SELECT * FROM targets ORDER BY folder").fetchall()
            groups = conn.execute(
                """SELECT repo, component, branch, status, category, release, priority, archived,
                max(scanned_at) AS scanned_at, COUNT(*) AS total FROM scoped
                GROUP BY repo, component, branch, status, category, release, priority, archived ORDER BY repo"""
            )
            return {
                "groups": [dict(row) for row in groups],
                "targets": [
                    dict(row) for row in targets if visible(Path(row["folder"]))
                ],
            }
        offset = max(0, int(params.get("offset", "0")))
        filters = {key: params.get(key) or None for key in workspace_views.FIELDS}
        filters["scope"] = filters["scope"] or "current"
        rows = conn.execute(
            """SELECT path, repo, component, branch, status, category, release, title, priority, created, archived,
            task_id, stable_id, count(*) OVER() AS matches FROM scoped
            WHERE (:repo IS NULL OR repo=:repo) AND (:status IS NULL OR status=:status)
            AND (:component IS NULL OR component=:component) AND (:branch IS NULL OR branch=:branch)
            AND (:category IS NULL OR category=:category)
            AND (:release IS NULL OR release=:release) AND instr(searchable, :q)
            AND (:priority IS NULL OR priority=:priority)
            AND (:scope='all' OR (:scope='closed' AND status IN ('done','wontfix'))
                OR (:scope='archived' AND archived=1) OR (:scope='current' AND archived=0)
                OR (:scope='open' AND archived=0 AND status NOT IN ('done','wontfix')))
            ORDER BY CASE WHEN :board THEN CASE priority WHEN 'urgent' THEN 1 WHEN 'high' THEN 2
                WHEN 'low' THEN 4 ELSE 3 END END,
                CASE WHEN :board THEN COALESCE(NULLIF(created,''),'9999') END, repo, path LIMIT :size OFFSET :offset""",
            {
                **filters,
                "board": params.get("board") == "1",
                "q": params.get("q", "").casefold(),
                "size": _LIMIT,
                "offset": offset,
            },
        ).fetchall()
        return {
            "tickets": [dict(row) for row in rows],
            "matches": rows[0]["matches"] if rows else 0,
            "size": _LIMIT,
        }


def _proof(secret: str) -> str:
    return hashlib.sha256(secret.encode("ascii")).hexdigest()


class BrowserServer(ThreadingHTTPServer):
    """An explicit fixed set of resources, with no generic file-serving handler."""

    allow_reuse_address = False

    def __init__(self, database: Path, port: int, *, edit: bool = False) -> None:
        self.editor = Editor(database) if edit else None
        self.database = database
        self.secret = secrets.token_urlsafe(32)
        super().__init__((_HOST, port), BrowserHandler)


class BrowserHandler(BaseHTTPRequestHandler):
    """Serve the application shell and authenticated, read-only JSON."""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002, ARG002
        """Do not log search queries or private paths."""

    def _send(self, status: int, content: bytes, mime: str = "text/plain") -> None:
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
        )
        self.end_headers()
        self.wfile.write(content)

    def _allowed(self, *, session: bool) -> bool:
        """Only accept the server's own loopback origin."""
        if not isinstance(self.server, BrowserServer):
            raise TypeError("Expected a workspace browser server")
        host = f"{_HOST}:{self.server.server_port}"
        if (
            self.headers.get("Host") != host
            or self.headers.get("Origin", "http://" + host) != "http://" + host
        ):
            self._send(403, b"Invalid origin")
            return False
        if session and not hmac.compare_digest(
            self.headers.get("X-KATL-Session", "").encode(), self.server.secret.encode()
        ):
            self._send(403, b"Invalid session")
            return False
        return True

    def do_POST(self) -> None:  # noqa: N802
        """Save local filters or handle an explicitly enabled checkout edit."""
        if not isinstance(self.server, BrowserServer):
            raise TypeError("Expected a workspace browser server")
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= (1024 * 1024 if self.path == "/tickets" else 65536):
                raise ValueError("Invalid request size")
            # Drain the bounded body so Windows can return a clean HTTP rejection.
            self.connection.settimeout(5)
            raw = self.rfile.read(length)
            if not self._allowed(session=True):
                return
            if (
                self.path not in ("/views", "/tickets")
                or self.headers.get_content_type() != "application/json"
            ):
                raise ValueError("Expected JSON at /views or /tickets")
            body = json.loads(raw.decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError("Expected JSON object")
            if self.path == "/tickets":
                if self.server.editor is None:
                    self._send(403, b"Start workspace ui --edit to change tickets.")
                    return
                result = self.server.editor.handle(body)
                self._send(200, json.dumps(result).encode(), "application/json")
                return
            if body.get("action") not in (
                "save",
                "remove",
            ):
                raise ValueError("Unknown view action")
            workspace_views.change(
                self.server.database,
                body["name"],
                body["filters"],
                remove=body["action"] == "remove",
            )
        except (KeyError, OSError, ValueError, sqlite3.Error) as exc:
            self._send(400, str(exc).encode("utf-8"))
        else:
            self._send(200, b"{}", "application/json")

    def do_GET(self) -> None:  # noqa: N802
        """Serve static assets and authenticated workspace queries."""
        url = urlsplit(self.path)
        if not self._allowed(session=url.path in {"/api", "/views"}):
            return
        if not isinstance(self.server, BrowserServer):
            raise TypeError("Expected a workspace browser server")
        if url.path in _FILES:
            filename, mime = _FILES[url.path]
            self._send(
                200,
                (Path(__file__).parent / "workspace_assets" / filename).read_bytes(),
                mime,
            )
        elif url.path == "/health":
            self._send(200, _proof(self.server.secret).encode())
        elif url.path == "/views":
            try:
                views = workspace_views.load(self.server.database)
            except (OSError, ValueError):
                self._send(400, b"Cannot read saved views")
            else:
                self._send(200, json.dumps(views).encode(), "application/json")
        elif url.path != "/api":
            self._send(404, b"Unknown path")
        else:
            try:
                params = dict(parse_qsl(url.query, max_num_fields=16))
                data = query(self.server.database, params)
                if "summary" in params:
                    data["editable"] = self.server.editor is not None
            except LookupError:
                self._send(404, b"Ticket unavailable. Refresh the list.")
            except (ValueError, OverflowError, OSError, sqlite3.Error):
                self._send(
                    400,
                    b"Unable to read the index. Check registered roots and run kaclm workspace scan.",
                )
            else:
                self._send(200, json.dumps(data).encode(), "application/json")


def _reuse(state: Path, database: Path, port: int, *, edit: bool = False) -> str:
    record = json.loads(state.read_text(encoding="utf-8"))
    if not isinstance(record, dict) or not isinstance(record.get("secret"), str):
        raise ValueError("Invalid browser state. Choose a different --port.")
    if record.get("database") != str(database.resolve()):
        raise ValueError(
            "Another cache uses this port. Select --port or stop that browser."
        )
    if record.get("edit", False) != edit:
        raise ValueError(
            "Different edit mode. Stop the existing server or choose another port."
        )
    secret = str(record["secret"])
    with closing(HTTPConnection(_HOST, port, timeout=2)) as conn:
        conn.request("GET", "/health")
        response = conn.getresponse()
        if response.status != 200 or response.read(65) != _proof(secret).encode():
            raise ValueError(
                "Port in use by another service. Choose a different --port."
            )
    return secret


def _open(port: int, secret: str, open_browser: bool) -> None:
    url = f"http://{_HOST}:{port}/#{secret}"
    print(f"Private KATL URL  {url}", flush=True)
    if open_browser:
        webbrowser.open(url)


def launch(
    database: Path, port: int, *, open_browser: bool, edit: bool = False
) -> None:
    """Reuse an authenticated instance or run until Ctrl+C."""
    if not 1 <= port <= 65535:
        raise ValueError("Choose a port from 1 to 65535.")
    roots = workspace.registered()
    if not roots:
        raise ValueError("Register a checkout with 'kaclm workspace add ROOT' first.")
    if not database.is_file():
        print("Scanning registered roots...", flush=True)
        _, warnings = workspace.rebuild(database, roots)
        for warning in warnings:
            print(warning)
    state = workspace.cache_path(None).with_name(f"ui-{port}.json")
    try:
        server = BrowserServer(database, port, edit=edit)
    except OSError as error:
        if not state.is_file():
            raise ValueError(
                "Cannot bind the local browser. Choose a different --port."
            ) from error
        _open(port, _reuse(state, database, port, edit=edit), open_browser)
        return
    with server:
        state.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        atomic_write_text(
            state,
            json.dumps(
                {
                    "database": str(database.resolve()),
                    "secret": server.secret,
                    "edit": edit,
                }
            ),
        )
        try:
            _open(port, server.secret, open_browser)
            print("Press Ctrl+C to stop this local browser.", flush=True)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            state.unlink(missing_ok=True)
