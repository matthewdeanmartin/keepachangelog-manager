# Scripting and CI Integration

This page covers machine-readable output, exit codes, `jq` patterns, and complete CI workflow
examples. It is aimed at shell scripts, GitHub Actions jobs, and any automation that consumes the
CLI non-interactively.

For day-to-day interactive use, see [Key workflows](workflows.md).
For the full option reference, see [CLI reference](cli.md).

______________________________________________________________________

## Exit codes

The CLI uses two exit codes:

| Code | Meaning |
|------|---------|
| `0` | Success — or a non-fatal info/warning diagnostic |
| `1` | Error — command failed, validation found errors, or a precondition was not met |

`validate` exits `1` when there are errors; warnings alone still produce `0`. All other commands
exit `1` only on hard failures (missing `[Unreleased]`, bad version, API error, etc.).

There is no exit code `2` for "usage error" — a bad flag causes argparse to print help and exit `2`
via the standard library, not via the CLI dispatch.

______________________________________________________________________

## Machine-readable flags

| Flag | Effect |
|------|--------|
| `--json` | Emit a single JSON object to stdout instead of human text |
| `--quiet` | Suppress non-error human output; diagnostics and exit codes still work |

`--json` and `--quiet` are global flags that go **before** the command name:

```sh
changelogmanager --json version --reference future
changelogmanager --quiet validate
```

Runtime logs (`--info`, `--verbose`) always go to stderr and never pollute stdout.

______________________________________________________________________

## JSON output shapes

### `version`

```sh
changelogmanager --json version --reference future
```

```json
{
  "version": "1.4.0",
  "reference": "future"
}
```

### `validate`

```sh
changelogmanager --json validate
```

```json
{
  "valid": true,
  "errors": [],
  "warnings": []
}
```

On failure the array contains diagnostic objects with `file`, `line`, `col`, and `message`.

### `release`

```sh
changelogmanager --json release --yes
```

```json
{
  "released": "1.4.0"
}
```

With `--bump-versions`:

```json
{
  "released": "1.4.0",
  "bumped_version": "1.4.0",
  "bumped_files": ["pyproject.toml", "mypackage/__about__.py"]
}
```

### `remove --list`

```sh
changelogmanager --json remove --list
```

```json
{
  "entries": [
    {"change_type": "added", "index": 0, "message": "Support dark mode"},
    {"change_type": "fixed", "index": 0, "message": "Crash on empty input"}
  ]
}
```

### `remove --count`

Prints the total number of unreleased entries as a bare integer — no `jq` needed:

```sh
changelogmanager remove --count   # prints e.g. "2"
```

With `--json`:

```sh
changelogmanager --json remove --count
```

```json
{ "count": 2 }
```

### `github-release`

```sh
changelogmanager --json github-release --repository owner/repo
```

```json
{
  "release_state": "draft",
  "version": "1.4.0",
  "html_url": "https://github.com/owner/repo/releases/tag/v1.4.0"
}
```

### `from-commits`

```sh
changelogmanager --json from-commits
```

```json
{
  "added": 3,
  "skipped": 1,
  "since": "v1.3.0"
}
```

### `backfill`

```sh
changelogmanager --json backfill --source tags --dry-run
```

```json
{
  "unreleased_added": 0,
  "since": null
}
```

______________________________________________________________________

## Extracting values with `jq`

Capture the next version into a shell variable:

```sh
NEXT_VERSION=$(changelogmanager --json version --reference future | jq -r '.version')
echo "Next release: $NEXT_VERSION"
```

Check whether validation passed:

```sh
RESULT=$(changelogmanager --json validate)
if echo "$RESULT" | jq -e '.valid == false' > /dev/null; then
  echo "Changelog has errors:" >&2
  echo "$RESULT" | jq -r '.errors[] | "\(.file):\(.line): \(.message)"' >&2
  exit 1
fi
```

List all unreleased entries:

```sh
changelogmanager --json remove --list \
  | jq -r '.entries[] | "[\(.change_type)] \(.message)"'
```

Check whether there are any unreleased entries before attempting a release:

```sh
COUNT=$(changelogmanager remove --count)
if [ "$COUNT" -eq 0 ]; then
  echo "Nothing to release." >&2
  exit 0
fi
```

Get all files that were version-bumped by `release --bump-versions`:

```sh
BUMPED=$(changelogmanager --json release --bump-versions --yes \
  | jq -r '.bumped_files[]')
git add CHANGELOG.md $BUMPED
```

