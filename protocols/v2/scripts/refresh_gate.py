"""Native identity/refresh-scope gate. Captures typed graphs; no ownership oracle.

PostgreSQL views stay at r0 while dbt declarations advance deliberately. This is
publisher disagreement, not a claim about the true physical dependency graph.
"""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import sys
import time
from urllib.parse import urlparse

from pilot import ROOT, MODEL_NAMES, expected, run, save

PG_CONNECTION = {'type': 'Postgres', 'username': 'pilot', 'authType': {'password': 'pilot'},
                 'hostPort': '127.0.0.1:5432', 'database': 'fixture'}


def fixtures(out):
    import psycopg2
    conn = psycopg2.connect(host='127.0.0.1', port=5432, dbname='fixture', user='pilot', password='pilot')
    conn.autocommit = True
    with conn.cursor() as c:
        c.execute("select exists(select 1 from pg_namespace where nspname='main')")
        if c.fetchone()[0]:
            raise RuntimeError('Fresh disposable PostgreSQL database required')
        c.execute('create schema main')
        for name in ('a', 'b', 'c'):
            c.execute(f'create table main.{name} (id integer)')
            c.execute(f'insert into main.{name} values (1)')
        sql = 'create view main.out as select * from main.a union all select * from main.b'
        c.execute(sql)
        c.execute('select version()')
        save(out/'postgres-fixture.json', {'view_ddl': sql, 'version': c.fetchone()[0],
             'scope': 'Physical view remains r0 throughout this gate.'})
    conn.close()
    manifests = {}
    for rev, sql in [('r0', "select * from {{ ref('a') }} union all select * from {{ ref('b') }}"),
                     ('r1', "select * from {{ ref('a') }} union all select * from {{ ref('c') }}"),
                     ('empty', 'select 42 as id')]:
        p = out/'projects'/rev
        shutil.copytree(ROOT/'fixtures', p, dirs_exist_ok=True)
        (p/'models/out.sql').write_text("{{ config(materialized='view') }}\n"+sql+'\n')
        (p/'profiles.yml').write_text('''reconciliation_fixture:
  target: dev
  outputs:
    dev:
      type: postgres
      host: 127.0.0.1
      port: 5432
      user: pilot
      password: pilot
      dbname: fixture
      schema: main
      threads: 1
''')
        if run(['dbt','parse','--no-partial-parse','--project-dir',str(p),'--profiles-dir',str(p)],out/'logs'/f'dbt-{rev}.log'):
            raise RuntimeError('Native PostgreSQL dbt fixture compilation failed')
        manifest=p/'target/manifest.json'
        j=json.loads(manifest.read_text());nodes=j['nodes']
        edges={(nodes[d]['name'],n['name']) for n in nodes.values() if n['resource_type']=='model'
               for d in n['depends_on']['nodes'] if d.startswith('model.')}
        if edges!=expected(rev) or j['metadata']['adapter_type']!='postgres':
            raise RuntimeError('Compiler contradicts manual PostgreSQL fixture oracle')
        manifests[rev]=manifest
    return manifests


def execute(recipe, directory, tool):
    save(directory/'recipe.json',recipe)
    code=run([tool,'ingest','-c',str(directory/'recipe.json')],directory/'ingest.log',timeout=300)
    save(directory/'execution.json',{'exit_code':code})
    if code:
        raise RuntimeError(f'Native ingestion failed: {directory}')


def dh_recipe(source, config, server):
    return {'pipeline_name': 'refresh-identity-gate', 'source':{'type':source,'config':config},
            'sink':{'type':'datahub-rest','config':{'server':server,'mode':'SYNC'}}}


def om_recipe(source, config, server, connection=False):
    recipe={'source':{'type':source,'serviceName':'refresh_gate','sourceConfig':{'config':config}},
            'sink':{'type':'metadata-rest','config':{}},'workflowConfig':{'loggerLevel':'INFO',
            'openMetadataServerConfig':{'hostPort':server+'/api','authProvider':'openmetadata',
              'securityConfig':{'jwtToken':'disposable-no-auth'}}}}
    if connection:
        recipe['source']['serviceConnection']={'config':PG_CONNECTION}
    return recipe


