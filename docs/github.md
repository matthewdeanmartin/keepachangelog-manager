# GitHub automation

This page covers GitHub-specific commands and the repository's current GitHub
Actions release flow. For generic validation gates, see [Generic CI](CI.md).

## `github-release`

`changelogmanager github-release` turns the current `[Unreleased]` section into
a GitHub release payload.

```sh
changelogmanager github-release --repository owner/repo
```

By default it creates or updates a **draft** release. With `--release`, it
publishes immediately instead.

Behavior summary:

1. reads the GitHub token from `--github-token` or `GITHUB_TOKEN`
1. validates that `[Unreleased]` exists and can produce a future version
1. finds the release with the exact selected tag and updates it in place, or creates it
1. preserves attached assets, existing titles and provider metadata
1. generates release notes from `[Unreleased]` using grouped category sections

If `[Unreleased]` has no entries, the command exits `0` with a skip notice unless
`--version` selects an existing release section.

Generated notes are enclosed by `<!-- kaclm:release-notes:start -->` and
`<!-- kaclm:release-notes:end -->`. Refresh replaces only that block. Put human
notes outside it. An older release without markers keeps its existing body and
gets a generated block appended; remove duplicated legacy notes once if desired.
Assets and other versions' drafts are never deleted by refresh. A background
`--draft` run leaves an already published release unchanged. An explicit
`--release` can publish an existing draft or refresh a published release.

### Python prereleases

Select PEP 440 explicitly in `pyproject.toml`:

```toml
[tool.changelogmanager.versioning]
scheme = "pep440"
```

```sh
kaclm github-release --repository owner/repo --version 1.4.0rc2
```

An existing numbered section supplies its own notes. Otherwise the command uses
`[Unreleased]` and validates the requested version before calling GitHub. Creating
a PEP 440 alpha/beta/rc/dev release sets GitHub's prerelease flag. Refresh preserves
existing prerelease/latest choices from GitHub's UI. Version syntax still comes
from configuration; the checkbox cannot distinguish alpha, beta, rc, or dev.

GitHub `published` is the event for publishing either a stable release or a
prerelease, including from a draft. It means the GitHub release is published,
not that an upload to PyPI has succeeded.

### Actions outputs

`release-bump --github-output` writes `version`, `branch`, `component`, `tag_name`,
`commit_sha`, and available PR details directly to `$GITHUB_OUTPUT`, removing
JSON extraction from workflow shell. Use `${{ steps.release.outputs.branch }}`
in subsequent steps. Dry runs do not write outputs.


## `github-pr`

`changelogmanager github-pr` opens or updates a pull request for a changelog or
release branch.

```sh
changelogmanager github-pr \
  --repository owner/repo \
  --head release/bump-123 \
  --base main \
  --title "chore: release 1.2.3"
```

If a matching open PR already exists for the same `head` and `base`, the command
updates its title/body instead of opening a duplicate.

## Example GitHub Actions step

The smallest useful example is keeping a draft release synced from
`[Unreleased]`:

```yaml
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
          python-version: "3.14"
      - uses: astral-sh/setup-uv@v8
      - run: uv sync --frozen
      - env:
          GITHUB_TOKEN: ${{ github.token }}
        run: uv run changelogmanager github-release --repository ${{ github.repository }}
```

## Workflows in this repository

Releases happen in this order, so the tag always contains the version it names:

1. Run **Prepare Release** (`prepare_release.yml`) from the Actions tab. It bumps
   the changelog, version files and `uv.lock` on a branch, then tests and builds
   that branch. A pull request opens only if everything passes.
1. Merge the pull request.
1. **Create Draft Release** (`create_draft_release.yml`) runs on the push to `main`
   and drafts a GitHub release that targets that commit.
1. Open **Releases**, review the draft, and click **Publish release**. GitHub creates
   the tag, and `release.yml` builds it and uploads to PyPI.

