import { Component, computed, inject } from '@angular/core';
import { LimitsView } from './agents';
import { RepoAgent, RepoSummary, Store } from './store';
import { AgoPipe, plural, splitOwner } from './util';

/** Something a human should look at, from any repo: a task on hold or a stale claim. */
interface Wait { repo: RepoSummary; id: string; title: string; why: string; kind: 'hold' | 'stale' }

const STATES: [string, string][] = [
  ['in_progress', 'in progress'],
  ['todo', 'to do'],
  ['hold', 'on hold'],
  ['stale', 'stale'],
];

/** The combined dashboard (`server.py --repo A --repo B ...`): every repo's progress, what waits for a
 * human anywhere, and all agents of all repos. Read-only: each repo links to its own full board for actions. */
@Component({
  selector: 'tf-overview',
  imports: [AgoPipe, LimitsView],
  template: `
    <header class="hero">
      <div class="hero-in">
        <div class="hero-top">
          <p class="cmd"><span class="prompt">$</span> python dashboard/server.py {{ repoArgs() }}</p>
          <div class="hero-tools">
            <button class="ghost-light" (click)="store.refresh()" title="Each repo fetches on its own. Click to fetch all now.">
              updated {{ ov()?.now | ago: store.now() }}
            </button>
            <ng-content />
          </div>
        </div>
        <h1>{{ headline() }}</h1>
        @if (ov(); as o) {
          <p class="hero-stats">
            <span><b>{{ totals().done }}</b>/{{ totals().total }} required done in {{ plural(o.repos.length, 'repo') }}</span>
            <span title="Agents that run and are not offline: working, waiting for work, or paused by a usage limit"><b>{{ totals().live }}</b> {{ totals().live === 1 ? 'agent' : 'agents' }} running</span>
            @if (waits().length) { <span class="warn"><b>{{ waits().length }}</b> waiting for you</span> }
            @if (totals().broken) { <span class="warn"><b>{{ totals().broken }}</b> not readable</span> }
          </p>
        }
      </div>
    </header>

    <main class="ov">
      @if (store.offline(); as o) {
        <div class="banner bad"><b>No connection.</b> {{ o }}</div>
      }
      @if (!ov()) {
        <p class="loading">Reading the repos…</p>
      } @else {
        <section class="block">
          <h2>Waiting for you</h2>
          <p class="lede">Tasks on hold and claims whose lease ran out, in every repo. Open the repo's board to act on them.</p>
          @if (waits().length) {
            <ul class="ov-waits panel">
              @for (w of waits(); track w.repo.port + ':' + w.id) {
                <li [attr.data-k]="w.kind">
                  <span class="pill" [attr.data-s]="w.kind === 'hold' ? 'paused' : 'offline'">{{ w.kind === 'hold' ? 'on hold' : 'stale' }}</span>
                  <a class="ov-repo" [href]="url(w.repo)" target="_blank" rel="noopener">{{ w.repo.name }}</a>
                  <span><span class="mono">{{ w.id }}</span> {{ w.title }}</span>
                  <span class="ov-why">{{ w.why }}</span>
                </li>
              }
            </ul>
          } @else {
            <div class="panel empty-state"><p>Nothing waits for you: no task is on hold and no claim is stale.</p></div>
          }
        </section>

        <section class="block">
          <h2>Repos</h2>
          <div class="ov-repos">
            @for (r of ov()!.repos; track r.port) {
              <article class="panel ov-card" [class.broken]="!r.ok && !r.starting">
                <div class="row-between">
                  <h3><a [href]="url(r)" target="_blank" rel="noopener" [title]="'Open the full board of ' + r.root">{{ r.name }}</a></h3>
                  @if (r.ok) { <span class="ov-frac"><b>{{ r.done }}</b>/{{ r.total }}</span> }
                </div>
                <p class="muted small mono" [title]="r.root">{{ r.root }}@if (r.ref) { · {{ r.ref }} &#64; {{ r.head }} }</p>
                @if (r.starting) { <p class="muted small">Starting: reading its board…</p> }
                @if (r.error) { <p class="banner bad small">{{ r.error }}</p> }
                @if (r.fetch_error) { <p class="banner warn small">{{ r.fetch_error }} Showing the last board it read.</p> }
                @if (r.frozen) { <p class="banner warn small"><b>Frozen:</b> {{ r.frozen }}</p> }
                @if (r.ok) {
                  <div class="progress ov-progress" role="img" [attr.aria-label]="r.done + ' of ' + r.total + ' done'">
                    <i class="p-done" [style.width.%]="pct(r, r.done)"></i>
                    <i class="p-work" [style.width.%]="pct(r, r.counts['in_progress'] || 0)"></i>
                    <i class="p-bad" [style.width.%]="pct(r, (r.counts['stale'] || 0) + (r.counts['hold'] || 0))"></i>
                  </div>
                  <p class="ov-counts">
                    @for (s of states; track s[0]) {
                      @if (r.counts[s[0]]) { <span [class.warn]="s[0] === 'hold' || s[0] === 'stale'"><b>{{ r.counts[s[0]] }}</b> {{ s[1] }}</span> }
                    }
                    <span><b>{{ r.ready }}</b> ready</span>
                    @if (r.chores) { <span class="muted">chores {{ r.chores_done }}/{{ r.chores }}</span> }
                    @if (r.inbox) { <span class="muted">inbox {{ r.inbox }}</span> }
                    @if (r.problems) { <span class="warn">{{ plural(r.problems, 'board problem') }}</span> }
                  </p>
                  <p class="small">
                    <b>{{ r.agents_live }}</b> {{ r.agents_live === 1 ? 'agent' : 'agents' }} running
                    @if (r.holds.length) { · <span class="warn">{{ r.holds.length }} on hold</span> }
                    @if (r.stale.length) { · <span class="warn">{{ r.stale.length }} stale</span> }
                  </p>
                }
                @if (r.ok || !r.error) {
                  <p class="small"><a [href]="url(r)" target="_blank" rel="noopener">Open the board</a>&nbsp;<span class="muted">(port {{ r.port }}: start agents, verify, edit tasks)</span></p>
                }
              </article>
            }
          </div>
        </section>

        <section class="block">
          <h2>Agents in all repos</h2>
          <p class="lede">Agents on this machine show whether they still run; agents elsewhere show what their status branch last reported.</p>
          @if (ov()!.agents.length) {
            <div class="ov-table-wrap panel">
              <table class="ov-table">
                <thead><tr><th>Repo</th><th>Agent</th><th>State</th><th>Task</th><th>Last activity</th><th>Usage windows</th></tr></thead>
                <tbody>
                  @for (a of ov()!.agents; track a.port + ':' + a.owner) {
                    <tr [class.dead]="!a.alive">
                      <td><a [href]="url(a)" target="_blank" rel="noopener">{{ a.repo }}</a></td>
                      <td><b>{{ name(a) }}</b>@if (host(a)) { <span class="muted"> &#64; {{ host(a) }}</span> }
                        <br /><span class="muted small">{{ a.here ? 'this machine' : 'status branch' }}</span></td>
                      <td><span class="pill" [attr.data-s]="a.state">{{ label(a) }}</span></td>
                      <td>@if (a.task) { <span class="mono">{{ a.task }}</span>&nbsp;<span class="small">{{ a.title }}</span> } @else { <span class="muted">–</span> }</td>
                      <td>
                        @if (a.at) { <span class="small">{{ a.at | ago: store.now() }}</span> }
                        @if (a.doing) { <p class="doing mono">{{ a.doing }}</p> }
                      </td>
                      <td><tf-limits [limits]="a.limits" /></td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          } @else {
            <div class="panel empty-state"><p>No agents in any repo yet. Start them from a repo's own board.</p></div>
          }
        </section>
      }
    </main>
  `,
})
export class OverviewView {
  store = inject(Store);
  plural = plural;
  states = STATES;
  readonly ov = this.store.overview;

