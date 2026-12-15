"""E9: retry the zero-dependency transitions that `dbt parse` could not parse offline.

compile_check_zero_deps.py parses each side with stub profiles for five adapters
and records `parse_failed` when all fail. This script reads that report, classifies
each failure from the dbt logs, and retries with remedies that do not change the
project's dependency graph:

  missing_env_var   set a placeholder for every env_var('NAME') referenced in the project
  missing_var       pass placeholders for variables dbt reports as required
  deps_failed       retry `dbt deps` once (network packages)
Unremediable classes (dbt version requirement, Jinja/compilation errors, missing
project files) stay in the ledger with their class. Every one of the 17 events is
reported, recovered or not, so the bias discussion can use the class counts.

  python scripts/protocol_v2_parse_recovery.py --report compile-report.json --clones clones/ --output recovery.json
Probe outside the frozen measurement.
"""
import argparse
import io
import json
import os
import re
import subprocess
import tarfile
import tempfile
from pathlib import Path

ENV_REF = re.compile(r"""env_var\(\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]""")
CLASSES = [
    ("missing_env_var", re.compile(r"Env var required but not provided", re.I)),
    ("missing_var", re.compile(r"Required var '([^']+)' not found", re.I)),
    ("dbt_version", re.compile(r"require-dbt-version|This version of dbt is not supported", re.I)),
    ("deps_failed", re.compile(r"deps_failed|Could not find a matching compatible version|package", re.I)),
    ("compilation_error", re.compile(r"Compilation Error|Parsing Error|jinja", re.I)),
    ("project_missing", re.compile(r"dbt_project.yml missing|no_dbt_project", re.I)),
]


def classify(text):
    for name, pattern in CLASSES:
        if pattern.search(text or ""):
            return name
    return "unknown"


def missing_vars(text):
    return sorted(set(re.findall(r"Required var '([^']+)' not found", text or "")))


def env_refs(files):
    names = set()
    for text in files:
        names |= set(ENV_REF.findall(text))
    return sorted(names)


def run(cmd, env, timeout=180):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    return {"returncode": p.returncode, "tail": (p.stdout + p.stderr)[-3000:]}


