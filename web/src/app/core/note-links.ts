import { RawFile } from './fixtures';
import { TaskFragment } from './models';

export interface NoteLink {
  fragment: string;
  tickets: string[];
  standalone: string;
  state: 'pending' | 'collected';
  sha256?: string;
}

const UUID = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/;

export function linkPath(path: string): string {
  return path.replace(/\.md$/, '.katl.json');
}

export function ticketLink(path: string, task: TaskFragment): string {
  const identity = task.custom['KATL-ID'];
  if (!UUID.test(identity)) throw new Error('Invalid KATL-ID. Correct the ticket before linking.');
  const link: NoteLink = {
    fragment: path.split('/').pop()!,
    tickets: [identity],
    standalone: '',
    state: 'pending',
  };
  return JSON.stringify(link, null, 2) + '\n';
}

export function readLinks(files: RawFile[]) {
  const links = new Map<string, NoteLink>();
  const errors: string[] = [];
  for (const file of files) {
    if (!/^changelog\.d\/[^/]+\.katl\.json$/.test(file.path)) continue;
    const path = file.path.replace(/\.katl\.json$/, '.md');
    try {
      const link: NoteLink = JSON.parse(file.content);
      if (
        link.fragment !== path.slice('changelog.d/'.length) ||
        !Array.isArray(link.tickets) ||
        !link.tickets.every((id) => typeof id === 'string' && UUID.test(id)) ||
        typeof link.standalone !== 'string' ||
        Boolean(link.tickets.length) === Boolean(link.standalone.trim()) ||
        !(
          link.state === 'pending' ||
          (link.state === 'collected' && /^[a-f0-9]{64}$/.test(link.sha256 ?? ''))
        )
      ) {
        throw new Error();
      }
      links.set(path, link);
    } catch {
      errors.push('Invalid ticket link in ' + file.path);
    }
  }
  return { links, errors };
}
