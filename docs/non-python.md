# Release Node.js, Rust and Tauri projects

Keep one changelog per release schedule. Files listed together under a component
receive the same version. Give independently released packages their own components,
changelogs and tags. The repository itself needs no Python package.

> **Unreleased.** To try these examples before the next PyPI release, run
> `uv tool install .` from a checkout of keepachangelog-manager containing
> these changes. Then run `kaclm` from your project. The CI example below
> assumes a PyPI release that includes this support.

## Example mixed repository

Place this in `changelogmanager.toml` at the repository root.

```toml
[versioning]
scheme = "semver"

[[components]]
name = "desktop"
changelog = "desktop/CHANGELOG.md"
version_files = [
  "desktop/package.json",
  "desktop/src-tauri/Cargo.toml",
  "desktop/src-tauri/tauri.conf.json",
  { path = "desktop/setup.iss", pattern = "AppVersion={version}" },
]
artifacts = ["dist/*.exe", "dist/*.deb"]

[[components]]
name = "sdk"
changelog = "sdk/CHANGELOG.md"
version_files = ["sdk/pyproject.toml", "sdk/src/sdk/__init__.py"]
```

Remove files and artifact patterns your project does not use. The configured scheme
applies across the project. A single component named `default` can omit
`--component`. To use only the changelog as the version source, leave out
`version_files` and run `release` without `--bump-versions`.

```sh
kaclm components validate
kaclm --component desktop release --bump-versions --dry-run
kaclm --component desktop release --bump-versions --yes
```

The desktop files advance together. The SDK keeps its existing version. Default
tags for this example are `desktop-v1.2.3` and `sdk-v1.2.3`. See the
[component guide](components.md) for custom tags and release branches.

## What changes

- List each manifest explicitly, relative to the configuration file. Leave lockfiles
  out of the list. The CLI updates existing companion lockfiles within the project
  and never runs an install or resolves dependencies.
- **npm** updates the top-level `package.json` version. The root lockfile gets the
  same version at the top level and in `packages[""]` when present. For a workspace
  member the CLI updates the matching entry such as `packages["apps/ui"]`.
  A private package with no version can stay out of the list.
- **Cargo** updates `[package].version` and the matching local crate in
  `Cargo.lock`. For inherited versions, list the workspace manifest containing
  `[workspace.package].version` instead of its members. Workspace members with
  their own versions can release separately. The tool leaves dependency
  requirements and registry entries alone.
- **Tauri** updates the top-level version in `tauri.conf.json`. If it points to
  `package.json`, the reference stays intact. List the referenced file to bump it.
- **Custom files** use a literal pattern containing one `{version}`. Include enough
  surrounding text to identify exactly one occurrence. Patterns are not regular
  expressions.
- A missing editable version fails validation. Preview changes with `--dry-run`.
  Recovery uses the selected fields to preserve unrelated edits in shared files.

## Check build outputs

Run verification after building. Every configured glob must match at least one
file and every matching filename must include the version, for example
`App_1.2.3_x64-setup.exe`. Configuration globs start at the configuration directory.
Repeat `--artifacts` for additional globs relative to the command's working directory.
Quote globs so the shell passes them through. Keep `--dist` for Python distributions.

```sh
kaclm --component desktop release-verify --tag desktop-v1.2.3 --artifacts "dist/*.zip"
```

This example assumes an existing draft release for the tag and a project script
`npm run installers` that writes both files to `dist/` on a configured build runner.
Only run it for trusted tags. If builds run on separate operating systems,
download their outputs into `dist/` before the verification step.

```yaml
name: Verify and attach desktop installers
on:
  workflow_dispatch:
    inputs:
      tag:
        description: Desktop release tag
        required: true
        type: string
permissions:
  contents: write
jobs:
  installers:
    runs-on: ubuntu-latest
    env:
      TAG: ${{ inputs.tag }}
    steps:
      - uses: actions/checkout@v4
        with:
          ref: refs/tags/${{ inputs.tag }}
          fetch-depth: 0
          persist-credentials: false
      - run: pipx install keepachangelog-manager-fork
      - run: npm ci
      - run: npm run installers
      - run: kaclm --component desktop release-verify --tag "$TAG"
      - run: gh release upload "$TAG" dist/*.exe dist/*.deb
        env:
          GH_TOKEN: ${{ github.token }}
```

The check covers names and versions. Building, signing, uploading and checking
publication in npm or crates.io remain separate steps.
