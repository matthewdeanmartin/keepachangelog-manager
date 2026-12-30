# Recovering a failed GitHub release

## Release the same version again

This is the usual answer. A version that never reached PyPI is still available, so do
not bump past it.

| What failed | State | What to do |
|---|---|---|
| Prepare Release | Nothing merged, no tag | Fix `main` and run it again. It reuses the version and branch. |
| Create Draft Release | Bump merged, no tag | Fix `main`; the next push drafts the same version. |
| Release, confirm job only | Upload completed, evidence missing | Inspect PyPI file hashes and re-run **only the failed confirmation job**. Never roll back or upload again to repair a receipt. |
| Release, temporary problem (PyPI, network) | Tagged | **Re-run failed jobs**. Built files are kept for 30 days. |
| Release, code or workflow problem | Tagged | Fix `main`, then use `--retry` below. |
| Release, after some files were uploaded | Tagged, on PyPI | **Re-run failed jobs** to send the rest. If that cannot work, release a new version: PyPI never accepts a changed file. |

Re-running a job uses the workflow and code from the tag, so it cannot pick up a fix.
To move the version to the fixed commit:

```bash
kaclm release-rollback --tag v1.2.0 --retry --dry-run   # preview
kaclm release-rollback --tag v1.2.0 --retry --yes
```

`--retry` deletes the GitHub release and tag but keeps the bumped version and its notes.
It refuses if that version is already on PyPI, looking up the `[project]` name from
`pyproject.toml` (or `--check-pypi PACKAGE`). Projects without a package name are not
checked. Then run **Create Draft Release**, or push to `main`, and publish the new draft.

If the fix added `[Unreleased]` entries, run **Prepare Release** first. It adds them to the
unpublished version instead of creating another one.

`release-bump` guards against piling up versions. It refuses a new version while the newest
one is bumped but untagged, or, with `--check-pypi PACKAGE`, tagged but missing from PyPI.
`--allow-unpublished` abandons that version deliberately.

The untagged check relies on the manifest that `release-bump` commits under
`.kaclm/releases/`, so old versions that were never tagged are not affected. With
`--check-pypi PACKAGE`, a newest version that is neither tagged nor on PyPI also counts as
unfinished, even if an older process bumped it: `--version auto` completes that version. A
version already on PyPI is finished, even without a tag. In
the Prepare Release workflow, tick **allow_unpublished** to abandon it instead.

If a version that was already on PyPI was prepared again by mistake, move the new entries
from its section back to `[Unreleased]`, delete its draft release and its manifest under
`.kaclm/releases/`, and run **Prepare Release**.

## Undo the version bump as well

Use this only when the version should not be released at all.

Use a forward recovery commit when a failed release has already merged its version bump. The recovery command restores release metadata while keeping later fixes. It never rewrites shared branch history or removes packages from PyPI.

Preview an older release using its original bump commit (not the merge commit):

```bash
uv run kaclm --json release-rollback --tag v1.2.0 \
  --bump-commit <commit-sha> --restore-unreleased --restore-versions --dry-run
```

Run the same command with `--yes` instead of `--dry-run` to apply it. Add `--commit` to create a recovery commit and `--push` to push the current branch without force. Omit either restoration flag to select only the work you need. The existing `--no-github`, `--no-local-tag`, and `--no-remote-tag` options independently disable deletion; use all three for file-only recovery. Without restoration flags, the existing deletion-only interface is unchanged.

New `release-bump` commits include a manifest under `.kaclm/releases/`. It records the parent SHA, component, tag, repository, release ID when supplied, known tag SHA, changelog path, and version-file paths. The manifest's Git commit identifies the bump; before/after file contents and changelog link changes come from that commit and its parent. Recovery can discover it without `--bump-commit`. Releasing the same unpublished version again replaces the manifest in a new commit; the earlier provenance remains in Git history.

Recovery requires a clean tracked working tree. It merges the failed section into Unreleased without duplicating entries, retaining later fixes and existing historical releases. A manually restored heading is accepted when the original entries are still present. The restored Unreleased comparison URL comes from the pre-bump changelog. Strict validation runs before changes are written or remote artifacts deleted.

Version restoration changes only assignments changed by the bump. It preserves neighboring edits. Conflicting version changes, non-version changes in a version file, and ambiguous repeated assignments require manual resolution. For a single-component project, changed Cargo and uv lockfiles are considered alongside the normal version files; no dependency resolution or lockfile regeneration runs. Multi-component projects use their explicit version-file ownership, plus each component's own version in `uv.lock`. A bump must already be an ancestor of the current checkout; for an unmerged bump branch, check out that branch first.

Dry-run is offline and does not write a manifest, receipt, commit, or file. JSON includes before/after content and planned/skipped actions; human output includes a diff. Live recovery checks resource identities before mutation and again before deletion. Remote tag deletion uses a SHA lease. A tag or release changing during recovery stops the operation. Authentication and transport errors are failures, not missing resources.

To check package publication, add `--check-pypi PACKAGE`. A published version produces an instruction to use a new version for the next release; GitHub cleanup can still proceed. An unavailable index stops this optional check. Without the flag, publication status remains unchecked. A 404 or empty version response reports only current absence, not a guarantee that a deleted PyPI filename can be reused.

Each applied step saves its state in `.git/kaclm/recovery/`. After a failure, fix the reported problem and resume the printed receipt:

```bash
uv run kaclm release-rollback --resume <receipt-path> \
  --repository owner/repo --restore-unreleased --restore-versions --commit --push --yes
```

Repeat the original deletion, commit/push, repository, remote, and PyPI-check options. The tag comes from the receipt if omitted. Completed steps are not repeated. A changed HEAD or edited recovery file requires inspection instead of silently applying a stale plan. JSON receipts distinguish planned, succeeded, already absent, skipped, and failed steps. They contain file contents, so keep them local. GitHub deletions and Git pushes are not an atomic transaction; a crash immediately after a commit can require manual reconciliation of the receipt with HEAD.

A successful push may trigger your repository's draft-release workflow. Recovery does not publish that draft. In GitHub Actions, prefer `release-bump --github-output` or redirect JSON outside the checkout to `$RUNNER_TEMP/release-bump.json`.