def extract(repo, rev, tmp):
    archive = subprocess.run(["git", "-C", str(repo), "archive", rev], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if archive.returncode:
        raise RuntimeError(archive.stderr.decode(errors="replace")[:500])
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
        if any(m.issym() or m.islnk() or m.name.startswith("/") or ".." in Path(m.name).parts for m in tar.getmembers()):
            raise RuntimeError("unsafe archive entries")
        tar.extractall(tmp, filter="data")


def parse(repo, rev, pdir, profiles_dir, env_names=(), variables=()):
    """dbt deps + parse with placeholder env vars and vars; returns (manifest or None, log)."""
    env = {**os.environ, **{n: "offline_placeholder" for n in env_names}}
    with tempfile.TemporaryDirectory(prefix="recover-") as tmp:
        extract(repo, rev, tmp)
        base = Path(tmp) / pdir
        if not (base / "dbt_project.yml").exists():
            return None, {"class": "project_missing"}
        project = base / "dbt_project.yml"
        if "profile:" not in project.read_text():
            with project.open("a") as fh:
                fh.write("\nprofile: default\n")
        common = ["--project-dir", str(base), "--profiles-dir", str(profiles_dir)]
        deps = run(["dbt", "--no-version-check", "deps", *common], env)
        if deps["returncode"]:
            deps = run(["dbt", "--no-version-check", "deps", *common], env)
            if deps["returncode"]:
                return None, {"class": "deps_failed", "log": deps}
        cmd = ["dbt", "--no-version-check", "parse", "--no-partial-parse", *common]
        if variables:
            cmd += ["--vars", json.dumps({v: "offline_placeholder" for v in variables})]
        out = run(cmd, env)
        manifest = base / "target" / "manifest.json"
        if out["returncode"] or not manifest.exists():
            return None, {"class": classify(out["tail"]), "log": out}
        return json.loads(manifest.read_text()), {"log": out}


def project_files(repo, rev, pdir):
    files = subprocess.run(["git", "-C", str(repo), "ls-tree", "-r", "--name-only", rev],
                           capture_output=True, text=True).stdout.split()
    keep = [f for f in files if (pdir == "." or f.startswith(pdir + "/")) and f.endswith((".yml", ".yaml", ".sql"))]
    out = []
    for f in keep[:2000]:
        r = subprocess.run(["git", "-C", str(repo), "show", f"{rev}:{f}"], capture_output=True, text=True)
        if r.returncode == 0:
            out.append(r.stdout)
    return out


def recover_side(repo, rev, pdir, path, work, adapters, profiles_for, identity, first_error):
    env_names = env_refs(project_files(repo, rev, pdir))
    variables = missing_vars(json.dumps(first_error))
    attempts = []
    for adapter in adapters:
        prof = work / f"recover-{adapter}"
        profiles_for(prof, adapter)
        manifest, meta = parse(repo, rev, pdir, prof, env_names, variables)
        if manifest is None and meta.get("class") == "missing_var":
            variables = sorted(set(variables) | set(missing_vars(meta["log"]["tail"])))
            manifest, meta = parse(repo, rev, pdir, prof, env_names, variables)
        attempts.append({"adapter": adapter, "class": meta.get("class"),
                         "tail": ((meta.get("log") or {}).get("tail") or "")[-400:]})
        if manifest is not None:
            rel = str(Path(path).relative_to(pdir)) if pdir != "." else path
            node, diag = identity(manifest, rel)
            return node, {"adapter": adapter, "env_placeholders": env_names, "var_placeholders": variables,
                          "attempts": attempts, "identity": diag}
    return None, {"env_placeholders": env_names, "var_placeholders": variables, "attempts": attempts,
                  "class": attempts[-1]["class"] if attempts else "unknown"}


def outcome(before, after):
    if before is None or after is None:
        return "unrecovered"
    if any(before[x] != after[x] for x in ("unique_id", "database", "schema", "alias")):
        return "identity_changed"
    if before["depends_on_nodes"] and not after["depends_on_nodes"]:
        return "confirmed_to_zero"
    return "not_confirmed"


def main():
    from compile_check_zero_deps import ADAPTERS, profile_name, profiles, project_dir
    from validate_public_revisions import identity
    p = argparse.ArgumentParser()
    p.add_argument("--report", type=Path, required=True, help="compile_check_zero_deps.py output")
    p.add_argument("--clones", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    report = json.loads(a.report.read_text())
    failed = [e for e in report["events"] if e.get("result") == "parse_failed"]
    ledger = []
    for e in failed:
        repo = a.clones / e["repo"].replace("/", "__")
        if not repo.exists():
            subprocess.run(["git", "clone", "-q", "--filter=blob:none", "--no-checkout",
                            f"https://github.com/{e['repo']}", str(repo)], check=False)
        rec = {k: e[k] for k in ("repo", "commit", "parent", "path")}
        rec["original_class"] = {side: classify(json.dumps(e.get(f"{side}_error"))) for side in ("before", "after")}
        pdir = project_dir(repo, e["commit"], e["path"])
        if pdir is None:
            rec.update(result="unrecovered", cls="project_missing")
            ledger.append(rec)
            continue
        nodes = {}
        for side, rev in (("before", e["parent"]), ("after", e["commit"])):
            name = profile_name(repo, rev, pdir)
            node, meta = recover_side(repo, rev, pdir, e["path"], a.output.parent / "work", ADAPTERS,
                                      lambda d, ad, name=name: profiles(d, name, ad), identity, e.get(f"{side}_error"))
            nodes[side] = node
            rec[f"{side}_recovery"] = meta
            rec[f"{side}_deps"] = node["depends_on_nodes"] if node else None
        rec["result"] = outcome(nodes["before"], nodes["after"])
        last = [a for side in ("before", "after") for a in rec[f"{side}_recovery"].get("attempts", [])]
        rec["error_tail"] = last[0]["tail"][-300:] if last and rec["result"] == "unrecovered" else None
        ledger.append(rec)
        detail = {side: (rec.get(f"{side}_recovery") or {}) for side in ("before", "after")}
        tails = {}
        for side, meta in detail.items():
            for att in meta.get("attempts", [])[:1]:
                tails[side] = {"class": att.get("class")}
        print(json.dumps({**{k: rec[k] for k in ("repo", "commit", "result")}, "first_attempt": tails,
                          "env_placeholders": len(detail["before"].get("env_placeholders", [])),
                          "error_tail": rec.get("error_tail")}), flush=True)
    counts = {}
    for r in ledger:
        counts[r["result"]] = counts.get(r["result"], 0) + 1
    classes = {}
    for r in ledger:
        if r["result"] == "unrecovered":
            c = r.get("cls") or (r.get("before_recovery", {}).get("class") or r.get("after_recovery", {}).get("class"))
            classes[c] = classes.get(c, 0) + 1
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps({"input_parse_failed": len(failed), "summary": counts,
                                    "unrecovered_classes": classes, "events": ledger}, indent=2) + "\n")
    print(json.dumps({"summary": counts, "unrecovered_classes": classes}))


if __name__ == "__main__":
    main()