______________________________________________________________________

## GitHub Actions patterns

The examples below assume
`changelogmanager` is installed into the job's virtualenv via `uv`.

### Minimal: validate on every PR

```yaml
- name: Validate changelog
  run: uv run changelogmanager --error-format github validate
```

`--error-format github` makes errors appear as inline annotations on the pull request diff.
The job fails automatically on exit code `1`.

### Release to PyPI from GitHub Actions

Requires 6.11.0 or newer. The order matters: **bump, merge, then tag**. If the tag is made
first, it contains the previous version, and anyone building from the tag gets the wrong one.

These are shortened examples. The workflows this repository runs are
[`prepare_release.yml`](https://github.com/matthewdeanmartin/keepachangelog-manager/blob/main/.github/workflows/prepare_release.yml),
[`create_draft_release.yml`](https://github.com/matthewdeanmartin/keepachangelog-manager/blob/main/.github/workflows/create_draft_release.yml) and
[`release.yml`](https://github.com/matthewdeanmartin/keepachangelog-manager/blob/main/.github/workflows/release.yml).
`--check-pypi` reads your PyPI name from `pyproject.toml`. Versions up to 6.13.0 need the
name spelled out (`--check-pypi my-package`) and accept it only on `release-bump`.

**1. Prepare** (`prepare_release.yml`). Start it by hand. It opens a pull request only if
the bumped source tests and builds.

```yaml
name: Prepare Release
on:
  workflow_dispatch:
concurrency: prepare-release
permissions:
  contents: read
jobs:
  bump:
    runs-on: ubuntu-latest
    permissions:
      contents: write
    outputs:
      branch: ${{ steps.bump.outputs.branch }}
      commit_sha: ${{ steps.bump.outputs.commit_sha }}
      version: ${{ steps.bump.outputs.version }}
    steps:
      - uses: actions/checkout@v7.0.1
        with:
          ref: main
          persist-credentials: false
      - uses: astral-sh/setup-uv@v10.3.0
      - run: uv sync --frozen
      - id: bump
        env:
          GITHUB_TOKEN: ${{ github.token }}
        run: >-
          uv run kaclm release-bump --version auto --base main
          --check-pypi --no-skip-ci --github-output --yes

  check:
    needs: bump
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7.0.1
        with:
          ref: ${{ needs.bump.outputs.commit_sha }}
          persist-credentials: false
      - uses: astral-sh/setup-uv@v10.3.0
      - run: uv sync --frozen
      - run: uv run pytest
      - run: uv build
      - env:
          VERSION: ${{ needs.bump.outputs.version }}
        run: uv run kaclm release-verify --version "$VERSION" --dist dist

  pull-request:
    needs: [bump, check]
    # The branch is main when this version was already prepared.
    if: needs.bump.outputs.branch != 'main'
    runs-on: ubuntu-latest
    permissions:
      contents: read
      pull-requests: write
    steps:
      - uses: actions/checkout@v7.0.1
        with:
          persist-credentials: false
      - uses: astral-sh/setup-uv@v10.3.0
      - run: uv sync --frozen
      - env:
          GITHUB_TOKEN: ${{ github.token }}
          BRANCH: ${{ needs.bump.outputs.branch }}
          VERSION: ${{ needs.bump.outputs.version }}
        run: >-
          uv run kaclm github-pr --repository "$GITHUB_REPOSITORY"
          --head "$BRANCH" --base main --no-skip-ci
          --title "chore: release $VERSION"
```

**2. Draft** (`create_draft_release.yml`). Runs when the pull request is merged, and does
nothing on other pushes.

```yaml
name: Create Draft Release
on:
  push:
    branches: [main]
  workflow_dispatch:
concurrency: draft-release
permissions:
  contents: write
jobs:
  draft:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7.0.1
        with:
          persist-credentials: false
      - uses: astral-sh/setup-uv@v10.3.0
      - run: uv sync --frozen
      - env:
          GITHUB_TOKEN: ${{ github.token }}
        run: uv run kaclm github-release --repository "$GITHUB_REPOSITORY" --pending-only --check-pypi
```

**3. Publish** (`release.yml`). Runs when you publish the draft, which creates the tag.

```yaml
name: Release
on:
  release:
    types: [published]
concurrency: release-${{ github.event.release.tag_name }}
permissions:
  contents: read
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7.0.1
        with:
          ref: refs/tags/${{ github.event.release.tag_name }}
          persist-credentials: false
      - uses: astral-sh/setup-uv@v10.3.0
      - run: uv sync --frozen
      - run: uv build
      - env:
          TAG: ${{ github.event.release.tag_name }}
        run: uv run kaclm release-verify --tag "$TAG" --dist dist --check-pypi
      - uses: actions/upload-artifact@v7.0.2
        with:
          name: packages
          path: dist/
          retention-days: 30

  publish:
    needs: build
    runs-on: ubuntu-latest
    environment: pypi
    permissions:
      id-token: write
    steps:
      - uses: actions/download-artifact@v8.0.2
        with:
          name: packages
          path: dist/
      - uses: pypa/gh-action-pypi-publish@v1.14.2
        with:
          skip-existing: true
```

Common mistakes:

- **`[skip ci]` on the release commit or pull request.** Merging it skips step 2. Keep
  `--no-skip-ci`, or set `skip_ci = false` under `[defaults]`.
- **One `concurrency` group for everything.** GitHub cancels a waiting run when a newer one
  joins its group, which can drop a release.
- **Bumping again after a failure.** Release the same version again instead; see
  [Failed release recovery](release-recovery.md).

GitHub asks you to approve checks on a pull request opened by a workflow. The checks already
ran in step 1, so approving them is optional unless your branch rules require them.

### Validate and auto-fix in CI (opt-in)

Preview what `--fix` would change without rewriting tracked files:

```yaml
- name: Preview changelog fixes
  run: uv run changelogmanager validate --fix --dry-run
```

If you want CI to commit autofixes automatically:

```yaml
- name: Autofix changelog
  run: |
    uv run changelogmanager validate --fix
    if ! git diff --quiet CHANGELOG.md; then
      git config user.name  "github-actions[bot]"
      git config user.email "github-actions[bot]@users.noreply.github.com"
      git add CHANGELOG.md
      git commit -m "chore: autofix changelog"
      git push
    fi
```

______________________________________________________________________

## Scripting guard patterns

### Skip gracefully when `[Unreleased]` is empty

`release` already exits `0` with a skip notice when `[Unreleased]` has no entries, so most CI
jobs need no guard at all:

```sh
changelogmanager release --yes   # safe to call unconditionally
```

If your script needs to branch on whether a release actually happened, check the `--json` output:

```sh
RESULT=$(changelogmanager --json release --yes)
if echo "$RESULT" | jq -e '.skipped' > /dev/null 2>&1; then
  echo "Nothing to release."
else
  VERSION=$(echo "$RESULT" | jq -r '.released')
  echo "Released $VERSION"
fi
```

Or use `remove --count` to check up front without `jq`:

```sh
if [ "$(changelogmanager remove --count)" -eq 0 ]; then
  echo "Nothing to release." >&2
  exit 0
fi
changelogmanager release --yes
```

### Gate on validation before releasing

```sh
changelogmanager validate || { echo "Fix changelog errors before releasing." >&2; exit 1; }
changelogmanager release --yes
```

### Capture next version before it is promoted

```sh
NEXT=$(changelogmanager --json version --reference future | jq -r '.version')
changelogmanager release --yes
echo "Released $NEXT"
```

### Non-interactive add in a commit hook

```sh
# In .git/hooks/post-commit or a CI step
SUBJECT=$(git log -1 --format=%s)
changelogmanager add \
  --change-type changed \
  --message "$SUBJECT" \
  --quiet
```

______________________________________________________________________

## Scripting behaviors to be aware of

- **`release` requires `--yes` in non-interactive contexts.** Without it the command detects no
  TTY and refuses. This is intentional — accidental releases in CI are hard to undo.
- **`release` exits `0` when `[Unreleased]` is empty.** If the `[Unreleased]` heading exists but
  has no entries, `release` prints a skip notice and exits `0` — so a "nothing to release" run
  does not fail a CI job. It still exits `1` if there is no `[Unreleased]` section at all.
- **`--dry-run` writes nothing.** All commands support `--dry-run`; use it to validate inputs
  before committing to a destructive change in CI.
- **`--json` does not suppress stderr diagnostics.** Validation errors printed by `validate` in
  LLVM/GitHub format still go to stderr even with `--json`. Redirect stderr if you want a
  completely clean stdout pipe.
- **Exit code `0` on warnings.** `validate` exits `0` for warnings. If your script needs to
  distinguish warnings from a clean run, parse the `--json` output and inspect `.warnings`.