`github-release --pending-only` drafts nothing until a bump is merged, so a draft on
the Releases page is always safe to publish. Until you publish it, each push to `main`
moves the draft to the newest commit.

Do not add `[skip ci]` to the release pull request: merging it would skip step 3.
`release-bump --no-skip-ci` and `github-pr --no-skip-ci` leave it out.

### Upgrading from the tag-first workflow

Older versions of this page published the GitHub release first and bumped afterwards.
Tags made that way contain the *previous* version, which breaks anyone who builds from
the tag. Existing `release-bump` options still work, so workflows can move one at a time.
Delete any leftover draft created from `[Unreleased]` when you switch, and leave existing
tags where they are: downstream packagers may have pinned their checksums.

### `release-verify`

```sh
kaclm release-verify --tag "$GITHUB_REF_NAME" --dist dist
```

Fails before anything is uploaded if the tag is not the checked-out commit, the changelog
has no such section, or `pyproject.toml`, `uv.lock`, or any built file carries another
version. Versions are compared by meaning, so `5.4.0-rc.1` matches `5.4.0rc1`.

### Git identity and credentials

Inside GitHub Actions, `release-bump` supplies the bot's git author and uses
`GITHUB_TOKEN` to push over HTTPS. It writes neither to the checkout, and it leaves
alone anything the workflow already configured.

## Other GitHub Actions in this repository

Not all workflows are release workflows:

- `build_and_test.yml`: full CI on pushes to `main`, pull requests, and manual dispatch
- `quality_checks.yml`: PR changelog validation
- `zizmor.yml`: workflow safety analysis when `.github/**` changes

## GitHub Actions permission prerequisite

The release workflow opens a pull request with the repository `GITHUB_TOKEN`.
Besides the YAML permissions, the repository-level Actions setting must also
allow this:

**Settings -> Actions -> General -> Workflow permissions -> Allow GitHub Actions to create and approve pull requests**

If that setting is disabled, branch push can succeed while the PR creation call
fails with `403 Resource not accessible by integration`.

## Failure recovery

A failed release does not use up its version. See
[Failed release recovery](release-recovery.md).

## Independent packages in a monorepo

For configuration, ownership rules, and the overall release process, see
[Component Workflows](components.md). Each component publishes a separate GitHub
release using its own changelog and tag namespace.

With the `core`/`plugin` configuration in that guide and pending plugin notes:

```shell
# Preview the next draft and its component-specific tag.
kaclm --component plugin --json github-release --repository owner/repo --dry-run

# Prepare its version bump and PR.
kaclm --component plugin --json release-bump \
  --version auto --base main --no-skip-ci \
  --repository owner/repo --open-pr --yes

# After merging, draft the release for the bumped commit.
kaclm --component plugin github-release --repository owner/repo --pending-only
```

The release-bump step promotes the selected component's local `[Unreleased]` notes and
changes its owned version files. The last command creates or refreshes a draft; publish
it in GitHub, or add `--release` to publish immediately.

`github-release` refreshes the selected tag in place and preserves sibling drafts.
`release-bump` accepts either the matching tag or a bare version. Its generated branch
name includes the component in multi-component projects, so independent releases of the
same version do not collide. The JSON result includes `component`, `tag_name`, `branch`,
`commit_sha`, and `changed_files` for CI checkout and inspection.

`release --bump-versions` and both commands' dry runs use the same file selection. A release
bump refuses pre-existing tracked edits and stages only its changelog and changed version
files, rather than every tracked modification. Untracked log/output files are not committed.
Run release commands from inside the intended Git repository. In a `uv.lock`, only the
released project's own version changes; dependency constraints are not updated.

If you already promoted a local changelog section, publish those notes explicitly
with `--version VERSION`. For PEP 440 prereleases, set the shared versioning scheme
to `pep440`; either a bare version such as `1.4.0rc2` or the selected component's
matching tag such as `plugin-v1.4.0rc2` is accepted.
