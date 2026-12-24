# KATL browser app

[Open Keep A Task Log (KATL)](https://matthewdeanmartin.github.io/keepachangelog-manager/app/)
to plan work on a board and draft release notes. The hosted app runs in your
browser, independently of the Python package. You can try it without installing
Python or Node.js.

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
4. Open **Release preview** to review the proposed `[Unreleased]` section
   and check for completed tickets missing a fragment.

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
