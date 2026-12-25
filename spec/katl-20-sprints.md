# KATL development plan • 20 sprints

This sequence starts after the original KATL Co prototypes. Each row defines a testable increment, not a calendar commitment. Work in this repository unless Co is named. Keep KACL-M usable independently.

## Product decisions

* Free single-developer use includes local multi-repo search, editing, component support and release integration. GitHub's configured branch owns accepted unhosted history. Local files are the working copy, including drafts. Label them as such. Never push on discovery, hide unpublished edits or claim exclusive coordination across clones.
* Use one disposable SQLite index per local workspace. Keep roots and routing configuration outside the cache. No daemon required. An optional browser interface can share one on-demand process.
* Paid hosting lives in katl_co. Proposed policy for hosted projects gives the server authority over planning. GitHub ticket files are optional exports. Treat incoming Git changes as proposals requiring reconciliation. Never mirror private records by default. Git remains authoritative for code and release artifacts. Validate this policy before changing existing sync defaults.
* A change-control register can cover every ticket while public Keep a Changelog notes cover just user-facing changes. Preserve the evidence linking the two. No required ticket for an emergency note.
* Keep views to search/table, board and release review. No workflow designer, Scrum, plugin framework or rich text. Defer external issue-tracker sync, multi-user expansion and automation work. The latter has a separate deferred roadmap in katl_co/spec/agent-roadmap.md.

## Delivery order

| Sprint | Deliverable | Exit test |
| --- | --- | --- |
| 01 | Co and web ticket-only writes, stale-save protection and batch validation | Replay two browser snapshots, reject the stale one and leave no partial files after a bad batch. |
| 02 | Co pending PR state and explicit repository routing | Pull before merge, merge, reject and retry. No rollback or arbitrary first-repo adoption. |
| 03 | Project-qualified board keys and links, collision checks | Open both same-named cards across projects and reject ambiguous edits. |
| 04 | Free CLI discovery, disposable index and offline search | Index two repos and a component, delete the cache and reproduce the results. |
| 05 | Earlier release review with separate internal and public output | Show completed internal work to the change board without emitting it into public notes. Preview matches collection. |
| 06 | Stable ticket IDs for new work and a legacy alias map | Rename a file, keep its references, detect duplicate IDs and dry-run migration with no rewrites. |
| 07 | Explicit release-note links and exemptions | Cover several tickets with one note and one ticket with notes in two components. Explain standalone notes. |
| 08 | Persist collection receipts and release manifests | Archive or delete fragments and rebuild the index. Collected work stays accounted for without claiming it shipped. |
| 09 | Integrate release confirmation and recovery with GitHub Actions | A failed publish stays pending. A successful retry records the version once. Verify a reverted change. |
| 10 | Durable workspace registration, exclusions and diagnostics | Reopen configured roots without scanning unrelated folders. Removing a root preserves source files. |
| 11 | Component routing shared with KACL-M | Resolve custom ticket, task, changelog and fragment paths in a mixed monorepo. Refuse ambiguous destinations. |
| 12 | Worktree and branch awareness | Separate drafts from accepted history across two checkouts. Show source ref, freshness and offline status. |
| 13 | Incremental indexing and recovery | Measure cold and warm scans over 250 test repos and 50,000 tickets. Isolate malformed files and inaccessible roots. |
| 14 | One optional local browser process | Open all registered roots, reuse the running process and keep the CLI functional after shutdown. Restrict access to explicitly registered paths. |
| 15 | Search table and saved views | Filter across repos by text, project, component, status and release. Persist saved queries outside SQLite. |
| 16 | Safe local ticket creation and editing | Save to the selected checkout, detect external changes, preserve custom Markdown and inspect a diff before manual Git publication. |
| 17 | Focused board and lightweight triage | Show a filtered backlog with priority and aging. Verify keyboard editing and empty/error states. |
| 18 | Archive, reopen and history | Search closed work without loading all bodies. Reopening preserves delivery history and avoids duplicate release notes. |
| 19 | Co hosted authority pilot | Restore from backup, disable Git export, explicitly export selected work and reconcile conflicting proposals without losing server history. |
| 20 | Single-developer dogfood and release gate | Run discovery through release on disposable polyrepo and monorepo fixtures, test upgrade/rollback and publish measured limits. Reassess deferred work separately. |

## Test discipline

Exercise GitHub flows with mocks and synthetic repositories. Keep tests out of the real changelog and live GitHub projects. For each sprint record implemented behavior, remaining limitations and regression coverage. A sprint is complete only after its exit test passes.

## Implementation checkpoint

