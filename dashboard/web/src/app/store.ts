import { Injectable, computed, signal } from '@angular/core';

/** `n` names it for confirm/reject; `review` is '' while it waits for a human. */
export interface Assumption {
  n: number;
  at: string;
  who: string;
  text: string;
  review: '' | 'confirmed' | 'rejected';
  reviewed_at: string;
  reviewed_by: string;
  note: string;
}

export const openAssumptions = (t: { assumptions: Assumption[] }) => t.assumptions.filter((a) => !a.review);
/** An acceptance criterion: mark ' ' open, 'x' verified, '~' skipped with a reason (`tasks.py verify`). */
export interface Criterion { n: number; mark: ' ' | 'x' | '~'; text: string; evidence: string[] }
export const openCriteria = (t: { criteria: Criterion[] }) => t.criteria.filter((c) => c.mark === ' ');
export interface SavedAttempt { n: number; branch: string; url: string | null }

export interface Task {
  id: string;
  title: string;
  /** 'inbox' (D13): proposed from outside the plan, not claimable until a human accepts it. */
  status: 'inbox' | 'todo' | 'in_progress' | 'done' | 'dropped';
  state: 'inbox' | 'todo' | 'in_progress' | 'done' | 'dropped' | 'hold' | 'stale';
  owner: string;
  lease_until: string;
  lease_end: number | null;
  attempts: number;
  releases: number;
  takeovers: number;
  hold: string;
  extended: string;
  parent: string;
  subtasks: string;
  deps: string[];
  touches: string[];
  prio: number;
  body: string;
  dependents: number;
  level: number;
  stale: boolean;
  ready: boolean;
  orphaned: string[];
  claimed_at: number | null;
  done_at: number | null;
  seen_at: number | null;
  health: '' | 'ok' | 'warn' | 'bad';
  assumptions: Assumption[];
  criteria: Criterion[];
  saved_attempts: SavedAttempt[];
  unblocks_direct: string[];
  has_wip: boolean;
  /** Work item kind (one of KINDS; a file without one is a 'feature'). 'chore': optional extra work
   *  (`tasks.py new --chore`), not counted in the required progress. */
  kind: string;
  /** Inbox items (`tasks.py propose`): where it came from, its dedup signatures, how often it was seen, the
   *  triage proposal (`accept kind=.. prio=..`, `merge <id>`, `close <reason>`), and why it was closed. */
  source: string;
  signatures: string[];
  occurrences: number;
  proposal: string;
  closed: string;
  merged_into: string;
  /** 1 mechanical (Haiku), 2 normal (Sonnet, the default), 3 hard (Opus), 4 the best model (Fable). */
  difficulty: number;
  /** In tasks/archive/: sent only because a dep names it (it resolves as done). Not on the board: only in byId. */
  archived?: boolean;
}

export const isInbox = (t: Pick<Task, 'status'>) => t.status === 'inbox';

/** The phase 1 kinds, as `tasks.py` KINDS. */
export const KINDS = ['feature', 'bug', 'chore', 'infra', 'incident', 'proposal', 'investigation'] as const;
export const kindOf = (t: Pick<Task, 'kind'>) => t.kind || 'feature';
export const isChore = (t: Pick<Task, 'kind'>) => t.kind === 'chore';

/** One Claude usage window: share used (1 = 100%) and when it resets (epoch s). */
export interface LimitWindow { utilization: number; resetsAt: number }
/** What agents.py publishes from the last rate_limit_event of a session (status.json `limits`). */
export interface Limits { five_hour?: LimitWindow | null; seven_day?: LimitWindow | null; at?: number }

export interface FeedEvent {
  at: number;
  kind: string;
  who: string;
  task: string | null;
  prev?: string | null;
  text: string;
  attempt?: string | null;
}

export interface LiveAgent {
  owner: string;
  state: string;
  task: string | null;
  doing: string | null;
  doing_at: number | null;
  updated: number;
  limits?: Limits | null;
  /** The models this agent may use (agents.py --models); each task runs on the one for its difficulty. */
  models?: string[] | null;
}

export interface RepoSync {
  run_at?: number;
  result?: string;
  message?: string;
  repos?: Record<string, { url?: string; branch?: string; pushed_at?: number; commit?: string; result?: string; message?: string }>;
}

export interface Board {
  ref: string;
  head: string;
  base: string;
  generated_at: number;
  tasks: Task[];
  feed: FeedEvent[];
  agents: LiveAgent[];
  sync: RepoSync | null;
  problems: string[];
  frozen: string | null;
  critical_path: number;
  offline_after: number;
}

