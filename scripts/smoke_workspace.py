# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.
"""Run against temporary repositories with uv run --with playwright python scripts/smoke_workspace.py --channel msedge."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import Page, expect, sync_playwright

from changelogmanager import workspace, workspace_ui


def seed(root: Path) -> Path:
    workspace.registered("add", [str(root)])
    for i, (title, repo, status) in enumerate(
        [
            ("Restore the last selected component", "atlas", "in-progress"),
            ("Validate archived fragment links", "atlas", "accepted"),
            ("Review the release checklist", "atlas", "proposed"),
            ("Retry failed uploads", "beacon", "blocked"),
            ("Show changes by component", "beacon", "done"),
            ("Handle missing configuration", "compass", "accepted"),
            ("Publish release notes", "compass", "done"),
        ]
    ):
        folder = root / repo
        (folder / ".git").mkdir(parents=True, exist_ok=True)
        (folder / ".git/HEAD").write_text("ref: refs/heads/main", encoding="utf-8")
        (folder / "tickets").mkdir(exist_ok=True)
        (folder / f"tickets/000{i+1}-work.md").write_text(
            f"# 000{i+1}-work - {title}\n- **Category:** fixed\n- **Status:** {status}\n- **Milestone:** {i%2+1}.0\n---\nTest description <img src=x>",
            encoding="utf-8",
        )
    db = root / "test.sqlite3"
    workspace.rebuild(db, [root])
    return db


def exercise(page: Page, server: workspace_ui.BrowserServer, root: Path) -> None:
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server.server_port}/#{server.secret}")
    page.wait_for_selector("tbody tr")
    assert page.locator("tbody tr").count() == 7
    page.locator("#new").click()
    page.locator("#target").select_option(index=1)
    page.locator("#summary").fill("Investigate stale builds")
    page.locator("#start").click()
    page.locator("#source").wait_for()
    page.locator("#set-priority").select_option("high")
    page.locator("#source").press("Control+Enter")
    page.locator("#write").click()
    expect(page.locator("tbody tr")).to_have_count(8)
    page.locator("#board").click()
    page.locator("#lanes button", has_text="Investigate stale builds").wait_for()

    page.locator("#lanes button", has_text="Investigate stale builds").press("Enter")
    page.locator("#edit").wait_for()
    page.keyboard.press("e")
    page.locator("#source").wait_for()
    page.locator("#set-status").select_option("done")
    page.locator("#preview").click()
    page.locator("#write").wait_for()

    page.locator("#write").click()
    expect(
        page.locator("#lanes button", has_text="Investigate stale builds")
    ).to_have_count(0)
    page.locator("#list").click()
    page.locator("#scope").select_option("closed")
    page.locator("tbody button", has_text="Investigate stale builds").click()
    page.locator("#archive").click()
    page.locator("#write").click()
    page.locator("#scope").select_option("archived")
    expect(page.locator("tbody tr")).to_have_count(1)
    page.locator("tbody button", has_text="Investigate stale builds").click()
    page.locator("#reopen").click()
    page.locator("#write").click()
    expect(page.locator("tbody tr")).to_have_count(0)
    page.locator("#reset").click()
    expect(page.locator("tbody tr")).to_have_count(8)
    print("Create, triage, keyboard edit, archive, reopen OK")
    page.locator("#release").select_option("2.0")
    expect(page.locator("tbody tr")).to_have_count(3)
    page.locator("#save").click()
    page.locator("#view-name").fill("Next release")
    page.locator("#name-view button[type=submit]").click()
    expect(page.locator("#views")).to_have_value("Next release")
    page.reload()
    page.locator("#views").select_option("Next release")
    expect(page.locator("tbody tr")).to_have_count(3)

    page.on("dialog", lambda dialog: dialog.accept())
    page.locator("#forget").click()
    expect(page.locator("#views")).to_have_value("")
    page.locator("#reset").click()
    page.locator("#q").fill("retry")
    expect(page.locator("tbody tr")).to_have_count(1)
    page.locator("tbody button").first.click()
    page.wait_for_selector("dialog[open]")
    assert page.locator("dialog img").count() == 0
    page.keyboard.press("Escape")
    page.locator("#reset").click()
    page.locator('#repos button[title$="atlas"]').click()
    expect(page.locator("tbody tr")).to_have_count(4)
    page.set_viewport_size({"width": 390, "height": 820})

    assert page.evaluate("document.body.scrollWidth") <= 390
    page.locator("#board").click()
    page.locator("#q").fill("no match here")
    expect(page.locator("#empty")).to_be_visible()
    page.locator("#q").fill("Investigate stale builds")
    page.locator("#lanes button", has_text="Investigate stale builds").click()
    page.locator("#edit").click()
    page.locator("#set-priority").select_option("low")
    page.locator("#preview").click()
    page.locator("#write").wait_for()
    path = next(root.glob("atlas/tickets/katl*.md"))
    expected = path.read_bytes() + b"external edit"
    path.write_bytes(expected)
    page.locator("#write").click()
    expect(page.locator("#edit-error")).to_contain_text("changed")
    assert path.read_bytes() == expected
    print("mobile conflict and empty board OK")
    assert not errors, errors


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--channel", help="Installed browser channel, e.g. msedge or chrome"
    )
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        root = Path(temp)
        with (
            patch.object(
                workspace, "registry_path", return_value=root / "registry.json"
            ),
            workspace_ui.BrowserServer(seed(root), 0, edit=True) as server,
            sync_playwright() as playwright,
        ):
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                browser = playwright.chromium.launch(
                    channel=args.channel, headless=True
                )
                page = browser.new_page(viewport={"width": 1180, "height": 760})
                exercise(page, server, root)
                browser.close()
            finally:
                server.shutdown()
                thread.join(5)


if __name__ == "__main__":
    main()
