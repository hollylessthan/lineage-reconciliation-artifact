"""E6: compare pre- and post-fix relation verdicts from downloaded artifacts.

  gh run download RUN_ID -D /tmp/e6
  python scripts/protocol_v2_fix_compare.py /tmp/e6

Artifacts are named e6-<catalog>-<arm>-rep<N>, each holding <path>/metamorphic-results.json.
For each catalog, path and relation it reports the verdicts per repetition in each arm.
Expectations (docs/protocol-v2-fixes.md):
  * targeted: MR1b on the patched paths changes from violation to holds in every admissible pair;
  * no regression: every other relation, and every relation on the control paths, keeps its verdict.
A pair counts only when both arms are admissible for that path and repetition.

Coverage is checked against the frozen plan, not against what happens to be present:
every required catalog must contribute every patched and control path, each with at
least --min-pairs admissible pairs, and MR1b must be observed in every admissible pair
of every patched path. Missing coverage is an issue (non-zero exit), never a pass.
"""
import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

TARGETED = {'datahub': {'dh-dbt', 'dh-view'}, 'openmetadata': {'om-dbt-override', 'om-view'}}
# MR7 compares an omitted dependency key with an explicit empty declaration. Once an
# explicit empty declaration withdraws edges, the two histories can legitimately differ
# on patched dbt paths (P17); the change is reported, not counted as a regression.
ENTAILED = {'MR7'}
CONTROLS = {'datahub': {'dh-view-incremental', 'dh-ol'}, 'openmetadata': {'om-dbt-default', 'om-ol'}}
REQUIRED = {c: TARGETED[c] | CONTROLS[c] for c in TARGETED}
TARGET_RELATION = 'MR1b'
NAME = re.compile(r'^e6-(datahub|openmetadata)-(pre|post)-rep(\d+)$')


def load(root):
    runs = {}
    for f in sorted(Path(root).glob('*/*/metamorphic-results.json')):
        m = NAME.match(f.parent.parent.name)
        if not m:
            raise ValueError(f'unexpected artifact name: {f.parent.parent.name}')
        catalog, arm, rep = m.group(1), m.group(2), int(m.group(3))
        data = json.loads(f.read_text())
        key = (catalog, data['path'], arm, rep)
        if key in runs:
            raise ValueError(f'duplicate result: {key}')
        runs[key] = data
    if not runs:
        raise ValueError(f'no e6 results under {root}')
    return runs


def coverage(pairs, admissible, catalogs, min_pairs):
    """Issues for required paths/relations that lack enough admissible pairs."""
    issues = []
    for catalog in catalogs:
        for path in sorted(REQUIRED[catalog]):
            reps = admissible.get((catalog, path), set())
            if len(reps) < min_pairs:
                issues.append(f'{catalog} {path}: {len(reps)} admissible pairs < {min_pairs} (required path)')
            if path in TARGETED[catalog]:
                seen = {r for r, _, _ in pairs.get((catalog, path, TARGET_RELATION), [])}
                missing = sorted(reps - seen)
                if missing or len(seen) < min_pairs:
                    issues.append(f'{catalog} {path}: {TARGET_RELATION} observed in {len(seen)} pairs '
                                  f'(missing reps {missing}); required in every admissible pair')
    return issues


def compare(runs, catalogs=('datahub', 'openmetadata'), min_pairs=3):
    unknown = sorted(set(catalogs) - set(REQUIRED))
    if unknown or not catalogs:
        raise ValueError(f'unknown or empty catalog list: {unknown}')
    pairs = defaultdict(list)
    admissible = defaultdict(set)
    issues = []
    for (catalog, path, arm, rep), data in runs.items():
        if arm != 'pre':
            continue
        post = runs.get((catalog, path, 'post', rep))
        if post is None:
            issues.append(f'{catalog} {path} rep{rep}: missing post arm')
            continue
        if not (data.get('admissible') and post.get('admissible')):
            issues.append(f'{catalog} {path} rep{rep}: inadmissible arm (diagnostic only)')
            continue
        before = {r['relation']: r['verdict'] for r in data['relations']}
        after = {r['relation']: r['verdict'] for r in post['relations']}
        if set(before) != set(after):
            issues.append(f'{catalog} {path} rep{rep}: relation sets differ')
            continue
        if not before:
            issues.append(f'{catalog} {path} rep{rep}: no relations recorded')
            continue
        admissible[catalog, path].add(rep)
        for rel in sorted(before):
            pairs[catalog, path, rel].append((rep, before[rel], after[rel]))
    for (catalog, path, arm, rep) in runs:
        if arm == 'post' and (catalog, path, 'pre', rep) not in runs:
            issues.append(f'{catalog} {path} rep{rep}: missing pre arm')
    rows = []
    for (catalog, path, rel), obs in sorted(pairs.items()):
        targeted = path in TARGETED[catalog] and rel == 'MR1b'
        if targeted:
            ok = all(b == 'violation' and a == 'holds' for _, b, a in obs)
            expectation = 'violation -> holds'
        elif path in TARGETED[catalog] and rel in ENTAILED:
            ok = all(b == a or (b == 'holds' and a == 'differs') for _, b, a in obs)
            expectation = 'unchanged, or holds -> differs (entailed, P17)'
        else:
            ok = all(b == a for _, b, a in obs)
            expectation = 'unchanged'
        rows.append({'catalog': catalog, 'path': path, 'relation': rel, 'expectation': expectation,
                     'pairs': len(obs), 'met': ok,
                     'observed': [f'rep{r}: {b} -> {a}' for r, b, a in sorted(obs)]})
    for r in rows:
        if r['pairs'] < min_pairs:
            issues.append(f"{r['catalog']} {r['path']} {r['relation']}: {r['pairs']} admissible pairs < {min_pairs}")
    issues += coverage(pairs, admissible, catalogs, min_pairs)
    return rows, issues


def main():
    p = argparse.ArgumentParser()
    p.add_argument('root', type=Path)
    p.add_argument('--min-pairs', type=int, default=3)
    p.add_argument('--catalogs', default='datahub,openmetadata', help='catalogs the frozen plan requires')
    a = p.parse_args()
    rows, issues = compare(load(a.root), tuple(a.catalogs.split(',')), a.min_pairs)
    print('| Catalog | Path | Relation | Expected | Pairs | Met | Observed |')
    print('|---|---|---|---|---:|---|---|')
    for r in rows:
        print(f"| {r['catalog']} | {r['path']} | {r['relation']} | {r['expectation']} | {r['pairs']} | "
              f"{'yes' if r['met'] else 'NO'} | {'; '.join(r['observed'])} |")
    for i in issues:
        print(i)
    if issues or not rows or not all(r['met'] for r in rows):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
