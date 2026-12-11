"""E1 late-persistence check (protocol-v2 addendum, docs/protocol-v2-e1.md).

Run after metamorphic_native.py has finished every path of a job, against the same
still-running catalog. For each recorded history namespace it waits until at least
--wait-seconds have passed since that history's stable read, re-reads the lineage
with the same stopping rule, and classifies the history as

  persisted     late state equals the original stable state
  changed       late state is stable and differs
  inconclusive  late read did not stabilize or raised an error
  unobserved    the original history had no stable state

It then re-evaluates every relation from the late states and reports verdicts that
differ from the original run. Run it twice per job: --label late after the wait, and
--label restart after the workflow restarts the catalog's server containers.

Labels ending in -index (late-index, restart-index) read the catalog's indexed/graph
layer instead of the authoritative store and compare it with the original
authoritative state. Catalogs without a separate index (Marquez) write a report
marked not_applicable.

Evidence only: the exit status is non-zero solely for harness errors (missing inputs).

Usage:
  python scripts/late_persistence.py --server URL --label late --wait-seconds 600 results/dh-dbt results/dh-view
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import metamorphic_core as core  # noqa: E402
import metamorphic_native as mn  # noqa: E402

PERSISTED, CHANGED, INCONCLUSIVE, UNOBSERVED = 'persisted', 'changed', 'inconclusive', 'unobserved'


def classify(original, late, late_stable, late_error=None):
    """Classify one history. `original` and `late` are edge lists or None."""
    if original is None:
        return UNOBSERVED
    if late_error is not None or not late_stable or late is None:
        return INCONCLUSIVE
    return PERSISTED if sorted(map(list, late)) == sorted(map(list, original)) else CHANGED


def wait_until(deadline, now=time.time, sleep=time.sleep):
    remaining = deadline - now()
    if remaining > 0:
        sleep(remaining)


def late_states(log, label):
    """Map formatted relations-phase history -> late frozenset, or None when not usable."""
    out = {}
    for h in log:
        if h.get('phase') != 'relations':
            continue
        key = tuple(h['history'])
        late = h.get(label, {})
        ok = late.get('class') in (PERSISTED, CHANGED)
        if key in out:
            raise ValueError(f'duplicate relation history: {key}')
        out[key] = frozenset(tuple(e) for e in late['edges']) if ok else None
    return out


def reevaluate(adapter, log, label):
    states = late_states(log, label)
    return core.evaluate(mn.relations_for(adapter), adapter.contract,
                         lambda h: states.get(tuple(core.fmt(h))))


def load(directory: Path):
    return json.loads((directory / 'metamorphic-results.json').read_text())


def deadline(results, wait_seconds):
    """One deadline for the whole job: every history gets at least wait_seconds."""
    stamps = [h['stable_at'] for res in results for h in res['histories'] if 'stable_at' in h]
    return max(stamps) + wait_seconds if stamps else 0


def check_path(directory: Path, res, server, label, wait_seconds, timeout, interval):
    adapter = mn.ADAPTERS[res['path']](server, directory, {})
    state_file = directory / 'adapter-state.json'
    if adapter.state_attrs and not state_file.is_file():
        raise ValueError(f'missing adapter state: {directory}')
    if state_file.exists():
        attrs = json.loads(state_file.read_text())
        if set(attrs) != set(adapter.state_attrs):
            raise ValueError(f'adapter state mismatch: {directory}')
        for k, v in attrs.items():
            setattr(adapter, k, v)
    log = res['histories']
    index = label.endswith('-index')
    if index and type(adapter).read_index is mn.Adapter.read_index:
        report = {'path': res['path'], 'label': label, 'not_applicable': True,
                  'reason': f'{type(adapter).__name__} has no separate index layer'}
        mn.save(directory / f'persistence-{label}.json', report)
        print(json.dumps(report))
        return report
    reader = adapter.read_index if index else adapter.read
    for h in log:
        rec = {'read_at': None, 'delay_s': None, 'edges': None, 'stable': False, 'error': None}
        if h.get('stable') and 'edges' in h and 'stable_at' in h:
            d = directory / 'histories' / h['ns'] / label
            rec['read_started_at'] = time.time()
            try:
                state, steady = mn.stable(lambda: reader(h['ns']), d, seconds=timeout, interval=interval)
                rec.update(edges=sorted(list(e) for e in state), stable=steady)
            except Exception as exc:  # recorded, not hidden
                rec['error'] = repr(exc)
            rec['read_at'] = round(time.time(), 1)
            if 'stable_at' in h:
                rec['delay_s'] = rec['read_started_at'] - h['stable_at']
        original = h.get('edges') if h.get('stable') and 'stable_at' in h else None
        rec['class'] = classify(original, rec['edges'], rec['stable'], rec['error'])
        if label.startswith('late') and rec['class'] in (PERSISTED, CHANGED) and rec['delay_s'] < wait_seconds:
            rec['class'] = INCONCLUSIVE
            rec['error'] = 'minimum delay not met'
        h[label] = rec
    rows = reevaluate(adapter, log, label)
    before = {r['relation']: r['verdict'] for r in res['relations']}
    changes = [{'relation': r['relation'], 'original': before.get(r['relation']), label: r['verdict']}
               for r in rows if r['verdict'] != before.get(r['relation'])]
    counts = {}
    for h in log:
        counts[h[label]['class']] = counts.get(h[label]['class'], 0) + 1
    report = {'path': res['path'], 'label': label, 'layer': 'index' if index else 'authoritative',
              'wait_seconds': wait_seconds, 'timeout': timeout,
              'original_admissible': res.get('admissible', False), 'github_sha': res.get('github_sha'),
              'interpretation': ('protocol-v1 relations; MR1b is a characterization under revised contracts'
                                 if res['path'] == 'dh-dbt' else 'protocol-v1 relations'),
              'interval': interval, 'history_classes': counts, 'verdict_changes': changes,
              'relations': rows, 'histories': log}
    mn.save(directory / f'persistence-{label}.json', report)
    print(json.dumps({'path': res['path'], 'label': label, 'history_classes': counts,
                      'verdict_changes': changes}))
    for h in log:
        print('MMLATE ' + json.dumps({'path': res['path'], 'label': label, 'ns': h['ns'],
                                      'history': h['history'], 'phase': h.get('phase'),
                                      'original': h.get('edges'), **h[label]}))
    for r in rows:
        print('MMLATEREL ' + json.dumps({'path': res['path'], 'label': label, 'rel': r['relation'],
                                         'verdict': r['verdict'], 'original': before.get(r['relation'])}))
    return report


def main():
    p = argparse.ArgumentParser()
    p.add_argument('dirs', nargs='+', type=Path)
    p.add_argument('--server', required=True)
    p.add_argument('--label', required=True, choices=['late', 'restart', 'late-index', 'restart-index'])
    p.add_argument('--wait-seconds', type=float, default=0)
    p.add_argument('--timeout', type=float, default=60)
    p.add_argument('--interval', type=float, default=2.0)
    a = p.parse_args()
    from urllib.parse import urlparse
    url = urlparse(a.server)
    if url.scheme != 'http' or url.hostname not in ('127.0.0.1', 'localhost'):
        p.error('disposable loopback HTTP catalog required')
    if a.wait_seconds < 0 or a.timeout <= 0 or a.interval < 0:
        p.error('invalid timing parameters')
    missing = [d for d in a.dirs if not (d / 'metamorphic-results.json').exists()]
    for d in missing:
        print(f'missing {d}: no metamorphic-results.json (path did not complete)', file=sys.stderr)
    dirs = [d for d in a.dirs if d not in missing]
    if not dirs:
        raise SystemExit('no completed paths to re-read')
    results = [load(d) for d in dirs]
    wait_until(deadline(results, a.wait_seconds))
    for d, res in zip(dirs, results):
        check_path(d, res, a.server, a.label, a.wait_seconds, a.timeout, a.interval)
    if missing:
        raise SystemExit('incomplete path coverage; see diagnostic reports')


if __name__ == '__main__':
    main()
