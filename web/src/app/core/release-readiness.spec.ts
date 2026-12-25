import { describe, it, expect } from 'vitest';
import { readLinks } from './note-links';
import { buildReadinessReport } from './release-readiness';
import { ChangelogFragment, TaskFragment } from './models';

function task(p: Partial<TaskFragment>): TaskFragment {
  return {
    taskId: 't',
    path: 'tickets/t.md',
    title: 'T',
    category: 'added',
    status: 'proposed',
    labels: [],
    assignees: [],
    custom: {},
    body: '',
    lint: [],
    ...p,
  };
}

function frag(p: Partial<ChangelogFragment>): ChangelogFragment {
  return {
    path: 'changelog.d/x.added.md',
    slug: 'x',
    changeType: 'added',
    text: 't',
    lint: [],
    ...p,
  };
}

describe('buildReadinessReport', () => {
  it('covers multiple tickets after archive, with exemptions and standalone notes', () => {
    const tickets = ['a', 'b'].map((taskId) =>
      task({ taskId, status: 'done', custom: { 'KATL-ID': crypto.randomUUID() } }),
    );
    const record = {
      fragment: 'login.fixed.md',
      tickets: tickets.map((t) => t.custom['KATL-ID']),
      state: 'pending',
      standalone: '',
    };
    const path = 'changelog.d/login.fixed.katl.json';
    const pending = readLinks([{ path, content: JSON.stringify(record) }]);
    expect(buildReadinessReport(tickets, [], pending).ready).toBe(false);
    const note = frag({ path: 'changelog.d/login.fixed.md', slug: 'login' });
    expect(buildReadinessReport(tickets, [note], pending).ready).toBe(true);
    const collected = readLinks([
      { path, content: JSON.stringify({ ...record, state: 'collected', sha256: 'a'.repeat(64) }) },
    ]);
    const exempt = task({ status: 'done', custom: { 'No-Release-Note': 'Internal rollout' } });
    expect(buildReadinessReport([...tickets, exempt], [], collected).ready).toBe(true);
    const standalone = readLinks([
      { path, content: JSON.stringify({ ...record, tickets: [], standalone: 'Hotfix' }) },
    ]);
    expect(buildReadinessReport([], [note], standalone).ready).toBe(true);
    expect(buildReadinessReport([], [], readLinks([{ path, content: '{' }])).ready).toBe(false);
  });

  it('flags done shipping tickets with no matching fragment', () => {
    const r = buildReadinessReport([task({ taskId: 'a', status: 'done', category: 'added' })], []);
    expect(r.doneMissingFragment.map((t) => t.taskId)).toEqual(['a']);
    expect(r.ready).toBe(false);
  });

  it('does not flag a done ticket that has a matching fragment', () => {
    const r = buildReadinessReport(
      [task({ taskId: 'a', status: 'done', category: 'added' })],
      [frag({ slug: 'a' })],
    );
    expect(r.doneMissingFragment).toEqual([]);
    expect(r.ready).toBe(true);
  });

  it('ignores non-shipping done tickets', () => {
    const r = buildReadinessReport(
      [task({ taskId: 'a', status: 'done', category: 'internal' })],
      [],
    );
    expect(r.doneMissingFragment).toEqual([]);
  });

  it('flags orphan fragments with no matching ticket', () => {
    const r = buildReadinessReport([task({ taskId: 'a' })], [frag({ slug: 'ghost' })]);
    expect(r.orphanFragments.map((f) => f.slug)).toEqual(['ghost']);
    expect(r.ready).toBe(false);
  });

  it('lists stuck (in-progress/blocked) tickets but they do not block readiness', () => {
    const r = buildReadinessReport(
      [task({ taskId: 'a', status: 'in-progress' }), task({ taskId: 'b', status: 'blocked' })],
      [],
    );
    expect(r.stuckTickets.map((t) => t.taskId)).toEqual(['a', 'b']);
    expect(r.ready).toBe(true);
  });
});
