"""Read-only recomputation from archived native responses, independent of collectors."""
import argparse
import hashlib
import json
from pathlib import Path

GOLD = {'r0': {('a', 'out'), ('b', 'out')}, 'r1': {('a', 'out'), ('c', 'out')}, 'empty': set()}
NAMES = {'a', 'b', 'c', 'out'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text())


def closure(edges, root, upstream):
    found = {root}
    while True:
        expanded = found | {a if upstream else b for a, b in edges
                            if (b if upstream else a) in found}
        if expanded == found:
            return sorted(found - {root})
        found = expanded


def dh_edges(sample):
    raw = sample['aspects']
    require(len(raw) == 4, 'Incomplete entity readback')
    edges = set()
    for urn, aspects in raw.items():
        name = urn.split('fixture.main.')[1].split(',')[0]
        env = urn.rsplit(',', 1)[1][:-1]
        require(urn == f'urn:li:dataset:(urn:li:dataPlatform:dbt,fixture.main.{name},{env})',
                'Wrong DataHub model projection')
        require(name in NAMES and aspects['status']['removed'] is False, 'Inactive entity')
        upstreams = (aspects['upstreamLineage'] or {}).get('upstreams', [])
        for item in upstreams:
            matches = [n for n in NAMES for platform in ('dbt', 'duckdb')
                       if item['dataset'] == f'urn:li:dataset:(urn:li:dataPlatform:{platform},fixture.main.{n},{env})']
            require(len(matches) == 1, 'Unknown upstream')
            edges.add((matches[0], name))
    require({u.split('fixture.main.')[1].split(',')[0] for u in raw} == NAMES, 'Missing model')
    return edges


def om_edges(sample, entities):
    ids = {v['id']: k for k, v in entities.items()}
    require(set(sample['raw']) == NAMES and set(ids.values()) == NAMES, 'Incomplete model set')
    edges = set()
    for name, raw in sample['raw'].items():
        require(raw['table']['id'] == entities[name]['id'] and not raw['table'].get('deleted'), 'Inactive table')
        require(raw['lineage']['entity']['id'] == entities[name]['id'], 'Wrong lineage root')
        for edge in raw['lineage']['upstreamEdges'] or []:
            a, b = edge['fromEntity'], edge['toEntity']
            require(a in ids and b == entities[name]['id'], 'Unknown or wrongly directed edge')
            edges.add((ids[a], ids[b]))
    return edges


def check_samples(samples, kind, entities=None, environment=None):
    require(len(samples) >= 3, 'Too few observations')
    previous = -1
    for sample in samples:
        require(sample['elapsed_seconds'] >= previous, 'Nonmonotonic observation times')
        previous = sample['elapsed_seconds']
        edges = dh_edges(sample) if kind == 'datahub' else om_edges(sample, entities)
        if kind == 'datahub' and environment is not None:
            require(set(sample['aspects']) == {
                f'urn:li:dataset:(urn:li:dataPlatform:dbt,fixture.main.{n},{environment})'
                for n in NAMES}, 'Readback environment does not match recipe')
        require(sorted(map(list, edges)) == sample['edges'], 'Raw edges disagree with listed edges')


def check(directory, result, wanted, kind, entities=None, environment=None):
    samples = read(directory / 'observations.json')
    check_samples(samples, kind, entities, environment)
    edges = set(map(tuple, samples[-1]['edges']))
    require(result['exact'] == (edges == wanted), 'Incorrect exact score')
    require(result['extra'] == sorted(map(list, edges - wanted)), 'Incorrect extras')
    require(result['missing'] == sorted(map(list, wanted - edges)), 'Incorrect missing')
    require(result['observed_edges'] == samples[-1]['edges'], 'Summary does not match last read')
    stable = all(set(map(tuple, s['edges'])) == wanted for s in samples[-3:])
    require(result['stable_exact'] == stable, 'Incorrect convergence score')
    require(stable or samples[-1]['elapsed_seconds'] >= 60, 'Nonconvergence window shorter than 60 seconds')
    require(result['elapsed_seconds'] == samples[-1]['elapsed_seconds'], 'Elapsed time mismatch')
    correct = 0
    require({(q['root'], q['direction']) for q in result['queries']} ==
            {(n, d) for n in NAMES for d in ('upstream', 'downstream')}, 'Missing query')
    for q in result['queries']:
        upstream = q['direction'] == 'upstream'
        actual, gold = closure(edges, q['root'], upstream), closure(wanted, q['root'], upstream)
        require(q['observed'] == actual and q['expected'] == gold, 'Incorrect query answers')
        correct += actual == gold
    require(result['query_matches'] == correct and result['query_total'] == 8, 'Query count mismatch')
    return len(samples)


