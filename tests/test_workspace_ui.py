"""Read-only local browser boundary and cache behavior."""

import json
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread
from urllib.parse import urlencode

import pytest

from changelogmanager import cli, workspace, workspace_ui, workspace_views


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, "registry_path", lambda: tmp_path / "registry.json")
    for name in ("allowed", "hidden"):
        root = tmp_path / name
        (root / ".git").mkdir(parents=True)
        (root / ".git/HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        (root / "tickets").mkdir()
        for i in range(62 if name == "allowed" else 1):
            (root / f"tickets/{i}.md").write_text(
                f"# {i} - {name} {i}\n- **Category:** fixed\n- **Milestone:** {i%2 + 1}.0\n- **Assignees:** @alice\n---\n<img src=x> Café",
                encoding="utf-8",
            )
    workspace.registered("add", [str(tmp_path / "allowed")])
    db = workspace.cache_path("cache")
    workspace.rebuild(db, [tmp_path])
    return db


def test_filters_and_scoped_detail(snapshot, tmp_path):
    data = workspace_ui.query(
        snapshot, {"q": "CAFÉ", "branch": "main", "status": "proposed"}
    )
    assert data["matches"] == 62 and len(data["tickets"]) == 60
    assert len(workspace_ui.query(snapshot, {"offset": "60"})["tickets"]) == 2
    assert workspace_ui.query(snapshot, {"category": "security"})["matches"] == 0
    first = data["tickets"][0]
    assert "body" not in first
    Path(first["path"]).write_text("External edit", encoding="utf-8")
    detail = workspace_ui.query(snapshot, {"path": first["path"]})
    assert detail["assignees"] == ["alice"] and "Café" in detail["body"]
    groups = workspace_ui.query(snapshot, {"summary": "1"})["groups"]
    assert {g["release"]: g["total"] for g in groups} == {"1.0": 31, "2.0": 31}
    workspace.registered("remove", [str(tmp_path / "allowed")])
    assert workspace_ui.query(snapshot, {})["matches"] == 0
    with pytest.raises(LookupError):
        workspace_ui.query(snapshot, {"path": first["path"]})


def test_local_server_and_reuse(snapshot, tmp_path):
    with workspace_ui.BrowserServer(snapshot, 0) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:

            def request(path, body=None, **headers):
                with closing(
                    HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                ) as client:
                    client.request(
                        "POST" if body else "GET", path, body=body, headers=headers
                    )
                    response = client.getresponse()
                    return response.status, response.read()

            auth = {"X-KATL-Session": server.secret}
            assert request("/views")[0] == 403
            save = json.dumps(
                {"action": "save", "name": "Café", "filters": {"release": "2.0"}}
            )
            post = {**auth, "Content-Type": "application/json"}
            assert request("/views", save)[0] == 403
            assert (
                request("/views", save, Origin="https://other.example", **post)[0]
                == 403
            )
            assert request("/tickets", save, **post)[0] == 403
            assert request("/views", save, **auth)[0] == 400
            assert request("/views", save, **post)[0] == 200
            assert request("/views", save, **post)[0] == 400
            assert json.loads(request("/views", **auth)[1]) == {
                "Café": {"release": "2.0"}
            }
            assert request("/api")[0] == 403
            assert request("/api", Host="another.example", **auth)[0] == 403
            assert request("/api", Origin="https://other.example", **auth)[0] == 403
            assert request("/../pyproject.toml", **auth)[0] == 404
            assert (
                request(
                    "/api?"
                    + urlencode({"path": str(tmp_path / "hidden/tickets/0.md")}),
                    **auth,
                )[0]
                == 404
            )
            assert json.loads(request("/api", **auth)[1])["matches"] == 62
            for asset in ("/", "/app.js", "/app.css", "/provider.js"):
                code, body = request(asset)
                assert code == 200 and server.secret.encode() not in body
            state = tmp_path / "session.json"
            state.write_text(
                json.dumps(
                    {"database": str(snapshot.resolve()), "secret": server.secret}
                ),
                encoding="utf-8",
            )
            assert (
                workspace_ui._reuse(state, snapshot, server.server_port)
                == server.secret
            )
            with pytest.raises(ValueError):
                workspace_ui._reuse(state, snapshot, server.server_port, edit=True)
            with pytest.raises(ValueError):
                workspace_ui._reuse(state, tmp_path / "other", server.server_port)
        finally:
            server.shutdown()
            thread.join(5)


def test_saved_search_across_rebuilds(snapshot, tmp_path, capsys):
    args = ["--json", "workspace", "--cache-dir", "cache"]

    def run(*command):
        assert cli.main([*args, *command]) == 0
        return json.loads(capsys.readouterr().out)

    filters = {
        "q": "Café",
        "repo": str(tmp_path / "allowed"),
        "status": "proposed",
        "release": "2.0",
        "category": "fixed",
        "branch": "main",
    }
    workspace_views.change(snapshot, "Next", filters)
    assert len(run("search", "--view", "Next")["tickets"]) == 31
    assert workspace_ui.query(snapshot, filters)["matches"] == 31
    assert run("search", "--release", "missing")["tickets"] == []
    run("search", "--category", "fixed", "--release", "1.0", "--save", "Current")
    snapshot.unlink()
    assert run("views")["views"]["Next"] == filters
    assert workspace_views.load(workspace.cache_path("different")) == {}
    run("scan")
    assert len(run("search", "--view", "Current")["tickets"]) == 31
    assert cli.main([*args, "search", "--view", "Next", "--status", "done"]) == 1
    capsys.readouterr()
    run("forget-view", "Next")
    assert "Next" not in run("views")["views"]
    assert cli.main([*args, "search", "--view", "Next"]) == 1


def test_view_validation(snapshot):
    for invalid in [
        {"path": "private"},
        {"status": 1},
        {"repo": "relative"},
        {"offset": "60"},
    ]:
        with pytest.raises(ValueError):
            workspace_views.change(snapshot, "Bad", invalid)
    workspace_views.change(snapshot, "Test", {"q": "original"})
    with pytest.raises(ValueError):
        workspace_views.change(snapshot, "Test", {"q": "stale"}, remove=True)
    assert workspace_views.load(snapshot)["Test"] == {"q": "original"}