def datahub(out, manifests, server):
    from datahub.ingestion.graph.client import DataHubGraph
    from datahub.ingestion.graph.config import DatahubClientConfig
    from datahub.metadata.schema_classes import StatusClass, UpstreamLineageClass
    graph=DataHubGraph(DatahubClientConfig(server=server))
    names={f'urn:li:dataset:(urn:li:dataPlatform:{platform},fixture.main.{n},DEV)':
           {'platform':platform,'name':n} for platform in ('postgres','dbt') for n in MODEL_NAMES}
    if any(graph.exists(urn) for urn in names):
        raise RuntimeError('Fresh disposable catalog required')
    warehouse=dh_recipe('postgres',{'host_port':'127.0.0.1:5432','database':'fixture','username':'pilot',
        'password':'pilot','env':'DEV','schema_pattern':{'allow':['^main$']},'include_view_lineage':True,
        'include_view_column_lineage':False,'profiling':{'enabled':False},'stateful_ingestion':{'enabled':False}},server)
    def snapshot(stage):
        raw,edges={},[]
        for urn, identity in names.items():
            status=graph.get_aspect(urn,StatusClass)
            aspect=graph.get_aspect(urn,UpstreamLineageClass)
            if identity['platform']=='postgres' or stage!='warehouse_r0':
                if status is None or status.removed:
                    raise RuntimeError(f'Expected active native entity: {urn}')
            raw[urn]={'identity':identity,'status':status.to_obj() if status else None,
                      'upstreamLineage':aspect.to_obj() if aspect else None}
            for upstream in aspect.upstreams if aspect else []:
                if upstream.dataset not in names:
                    raise RuntimeError(f'Unrecognized fixture identity {upstream.dataset}')
                edges.append([upstream.dataset,urn])
        return {'typed_edges':sorted(edges),'entities':raw}
    results=[]
    for stage, rev in [('warehouse_r0',None),('dbt_r0','r0'),('dbt_r1','r1'),('warehouse_r0_refresh',None),('dbt_empty','empty')]:
        directory=out/stage
        if rev:
            recipe=dh_recipe('dbt',{'manifest_path':str(manifests[rev]),'target_platform':'postgres','env':'DEV',
               'write_semantics':'OVERRIDE','include_column_lineage':False,'infer_dbt_schemas':False,
               'stateful_ingestion':{'enabled':False}},server)
        else:
            recipe=warehouse
        execute(recipe,directory,'datahub')
        samples=[]
        for _ in range(3):
            samples.append(snapshot(stage));time.sleep(1)
        save(directory/'observations.json',samples)
        if stage=='warehouse_r0':
            gold={(f'urn:li:dataset:(urn:li:dataPlatform:postgres,fixture.main.{s},DEV)',
                   f'urn:li:dataset:(urn:li:dataPlatform:postgres,fixture.main.{t},DEV)')
                  for s,t in expected('r0')}
            if any(set(map(tuple,s['typed_edges']))!=gold for s in samples):
                raise RuntimeError('Native warehouse baseline not established')
        results.append({'stage':stage,'typed_edges':samples[-1]['typed_edges']})
    save(out/'native-results.json',results)


def openmetadata(out, manifests, server):
    from openmetadata_pilot import api, snapshot
    config={'type':'DatabaseMetadata','markDeletedTables':False,'markDeletedSchemas':False,
            'markDeletedDatabases':False,'includeTables':True,'includeViews':True,
            'schemaFilterPattern':{'includes':['^main$']}}
    execute(om_recipe('postgres',config,server,connection=True),out/'metadata_setup','metadata')
    entities={n:api(server,'GET','/tables/name/refresh_gate.fixture.main.'+n) for n in MODEL_NAMES}
    save(out/'registered-entities.json',entities)
    results=[]
    for stage, rev in [('warehouse_r0',None),('dbt_r0','r0'),('dbt_r1','r1'),('warehouse_r0_refresh',None),('dbt_empty','empty')]:
        directory=out/stage
        if rev:
            recipe=om_recipe('dbt',{'type':'DBT','overrideLineage':True,'dbtConfigSource':{
                'dbtConfigType':'local','dbtManifestFilePath':str(manifests[rev])}},server)
        else:
            recipe=om_recipe('postgres-lineage',{'type':'DatabaseLineage','processViewLineage':True,
              'processQueryLineage':False,'processStoredProcedureLineage':False,
              'incrementalLineageProcessing':False,'overrideViewLineage':True,
              'schemaFilterPattern':{'includes':['^main$']}},server,connection=True)
        execute(recipe,directory,'metadata')
        samples=[]
        for _ in range(3):
            edges,raw=snapshot(server,entities)
            samples.append({'edges':sorted(edges),'raw':raw});time.sleep(1)
        save(directory/'observations.json',samples)
        if stage=='warehouse_r0' and any(set(map(tuple,s['edges']))!=expected('r0') for s in samples):
            raise RuntimeError('Native warehouse baseline not established')
        results.append({'stage':stage,'edges':samples[-1]['edges']})
    save(out/'native-results.json',results)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('kind',choices=('datahub','openmetadata'))
    p.add_argument('--server',required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if urlparse(a.server).scheme!='http' or urlparse(a.server).hostname not in ('localhost','127.0.0.1'):
        p.error('Disposable loopback HTTP catalog required')
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
    manifests=fixtures(out)
    save(out/'execution-identity.json',{'github_sha':os.environ.get('GITHUB_SHA'),'python':sys.version,
        'packages':{n:importlib.metadata.version(n) for n in
          (('acryl-datahub','dbt-core','dbt-postgres') if a.kind=='datahub' else
           ('openmetadata-ingestion','dbt-core','dbt-postgres'))},
        'manifest_sha256':{r:hashlib.sha256(f.read_bytes()).hexdigest() for r,f in manifests.items()},
        'scope':'Identity and update-scope probe only. No ownership, recovery or global-current-truth score.'})
    (datahub if a.kind=='datahub' else openmetadata)(out,manifests,a.server)


if __name__=='__main__':
    main()