def audit(root, kind):
    identity = read(root / 'execution-identity.json')
    # Confirm the saved native inputs, rather than trusting only graph summaries.
    for revision in ('r0', 'r1', 'empty'):
        manifest_path = root / 'projects' / revision / 'target/manifest.json'
        require(hashlib.sha256(manifest_path.read_bytes()).hexdigest() ==
                identity['manifest_sha256'][revision], 'Compiler artifact hash mismatch')
        manifest = read(manifest_path)
        nodes = manifest['nodes']
        models = {key: node for key, node in nodes.items() if node['resource_type'] == 'model'}
        require({n['name'] for n in models.values()} == NAMES and len(models) == 4,
                'Compiler artifact has wrong model identities')
        edges = {(nodes[parent]['name'], node['name']) for node in models.values()
                 for parent in node['depends_on']['nodes'] if parent.startswith('model.')}
        require(edges == GOLD[revision], 'Compiler artifact contradicts manual oracle')
    omitted_path = root / 'projects/omitted/manifest.json'
    require(hashlib.sha256(omitted_path.read_bytes()).hexdigest() ==
            identity['manifest_sha256']['omitted'], 'Omitted artifact hash mismatch')
    require({n['name'] for n in read(omitted_path)['nodes'].values()
             if n['resource_type'] == 'model'} == NAMES - {'out'}, 'Wrong omission fault')
    require(not (root / 'projects/missing/manifest.json').exists(), 'Missing-file fault is present')
    count = 0
    if kind == 'datahub':
        rows = read(root / 'settings-results.json')
        require({r['mode'] for r in rows} == {'default', 'override', 'nonincremental', 'stateful', 'combined'} and len(rows) == 5, 'Missing config')
        for row in rows:
            for stage, rev in [('initial', 'r0'), ('replacement', 'r1'), ('empty', 'empty'), ('empty_retry', 'empty')]:
                recipe = read(root / row['mode'] / stage / 'recipe.json')
                require(recipe['source']['type'] == 'dbt' and recipe['sink']['type'] == 'datahub-rest', 'Wrong native path')
                cfg = recipe['source']['config']
                require(cfg['manifest_path'].endswith(f'/projects/{rev}/target/manifest.json'), 'Wrong native input recipe')
                require(cfg['env'] == row['environment'], 'Wrong environment recipe')
                require(cfg['stateful_ingestion']['enabled'] == (row['mode'] in ('stateful', 'combined')),
                        'Wrong stateful setting')
                require(cfg.get('write_semantics', 'PATCH') == ('OVERRIDE' if row['mode'] in ('override', 'combined') else 'PATCH'),
                        'Wrong write setting')
                require(cfg.get('incremental_lineage', True) == (row['mode'] not in ('nonincremental', 'combined')),
                        'Wrong incremental setting')
                count += check(root / row['mode'] / stage, row['stages'][stage], GOLD[rev], kind,
                               environment=row['environment'])
                require(read(root / row['mode'] / stage / 'execution.json')['exit_code'] == 0, 'Failed native ingest')
            count += check(root / row['mode'] / 'explicit_clear', row['explicit_clear'], set(), kind,
                           environment=row['environment'])
            require(row['explicit_clear']['stable_exact'], 'Clear control failed')
    else:
        rows = read(root / 'native-results.json')
        cases = {'replacement', 'last_dependency_removed', 'explicit_missing_manifest', 'unreported_omission', 'stale_artifact_replay', 'interrupted_delivery'}
        require(len(rows) == 12 and {(r['mode'], r['case']) for r in rows} ==
                {(m, c) for m in ('default', 'override') for c in cases}, 'Missing trace')
        for row in rows:
            d = root / row['mode'] / row['case']
            entities = read(d / 'registered-entities.json')
            service = entities['out']['fullyQualifiedName'].split('.')[0]
            require(all(e['fullyQualifiedName'] == f'{service}.fixture.main.{name}'
                        for name, e in entities.items()), 'Wrong registered fixture identities')
            for stage in ('initial', 'advance', 'changed', 'recovery'):
                recipe_path = d / stage / 'recipe.json'
                if recipe_path.exists():
                    recipe = read(recipe_path)
                    require(recipe['source']['type'] == 'dbt' and recipe['sink']['type'] == 'metadata-rest', 'Wrong native path')
                    require(recipe['source']['serviceName'] == service, 'Wrong fixture service')
                    cfg = recipe['source']['sourceConfig']['config']
                    require(cfg.get('overrideLineage', False) == (row['mode'] == 'override'), 'Wrong override recipe')
                    changed_revisions = {'replacement': 'r1', 'last_dependency_removed': 'empty',
                        'explicit_missing_manifest': 'missing', 'unreported_omission': 'omitted',
                        'stale_artifact_replay': 'r0', 'interrupted_delivery': 'r1'}
                    rev = ('r0' if stage == 'initial' else 'r1' if stage == 'advance' else
                           changed_revisions[row['case']] if stage == 'changed' else
                           'empty' if row['case'] == 'last_dependency_removed' else 'r1')
                    suffix = f'/projects/{rev}/' + ('manifest.json' if rev in ('missing', 'omitted') else 'target/manifest.json')
                    require(cfg['dbtConfigSource']['dbtManifestFilePath'].endswith(suffix), 'Wrong native input recipe')
            initial = read(d / 'initial' / 'observations.json')
            check_samples(initial, kind, entities)
            require(all(om_edges(s, entities) == GOLD['r0'] for s in initial[-3:]), 'Incorrect initial state')
            count += len(initial)
            if row.get('not_established'):
                require(row['case'] == 'stale_artifact_replay', 'Unexpected exclusion')
                advanced = read(d / 'advance' / 'observations.json')
                check_samples(advanced, kind, entities)
                require(advanced[-1]['elapsed_seconds'] >= 60 and om_edges(advanced[-1], entities) != GOLD['r1'], 'Invalid exclusion')
                count += len(advanced)
                continue
            case = row['case']
            wanted = GOLD['r0' if case in ('explicit_missing_manifest', 'interrupted_delivery') else
                          'empty' if case == 'last_dependency_removed' else 'r1']
            count += check(d / 'changed', row['changed'], wanted, kind, entities)
            count += check(d / 'recovery', row['recovery'], GOLD['empty' if case == 'last_dependency_removed' else 'r1'], kind, entities)
            require(row['recovery_exit_code'] == 0, 'Recovery ingest failed')
            require((row['changed_exit_code'] != 0) if case in ('explicit_missing_manifest', 'interrupted_delivery') else (row['changed_exit_code'] == 0), 'Unexpected child exit')
            if case == 'stale_artifact_replay':
                advanced = read(d / 'advance' / 'observations.json')
                check_samples(advanced, kind, entities)
                require(all(om_edges(s, entities) == GOLD['r1'] for s in advanced[-3:]), 'Replay starts from incorrect graph')
                count += len(advanced)
            if case == 'interrupted_delivery':
                cut = read(d / 'changed' / 'interruption.json')
                require(cut['target_blocked'] and cut['child_return_code'] == -9 and
                        any(200 <= w['status'] < 300 for w in cut['forwarded_writes']), 'Invalid interruption')
            if case == 'last_dependency_removed':
                count += check(d / 'explicit_clear', row['explicit_clear'], set(), kind, entities)
                require(row['explicit_clear']['stable_exact'], 'Clear control failed')
    print(f'{kind}: {len(rows)} rows, {count} native readback samples verified')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('kind', choices=('datahub', 'openmetadata'))
    p.add_argument('root', type=Path)
    a = p.parse_args()
    audit(a.root, a.kind)
