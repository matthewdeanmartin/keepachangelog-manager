import { describe, it, expect } from 'vitest';
import {
  KatlMergedBackend,
  KatlServerBackend,
  KatlServerConfig,
  KatlServerError,
  ticketIdFromPath,
} from './katl-server-backend';
import { FetchLike } from './github-client';
import { FileChange } from './repo-backend';

type Json = Record<string, unknown>;

interface RecordedCall {
  method: string;
  url: string;
  headers: Record<string, string>;
  body: Json | undefined;
}

/** A scripted fake fetch that records requests and replies by route. */
function fakeFetch(
  routes: Record<string, (body: Json | undefined) => { status?: number; payload?: Json }>,
): { fetchImpl: FetchLike; calls: RecordedCall[] } {
  const calls: RecordedCall[] = [];
  const fetchImpl: FetchLike = async (url, init) => {
    const body = init.body ? JSON.parse(init.body) : undefined;
    calls.push({ method: init.method, url, headers: init.headers, body });
    const key = Object.keys(routes).find((k) => {
      const [m, ...rest] = k.split(' ');
      return m === init.method && url.includes(rest.join(' '));
    });
    const { status = 200, payload = {} } = key ? routes[key](body) : {};
    return {
      ok: status >= 200 && status < 300,
      status,
      json: async () => payload,
      text: async () => JSON.stringify(payload),
    };
  };
  return { fetchImpl, calls };
}

function makeBackend(fetchImpl: FetchLike, overrides: Partial<KatlServerConfig> = {}) {
  return new KatlServerBackend({
    baseUrl: 'https://katl.example.com/',
    token: 'sekret',
    project: 'proj',
    fetchImpl,
    ...overrides,
  });
}

describe('ticketIdFromPath', () => {
  it('extracts the task id from tickets/*.md', () => {
    expect(ticketIdFromPath('tickets/0001-a.md')).toBe('0001-a');
  });
  it('returns null for non-ticket paths', () => {
    expect(ticketIdFromPath('changelog.d/x.added.md')).toBeNull();
    expect(ticketIdFromPath('tickets/0001-a.txt')).toBeNull();
  });
});

describe('KatlServerBackend.scan', () => {
  it('maps the export payload to RawFile[] and sends the auth header', async () => {
    const { fetchImpl, calls } = fakeFetch({
      'GET /projects/proj/export': () => ({
        payload: {
          files: [
            { path: 'tickets/0001-a.md', content: 'hello' },
            { path: 'tickets/0002-b.md', content: 'world' },
          ],
        },
      }),
    });
    const files = await makeBackend(fetchImpl).scan();
    expect(files).toEqual([
      { path: 'tickets/0001-a.md', content: 'hello' },
      { path: 'tickets/0002-b.md', content: 'world' },
    ]);
    expect(calls[0].url).toBe('https://katl.example.com/projects/proj/export');
    expect(calls[0].headers['X-Katl-Token']).toBe('sekret');
  });
});

describe('KatlServerBackend.save', () => {
  it('sends snapshot revisions for updates and deletes and advances them after save', async () => {
    const path = 'tickets/0001-a.md';
    const { fetchImpl, calls } = fakeFetch({
      'GET /projects/proj/export': () => ({
        payload: { files: [{ path, content: 'a', revision: 'v1' }] },
      }),
      'POST /projects/proj/save': () => ({ payload: { revisions: { [path]: 'v2' } } }),
    });
    const backend = makeBackend(fetchImpl);
    await backend.scan();
    await backend.save([{ path, op: 'upsert', content: 'b' }]);
    await backend.save([{ path, op: 'delete' }]);
    expect(calls[1].body).toEqual({ files: [{ path, content: 'b', expected_revision: 'v1' }] });
    expect(calls[2].body).toEqual({ files: [{ path, content: null, expected_revision: 'v2' }] });
  });

  it('rejects mixed batches before sending anything', async () => {
    const { fetchImpl, calls } = fakeFetch({});
    const changes: FileChange[] = [
      { path: 'tickets/x.md', op: 'upsert', content: 'x' },
      { path: 'changelog.d/x.fixed.md', op: 'upsert', content: 'y' },
    ];
    await expect(makeBackend(fetchImpl).save(changes)).rejects.toThrow(/only stores ticket/);
    expect(calls).toHaveLength(0);
  });

  it('no-ops on an empty change set', async () => {
    const { fetchImpl, calls } = fakeFetch({});
    const result = await makeBackend(fetchImpl).save([]);
    expect(result.message).toContain('Nothing');
    expect(calls.length).toBe(0);
  });

  it('surfaces the server error detail on non-2xx', async () => {
    const { fetchImpl } = fakeFetch({
      'GET /projects/proj/export': () => ({
        status: 403,
        payload: { detail: 'bad token' },
      }),
    });
    const backend = makeBackend(fetchImpl);
    await expect(backend.scan()).rejects.toThrowError('bad token');
    await expect(backend.scan()).rejects.toBeInstanceOf(KatlServerError);
  });
});

