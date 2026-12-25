// Release-readiness report: cross-checks tickets against changelog fragments so
// a release manager sees gaps before opening the PR. Pure + tested; the Preview
// screen renders it. See spec/web_remaining_phases.md §7 (W4).

import { ChangelogFragment, TaskFragment, shipsToChangelog } from './models';

import { readLinks } from './note-links';

export interface ReadinessReport {
  errors: string[];
  evidence: string[];
  /** done + shipping tickets with no changelog fragment whose slug == taskId. */
  doneMissingFragment: TaskFragment[];
  /** changelog fragments whose slug matches no ticket id. */
  orphanFragments: ChangelogFragment[];
  /** tickets that have been in-progress/blocked (i.e. started but not done). */
  stuckTickets: TaskFragment[];
  /** true when nothing blocks a clean release. */
  ready: boolean;
}

const STUCK_STATUSES = new Set(['in-progress', 'blocked']);

export function buildReadinessReport(
  tasks: TaskFragment[],
  fragments: ChangelogFragment[],
  records = readLinks([]),
): ReadinessReport {
  const errors = [...records.errors];
  const evidence: string[] = [];
  const covered = new Set<TaskFragment>();
  const refs = new Map<string, TaskFragment>();
  for (const task of tasks) {
    for (const ref of [task.taskId, task.custom['KATL-ID'], task.custom['KATL-Alias']]) {
      if (!ref) continue;
      if (refs.has(ref) && refs.get(ref) !== task)
        errors.push('Duplicate ticket reference: ' + ref);
      refs.set(ref, task);
    }
    const reason = task.custom['No-Release-Note']?.trim();
    if (reason) {
      covered.add(task);
      evidence.push(task.taskId + ' exempt: ' + reason);
    }
  }
  const pending = new Set(fragments.map((f) => f.path));
  for (const [path, link] of records.links) {
    if (link.state === 'pending' && !pending.has(path)) {
      errors.push('Missing pending note: ' + path);
      continue;
    }
    if (link.standalone) evidence.push(link.fragment + ' standalone: ' + link.standalone);
    for (const id of link.tickets) {
      const ticket = refs.get(id);
      if (ticket) {
        covered.add(ticket);
        evidence.push(ticket.taskId + ' / ' + link.fragment + ' (' + link.state + ')');
      } else if (link.state === 'pending') {
        errors.push('Unresolved ticket for ' + link.fragment + ': ' + id);
      }
    }
  }
  const orphanFragments = fragments.filter((f) => {
    if (records.links.has(f.path)) return false;
    const ticket = refs.get(f.slug);
    if (ticket) covered.add(ticket);
    return !ticket;
  });
  const doneMissingFragment = tasks.filter(
    (t) => t.status === 'done' && shipsToChangelog(t.category) && !covered.has(t),
  );
  const stuckTickets = tasks.filter((t) => STUCK_STATUSES.has(t.status));

  return {
    doneMissingFragment,
    orphanFragments,
    stuckTickets,
    errors,
    evidence,
    ready: !errors.length && doneMissingFragment.length === 0 && orphanFragments.length === 0,
  };
}