export interface LocalAgent {
  name: string;
  pid: number;
  owner: string;
  clone: string;
  alive: boolean;
  finishing: boolean;
  stopping: boolean;
  status: LiveAgent | null;
  last_log: string;
}

export interface Local {
  root: string;
  name: string;
  branch: string;
  upstream: string | null;
  ahead: number;
  behind: number;
  dirty: string[];
  merge_state: string | null;
  conflicted: string[];
  me: string;
  git_user: string;
  acting_as: string | null;
  check_cmd: string | null;
  agents_dir: string;
  agents: LocalAgent[];
  host: string;
  repos: boolean;
}

export interface State {
  version: number;
  board: Board | null;
  error: string | null;
  fetched_at: number | null;
  interval: number;
  local: Local;
  now: number;
  busy: boolean;
}

export interface Job {
  id: number;
  title: string;
  display: string;
  state: 'queued' | 'running' | 'ok' | 'failed';
  output: string;
  exit: number | null;
  queued_at: number;
  started_at: number | null;
  ended_at: number | null;
}

/** One agent of the combined view (`server.py --repo A --repo B`), qualified by its repo. `here`: run by
 * this machine (alive from its pid); otherwise known from what its status branch reports. */
export interface RepoAgent {
  repo: string;
  port: number;
  owner: string;
  state: string;
  task: string | null;
  title: string;
  doing: string | null;
  at: number | null;
  limits: Limits | null;
  here: boolean;
  alive: boolean;
}

export interface RepoSummary {
  name: string;
  root: string;
  port: number;
  /** The repo's own dashboard does not run or answer (not a TFP clone, starting, crashed). */
  error: string | null;
  /** Its last fetch from origin failed (offline, auth): the numbers are from the last board it read. */
  fetch_error: string | null;
  fetched_at: number | null;
  polled_at: number | null;
  /** Its dashboard is still reading the board for the first time. */
  starting: boolean;
  ok: boolean;
  ref: string | null;
  head: string | null;
  frozen: string | null;
  done: number;
  total: number;
  counts: Record<string, number>;
  ready: number;
  chores: number;
  chores_done: number;
  inbox: number;
  problems: number;
  holds: { id: string; title: string; reason: string; kind: string }[];
  stale: { id: string; title: string; owner: string; lease_end: number | null }[];
  agents: RepoAgent[];
  agents_live: number;
}

export interface Overview { now: number; repos: RepoSummary[]; agents: RepoAgent[] }

/** Everything the page shows, polled from the local dashboard server (dashboard/server.py). */
@Injectable({ providedIn: 'root' })
export class Store {
  readonly state = signal<State | null>(null);
  readonly jobs = signal<Job[]>([]);
  readonly offline = signal<string | null>(null);
  /** Seconds since epoch, ticking, so "3 min ago" stays true between polls. */
  readonly now = signal(Date.now() / 1000);
  /** Served by a combined dashboard (`--repo` more than once): the page is the overview of several repos. */
  readonly overviewMode = document.querySelector('meta[name="tfp-mode"]')?.getAttribute('content') === 'overview';
  readonly overview = signal<Overview | null>(null);

  readonly board = computed(() => this.state()?.board ?? null);
  readonly local = computed(() => this.state()?.local ?? null);
  /** The items on the board. Archived items the snapshot sends (deps name them) are left out here. */
  readonly tasks = computed(() => (this.board()?.tasks ?? []).filter((t) => !t.archived));
  /** Every item sent, archived deps included, so a dep on an archived item resolves as done. */
  readonly byId = computed(() => new Map((this.board()?.tasks ?? []).map((t) => [t.id, t])));
  readonly me = computed(() => this.local()?.me ?? '');

  /** Board-wide numbers for the header: required work only (chores are optional extras, counted apart).
   * Dropped tasks are no longer part of the plan; inbox items aren't part of it yet (counted apart). */
  readonly counts = computed(() => {
    const ts = this.tasks().filter((t) => !isChore(t) && !isInbox(t));
    const n = (f: (t: Task) => boolean) => ts.filter(f).length;
    const live = ts.filter((t) => t.state !== 'dropped');
    const chores = this.tasks().filter((t) => isChore(t) && t.state !== 'dropped');
    return {
      chores: chores.length,
      choresDone: chores.filter((t) => t.state === 'done').length,
      total: live.length,
      done: n((t) => t.state === 'done'),
      working: n((t) => t.state === 'in_progress'),
      stale: n((t) => t.state === 'stale'),
      human: n((t) => t.state === 'hold'),
      ready: n((t) => t.ready && t.status === 'todo' && !t.hold),
      waiting: n((t) => t.state === 'todo' && !t.ready),
      dropped: n((t) => t.state === 'dropped'),
      inbox: this.tasks().filter(isInbox).length,
    };
  });

