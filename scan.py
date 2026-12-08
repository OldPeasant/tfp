#!/usr/bin/env python3
"""Security findings into the inbox (D26, phase 1). Stdlib only.

    python scan.py import <report> [--format trivy] [--max N] [--dry-run]

Reads a dependency scanner's report and proposes one inbox item per advisory and package
(`python tasks.py propose`), so a human (or the triage agent) decides what becomes work:

- signature `<advisory>:<package>`: the inbox dedup key. A finding already on an open or recently closed
  item only adds an occurrence there, so re-running on the same report creates nothing new.
- suggested kind: `bug` for HIGH/CRITICAL, otherwise `chore`.
- critical findings are marked urgent: their title starts with `URGENT:` (so they stand out in
  `tasks.py inbox` and are triaged first).
- at most N new items per run (`--max`, else the project setting `SCAN_MAX_NEW`, default 10), the most
  severe first. Findings over the cap are listed in the summary (not dropped silently); the next run
  proposes them. Findings already on the board don't count towards the cap.

Scanners plug in as adapters: a function report-JSON -> list of Finding (ADAPTERS). Trivy is the first
(`trivy fs --format json --output trivy.json .`, also `trivy image`).
"""
import argparse, hashlib, json, os, re, subprocess, sys
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_MAX = 10
SEVERITIES = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"]  # most severe first
BUG_SEVERITIES = {"CRITICAL", "HIGH"}
URGENT_SEVERITIES = {"CRITICAL"}
ID_MAX = 60


@dataclass
class Finding:
    advisory: str  # CVE-..., GHSA-...
    package: str
    severity: str = "UNKNOWN"
    installed: list = field(default_factory=list)  # versions found
    fixed: str = ""  # version(s) with the fix, as the scanner says
    title: str = ""
    url: str = ""
    targets: list = field(default_factory=list)  # lock files / images it was found in

    @property
    def signature(self):
        return f"{self.advisory}:{self.package}"

    @property
    def kind(self):
        return "bug" if self.severity in BUG_SEVERITIES else "chore"

    @property
    def urgent(self):
        return self.severity in URGENT_SEVERITIES


def one_line(s):
    return " ".join(str(s or "").split())


def norm_severity(s):
    s = one_line(s).upper()
    return s if s in SEVERITIES else "UNKNOWN"


# --- adapters: report JSON -> [Finding] ---

def parse_trivy(data):
    """Trivy JSON (`--format json`): schema 2 ({"Results": [...]}) or the older list of results."""
    results = data.get("Results") if isinstance(data, dict) else data
    if not isinstance(results, list):
        raise ValueError("not a Trivy JSON report (no Results list)")
    out = []
    for r in results:
        if not isinstance(r, dict):
            continue
        vulns = r.get("Vulnerabilities")
        for v in vulns if isinstance(vulns, list) else []:
            if not isinstance(v, dict):  # a malformed entry: skipped, like a result that isn't an object
                continue
            adv, pkg = one_line(v.get("VulnerabilityID")), one_line(v.get("PkgName"))
            if not adv or not pkg:
                continue
            out.append(Finding(adv, pkg, norm_severity(v.get("Severity")),
                               [one_line(v.get("InstalledVersion"))] if v.get("InstalledVersion") else [],
                               one_line(v.get("FixedVersion")), one_line(v.get("Title")),
                               one_line(v.get("PrimaryURL")), [one_line(r.get("Target"))] if r.get("Target") else []))
    return out


ADAPTERS = {"trivy": parse_trivy}


def merge_findings(found):
    """One finding per advisory and package (Trivy repeats it per lock file / image layer), most severe first."""
    by_sig = {}
    for f in found:
        g = by_sig.get(f.signature)
        if g is None:
            by_sig[f.signature] = f
            continue
        if SEVERITIES.index(f.severity) < SEVERITIES.index(g.severity):
            g.severity = f.severity
        g.installed += [v for v in f.installed if v not in g.installed]
        g.targets += [t for t in f.targets if t not in g.targets]
        g.fixed, g.title, g.url = g.fixed or f.fixed, g.title or f.title, g.url or f.url
    return sorted(by_sig.values(), key=lambda f: (SEVERITIES.index(f.severity), f.advisory, f.package))


# --- inbox items ---

def item_id(f):
    """A valid task id (a-z, 0-9, -) from the signature; long ones are cut and keep a hash to stay unique."""
    slug = re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", f"sec-{f.advisory}-{f.package}".lower())).strip("-")
    if len(slug) > ID_MAX:
        h = hashlib.sha1(f.signature.encode()).hexdigest()[:8]
        slug = slug[:ID_MAX - 9].rstrip("-") + "-" + h
    return slug


def free_id(f, taken):
    """item_id(f), unless the board (or this run) already uses it: then item_id + a short hash of the
    signature, then a number. Ids collide when two signatures give one slug (`@babel/traverse`,
    `babel-traverse`) or when the finding comes back after its old item closed outside the dedup window."""
    base = item_id(f)
    if base not in taken:
        return base
    h = hashlib.sha1(f.signature.encode()).hexdigest()[:8]
    stem = base[:ID_MAX - 9].rstrip("-")
    cand = f"{stem}-{h}"
    n = 2
    while cand in taken:
        suffix = f"-{h}-{n}"
        cand = base[:ID_MAX - len(suffix)].rstrip("-") + suffix
        n += 1
    return cand


