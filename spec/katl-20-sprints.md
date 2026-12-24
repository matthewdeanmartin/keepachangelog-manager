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
