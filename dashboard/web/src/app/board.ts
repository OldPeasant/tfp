import { Component, computed, inject, input, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { KINDS, LiveAgent, Store, Task, isChore, isInbox, kindOf, openAssumptions } from './store';
import { Ui } from './ui';
import { AgoPipe, dur, plural } from './util';

@Component({
  selector: 'tf-card',
  imports: [AgoPipe],
  template: `
    @let t = task();
    <button class="card" [attr.data-state]="t.state" [attr.data-h]="t.health" [class.next]="next()" [class.mine]="t.owner === store.me() && t.status === 'in_progress'" (click)="ui.open(t.id)">
      <span class="card-top">
        <span class="mono id">{{ t.id }}</span>
        @if (kind() !== 'feature' && kind() !== 'chore') { <span class="tag kind" [attr.data-kind]="kind()" title="Kind of work item">{{ kind() }}</span> }
        @if (next()) { <span class="tag next">next up</span> }
        @if (t.owner === store.me() && t.status === 'in_progress') { <span class="tag mine">yours</span> }
        @if (t.stale) { <span class="tag bad">stale</span> }
      </span>
      <span class="card-title">{{ t.title }}</span>
      @switch (t.state) {
        @case ('in_progress') {
          <span class="card-who">{{ t.owner }}</span>
          @if (live()?.doing; as d) { <span class="doing mono">{{ d }}</span> }
        }
        @case ('stale') { <span class="card-who">{{ t.owner }} went quiet {{ t.seen_at | ago: store.now() }}</span> }
        @case ('hold') { <span class="card-why">{{ t.hold || 'depends on dropped ' + t.orphaned.join(', ') }}</span> }
        @case ('todo') {
          @if (!t.ready) { <span class="card-why">waits for {{ waitsFor() }}</span> }
        }
      }
      <span class="card-meta">
        @if (t.dependents) { <span title="Open tasks that wait on this one">unblocks {{ t.dependents }}</span> }
        @if (t.prio !== 2) { <span>prio {{ t.prio }}</span> }
        @if (t.difficulty) { <span title="Difficulty: 1 Haiku, 2 Sonnet, 3 Opus, 4 Fable">difficulty {{ t.difficulty }}</span> }
        @if (time()) { <span>{{ time() }}</span> }
        @if (t.attempts > 1) { <span>attempt {{ t.attempts }}</span> }
        @if (open(t); as n) { <span title="Assumptions waiting for a human to confirm or reject">{{ n }} assumed</span> }
      </span>
    </button>
  `,
})
export class TaskCard {
  readonly open = (t: Task) => openAssumptions(t).length;
  store = inject(Store);
  ui = inject(Ui);
  task = input.required<Task>();
  next = input(false);
  live = input<LiveAgent | undefined>();
  /** Features (the default) and chores (their own section) carry no kind tag. */
  kind = computed(() => kindOf(this.task()));
  waitsFor = computed(() => {
    const by = this.store.byId();
    return this.task().deps.filter((d) => by.get(d)?.status !== 'done').join(', ');
  });
  time = computed(() => {
    const t = this.task();
    if (t.status === 'done' && t.claimed_at && t.done_at) return dur(t.done_at - t.claimed_at);
    if (t.status === 'in_progress' && t.claimed_at) return dur(this.store.now() - t.claimed_at);
    return '';
  });
}

interface Column { key: string; title: string; help: string; empty: string; tasks: Task[] }

@Component({
  selector: 'tf-board',
  imports: [TaskCard, FormsModule],
  template: `
    <div class="toolbar">
      <input class="search" type="search" placeholder="Filter by id, title or owner" [ngModel]="q()" (ngModelChange)="q.set($event)" aria-label="Filter tasks" />
      <select class="kind-filter" [ngModel]="kind()" (ngModelChange)="kind.set($event)" aria-label="Filter by kind">
        <option value="">All kinds</option>
        @for (k of kinds; track k) { <option [value]="k">{{ k }} ({{ kindCounts().get(k) ?? 0 }})</option> }
      </select>
      <label class="toggle"><input type="checkbox" [ngModel]="onlyMine()" (ngModelChange)="onlyMine.set($event)" /> Only mine</label>
      <span class="grow"></span>
      <button class="btn" (click)="ui.act('new')">New task</button>
    </div>
    <div class="columns">
      @for (c of columns(); track c.key) {
        <section class="col" [attr.data-col]="c.key">
          <header>
            <h3>{{ c.title }} <span class="count">{{ c.tasks.length }}</span></h3>
            <p>{{ c.help }}</p>
          </header>
          <div class="col-body">
            @for (t of c.tasks; track t.id) {
              <tf-card [task]="t" [next]="c.key === 'ready' && $first && !store.board()?.frozen" [live]="live().get(t.id)" />
            } @empty {
              <p class="empty">{{ c.empty }}</p>
            }
          </div>
        </section>
      }
    </div>
    @if (inbox().length) {
      <section class="inbox" aria-label="Inbox">
        <header>
          <h3>Inbox <span class="count">{{ inbox().length }}</span></h3>
          <p>Proposed from outside the plan (scanners, ops, people). Not claimable until a human accepts, merges or closes them: <code>python tasks.py inbox</code>.</p>
        </header>
        <div class="inbox-list">
          @for (t of inbox(); track t.id) {
            <button class="inbox-item" (click)="ui.open(t.id)">
              <span class="card-top">
                <span class="mono id">{{ t.id }}</span>
                @if (kindOfItem(t) !== 'feature') { <span class="tag kind" [attr.data-kind]="kindOfItem(t)">{{ kindOfItem(t) }}</span> }
                @if (t.occurrences > 1) { <span class="tag" title="Times this signature was proposed">seen {{ t.occurrences }}x</span> }
              </span>
              <span class="card-title">{{ t.title }}</span>
              @if (t.source) { <span class="card-why">from {{ t.source }}</span> }
              <span class="inbox-proposal" [class.none]="!t.proposal">{{ t.proposal ? 'proposal: ' + t.proposal : 'no triage proposal yet' }}</span>
            </button>
          }
        </div>
      </section>
    }
    @if (chores().length) {
      <section class="chores">
        <header>
          <h3>Chores <span class="count">{{ chores().length }}</span></h3>
          <p>Optional extras (more tests, small refactors). Agents take one only when no required task is ready; they don't count in the progress.</p>
        </header>
        <div class="chore-grid">
          @for (t of chores(); track t.id) {
            <tf-card [task]="t" [live]="live().get(t.id)" />
          }
        </div>
      </section>
    }
    @if (dropped().length) {
      <details class="dropped">
        <summary>{{ dropped().length }} dropped {{ dropped().length === 1 ? 'task' : 'tasks' }} (no longer part of the plan)</summary>
        <div class="dropped-list">
          @for (t of dropped(); track t.id) {
            <button class="chip" data-state="dropped" (click)="ui.open(t.id)">{{ t.id }} · {{ t.title }}</button>
          }
        </div>
      </details>
    }
  `,
})
export class BoardView {
  store = inject(Store);
  ui = inject(Ui);
  readonly q = signal('');
  readonly onlyMine = signal(false);
  /** '' = every kind. */
  readonly kind = signal('');
  readonly kinds = KINDS;
  readonly kindCounts = computed(() => {
    const m = new Map<string, number>();
    for (const t of this.store.tasks()) if (t.state !== 'dropped' && !isInbox(t)) m.set(kindOf(t), (m.get(kindOf(t)) ?? 0) + 1);
    return m;
  });

  readonly live = computed(() => {
    const m = new Map<string, LiveAgent>();
    for (const a of this.store.board()?.agents ?? []) if (a.task) m.set(a.task, a);
    return m;
  });

  private filtered = computed(() => {
    const q = this.q().trim().toLowerCase();
    const me = this.store.me();
    return this.store.tasks().filter(
      (t) =>
        (!q || `${t.id} ${t.title} ${t.owner}`.toLowerCase().includes(q)) &&
        (!this.onlyMine() || t.owner === me) &&
        (!this.kind() || kindOf(t) === this.kind()),
    );
  });

  readonly dropped = computed(() => this.filtered().filter((t) => t.state === 'dropped'));

  /** The inbox, apart from the plan: most often seen first. */
  readonly inbox = computed(() =>
    this.filtered().filter(isInbox).sort((a, b) => b.occurrences - a.occurrences || a.id.localeCompare(b.id)),
  );
  readonly kindOfItem = kindOf;

  /** Chores apart from the required columns: active first, then todo, done last. */
  readonly chores = computed(() => {
    const rank: Record<string, number> = { hold: 0, stale: 0, in_progress: 1, todo: 2, done: 3 };
    return this.filtered()
      .filter((t) => isChore(t) && t.state !== 'dropped' && !isInbox(t))
      .sort((a, b) => rank[a.state] - rank[b.state] || +b.ready - +a.ready || (b.done_at ?? 0) - (a.done_at ?? 0) || a.id.localeCompare(b.id));
  });

  readonly columns = computed<Column[]>(() => {
    const ts = this.filtered().filter((t) => !isChore(t) && !isInbox(t));
    const ids = new Set(ts.map((t) => t.id));
    const by = (f: (t: Task) => boolean) => ts.filter(f);
    const human = by((t) => t.state === 'hold');
    const cols: Column[] = [];
    if (human.length)
      cols.push({ key: 'human', title: 'Needs a human', help: 'Agents leave these alone until someone decides.', empty: '', tasks: human });
    const waiting = by((t) => t.state === 'todo' && !t.ready);
    cols.push(
      {
        key: 'ready',
        title: 'Ready',
        help: 'Nothing blocks them. Agents take the top one first.',
        empty: waiting.length ? 'Nothing ready: everything open waits for work in progress.' : 'Nothing ready.',
        tasks: this.store.ranked().filter((t) => ids.has(t.id) && !t.stale),
      },
      {
        key: 'progress',
        title: 'In progress',
        help: 'Claimed. A stale one lost its owner and can be taken over.',
        empty: 'Nobody is working on anything.',
        tasks: by((t) => t.state === 'in_progress' || t.state === 'stale').sort((a, b) => +b.stale - +a.stale || (a.claimed_at ?? 0) - (b.claimed_at ?? 0)),
      },
      {
        key: 'waiting',
        title: 'Waiting',
        help: 'Become ready when their dependencies are done.',
        empty: 'No task waits for another.',
        tasks: waiting.sort((a, b) => a.level - b.level || b.dependents - a.dependents),
      },
      {
        key: 'done',
        title: 'Done',
        help: 'On main. Change them with a follow-up task.',
        empty: 'Nothing finished yet.',
        tasks: by((t) => t.state === 'done').sort((a, b) => (b.done_at ?? 0) - (a.done_at ?? 0)),
      },
    );
    return cols;
  });

  plural = plural;
}