* 01–02 have Co API, SQLite and mocked GitHub regression tests. Deployment and reconciliation of older pending PRs remain operational work.
* 03–05 have project-qualified lookups, local scan/search and separate internal/public previews. Browser coverage is currently service and parser tests. The CLI dry run still resolves existing changelog duplicates.
* 06 has UUID creation in the free CLI and web app, legacy migration, duplicate detection and promotion continuity in `tests/test_ticket_identity.py`. Co still addresses its API by project and task name.
* 07–08 have per-note links, exemptions and collection manifests in `tests/test_note_links.py`, browser readiness tests and backend scan tests. Evidence is scoped to the selected fragment directory. No release publication status is inferred.
* 10 has a root registry outside the cache, scan exclusions and diagnostics in `tests/test_local_workspace.py`. Exclusions apply to a single scan.
* 11 has shared component ticket routing, explicit path overrides and checks for ambiguous sources and assembly outputs. `tests/test_workspace_sources.py` covers a mixed repository accessed from outside the checkout.
* 12 records the checkout path, branch or detached HEAD, and UTC scan time. The worktree test uses two working directories and a reciprocal Git worktree pointer. Accepted GitHub history and local draft differences are still unverified offline.
* 13 has incremental parsing, stale row removal, bounded concurrent reads, explicit full refresh, invalid-source diagnostics and a scale exercise. The scan still enumerates each source tree, so very large non-ticket subtrees can dominate a refresh.
* 09 has a post-upload PyPI hash check and downloadable per-version evidence. Tests cover missing files, a retry, a removed note and conflicting evidence. Live Actions confirmation awaits the next release. Long-term retention requires saving the artifact.
* 14 has a read-only, reusable local browser over the v4 cache. Tests cover registered roots, removal and server reuse. Run a scan and refresh to pick up changes.
* 15 supports named filters shared by the browser and CLI, persisted outside SQLite per cache directory. Repository scope identifies the project. Target release uses the existing Milestone field. Publication evidence remains separate. Tests cover rebuilds, missing targets, duplicate names and stale deletion.
* 16 adds opt-in local editing with a reviewed diff, scoped checkout targets, content and branch checks, and single-ticket index updates. Run a scan to populate v5. Existing saved views carry over.
* 17 adds a paginated priority board with UTC age, keyboard editing, lifecycle filters and explicit empty and error states. A local browser smoke test covered keyboard edits and mobile layout.
* 18 adds in-place archive, reopen and ticket lifecycle history. Tests in `tests/test_workspace_editor.py` cover promotion, release, archive, rebuild, reopen and re-close without a duplicate entry. Keep promotion markers and collection receipts.
* 19 has an opt-in Co SQLite authority pilot. See `katl_co/server/tests/test_authority.py` for restore, selective mocked GitHub exports, revision conflicts and proposal withdrawal. Admin controls are API-only. No live project was activated.
* 20 passed the offline workspace release gate with adjacent standalone and monorepo projects. See `tests/test_workspace_release_gate.py` for discovery, reviewed writes, UUID linking, collection, release, verification and cache replacement. The older cache fixture tests preservation and rollback reads. Co separately tests a populated schema 5 upgrade, rollback from backup and failed migration. Publication verification uses mocked package-index responses. Live deployment and GitHub Actions confirmation remain operational checks.
* The Angular board now shares priority, archive and history metadata with the local browser. Angular does not own the SQLite index or the local diff editor.
* Keep agent work and multi-user expansion deferred. Evaluate history growth, operator recovery and the cost of warm scans on real checkouts before expanding the pilot. The offline gate covers a single developer and synthetic workspaces.

### Sprint 20 measurements

On Windows on 2026-12-24 the v5 index took 82.243 s to parse 50,000 tickets
across 250 repositories. An unchanged scan reused all files in 6.532 s.
A one-ticket edit parsed one file and reused 49,999 in 5.666 s. Search
returned 250 hits in 0.204 s. The database occupied 58.2 MB. These are
single local observations during development. The larger v5 index and
slower warm pass warrant profiling. Neither run establishes a steady-state
latency or a supported upper bound.

### Earlier local scale exercise

Run `uv run python -X utf8 scripts/benchmark_workspace.py` from the checkout.
The script creates and removes a temporary fixture with 250 synthetic Git
directories and 200 short Markdown tickets per directory. It checks the
result count and parse count on every pass. It does not fetch remote data.

On Windows on 2026-12-24 the first scan parsed 50,000 files in 139.022 s.
The unchanged scan reused all 50,000 in 2.085 s. After one edit it parsed one
file and reused 49,999 in 2.211 s. Search returned 250 hits in 0.140 s from
a 44.4 MB database. These are in-process wall times under concurrent local
load, excluding fixture setup, CLI startup, terminal printing and cleanup.
Real repositories will have different directory counts and ticket sizes.
