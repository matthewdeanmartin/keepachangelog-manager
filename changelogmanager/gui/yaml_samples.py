# SPDX-License-Identifier: Apache-2.0; see LICENSE.md.

"""Static sample CI pipeline snippets for the Releases screen.

These are shown (copyable) when running outside CI so a user can paste a working
release step into their own pipeline rather than running a live API call locally.
"""

from __future__ import annotations

GITHUB_ACTIONS_RELEASE = """\
# .github/workflows/create_draft_release.yml
# Drafts a release once a version bump is merged. Publishing the draft tags that
# commit. Prepare the bump first with `kaclm release-bump`. Full workflows:
# https://keepachangelog-manager.readthedocs.io/en/latest/scripting/
name: Create Draft Release
on:
  push:
    branches: [main]
jobs:
  release:
    runs-on: ubuntu-latest
    permissions:
      contents: write
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install keepachangelog-manager-fork
      - name: Draft GitHub release for a merged version bump
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: changelogmanager github-release --repository ${{ github.repository }} --pending-only
"""

GITHUB_ACTIONS_PR = """\
# .github/workflows/changelog-pr.yml
name: Changelog PR
on:
  workflow_dispatch:
jobs:
  changelog-pr:
    runs-on: ubuntu-latest
    permissions:
      contents: write
      pull-requests: write
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install keepachangelog-manager-fork
      - name: Open changelog PR
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: changelogmanager github-pr --repository ${{ github.repository }} --head ${{ github.ref_name }} --base main
"""

GITLAB_CI_RELEASE = """\
# .gitlab-ci.yml
# Tags the current commit from [Unreleased], before any version bump. Use it only
# if the version is not stored in your source files.
changelog_release:
  image: python:3.12
  rules:
    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH
  script:
    - pip install keepachangelog-manager-fork
    - changelogmanager gitlab-release --project "$CI_PROJECT_ID"
  variables:
    GITLAB_TOKEN: $CI_JOB_TOKEN
"""

SAMPLES: dict[str, str] = {
    "release-verify": """# After checkout and build, before uploading
- name: Verify release files
  run: |
    kaclm release-verify --tag "$GITHUB_REF_NAME" --artifacts "dist/*.exe" --artifacts "dist/*.deb"
""",
    "github-release": GITHUB_ACTIONS_RELEASE,
    "github-pr": GITHUB_ACTIONS_PR,
    "gitlab-release": GITLAB_CI_RELEASE,
}
