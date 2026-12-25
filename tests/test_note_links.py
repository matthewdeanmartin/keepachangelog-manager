# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Integration coverage for optional ticket links."""

import json
from pathlib import Path
from uuid import uuid4

import pytest

from changelogmanager import cli, note_links

NOTE = Path("changelog.d/login.fixed.md")
LINK = NOTE.with_suffix(".katl.json")
LOG = Path("CHANGELOG.md")


def prepare():
    NOTE.parent.mkdir()
    NOTE.write_text("Restored login.\n", encoding="utf-8")
    LOG.write_text("# Changelog\n\n## [Unreleased]\n", encoding="utf-8")


@pytest.mark.parametrize("mode", ["archive", "delete", "keep"])
def test_many_tickets_one_receipt(mode):
    prepare()
    ids = [str(uuid4()), str(uuid4())]
    link = ["fragments", "link", NOTE.name, "--ticket", ids[0], "--ticket", ids[1]]
    assert cli.main([*link, "--dry-run"]) == 0
    assert not LINK.exists()
    assert cli.main(link) == 0
    pending = LINK.read_bytes()
    collect = ["fragments", "collect", "--consume", mode]
    assert cli.main([*collect, "--dry-run"]) == 0
    assert LINK.read_bytes() == pending
    assert cli.main(collect) == 0
    data = json.loads(LINK.read_text(encoding="utf-8"))
    assert data["tickets"] == sorted(ids)
    assert data["state"] == "collected"
    assert "version" not in data
    assert note_links.manifest(NOTE.parent) == [data]
    assert NOTE.exists() == (mode == "keep")
    assert cli.main(["release", "--override-version", "1.0.0", "--yes"]) == 0
    assert cli.main(collect) == 0
    public = LOG.read_text(encoding="utf-8")
    assert public.count("Restored login.") == 1
    assert ids[0] not in public
    NOTE.write_text("Different content", encoding="utf-8")
    assert cli.main(collect) == 1
    assert NOTE.exists()


def test_internal_change_never_promoted():
    prepare()
    path = Path("tickets/one.md")
    path.parent.mkdir()
    path.write_text(
        "# one - Internal change\n\n- **Category:** fixed\n- **Status:** done\n- **No-Release-Note:** Internal only\n",
        encoding="utf-8",
    )
    assert cli.main(["tasks", "assemble"]) == 0
    assert "Internal change" in Path("TASKS.md").read_text(encoding="utf-8")
    assert cli.main(["tasks", "promote"]) == 0
    assert "Internal change" not in LOG.read_text(encoding="utf-8")


def test_two_component_manifests(capsys):
    identity = str(uuid4())
    for name in ["api", "web"]:
        directory = Path(name) / "changelog.d"
        directory.mkdir(parents=True)
        log = Path(name) / "CHANGELOG.md"
        log.write_text("# Changelog\n\n## [Unreleased]\n", encoding="utf-8")
        (directory / NOTE.name).write_text(name, encoding="utf-8")
        opts = ["--component", name, "--input-file", str(log), "fragments"]
        folder = ["--fragment-dir", str(directory)]
        assert cli.main([*opts, "link", NOTE.name, "--ticket", identity, *folder]) == 0
        assert cli.main([*opts, "collect", "--consume", "delete", *folder]) == 0
        capsys.readouterr()
        assert cli.main(["--json", *opts, "manifest", *folder]) == 0
        (receipt,) = json.loads(capsys.readouterr().out)["notes"]
        assert receipt["component"] == name and receipt["tickets"] == [identity]


def test_invalid_or_failed_receipt_preserves_inputs(monkeypatch):
    prepare()
    original = LOG.read_bytes()
    assert cli.main(["fragments", "link", NOTE.name, "--ticket", "unknown"]) == 1
    assert cli.main(["fragments", "link", NOTE.name, "--standalone", "Hotfix"]) == 0
    pending = LINK.read_bytes()
    LINK.write_bytes(b"{")
    assert cli.main(["fragments", "collect"]) == 1
    assert NOTE.exists() and LOG.read_bytes() == original
    LINK.write_bytes(pending)

    def fail(path, content):
        raise OSError("disk full")

    monkeypatch.setattr(note_links, "atomic_write_text", fail)
    assert cli.main(["fragments", "collect"]) == 1
    assert (
        LOG.read_bytes() == original and LINK.read_bytes() == pending and NOTE.exists()
    )
