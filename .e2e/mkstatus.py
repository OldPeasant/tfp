import json, subprocess, time, sys
now = int(time.time())
st = {"owner": "e2e/agent-9", "state": "working", "task": "chore-dashboard", "doing": "e2e check",
      "doing_at": now, "updated": now, "error": None,
      "limits": {"five_hour": {"utilization": 0.82, "resetsAt": now + 2 * 3600 + 600},
                 "seven_day": {"utilization": 0.31, "resetsAt": now + 3 * 86400}, "at": now}}
g = lambda *a, inp=None: subprocess.run(["git", *a], input=inp, capture_output=True, text=True, check=True).stdout.strip()
blob = g("hash-object", "-w", "--stdin", inp=json.dumps(st))
tree = g("mktree", inp=f"100644 blob {blob}\tstatus.json\n")
c = g("commit-tree", tree, "-m", "e2e status")
g("update-ref", "refs/remotes/origin/status/e2e/agent-9", c)
print("ok", c)
