import { Component, computed, inject, signal } from '@angular/core';
import { shipsToChangelog } from '../core/models';
import { RouterLink } from '@angular/router';
import { RepoService } from '../core/repo.service';
import {
  completedWork,
  buildUnreleasedGroups,
  renderUnreleasedMarkdown,
} from '../core/changelog-preview';
import { buildReadinessReport } from '../core/release-readiness';

@Component({
  selector: 'app-preview',
  imports: [RouterLink],
  template: `
    <h1>Release preview</h1>
    <details>
      <summary>Internal change review ({{ completed().length }} completed tickets)</summary>
      <p>
        All completed work in this view, including internal tasks. Check the release scope
        separately.
      </p>
      <ul>
        @for (t of completed(); track (t.project ?? '') + '/' + t.taskId) {
          <li>
            {{ t.project ? t.project + '/' : '' }}{{ t.taskId }} · {{ t.title }} ({{ t.category }})
          </li>
        }
      </ul>
    </details>
    @if (!repo.supportsFragments()) {
      <p>Connect a local folder or GitHub to preview public changelog fragments.</p>
    } @else {
      <p class="hint">
        Pending public fragments only. Collection checks for duplicates against the existing
        changelog.
      </p>
      <div class="grid">
        <section>
          <h2>Generated <code>CHANGELOG.md</code> · [Unreleased]</h2>
          <pre>{{ markdown() }}</pre>

          <div class="release">
            <h3>Cut a release</h3>
            @if (repo.canOpenPr()) {
              <p class="hint">
                Opens a pull request for pending changes. Run
                <code>kaclm fragments collect</code> in the merged checkout before release.
              </p>
              <button (click)="openReleasePr()" [disabled]="busy() || !repo.dirtyPaths().length">
                {{ busy() ? 'Opening PR…' : 'Open release PR' }}
              </button>
              @if (!repo.dirtyPaths().length && !result()) {
                <span class="muted">No pending changes to include.</span>
              }
              @if (result(); as r) {
                @if (r.url) {
                  <a class="link" [href]="r.url" target="_blank" rel="noopener"
                    >{{ r.message }} ↗</a
                  >
                } @else {
                  <span [class.err]="r.error" class="muted">{{ r.message }}</span>
                }
              }
            } @else {
              <p class="muted">
                The active backend (<strong>{{ repo.backendId() }}</strong
                >) writes files directly — there is no PR step. Switch to the GitHub backend in
                <a routerLink="/workspace">Workspace</a> to open release PRs.
              </p>
            }
          </div>
        </section>

        <section>
          <h2>Readiness report</h2>
          @if (report().ready) {
            <div class="ok">All visible shipping tickets and notes are accounted for.</div>
          } @else {
            <div class="warn">Not release-ready — see the gaps below.</div>
          }

          @for (problem of report().errors; track $index) {
            <p class="warn">{{ problem }}</p>
          }
          @for (item of report().evidence; track $index) {
            <p>{{ item }}</p>
          }
          @if (report().doneMissingFragment.length) {
            <h3>Done tickets without a changelog fragment</h3>
            <ul>
              @for (t of report().doneMissingFragment; track t.taskId) {
                <li>
                  <code>{{ t.taskId }}</code> — {{ t.title }}
                </li>
              }
            </ul>
          }

          @if (report().orphanFragments.length) {
            <h3>Changelog fragments with no matching ticket</h3>
            <ul>
              @for (f of report().orphanFragments; track f.path) {
                <li>
                  <code>{{ f.slug }}.{{ f.changeType }}</code> — {{ f.text }}
                </li>
              }
            </ul>
          }

          @if (report().stuckTickets.length) {
            <h3>In progress / blocked</h3>
            <ul class="muted-list">
              @for (t of report().stuckTickets; track t.taskId) {
                <li>
                  <code>{{ t.taskId }}</code> — {{ t.title }} ({{ t.status }})
                </li>
              }
            </ul>
          }

          <h3>Counts</h3>
          <ul class="counts">
            <li>Tickets: {{ repo.tasks().length }}</li>
            <li>Done shipping tickets: {{ doneShipping() }}</li>
            <li>Changelog fragments: {{ repo.changelogFragments().length }}</li>
          </ul>

          @if (repo.dirtyPaths().length) {
            <h3>Pending changes (PR payload)</h3>
            <ul class="dirty">
              @for (p of repo.dirtyPaths(); track p) {
                <li>
                  <code>{{ p }}</code>
                </li>
              }
            </ul>
          }
        </section>
      </div>
    }
  `,
  styles: [
    `
      .hint {
        color: #7b8794;
        font-size: 0.85rem;
      }
      .grid {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 1.5rem;
        align-items: start;
      }
      h2 {
        font-size: 0.9rem;
        color: #3e4c59;
      }
      h3 {
        font-size: 0.8rem;
        color: #3e4c59;
        margin-bottom: 0.3rem;
      }
      pre {
        background: #1f2933;
        color: #e4e7eb;
        padding: 1rem;
        border-radius: 8px;
        overflow: auto;
        font-size: 0.85rem;
        white-space: pre-wrap;
      }
      .release {
        margin-top: 1rem;
        background: #f5f7fa;
        border-radius: 8px;
        padding: 0.75rem 1rem;
      }
      button {
        background: #4da8da;
        color: #fff;
        border: 0;
        padding: 0.5rem 0.9rem;
        border-radius: 6px;
        cursor: pointer;
      }
      button:disabled {
        opacity: 0.4;
        cursor: not-allowed;
      }
      .link {
        color: #2779bd;
        font-size: 0.85rem;
        margin-left: 0.5rem;
      }
      .muted {
        color: #7b8794;
        font-size: 0.85rem;
        margin-left: 0.5rem;
      }
      .err {
        color: #cf1124;
      }
      .warn {
        background: #fffbea;
        border: 1px solid #f0b429;
        border-radius: 6px;
        padding: 0.75rem;
        font-size: 0.85rem;
      }
      .ok {
        background: #e3f9e5;
        border: 1px solid #57ae5b;
        border-radius: 6px;
        padding: 0.75rem;
        font-size: 0.85rem;
      }
      ul {
        font-size: 0.85rem;
        margin-top: 0.2rem;
      }
      .muted-list {
        color: #7b8794;
      }
      code {
        font-family: monospace;
      }
      @media (max-width: 800px) {
        .grid {
          grid-template-columns: 1fr;
        }
      }
    `,
  ],
})
export class PreviewComponent {
  repo = inject(RepoService);

  busy = signal(false);
  result = signal<{ message: string; url?: string; error?: boolean } | null>(null);

  private groups = computed(() => buildUnreleasedGroups(this.repo.changelogFragments()));
  markdown = computed(() => renderUnreleasedMarkdown(this.groups()));
  report = computed(() =>
    buildReadinessReport(this.repo.tasks(), this.repo.changelogFragments(), this.repo.noteLinks()),
  );
  completed = computed(() => completedWork(this.repo.tasks()));
  doneShipping = computed(
    () => this.completed().filter((t) => shipsToChangelog(t.category)).length,
  );

  async openReleasePr(): Promise<void> {
    this.busy.set(true);
    this.result.set(null);
    try {
      const r = await this.repo.commit();
      this.result.set({ message: r.message, url: r.url });
    } catch (e) {
      this.result.set({ message: `Failed: ${(e as Error).message}`, error: true });
    } finally {
      this.busy.set(false);
    }
  }
}
