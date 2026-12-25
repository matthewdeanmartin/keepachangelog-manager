import { describe, expect, it } from 'vitest';
import { age, inScope, lifecycle, priorityOf } from './ticket-lifecycle';
import { parseTaskFragment, renderTaskFragment } from './fragment-parser';

describe('shared Markdown lifecycle', () => {
  it('preserves identity, release links and history across archive and reopen', () => {
    const first = parseTaskFragment(
      '# one — Login\n- **Category:** fixed\n- **Status:** done\n- **KATL-ID:** 85027ab8-19ba-4635-a0af-9db666cf44e5\n- **Priority:** High\n- **KATL-History:** previous\n- **Created:** 2026-01-01\n---\nKeep this.',
      'tickets/one.md',
    );
    const archived = lifecycle(first, {
      ...first,
      custom: { ...first.custom, 'KATL-Archived': 'yes' },
    });
    expect(inScope(archived, 'current')).toBe(false);
    expect(inScope(archived, 'closed')).toBe(true);
    expect(inScope(archived, 'archived')).toBe(true);
    const saved = parseTaskFragment(renderTaskFragment(archived), first.path);
    const reopened = lifecycle(saved, { ...saved, status: 'accepted' });
    expect(reopened.custom['KATL-ID']).toBe(first.custom['KATL-ID']);
    expect(reopened.custom['KATL-History']).toMatch(
      /previous.*archived done.* reopen done → accepted/,
    );
    expect(inScope(reopened, 'open')).toBe(true);
    expect(reopened.body).toContain('Keep this.', 'tickets/one.md');
    expect(age(reopened, Date.parse('2026-01-11'))).toBe('10d old');
    expect(priorityOf(reopened)).toBe('high');
  });
  it('records creation once and gives old files no invented age', () => {
    const legacy = parseTaskFragment('# old — Legacy', 'tickets/old.md');
    expect(age(legacy)).toBe('Age unknown');
    const created = lifecycle(undefined, legacy, '2026-01-02T00:00:00Z');
    expect(created.custom['Created']).toBe('2026-01-02');
    expect(lifecycle(created, { ...created, title: 'Edited' }).custom).toEqual(created.custom);
  });
});