def item_title(f):
    ver = f" {', '.join(f.installed)}" if f.installed else ""
    fix = f" (fixed in {f.fixed})" if f.fixed else ""
    what = f": {f.title}" if f.title else ""
    title = f"{f.severity.capitalize()} {f.advisory} in {f.package}{ver}{fix}{what}"
    title = title if len(title) <= 150 else title[:147].rstrip() + "..."
    return ("URGENT: " if f.urgent else "") + title


def item_source(scanner, f):
    where = f" in {', '.join(f.targets)}" if f.targets else ""
    return one_line(f"{scanner} {f.severity}{where}" + (f" {f.url}" if f.url else ""))


def tasks_module():
    """tasks.py next to this script (it honours TASKS_ROOT), to see which signatures the board knows."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("tfp_tasks", HERE / "tasks.py")
    m = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(m)
    return m


def board_state(findings, sync=True):
    """({signature: item id} for the findings the board already has (open, or closed recently): proposing
    them only records an occurrence, so they don't count towards the cap; {signature: id} for the others,
    an id no item on the board (nor another finding of this run) uses yet). sync=False (--dry-run): read
    the board as it is in this checkout, without catching up with the remote (no pull)."""
    t = tasks_module()
    if sync:
        t.sync()
    ts = t.analyze(t.load())
    loc = t.board_loc()
    known, ids, taken = {}, {}, set(ts) | set(t.archive_ids(loc[0] if loc else None))  # archived ids stay taken
    for f in findings:
        m = t.dedup_match(ts, f.signature)
        if m:
            known[f.signature] = m["id"]
        else:
            ids[f.signature] = free_id(f, taken)
            taken.add(ids[f.signature])
    return known, ids


def propose(scanner, f, tid):
    cmd = [sys.executable, str(HERE / "tasks.py"), "propose", tid, item_title(f), "--kind", f.kind,
           "--source", item_source(scanner, f), "--signature", f.signature]
    root = os.environ.get("TASKS_ROOT") or os.getcwd()
    return subprocess.run(cmd, cwd=root, capture_output=True, text=True)


def max_new(arg):
    raw = arg if arg is not None else os.environ.get("SCAN_MAX_NEW", "")
    try:
        n = int(raw) if str(raw).strip() else DEFAULT_MAX
    except ValueError:
        sys.exit(f"bad cap '{raw}': want a whole number (--max or SCAN_MAX_NEW)")
    if n < 0:
        sys.exit(f"bad cap {n}: want 0 or more")
    return n


def cmd_import(a):
    try:
        data = json.loads(Path(a.report).read_text(encoding="utf-8"))
    except OSError as e:
        sys.exit(f"cannot read {a.report}: {e}")
    except UnicodeDecodeError as e:
        sys.exit(f"{a.report} is not UTF-8 JSON (save the report as UTF-8): {e}")
    except json.JSONDecodeError as e:
        sys.exit(f"{a.report} is not JSON: {e}")
    try:
        findings = merge_findings(ADAPTERS[a.format](data))
    except ValueError as e:
        sys.exit(f"{a.report}: {e}")
    cap = max_new(a.max)
    if not findings:
        return print(f"SUMMARY: {a.report}: no findings, nothing proposed")
    known, ids = board_state(findings, sync=not a.dry_run)
    new, seen, over, failed = [], [], [], []
    for f in findings:
        tag = f"{f.signature} ({f.severity}, {f.kind}{', urgent' if f.urgent else ''})"
        if f.signature not in known and len(new) >= cap:
            over.append(tag)
            continue
        if a.dry_run:
            (seen if f.signature in known else new).append(tag)
            continue
        r = propose(a.format, f, ids.get(f.signature) or item_id(f))
        out = (r.stdout + r.stderr).strip()
        if r.returncode:
            failed.append(f"{tag}: {out.splitlines()[-1] if out else f'exit {r.returncode}'}")
        elif out.startswith("DUPLICATE"):
            seen.append(tag)
        else:
            new.append(tag)
        print(out)
    verb = "would propose" if a.dry_run else "proposed"
    print(f"\nSUMMARY: {a.report}: {len(findings)} findings (advisory x package); {verb} {len(new)} new "
          f"(cap {cap}), {len(seen)} already on the board, {len(over)} over the cap, {len(failed)} failed")
    for label, rows in ((f"{verb.capitalize()}", new), ("Already on the board (occurrence recorded)"
                        if not a.dry_run else "Already on the board", seen),
                        ("Over the cap, not proposed this run (the next run proposes them)", over),
                        ("FAILED", failed)):
        if rows:
            print(f"{label}:")
            for row in rows:
                print(f"  - {row}")
    if failed:
        sys.exit(1)


def main(argv=None):
    p = argparse.ArgumentParser(prog="scan.py", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("import", help="propose inbox items from a scanner report")
    i.add_argument("report", help="the scanner's JSON report")
    i.add_argument("--format", default="trivy", choices=sorted(ADAPTERS), help="report format (default trivy)")
    i.add_argument("--max", help=f"at most this many new items (default $SCAN_MAX_NEW or {DEFAULT_MAX})")
    i.add_argument("--dry-run", action="store_true", help="show what would be proposed, change nothing (reads the board "
                   "as it is in this checkout: no pull, no push)")
    a = p.parse_args(argv)
    cmd_import(a)


if __name__ == "__main__":
    main()
