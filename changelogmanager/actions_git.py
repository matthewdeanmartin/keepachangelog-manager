# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Git identity and push credentials for commits made inside GitHub Actions.

Workflows used to configure these in shell. The settings are passed through
``GIT_CONFIG_*`` environment variables: nothing is written to the checkout, and
the token never appears in a command line or remote URL.
"""

from __future__ import annotations

import base64
import os
from collections.abc import Generator
from contextlib import contextmanager

BOT_NAME = "github-actions[bot]"
BOT_EMAIL = "41898282+github-actions[bot]@users.noreply.github.com"


def actions_git_settings(token: str | None) -> list[tuple[str, str]]:
    """Returns only the settings the workflow has not already provided."""
    from changelogmanager.services import _run_git

    if os.environ.get("GITHUB_ACTIONS") != "true":
        return []

    def configured(*args: str) -> str:
        return _run_git(["config", *args], check=False).stdout.strip()

    settings = []
    if not configured("user.name"):
        settings.append(("user.name", BOT_NAME))
    if not configured("user.email"):
        settings.append(("user.email", BOT_EMAIL))

    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com").rstrip("/")
    origin = _run_git(["remote", "get-url", "origin"], check=False).stdout.strip()
    if (
        token
        and origin.startswith(f"{server}/")
        and not configured("--get-regexp", r"^http\..*\.extraheader$")
    ):
        credential = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        settings.append(
            (f"http.{server}/.extraheader", f"AUTHORIZATION: basic {credential}")
        )
    return settings


@contextmanager
def actions_git(token: str | None) -> Generator[None]:
    """Applies the settings to every git command run inside the block."""
    settings = actions_git_settings(token)
    if not settings:
        yield
        return
    offset = int(os.environ.get("GIT_CONFIG_COUNT") or 0)
    values = {"GIT_CONFIG_COUNT": str(offset + len(settings))}
    for index, (key, value) in enumerate(settings, start=offset):
        values[f"GIT_CONFIG_KEY_{index}"] = key
        values[f"GIT_CONFIG_VALUE_{index}"] = value
    previous = {name: os.environ.get(name) for name in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for name, old in previous.items():
            if old is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = old
