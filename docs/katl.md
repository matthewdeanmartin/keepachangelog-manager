# KATL browser app

[Open Keep A Task Log (KATL)](https://matthewdeanmartin.github.io/keepachangelog-manager/app/)
to plan work on a board and draft release notes. The hosted app runs in your
browser, independently of the Python package. You can try it without installing
Python or Node.js.

## Search local working copies with the free CLI

Run a scan with one or more checkout roots or parent directories. The CLI
needs no server, account, access token or network connection.

```powershell
uv run kaclm workspace scan C:\github
uv run kaclm workspace search
uv run kaclm workspace search "login" --status proposed
uv run kaclm --json workspace search --status done
```

With an installed package, omit `uv run`. Each scan replaces the snapshot
for the given cache, so pass all desired roots together. Use
`kaclm workspace --cache-dir PATH scan ROOT` and the same `--cache-dir` before
`search` for a separate workspace. Delete the index file printed by the scan
and rerun the scan to rebuild it.

The scanner looks for directories named `tickets` inside checkouts with a
`.git` directory or worktree marker. This includes nested component paths
and `.changelogmanager/tickets`. It skips README and underscore-prefixed
files, linked subdirectories and common dependency and build directories.
Custom ticket directory names are not discovered yet. Results show full
paths so identical ticket IDs in different checkouts stay distinguishable.

Search covers paths, IDs, titles, bodies, labels and assignees. The disposable
SQLite file contains searchable ticket text in plain text. Keep the cache
private and outside version control. Its default location is
`~/.cache/kaclm/workspace-v1.sqlite3`.

The working copy can include drafts, untracked files or a different branch
from the one accepted on GitHub. The scanner reads local files only and
never fetches, commits or pushes. Scan again after switching branches or
changing files. Check warnings for unreadable tickets or directories.

## Choose where edits go

| Workspace | Where changes go |
| --- | --- |
| Sample | Browser storage. Try the workflow here before connecting a project. |
| Local folder | Markdown files in a checkout you select. Requires a browser with folder access. Review the diff before committing. |
| GitHub | Connect a repository with a personal access token. Submit edits on a new branch as a pull request. |

## Turn a ticket into a release note

1. Create a ticket on the board. In a repository, each ticket has its own file in `tickets/`.
2. Mark the shipping ticket as done. Open it and choose **Create changelog fragment**.
   Describe what changed for the user. For example, a `fixed` entry might say
   “Opening a saved project now restores the selected component.”
3. Review the fragment in **Changelog**. Its filename records the category,
   for example `changelog.d/restore-component.fixed.md`.
4. Open **Release preview**. Internal change review includes all completed
   tickets visible in the workspace, including maintenance work. The public
   preview uses only pending changelog fragments. A completed ticket title
   alone never becomes a public bullet here.

The internal list has no release date filter yet. The missing-fragment check
only matches pending filenames against ticket IDs. A previously collected
fragment can therefore appear missing. Check release history before
creating a replacement. Use the CLI dry run for the actual collection against
your existing changelog.

## Continue in the CLI

From a checkout containing the saved or merged fragments, preview collection
without changing the changelog.

```sh
kaclm fragments list
kaclm fragments collect --dry-run
```

When the preview looks right, run `kaclm fragments collect` and then
`kaclm validate`. See [changelog fragments](fragments.md) for collection
options and [tasks](tasks.md) for the separate single-file `TASKS.md` workflow.