describe('listProjects', () => {
  it('GETs /projects with the connection token', async () => {
    const { fetchImpl, calls } = fakeFetch({
      'GET /projects': () => ({
        payload: [
          { key: 'alpha', name: 'Alpha' },
          { key: 'beta', name: 'Beta' },
        ] as unknown as Json,
      }),
    });
    const projects = await makeBackend(fetchImpl).listProjects();
    expect(projects.map((p) => p.key)).toEqual(['alpha', 'beta']);
    expect(calls[0].url).toBe('https://katl.example.com/projects');
    expect(calls[0].headers['X-Katl-Token']).toBe('sekret');
  });
});

describe('multi-repo (sprint 8)', () => {
  it("scan carries each file's repo so cards can badge", async () => {
    const { fetchImpl } = fakeFetch({
      'GET /projects/proj/export': () => ({
        payload: {
          files: [
            { path: 'tickets/0001-a.md', content: '# a', repo: 'acme/widgets' },
            { path: 'tickets/0002-b.md', content: '# b', repo: null },
          ],
        } as unknown as Json,
      }),
    });
    const files = await makeBackend(fetchImpl).scan();
    expect(files.map((f) => f.repo)).toEqual(['acme/widgets', null]);
  });

  it('listRepoLinks GETs the project repo-links', async () => {
    const { fetchImpl, calls } = fakeFetch({
      'GET /projects/proj/repo-links': () => ({
        payload: [
          {
            full_name: 'acme/widgets',
            branch: 'main',
            tickets_dir: 'tickets',
            push_policy: 'direct-commit',
          },
        ] as unknown as Json,
      }),
    });
    const links = await makeBackend(fetchImpl).listRepoLinks();
    expect(links[0].full_name).toBe('acme/widgets');
    expect(calls[0].url).toBe('https://katl.example.com/projects/proj/repo-links');
  });
});

describe('KatlMergedBackend', () => {
  function makeMerged(fetchImpl: FetchLike) {
    return new KatlMergedBackend({
      baseUrl: 'https://katl.example.com/',
      token: 'sekret',
      fetchImpl,
    });
  }

  it('scans every project and stamps each file with its project key', async () => {
    const { fetchImpl, calls } = fakeFetch({
      'GET /projects/alpha/export': () => ({
        payload: { files: [{ path: 'tickets/0001-a.md', content: 'a', repo: 'acme/widgets' }] },
      }),
      'GET /projects/beta/export': () => ({
        payload: { files: [{ path: 'tickets/0001-b.md', content: 'b' }] },
      }),
      'GET /projects': () => ({
        payload: [
          { key: 'alpha', name: 'Alpha' },
          { key: 'beta', name: 'Beta' },
        ] as unknown as Json,
      }),
    });
    const files = await makeMerged(fetchImpl).scan();
    expect(files).toEqual([
      { path: 'tickets/0001-a.md', content: 'a', repo: 'acme/widgets', project: 'alpha' },
      { path: 'tickets/0001-b.md', content: 'b', repo: undefined, project: 'beta' },
    ]);
    expect(calls.every((c) => c.headers['X-Katl-Token'] === 'sekret')).toBe(true);
  });

  it('is read-only: capability set, save() throws', async () => {
    const { fetchImpl } = fakeFetch({});
    const backend = makeMerged(fetchImpl);
    expect(backend.capabilities.readOnly).toBe(true);
    await expect(backend.save()).rejects.toThrow(/read-only/);
  });

  it('describes itself as all projects on the server host', () => {
    const { fetchImpl } = fakeFetch({});
    expect(makeMerged(fetchImpl).describe()).toEqual({
      label: 'All projects',
      detail: 'KATL server at katl.example.com',
    });
  });

  it('withProject returns an editable single-project connection', () => {
    const { fetchImpl } = fakeFetch({});
    const single = makeMerged(fetchImpl).withProject('alpha');
    expect(single).toBeInstanceOf(KatlServerBackend);
    expect(single.serverConfig.project).toBe('alpha');
    expect(single.capabilities.readOnly).toBeUndefined();
  });
});