  /** The order `tasks.py next` uses: required before chores, most-blocking first, then prio, then id. */
  readonly ranked = computed(() =>
    this.tasks()
      .filter((t) => t.ready)
      .sort((a, b) => +isChore(a) - +isChore(b) || b.dependents - a.dependents || a.prio - b.prio || a.id.localeCompare(b.id)),
  );

  readonly mine = computed(() =>
    this.tasks().filter((t) => t.status === 'in_progress' && t.owner === this.me()),
  );

  private token = '';
  private timer?: ReturnType<typeof setTimeout>;
  private jobTimer?: ReturnType<typeof setTimeout>;
  private watched = new Set<number>();
  private listeners: ((j: Job) => void)[] = [];

  constructor() {
    const meta = document.querySelector('meta[name="tfp-token"]')?.getAttribute('content');
    const q = new URLSearchParams(location.search).get('token');
    if (q) {
      try { sessionStorage.setItem('tfp-token', q); } catch {}
    }
    let stored: string | null = null;
    try { stored = sessionStorage.getItem('tfp-token'); } catch {}
    this.token = meta || q || stored || '';
    setInterval(() => this.now.set(Date.now() / 1000), 1000);
    if (this.overviewMode) {
      this.pollOverview();
      return;
    }
    this.poll();
    this.pollJobs();
  }

  async pollOverview() {
    clearTimeout(this.timer);
    try {
      this.overview.set(await this.api<Overview>('/api/overview'));
      this.offline.set(null);
    } catch (e) {
      this.offline.set(e instanceof TypeError ? 'The dashboard server is not running. Start it again with: python dashboard/server.py --repo <clone> --repo <clone>' : String((e as Error).message));
    }
    this.timer = setTimeout(() => this.pollOverview(), document.hidden ? 15000 : 3000);
  }

  private async api<T>(path: string, init?: RequestInit): Promise<T> {
    const r = await fetch(path, {
      ...init,
      headers: { 'Content-Type': 'application/json', 'X-TFP-Token': this.token },
    });
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(body.error || `${r.status} ${r.statusText}`);
    return body as T;
  }

  get<T>(path: string) {
    return this.api<T>(path);
  }

  async poll() {
    clearTimeout(this.timer);
    try {
      this.state.set(await this.api<State>('/api/state'));
      this.offline.set(null);
    } catch (e) {
      this.offline.set(e instanceof TypeError ? 'The dashboard server is not running. Start it again with: python dashboard/server.py' : String((e as Error).message));
    }
    this.timer = setTimeout(() => this.poll(), document.hidden ? 15000 : 3000);
  }

  async refresh() {
    await this.api('/api/refresh', { method: 'POST', body: '{}' }).catch(() => {});
    setTimeout(() => (this.overviewMode ? this.pollOverview() : this.poll()), this.overviewMode ? 3000 : 1500);
  }

  /** Queue an action on the server: the job right away, and a promise for when it has finished. */
  async run(action: string, params: Record<string, unknown> = {}): Promise<{ job: Job; done: Promise<Job> }> {
    const job = await this.api<Job>('/api/action', { method: 'POST', body: JSON.stringify({ action, params }) });
    this.jobs.update((js) => [...js.filter((j) => j.id !== job.id), job]);
    this.watched.add(job.id);
    const done = new Promise<Job>((resolve) => {
      const l = (j: Job) => {
        if (j.id === job.id) {
          this.listeners = this.listeners.filter((x) => x !== l);
          resolve(j);
        }
      };
      this.listeners.push(l);
    });
    this.pollJobs(300);
    return { job, done };
  }

  private async pollJobs(delay = 0) {
    clearTimeout(this.jobTimer);
    this.jobTimer = setTimeout(async () => {
      let active = false;
      try {
        const js = await this.api<Job[]>('/api/jobs');
        this.jobs.set(js);
        for (const j of js) {
          if (j.state === 'queued' || j.state === 'running') active = true;
          else if (this.watched.delete(j.id)) {
            this.listeners.forEach((l) => l(j));
            this.poll();
          }
        }
      } catch {}
      this.pollJobs(active || this.watched.size ? 700 : 5000);
    }, delay);
  }
}
