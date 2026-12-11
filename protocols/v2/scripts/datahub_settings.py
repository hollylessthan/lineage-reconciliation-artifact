"""Milestone 1: native dbt settings and explicit empty-aspect positive control."""
import argparse
import hashlib
import importlib.metadata
import os
from pathlib import Path
from urllib.parse import urlparse

from pilot import build_fixtures, expected, ingest, observe, save, MODEL_NAMES, CASE_ENVS


def main():
    from datahub.ingestion.graph.client import DataHubGraph
    from datahub.ingestion.graph.config import DatahubClientConfig
    from datahub.emitter.mcp import MetadataChangeProposalWrapper
    from datahub.metadata.schema_classes import UpstreamLineageClass
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--server', required=True)
    args = p.parse_args()
    if urlparse(args.server).hostname not in ('localhost', '127.0.0.1') or urlparse(args.server).scheme != 'http':
        p.error('Disposable loopback HTTP server required')
    out = args.output.resolve()
    manifests = build_fixtures(out)
    graph = DataHubGraph(DatahubClientConfig(server=args.server))
    save(out / 'execution-identity.json', {'github_sha': os.environ.get('GITHUB_SHA'),
         'client': importlib.metadata.version('acryl-datahub'),
         'manifest_sha256': {r: hashlib.sha256(f.read_bytes()).hexdigest()
                             for r, f in manifests.items() if f.exists()}})
    results = []
    for mode, env in zip(('default', 'override', 'nonincremental', 'stateful', 'combined'), CASE_ENVS):
        d = out / mode
        if any(graph.exists(f'urn:li:dataset:(urn:li:dataPlatform:dbt,fixture.main.{n},{env})') for n in MODEL_NAMES):
            raise RuntimeError('Fresh disposable server required')
        row = {'mode': mode, 'environment': env, 'stages': {}}
        for stage, revision in [('initial', 'r0'), ('replacement', 'r1'),
                                ('empty', 'empty'), ('empty_retry', 'empty')]:
            code = ingest(manifests[revision], env, mode, d / stage, args.server)
            if code:
                raise RuntimeError(f'Native ingest failed: {mode}/{stage}')
            row['stages'][stage] = observe(graph, env, expected(revision), d / stage, seconds=60)
            if stage == 'initial' and not row['stages'][stage]['stable_exact']:
                raise RuntimeError('Cannot establish correct initial graph')
        # Intervention is deliberately separate from native connector results.
        urn = f'urn:li:dataset:(urn:li:dataPlatform:dbt,fixture.main.out,{env})'
        mcp = MetadataChangeProposalWrapper(entityUrn=urn, aspect=UpstreamLineageClass(upstreams=[]))
        save(d / 'explicit_clear' / 'request.json', mcp.to_obj())
        graph.emit_mcp(mcp)
        row['explicit_clear'] = observe(graph, env, set(), d / 'explicit_clear', seconds=60)
        if not row['explicit_clear']['stable_exact']:
            raise RuntimeError('Explicit empty-aspect control failed')
        results.append(row)
        save(out / 'settings-results.json', results)


if __name__ == '__main__':
    main()
