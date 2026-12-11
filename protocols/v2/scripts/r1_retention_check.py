"""Post-hoc checks on frozen protocol-v1 observations for the IEEE Access R1 revision.

Analysis only; not part of the frozen measurement and runs no catalog.

1. Retention (reviewer R6.3): on Additive paths, the MR4 bound alone is also
   satisfied by full replacement. This checks the stronger accumulation property
   L(<r0, d>) contains L(<r0>) on the MR4a history (d = r1) and, for batch paths,
   the MR4b history (d = empty).
2. Ablation provenance (reviewer R6.6): MR4a/MR4b use the same histories as
   MR1a/MR1b, so the unconditioned comparator can be applied to them. This lists
   the exact path / history pair / outcome behind each of the eight original alarms.
3. Revised assignment: the DataHub dbt empty declaration is Undetermined, so its
   MR1b comparison (protocol-v1 label Replace) becomes an unsupported replacement
   judgment. Its rows are extracted from the same raw logs, giving ten comparisons.

Usage: python scripts/r1_retention_check.py RUN_ID [--cache DIR]
Reads job logs through the GitHub REST API (no workflow is triggered).
"""
import argparse
import hashlib
import json
import os
from collections import Counter

import analyze_protocol as ap
from ablation_from_logs import revision

PATHS = {'dh-view-incremental': 'Additive', 'om-dbt-default': 'Additive',
         'dh-ol-patch': 'Additive', 'om-ol': 'Undetermined',
         'dh-dbt': 'Undetermined (empty declaration; revised)'}
PAIRS = {'MR1a/MR4a': (('r0', 'r1'), ('r1',)), 'MR1b/MR4b': (('r0', 'empty'), ('empty',))}
# Comparisons per path: OpenLineage paths have no MR4b; DataHub dbt contributes only its
# empty-declaration comparison (MR1b), since its nonempty contract remains Replace.
RELS = {'dh-ol-patch': ('MR1a/MR4a',), 'om-ol': ('MR1a/MR4a',), 'dh-dbt': ('MR1b',)}
ASSIGNMENT = {'dh-dbt': 'revised'}


def logs(run_id, cache):
    for j in ap.jobs(run_id):
        m = ap.REP.search(j['name'])
        if not m or j['conclusion'] == 'skipped':
            continue
        f = os.path.join(cache, f"{j['id']}.log") if cache else None
        if f and os.path.exists(f):
            text = open(f).read()
        else:
            text = ap.gh(f"repos/{ap.REPO}/actions/jobs/{j['id']}/logs")
            if f:
                open(f, 'w').write(text)
        yield j, int(m.group(1)), text


def main():
    p = argparse.ArgumentParser()
    p.add_argument('run_id')
    p.add_argument('--cache')
    a = p.parse_args()
    rows = audit(logs(a.run_id, a.cache), a.run_id)
    print(json.dumps(rows, indent=1))


def audit(records, run_id):
    """Fail closed on incomplete or conflicting evidence; preserve full edge identity."""
    obs = {}
    provenance = {}
    for job, rep, text in records:
        name = job['name']
        variant = name.split('/', 1)[-1].strip().replace(f'rep{rep}', '')
        parsed = ap.parse(text)
        for line in text.splitlines():
            i = line.find('MMHIST ')
            if i < 0:
                continue
            r = json.loads(line[i + 7:])
            path = r.get('path')
            if path not in PATHS:
                continue
            if job.get('status') != 'completed':
                raise ValueError(f"incomplete relevant job: {job['id']}")
            if job.get('conclusion') != 'success':
                # A job fails when any of its paths trips the integrity gate. Accept the
                # job only if that failure is attributable to a different, inadmissible path.
                others = [q for q in parsed if q != path and not ap.admissible(parsed[q])[0]]
                if not others:
                    raise ValueError(f"unsuccessful relevant job: {job['id']}")
            if not ap.admissible(parsed[path])[0]:
                raise ValueError(f"inadmissible path: {path}, job {job['id']}")
            if 'error' in r or not r.get('stable') or 'edges' not in r:
                raise ValueError(f"invalid history: {path}, job {job['id']}")
            history = tuple(revision(s) for s in r['history'])
            if None in history:
                continue
            key = (path, variant, rep, history)
            edges = frozenset(tuple(e) for e in r['edges'])
            if key in obs and (obs[key] != edges or provenance[key]['job_id'] != job['id']):
                raise ValueError(f"conflicting duplicate history: {key}")
            obs[key] = edges
            provenance[key] = {'run_id': str(run_id), 'job_id': job['id'],
                               'log_sha256': hashlib.sha256(text.encode()).hexdigest()}
    groups = {(p, v) for p, v, _, _ in obs}
    expected = Counter({'dh-ol-patch': 2, 'dh-view-incremental': 1,
                        'om-dbt-default': 1, 'om-ol': 2, 'dh-dbt': 2})
    if Counter(p for p, _ in groups) != expected:
        raise ValueError(f"unexpected path/version coverage: {groups}")
    rows = []
    for path, variant in sorted(groups):
        for rel in RELS.get(path, tuple(PAIRS)):
            h1, h2 = PAIRS['MR1b/MR4b' if rel == 'MR1b' else rel]
            for rep in (1, 2, 3):
                keys = [(path, variant, rep, h) for h in (h1, h2, ('r0',))]
                if any(k not in obs for k in keys):
                    raise ValueError(f"missing required histories: {keys}")
                a1, a2, base = (obs[k] for k in keys)
                rows.append({'path': path, 'variant': variant, 'contract': PATHS[path],
                             'assignment': ASSIGNMENT.get(path, 'original'), 'pair': rel, 'rep': rep, 'H1': sorted(a1), 'H2': sorted(a2),
                             'unconditioned': 'alarm' if a1 != a2 else 'agree',
                             'retains_r0': (base <= a1) if path not in ASSIGNMENT else None,
                             'source': [provenance[k] for k in keys]})
    if len(rows) != 30:
        raise ValueError(f"expected 30 comparisons (10 x 3 repetitions), got {len(rows)}")
    return rows


if __name__ == '__main__':
    main()
