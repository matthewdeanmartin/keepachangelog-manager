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

To reuse a set of roots without typing their paths each time, register them
once. Registration only updates `~/.config/kaclm/workspace.json`. All cache
directories share this registry. Explicit scan roots override it for one run.

```powershell
uv run kaclm workspace add C:\github
uv run kaclm workspace list
uv run kaclm workspace scan --exclude C:\github\scratch
uv run kaclm workspace remove C:\github
```

Repeat `--exclude` as needed on each scan. Removing a root leaves source
files and the last snapshot intact. Rescan the remaining roots or delete the
index to discard old search results. A scan without any roots fails.

The scanner looks for directories named `tickets` inside checkouts with a
`.git` directory or worktree marker. This includes nested component paths
and `.changelogmanager/tickets`. It skips README and underscore-prefixed
files, linked subdirectories and common dependency and build directories.
The scanner also recognizes custom `tickets_directory` paths from the
[component configuration](components.md#route-ticket-files) in the checkout
root. Configuration never extends the scan to another directory tree.
Results show full paths so identical ticket IDs in different checkouts stay
distinguishable.

### Refresh and filter

```powershell
uv run kaclm workspace scan
uv run kaclm workspace search --component api --branch main
uv run kaclm --json workspace search "login" --repo C:\github\my-product
uv run kaclm workspace scan --full
```

The scanner checks directory membership and local Git HEAD each time. It
reuses parsed ticket text when file identity, size and timestamps match.
Use `--full` after restoring files with preserved metadata, or to force a
fresh parse. Missing and unreadable files leave the snapshot. Check warnings
for unreadable files and ambiguous configuration. A nonexistent root aborts
the scan and keeps the previous snapshot.

Each worktree stays separate. The branch shown is the local branch at scan
time. Detached checkouts show `detached@` followed by a short commit ID.
Unrecognized Git layouts can have a blank branch. JSON rows include
`scanned_at` in UTC, `repo`, `branch`, `component` and `stable_id`. These
fields describe the local snapshot. They cannot establish that any change
has been pushed or merged.

Search covers paths, IDs, migrated aliases, titles, bodies, labels and assignees. The disposable
SQLite file contains searchable ticket text in plain text. Keep the cache
private and outside version control. Its default location is
`~/.cache/kaclm/workspace-v5.sqlite3`. Run a scan to populate the new
cache when upgrading. Earlier index files are left untouched.

### Browse registered repositories

```powershell
uv run kaclm workspace add C:\github
uv run kaclm workspace scan
uv run kaclm workspace ui
```

One foreground process serves all registered roots on 127.0.0.1. Use
`--port 8765` to choose a port or `--no-browser` to print the private URL
without opening a tab. Keep that URL private. Running the command again
with the same port and cache reuses the process. Ctrl+C stops it. CLI
search and scanning work independently.

The browser creates an absent index on first use. An existing index is a
snapshot. Run `workspace scan` with your usual exclusions and refresh the
page after registering new roots or changing files. Removing a root limits
subsequent reads immediately, unless another registration covers it.
Previously displayed data remains in open tabs. Ticket editing is opt-in.
The cache includes full ticket bodies.

### Edit local tickets

Run a scan with your usual exclusions when upgrading to v5. Saved views
carry over when you keep the same cache directory. Stop the previous
browser with Ctrl+C before switching edit modes on the same port.

```powershell
uv run kaclm workspace scan
uv run kaclm workspace ui --edit
```

Anyone with the private edit URL can change eligible local tickets. Keep the
URL private and stop the process when finished. Without `--edit` the server
rejects ticket writes, including requests from other tabs.

1. Choose **New ticket** and check the destination folder, component and
   branch, or open an existing ticket and press **E**. Only registered,
   scanned checkout destinations are available. A new draft gets a UUID.
2. Edit the Markdown directly. Status and priority selectors override those
   fields when set. Preserve the ID, alias, creation date and history.
3. Press **Ctrl+Enter** or **Review diff**. Check the branch, full path and
   proposed changes. Editing again invalidates the preview.
4. **Save to checkout** updates that file and its local index entry.
   Inspect the working tree and publish through your usual Git process.

If a file changes before save, copy out any unsaved text, scan again,
refresh and reopen it. The editor compares file contents again just before
replacement. There is no cross-process lock against simultaneous external
writes. The editor accepts UTF-8 Markdown up to 256 KiB with uniform LF or
CRLF endings. It refuses linked files, ambiguous routing and unreadable
branch information. New-file saves require filesystem hard link support.
Drafts live in memory and expire when the process exits or after 32 newer
drafts. Cancelling leaves the checkout untouched.

### Triage and revisit closed work

**Board** defaults to open work from the current filters. It groups the
current page by urgent, high, normal and low priority. Older tickets come
first within each priority. Age uses the `Created` date in UTC. Older files
without that field show unknown age. Tickets without priority default to
normal. Use Tab and Enter to open a card, E to edit, and Escape to dismiss
the dialog. Switch back to **List** for the same filters.

```powershell
uv run kaclm workspace search --scope open --priority high
uv run kaclm workspace search --scope closed
uv run kaclm workspace search --scope archived
uv run kaclm workspace search --scope all
```

Current tickets exclude archives. Closed includes both `done` and
`wontfix`, including archived work. **Archive** sets `KATL-Archived` on a
closed ticket without moving the Markdown. **Reopen** clears that marker
and returns the ticket to `accepted`. Review either change before saving.
The browser records creation and status transitions in `KATL-History`.
Earlier manual edits have no inferred history. Searches read cached fields
and return summaries. Only opening a ticket loads its detail.

Reopening keeps the existing identity, note links and delivery evidence.
It creates no release fragment. Keep the promotion comments in `TASKS.md`
when using `tasks promote`. A promoted ticket can reappear as open work
on reassembly, then close again without promoting its title twice.

### Save a search

Choose a repository and status, then filter by text, component, branch,
category or target release. **Save view** stores the current filters under
a unique name. Choose it from **Saved views** to run the search again on
the latest snapshot. **Clear** resets the filters. **Delete view** removes
only the saved search.

The browser and CLI share the same views for a given cache directory.

```powershell
uv run kaclm workspace search "login" --status proposed --release 6.14.0 --save "Login fixes"
uv run kaclm workspace views
uv run kaclm workspace search --view "Login fixes"
uv run kaclm workspace forget-view "Login fixes"
```

The target release is an exact match on the ticket's `Milestone` field.
It describes plans. Only [publication confirmation](releases.md#confirm-a-pypi-publication)
provides evidence of shipment. Use `--repo` for a particular checkout
and `--component` for a project within a monorepo. Missing selections
return zero matches. The browser always limits results to registered roots,
while the CLI searches the whole scanned snapshot.

Views live in `~/.config/kaclm/views-<cache-key>.json`. They survive
removing or rebuilding SQLite. Keep this file private because search text
and checkout paths are stored in plain text. Results and session tokens
are excluded.

The working copy can include drafts, untracked files or a different branch
from the one accepted on GitHub. The scanner reads local files only and
never fetches, commits or pushes. Scan again after switching branches or
changing files. Check warnings for unreadable tickets or directories.

### Try the Explorer on GitHub Pages

Use the [Explorer demo](https://matthewdeanmartin.github.io/keepachangelog-manager/explorer/)
to browse four sample repositories. Choose **Release blockers** in the
sample views, switch to **Board**, open a ticket and choose **Preview edit**.
A draft can show a Markdown diff. Closing the dialog discards it.
The static demo has no save or delete operations, browser database, local
session or API connection. **Reset demo** returns to the initial filters.

The Pages build copies the same Explorer interface used by the CLI and
substitutes a read-only sample provider. To reproduce it locally, run
`hugo --source landing --minify`, `node landing/build-explorer.mjs`
and `node --test landing/explorer.test.mjs` at the repository root.

### Angular and the local explorer

The Angular board supports priority grouping, age, lifecycle filters,
archive, reopen and ticket history using the same Markdown fields. Open
**Workspace** for the local explorer launch command. Run it in the terminal
that owns the checkout. The private session URL stays outside Angular.

Registered multi-repo search, saved queries, and the mandatory before-save
Markdown diff run in the separate local explorer. Angular file saves follow
the selected backend. The Co pilot's administrative proposal review,
backup and selective exports are documented in the Co server README.

## Stable references

New tickets created by `tasks new` or the browser have a `KATL-ID` UUID.
Keep it when changing the filename and H1 together. Give a new ticket a
fresh UUID even if copying an old file as a template. The browser board
links by UUID when available. Search the index by UUID after a rescan.

Older tickets can keep their existing names. To migrate one ticket directory,
run the following commands in its checkout. Use `--tickets-dir` for a
nondefault path.

```sh
uv run kaclm tasks fragments migrate-ids --dry-run
uv run kaclm tasks fragments migrate-ids
uv run kaclm tasks fragments lint --strict
```

The preview generates provisional IDs and writes nothing. Migration inserts
the UUID and the original name as `KATL-Alias` under the first-line H1.
Keep that alias to preserve older promotion history. Reassemble generated
task files after migration. Duplicate references block assembly. Review
the diff before publishing changes. Migration cannot reconstruct already
lost history.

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

The internal list has no release date filter yet. Use the CLI dry run for
the actual collection against your existing changelog. For work that needs
change control only, enter a reason in the Advanced ticket form or add
`- **No-Release-Note:** Internal rollout` to the ticket head. The reason
appears in readiness review. Generated flat checklists carry an exemption
marker so `tasks promote` skips that row. Explicitly written public fragments
are still collected.

## Link tickets and keep collection history

Creating a note from a ticket with a UUID in the browser also creates a
`.katl.json` file next to the note. For an existing unlinked fragment,
use its filename and the ticket UUIDs from the Markdown headers. For example,
these commands illustrate a shared fix and a separate emergency note.

```sh
uv run kaclm fragments link login.fixed.md --ticket 9da7408f-115c-4a06-9172-74771e596f72 --ticket b3f00340-966e-4257-8a9d-a9f64cfcdd14
uv run kaclm fragments link emergency.fixed.md --standalone "Emergency repair"
uv run kaclm --json fragments manifest
```

Use the same UUID for separate notes in different components, selecting
`--component NAME` before `fragments`. UUIDs are checked for format without
requiring a local copy of every ticket. The browser reports unresolved
pending references. Standalone reasons and ticket metadata stay out of the
generated public changelog, but are visible to readers of the repository.

Keep the JSON files in version control. Collection records a content digest,
component and `collected` state before archiving or deleting the Markdown.
The manifest reads these files directly without a cache or server. Use a
new filename for subsequent work. Collection does **not** confirm that a
release shipped. The browser relies on recorded state, while CLI validation
checks retained fragment content. Unlinked notes still work by matching
their slug to the ticket name, but have no durable receipt. Check release
history before replacing a missing legacy note.

After upload, [publication confirmation](releases.md#confirm-a-pypi-publication)
can associate collected notes with a verified PyPI version. The evidence
lives in a separate receipt. The checkout keeps its collection history.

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
