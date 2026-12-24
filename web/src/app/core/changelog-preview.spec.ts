import { describe, it, expect } from 'vitest';
import {
  completedWork,
  buildUnreleasedGroups,
  renderUnreleasedMarkdown,
} from './changelog-preview';
import { ChangelogFragment, TaskFragment } from './models';

function task(partial: Partial<TaskFragment>): TaskFragment {
  return {
    taskId: 't',
    path: 'tickets/t.md',
    title: 'A task',
    category: 'added',
    status: 'done',
    labels: [],
    assignees: [],
    custom: {},
    body: '',
    lint: [],
    ...partial,
  };
}

function frag(partial: Partial<ChangelogFragment>): ChangelogFragment {
  return {
    path: 'changelog.d/x.added.md',
    slug: 'x',
    changeType: 'added',
    text: 't',
    lint: [],
    ...partial,
  };
}

describe('buildUnreleasedGroups', () => {
  it('separates the internal register from public notes', () => {
    const internal = task({ category: 'internal', title: 'Private maintenance' });
    const shipping = task({ title: 'Implementation details' });
    expect(completedWork([internal, shipping, task({ status: 'blocked' })])).toEqual([
      internal,
      shipping,
    ]);
    const groups = buildUnreleasedGroups([frag({ slug: 't', text: 'Public description' })]);
    expect(groups[0].entries).toEqual([{ text: 'Public description' }]);
    expect(buildUnreleasedGroups([])).toEqual([]);
  });

  it('treats unknown categories as non-shipping', () => {
    const groups = buildUnreleasedGroups([frag({ changeType: 'wibble' })]);
    expect(groups).toEqual([]);
  });
});

describe('renderUnreleasedMarkdown', () => {
  it('renders KAC headings', () => {
    const md = renderUnreleasedMarkdown(buildUnreleasedGroups([frag({ text: 'Added thing' })]));
    expect(md).toContain('## [Unreleased]');
    expect(md).toContain('### Added');
    expect(md).toContain('- Added thing');
  });

  it('shows a placeholder when empty', () => {
    expect(renderUnreleasedMarkdown([])).toContain('No shipping changes');
  });
});
