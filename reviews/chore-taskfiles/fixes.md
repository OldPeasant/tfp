# Fix Report

Date: 2026-12-07

Task: chore-taskfiles - done on a chore: task-file changes in the chore's commits go to main, not only extras

Scope: current task; finding CR-1 from `reviews/chore-taskfiles/review.md` (CR-2 was already addressed by the parent worker with tests in `tests/test_extras.py` and was not part of this fix request).

## Fixed findings

### CR-1 — Retry path of the new board publish reuses extras wording and skips the retry pause

Files changed:
- `tasks.py`

Problem:
In `done_chore()`, when `publish_chore_board()` failed for a reason that is neither a refusal nor a lost race (e.g. a transient GH006 or a network error), the loop printed "lost a race" and retried immediately without `time.sleep(RETRY_PAUSE)`. If all 5 attempts failed, the `for/else` messages named `extras` although the failing push was to main.

Fix:
- The publish failure branch now separates `lost_race()` (prints "lost a race", retries immediately) from other errors (prints "publishing <id>'s task files to main failed (<git error>)" and sleeps `RETRY_PAUSE`), the same way the extras push path already did.
- A local `failed` records which branch the last failed push went to (`"main"` in the publish branch, `EXTRAS` once the publish step succeeded). The final `for/else` messages ("Could not push ... 5 times (not a lost race)" and "BUSY: ... kept changing") now use `failed` instead of always saying `EXTRAS`. The BUSY reason text changed from "(other chores were merged)" to "(other agents pushed)" so that it is true for both branches. `RACE_HINT` is unchanged, so agents.py still detects the retryable message.
- `refused()` handling is unchanged. The diff is limited to `done_chore()` (8 lines added, 3 changed).

Validation:
- `sh .taskcheck` (runs every test file including tests/test_extras.py, tests/test_chores.py, tests/test_chore_runner.py and tests/test_publish.sh) — Pass (no FAIL output, 3m12s)

## Not fixed

None.

## Validation summary

Focused tests:
- tests/test_extras.py, tests/test_chores.py and tests/test_chore_runner.py are part of `.taskcheck` — Pass

Full test suite:
- `sh .taskcheck` — Pass

Lint/type-check/build:
- Not applicable (the project has no separate lint or type-check step)

`.taskcheck`:
- Pass

Remaining unresolved findings:
0

## Final status

All validated findings fixed and validation passed.
