# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Post-upload verification never relies on an upload job's exit code."""

import hashlib
import io
import json
from pathlib import Path
from urllib.error import HTTPError
from uuid import uuid4

import pytest

from changelogmanager import cli, publication, release_state

VERIFY = ["release-verify", "--tag", "v1.0.0", "--dist", "dist"]
OUTPUT = Path("publication.json")
CONFIRM = [*VERIFY, "--publication-receipt", str(OUTPUT)]


@pytest.fixture
def published(monkeypatch):
    monkeypatch.setattr(release_state, "git", lambda *_: "abc")
    monkeypatch.setattr(release_state, "tag_sha", lambda _: "abc")
    Path("pyproject.toml").write_text(
        '[project]\nname="example"\nversion="1.0.0"\n', encoding="utf-8"
    )
    Path("CHANGELOG.md").write_text(
        "# Changelog\n\n## [Unreleased]\n\n## [1.0.0] - 2026-01-01\n\n### Fixed\n\n- Restored login.\n",
        encoding="utf-8",
    )
    Path("dist").mkdir()
    urls = []
    for filename in ("example-1.0.0-py3-none-any.whl", "example-1.0.0.tar.gz"):
        content = filename.encode("utf-8")
        Path("dist", filename).write_bytes(content)
        urls.append(
            {
                "filename": filename,
                "digests": {"sha256": hashlib.sha256(content).hexdigest()},
            }
        )
    data = {"info": {"name": "example", "version": "1.0.0"}, "urls": urls}

    def fetch(url, timeout):
        assert url == "https://pypi.org/pypi/example/1.0.0/json"
        assert timeout > 0
        return io.BytesIO(json.dumps(data).encode("utf-8"))

    monkeypatch.setattr(publication, "urlopen", fetch)
    return data


def test_retry_and_reverted_notes(published):
    folder = Path("changelog.d")
    folder.mkdir()
    for slug, text in [("login", "Restored login."), ("reverted", "Removed login.")]:
        record = {
            "state": "collected",
            "fragment": f"{slug}.fixed.md",
            "component": "default",
            "tickets": [str(uuid4())],
            "standalone": "",
            "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        }
        (folder / f"{slug}.fixed.katl.json").write_text(
            json.dumps(record), encoding="utf-8"
        )
    missing = published["urls"].pop()
    assert cli.main(CONFIRM) == 1
    assert not OUTPUT.exists()
    published["urls"].append(missing)
    assert cli.main(CONFIRM) == 0
    receipt = json.loads(OUTPUT.read_text(encoding="utf-8"))
    assert receipt["version"] == "1.0.0"
    assert len(receipt["artifacts"]) == 2
    assert [n["fragment"] for n in receipt["notes"]] == ["login.fixed.md"]
    original = OUTPUT.stat().st_mtime_ns
    assert cli.main(CONFIRM) == 0
    assert OUTPUT.stat().st_mtime_ns == original
    OUTPUT.write_bytes(b"prior evidence")
    assert cli.main(CONFIRM) == 1
    assert OUTPUT.read_bytes() == b"prior evidence"


def test_no_lookup_before_local_checks(published, monkeypatch):
    monkeypatch.setattr(
        publication, "urlopen", lambda *a, **kw: pytest.fail("unexpected network")
    )
    assert cli.main(VERIFY) == 0
    assert cli.main(["release-verify", "--publication-receipt", str(OUTPUT)]) == 1
    monkeypatch.setattr(release_state, "tag_sha", lambda _: "")
    assert cli.main(CONFIRM) == 1
    assert not OUTPUT.exists()


def test_wrong_hash(published):
    published["urls"][0]["digests"]["sha256"] = "wrong"
    assert cli.main(CONFIRM) == 1
    assert not OUTPUT.exists()


def test_upload_check_accepts_only_our_own_files(published, monkeypatch):
    check = [*VERIFY, "--check-pypi"]
    assert cli.main(check) == 0
    wheel = published["urls"].pop(0)
    assert cli.main(check) == 0, "an interrupted upload can be finished"
    published["urls"].append({**wheel, "digests": {"sha256": "other"}})
    assert cli.main(check) == 1
    published["urls"][-1] = {**wheel, "filename": "example-1.0.0-cp314-win32.whl"}
    assert cli.main(check) == 1, "files we did not build came from another release"
    assert cli.main([*VERIFY, "--check-pypi", "old-name"]) == 1
    assert cli.main(["release-verify", "--check-pypi"]) == 1


@pytest.mark.parametrize(("status", "expected"), [(404, 0), (503, 1)])
def test_upload_check_needs_an_answer_from_pypi(
    published, monkeypatch, status, expected
):
    def fail(url, timeout):
        raise HTTPError(url, status, "no", None, None)

    monkeypatch.setattr(publication, "urlopen", fail)
    assert cli.main([*VERIFY, "--check-pypi"]) == expected
