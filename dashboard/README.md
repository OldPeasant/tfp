# Dashboard

A local web app for the task board: everything `tasks.py` and `agents.py` can do, with buttons.
Each team member runs it on their own laptop, in their own clone of the working repo.

```bash
python dashboard/server.py          # opens http://127.0.0.1:8765/
```

Needs only Python 3 and git, like the rest of TFP: the built app is committed in `app/`.
Options: `--port`, `--interval` (seconds between fetches, default 20), `--ref`, `--repo`, `--no-browser`.

## Several repos at once
With agents in more than one repo (say TFP and the two test bed repos), give `--repo` once per clone:

```bash
python dashboard/server.py --repo ~/work/tfp --repo ~/work/tfp-testbed-compose --repo ~/work/tfp-testbed-k8s
```

The page on `--port` (8765) is then an overview, and each repo also gets its own full dashboard on
the next ports (8766, 8767, ... in the order given), linked from the overview. Use those for actions:
the overview only reads.
- **Overview:** each repo's progress (required done / total), counts per status, its holds and stale
  tasks, and how many agents work in it. "Waiting for you" lists the holds and stale claims of all repos.
- **Agents in all repos:** every agent, qualified by its repo (the same `<host>/agent-N` exists in each),
  with its task, last activity, usage windows and state. Agents this machine runs show whether they
  still run; agents on other machines show what their status branch last reported.
- **Each repo on its own:** every repo's dashboard is a separate process with its own fetch loop. A repo
  that fails to fetch (offline, auth) shows the error and its last known board; one that can't be read at
  all (not a clone, no `tasks.py`) shows why. Neither blocks the others. The repos need `tasks.py`,
  `board.py` and `agents.py`, not `dashboard/`.

## How it works
- **Reading:** the server fetches origin every 20 s and reads the board exactly like `tasks.py watch`
  (it imports `tasks.py` and `board.py`), plus this laptop's agents (`../<repo>-agents/`).
- **Acting:** every button runs the real command (`python tasks.py claim <id>`, `python agents.py start 2`, ...)
  in this clone, one at a time, and shows it with its output (bottom right). So the protocol's rules,
  races and refusals are exactly the CLI's. Editing or creating a task file goes through `taskedit.py`,
  which never touches protocol fields (status, owner, lease, ...) and pushes only that file.
- **Safety:** it listens on 127.0.0.1 only, and every API call needs a random token embedded in the page.

## Changing the app
The Angular source is in `web/`. With Node 22+:

```bash
cd dashboard/web && npm install
npm run build                        # writes ../app (commit it)
# live reload while developing:
TFP_DASHBOARD_TOKEN=dev python dashboard/server.py --no-browser &
npm start                            # then open http://localhost:4200/?token=dev
```

Tests for the server: `python dashboard/test_dashboard.py`.
