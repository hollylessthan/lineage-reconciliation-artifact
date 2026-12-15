#!/usr/bin/env python3
"""Recompute protocol-v2 results from exported observations, without a catalog."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "protocols/v2"
sys.path.insert(0, str(V2 / "scripts"))
import metamorphic_core as core
from protocol_v2_openlineage import matched_relations
from protocol_v2_baselines import Observation, evaluate
from protocol_v2_graph import fixture, update, impact
from protocol_v2_fix_compare import load as load_fixes, compare as compare_fixes
from protocol_v2_mutation_report import load as load_mutants, compare as compare_mutants
from summarize_persistence import PATHS

EVIDENCE = ROOT / "evidence/v2"


def state(edges):
    return None if edges is None else frozenset(map(tuple, edges))


def unpack(out):
    inventory = {r["id"]: r for r in json.loads((EVIDENCE / "inventory.json").read_text())}
    seen = set()
    for bundle in sorted(EVIDENCE.glob("*.json.gz")):
        run = int(bundle.name.split("-")[0])
        for entry in json.loads(gzip.decompress(bundle.read_bytes())):
            ident = entry["artifact_id"]
            row = inventory[ident]
            assert ident not in seen and row["included"] and row["run"] == run
            assert row["name"] == entry["name"]
            seen.add(ident)
            for name, value in entry["files"].items():
                path = PurePosixPath(name)
                assert not path.is_absolute() and ".." not in path.parts
                dest = out / str(run) / row["name"] / path
                assert not dest.exists()
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(json.dumps(value, indent=2) + "\n")
    assert seen == {i for i, r in inventory.items() if r["included"]}
    assert len(seen) == 133 and len(inventory) == 135


def verdicts(data, histories=None, label=None):
    rels = (core.batch_relations(supports_omit=any(r["relation"] == "MR7" for r in data["relations"]))
            + core.fault_relations() if data["family"] == "batch" else
            core.openlineage_relations() + (matched_relations() if data.get("suite") == "v2-events" else []))
    recorded = {r["relation"]: r["verdict"] for r in data["relations"]}
    rels = [r for r in rels if r.id in recorded]
    assert {r.id for r in rels} == set(recorded)
    observations = {}
    for h in histories if histories is not None else data["histories"]:
        if h["phase"] != "relations":
            continue
        read = h[label] if label else h
        observations[tuple(h["history"])] = state(read.get("edges")) if read.get("stable") and not read.get("error") else None
    computed = {r["relation"]: r["verdict"] for r in core.evaluate(
        rels, data["contract"], lambda h: observations.get(tuple(core.fmt(h))))}
    return computed, recorded


def verify(out):
    unpack(out)
    # Re-interpret the same v1 observations; preserve the original frozen verdicts.
    from verify_frozen import verify as verify_v1
    original = verify_v1()
    differences = [(p, r) for p, r in original["violations"] if r == "MR1b"]
    characterized = [(p, r) for p, r in differences if p.split(" [")[0] == "dh-dbt"]
    assert len(differences) == 17 and len(characterized) == 2
    assert len(differences) - len(characterized) == 15 and len(original["false_alarms"]) + len(characterized) == 10
    for path in out.rglob("metamorphic-results.json"):
        data = json.loads(path.read_text())
        actual, recorded = verdicts(data)
        assert actual == recorded, (path, actual, recorded)
    persist = out / "48196083444"
    for labels, paths in [(("late","restart"), PATHS), (("late-index","restart-index"), PATHS)]:
        seen = {}
        # Frozen summarizer expects only the requested labels in the input.
        for p in persist.rglob("persistence-*.json"):
            d = json.loads(p.read_text())
            if d["label"] not in labels or d.get("not_applicable"):
                continue
            data = json.loads((p.parent / "metamorphic-results.json").read_text())
            actual, recorded = verdicts(data,d["histories"],d["label"])
            assert actual == {r["relation"]:r["verdict"] for r in d["relations"]}, p
            for h in d["histories"]:
                read = h[d["label"]]
                classification = ("unobserved" if h.get("edges") is None else
                                  "inconclusive" if not read.get("stable") or read.get("error") or read.get("edges") is None else
                                  "persisted" if state(h["edges"]) == state(read["edges"]) else "changed")
                assert classification == read["class"], p
                if d["label"].startswith("late"): assert read["delay_s"] >= d["wait_seconds"]
            seen[(d["path"],d["label"],p.parent.parent.name)] = d
        assert len(seen) == (54 if labels[0]=="late" else 48)
        if labels[0]=="late":
            assert all(d["history_classes"] == {"persisted":len(d["histories"])} and not d["verdict_changes"] for d in seen.values())
            assert sum(len(d["histories"]) for d in seen.values()) == 774
        else:
            assert any(d["history_classes"].get("changed",0) for d in seen.values() if d["path"].startswith("om-"))
            assert all(not d["history_classes"].get("changed",0) for d in seen.values() if d["path"].startswith("dh-"))
    fixes, issues = compare_fixes(load_fixes(out/"48196078933"), ("datahub","openmetadata"), 3)
    assert fixes and not issues and all(r["met"] for r in fixes), issues
    specs = {p.stem:json.loads(p.read_text()) for p in (V2/"patches/mutants").glob("*.json")}
    mutants, issues = compare_mutants(load_mutants(out/"48210928004"), specs, [1,2,3])
    assert not issues and Counter(r["outcome"] for r in mutants)=={"detected":12,"true_negative":6}, issues
    for r in mutants:
        if r["fault_class"] in ("drop_expected","unexpected_extra"): assert r["gate"] and not r["relations"]
    graph = []
    for path in out.rglob("case-report.json"):
        d=json.loads(path.read_text()); f=fixture(d["size"],d["shape"])
        assert state(d["initial_graph"])==f.initial
        parents=sorted(u for u,v in f.initial if v==f.target)
        remaining=parents[1:] if d["revision"]=="partial" else []
        expected=update(f.initial,f.target,remaining,d["contract"])
        physical=update(f.initial,f.target,remaining,"replace")
        assert state(d["expected"])==expected and state(d["terminal_declaration_graph"])==physical
        obs=d["observations"]
        def read(arm,step):
            r=obs[arm][step]; return state(r["edges"]) if r["stable"] else None
        fresh,previous,final,repeated,calibration=(read("fresh","initial"),read("history","initial"),read("history","final"),read("history","repeated"),read("calibration","initial"))
        admissible=fresh==physical and previous==f.initial and calibration==fresh and final is not None and repeated is not None
        assert admissible and d["admissible"]
        scores=evaluate(Observation(d["contract"],previous,fresh,final,repeated,None,expected,admissible))
        assert scores==d["scores"]
        impacted=[impact(expected,final,n) for n in f.nodes]
        wrong=sum(bool(x["false_affected"] or x["missed_affected"]) for x in impacted)
        assert all(not x["missed_affected"] for x in impacted)
        complete=d["contract"]=="replace" and d["revision"]=="empty"
        assert wrong==(1 if d["shape"]=="fanout" else d["size"]-1) if complete else wrong==0
        graph.append((d,final,scores))
    assert len(graph)==48 and len({d["case_id"] for d,_,_ in graph})==48
    assert Counter((d["contract"],d["revision"],s["conditioned"]) for d,_,s in graph)=={("replace","empty","alarm"):36,("replace","partial","holds"):6,("additive","empty","holds"):3,("additive","partial","holds"):3}
    assert all(s["conditioned"]==s["regression"] and s["idempotency"]=="holds" for _,_,s in graph)
    assert sum(s["unconditional"]=="alarm" for d,_,s in graph if d["contract"]=="additive")==6
    pairs=defaultdict(list)
    for d,final,s in graph:
        if d["contract"]=="replace": pairs[(d["size"],d["shape"],d["revision"],d["case_id"].split("-")[-1])].append(final)
    assert len(pairs)==21 and all(len(v)==2 and v[0]==v[1] for v in pairs.values())
    events=defaultdict(list)
    for path in (out/"48218164374").rglob("metamorphic-results.json"):
        d=json.loads(path.read_text()); assert d["admissible"]
        events[d["path"]].append(verdicts(d)[0])
    assert set(events)=={"dh-ol","om-ol","marquez-ol"}
    for path,rows in events.items():
        assert len(rows)==10 and all(r==rows[0] for r in rows)
        assert {r for r,v in rows[0].items() if v=="violation"}==({"MR9a","MR9c","MR9d"} if path!="marquez-ol" else set())
    multi=list(out.rglob("multiwriter-report.json")); assert len(multi)==3
    for p in multi:
        rows=json.loads(p.read_text())["results"]; assert len(rows)==7
        for r in rows:
            last={w:set(s) for w,s in r["steps"]}; expected=set().union(*last.values())
            final={e[0] for e in r["history_reads"][-1]["edges"]}
            assert r["admissible"] and r["fresh"]["stable"] and all(x["stable"] for x in r["history_reads"])
            assert set(r["expected_union"])==expected and set(r["final_nodes"])==final
            assert (expected-final)==({"a"} if r["history"].startswith("mw6-") else set())
    diagnosis=list(out.rglob("diagnosis.json")); assert len(diagnosis)==6
    diagnostic_rows=[d for p in diagnosis for d in json.loads(p.read_text())]
    assert sum(d["stage_counts"]=={"parser":13} and not d["admissible"] for d in diagnostic_rows)==3
    assert sum(d["admissible"] for d in diagnostic_rows)==6
    parse=json.loads(next(out.rglob("parse-recovery.json")).read_text())
    assert len(parse["events"])==17 and parse["summary"]=={"unrecovered":17} and parse["unrecovered_classes"]=={"deps_failed":3,"compilation_error":14}
    # Recompute the reported parse-failure classes and repository counts from events.
    diagnostics = json.loads((EVIDENCE / "parse-diagnostics.json").read_text())
    groups = diagnostics["groups"]
    observed = Counter()
    for event in parse["events"]:
        assert event["result"] == "unrecovered"
        before, after = event["before_recovery"]["class"], event["after_recovery"]["class"]
        assert before == after
        observed[(event["repo"], before)] += 1
    assert observed == Counter({(g["repo"], g["recorded_class"]):g["event_count"] for g in groups})
    assert len(groups) == len(observed) == 4
    assert Counter({cls:sum(n for (_, c), n in observed.items() if c == cls)
                    for cls in parse["unrecovered_classes"]}) == parse["unrecovered_classes"]
    inventory = json.loads((EVIDENCE / "inventory.json").read_text())
    source = next(r for r in inventory if r["id"] == diagnostics["source_artifact_id"])
    assert source["digest"] == "sha256:" + diagnostics["source_archive_sha256"]
    assert source["included"] and source["run"] == 48242318753
    compile_report=json.loads(next(out.rglob("zero-dep-compile-check.json")).read_text())
    assert Counter(e.get("result","duplicate_history") for e in compile_report["events"])==compile_report["summary"]
    manifest=json.loads((V2/"patches/upstream/manifest.json").read_text())
    for name,entry in manifest.items():
        assert hashlib.sha256((V2/"patches/upstream"/name).read_bytes()).hexdigest()==entry["diff_sha256"]
    for p in out.rglob("patch-receipt.json"):
        for r in json.loads(p.read_text()):
            entry=manifest[r["patch"]]
            assert r["diff_sha256"]==entry["diff_sha256"] and r["files"]=={n:f["patched_sha256"] for n,f in entry["files"].items()}
    print("PASS: 387 persistent histories per phase; paired patches; 12 mutant detections and 6 silent controls; 48 graphs, 21 differential pairs; 30 event runs; 21 multiwriter histories; diagnostic and mining evidence; patch hashes.")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--extract",type=Path,help="Extract sanitized JSON for inspection instead of verifying")
    args=parser.parse_args()
    if args.extract:
        args.extract.mkdir(parents=True,exist_ok=False); unpack(args.extract)
    else:
        subprocess.run([sys.executable,str(V2/"scripts/protocol_v2_freeze.py"),"verify"],check=True)
        with tempfile.TemporaryDirectory() as tmp: verify(Path(tmp))


if __name__=="__main__":
    main()
