# Spec: Release projects that are not Python packages

## Status

Proposed, 2026-12-23. Not started. Tested against 6.12.0.

## Motivation

kaclm's changelog commands work for any project. Its release commands assume a Python package in
three places: which files hold a version, what a release build looks like, and where to check that a
version was published.

Two projects by the same owner already work around this:

- **NullPointer** (`../NullPointer`): TypeScript and Rust, ships a Tauri desktop app for Windows and
  Linux as GitHub release assets. It uses kaclm in changelog-only mode and reads the app version from
  `CHANGELOG.md` at build time (`desktop/version.ts`).
- **Mawkingbird Native** (`../mimb/mawkingbird`): Tauri. It stamps three files with its own script,
  `mawkingbird_native/scripts/release-version.mjs`.

## What works today

Tried on a throwaway repository with only `CHANGELOG.md`, `package.json` and `src-tauri/Cargo.toml`:

| Command | Result |
| --- | --- |
| `validate`, `add`, `version` | Fine |
| `release-bump --version auto --base main --no-skip-ci --yes` | Fine without `version_files`. Promotes the changelog, writes the `.kaclm/releases/*.json` manifest with `"version_files": []`, pushes the branch |
| `release_state.prepared_version` | Relies on that manifest, so `github-release --pending-only` should not need a Python file. Read, not run |

**This must keep working.** Changelog-only is a good design for some projects, not a gap to close.

## Gaps

### 1. `version_files` accepts only Python files

```text
$ kaclm --component desktop release --bump-versions --dry-run --yes
error: Unsupported version file: package.json; use pyproject.toml or a Python file
```

The check is in `release_scope.py`, about line 159. Beyond it, `version_bumper.py` (`version_file_issue`,
`plan_version_files`, `bump_version_files`) and `vendor/jiggle_version/update.py` know only
`pyproject.toml` and `__version__`. `lockfile.py` knows only `uv.lock`.

### 2. `release-verify` accepts only wheels and source distributions

```text
$ kaclm release-verify --version 0.1.0 --dist .
error: Release 0.1.0 is inconsistent:
  - No wheels or source distributions found in .
```

`release_state.verify_release` parses file names with `packaging.utils`. There is no way to check
`NullPointer_0.1.0_x64-setup.exe`. `project_files` and `package_name` also look only for
`pyproject.toml`.

### 3. "Was it published?" means PyPI

`--check-pypi`, `recovery.pypi_published` and `release_state.pending_version(package=...)` are the only
registry evidence. A desktop app is published when its GitHub release has its files attached.
Recovery advice also says "Already on PyPI: that version is finished".

### 4. Versions are compared with PEP 440 rules

`same_version` uses `packaging.version.Version`. That is right for `scheme = "pep440"`. With
`scheme = "semver"`, a valid version such as `1.0.0-alpha.beta` raises `InvalidVersion` and falls back
to comparing text. Compare with the configured scheme instead.

## Proposal

### A. One adapter per kind of version file

Replace the suffix check with a small registry. Each adapter can say if it handles a path, read the
version, and return the new text. Return text, do not write: `file_updates.py` owns writing.

| File | What to change |
| --- | --- |
| `pyproject.toml`, `*.py` | As today |
| `package.json` | Top-level `version` only |
| `package-lock.json` | Top-level `version` and `packages[""].version` |
| `Cargo.toml` | `[package].version`, or `[workspace.package].version` |
| `Cargo.lock` | The entry whose `name` matches the crate and that has no `source` |
| `tauri.conf.json` | Top-level `version`. Leave it alone if the value is a path to a `package.json` |

Rules:

- Never touch a dependency's version.
- Keep the file's formatting, indentation, line endings and final newline. A release diff should be one
  line per file.
- Fail before writing anything if a listed file has no version to replace.
- Update a lock file with its manifest. Do not make users list both.
- `version_files` stays an explicit list. Do not go looking for these files: see the 6.8.0 incident,
  where a search rewrote installed packages.

For anything else, allow a pattern with exactly one `{version}`:

```toml
version_files = [
  "package.json",
  "src-tauri/Cargo.toml",
  { path = "installer/app.iss", pattern = "AppVersion={version}" },
]
```

### B. Verify any release files

```sh
kaclm release-verify --tag v0.1.0 --artifacts "dist/*.exe" --artifacts "dist/*.deb"
```

- Check that each pattern matches at least one file, and that each file name contains the exact
  version. `0.1.0` must not match `10.1.0` or `0.1.01`.
- `--dist` keeps its meaning.
- Allow `artifacts = [...]` per component in config.

### C. Say where a version is published

```toml
[[components]]
name = "desktop"
publish = "github"   # "pypi" (default when there is a pyproject.toml), "github" or "none"
```

- `github`: finished when the release for the tag is published and has files attached.
- `none`: finished when the tag exists.
- Recovery messages name the right place.

Add npm and crates.io only when a project needs them.

### D. Documentation

Add `docs/non-python.md` with one complete GitHub workflow that attaches installers, and link it from
the README. Update the skill in `changelogmanager/skills/`, which describes only Python.

## Order of work

1. **A** for `package.json`, `Cargo.toml` and `Cargo.lock`, with the pattern form.
2. **B**.
3. **C**, then the semver comparison in gap 4.
4. **A** for `tauri.conf.json` and `package-lock.json`, then **D**.

Each step is useful alone. 1 and 2 let Mawkingbird delete its script.

## Acceptance

- `release-bump` on a repository with no `pyproject.toml` and the three files above changes only the
  version lines, the changelog and the manifest. Test CRLF and LF, and tabs and spaces.
- A dependency with the same version as the app is not changed, in `Cargo.lock` and `package-lock.json`.
- A Cargo workspace member that inherits its version gives a clear error naming the file to list.
- Rollback and retry restore the new file kinds, including lock files.
- `release-verify --artifacts` fails when one of two patterns matches nothing.
- Changelog-only releases, and every existing Python test, pass unchanged.
- `uv run pytest`, `make lint` and `make validate` pass.

## Out of scope

- Building or signing installers, and uploading them. `gh release upload` does that.
- Finding version files automatically.
- Changing NullPointer. It keeps the version only in its changelog on purpose. It would use **B** in
  place of `desktop/version.ts`'s check.