  readonly repoArgs = computed(() => (this.ov()?.repos ?? []).map((r) => '--repo ' + r.root).join(' '));

  readonly totals = computed(() => {
    const rs = this.ov()?.repos ?? [];
    return {
      done: rs.reduce((n, r) => n + r.done, 0),
      total: rs.reduce((n, r) => n + r.total, 0),
      live: rs.reduce((n, r) => n + r.agents_live, 0),
      broken: rs.filter((r) => !r.ok && !r.starting).length,
    };
  });

  readonly waits = computed<Wait[]>(() =>
    (this.ov()?.repos ?? []).flatMap((r) => [
      ...r.holds.map((h) => ({ repo: r, id: h.id, title: h.title, why: h.reason, kind: 'hold' as const })),
      ...r.stale.map((s) => ({ repo: r, id: s.id, title: s.title, why: `${s.owner}'s lease ran out`, kind: 'stale' as const })),
    ]),
  );

  readonly headline = computed(() => {
    const o = this.ov();
    if (!o) return 'Reading the repos…';
    const t = this.totals();
    const w = this.waits().length;
    let s = `${plural(o.repos.length, 'repo')}, ${t.live ? plural(t.live, 'agent') + ' running' : 'no agent running'}.`;
    if (w) s += ` ${w} ${w === 1 ? 'needs' : 'need'} you.`;
    return s;
  });

  url(r: { port: number }) {
    return `${location.protocol}//${location.hostname}:${r.port}/`;
  }

  pct(r: RepoSummary, n: number) {
    return r.total ? (100 * n) / r.total : 0;
  }

  name(a: RepoAgent) {
    return splitOwner(a.owner).name;
  }

  host(a: RepoAgent) {
    return splitOwner(a.owner).host;
  }

  label(a: RepoAgent) {
    if (a.here && !a.alive) return 'not running';
    return a.state === 'nostatus' ? 'no live status' : a.state === 'limited' ? 'usage limit' : a.state;
  }
}
