"""Rebuild per-path result files from GitHub Actions job logs.

Artifacts are not downloadable from every analysis environment, but job logs are.
metamorphic_native.py prints, on stdout and in order, MMHIST (one per history), MMREL
(one per relation), MMCAL (calibration) and MMORACLE (fresh-state checks) for each path.
The 'Harness integrity gate failed' message goes to stderr, which GitHub can interleave
out of order, so the gate verdict is re-derived per path from the stdout markers using
the harness's own rules. A gate message with no derivable failure, or a derived failure
with no gate message, is recorded as `log_inconsistent` so the analyses fail closed.
This rebuilds <artifact>/<path>/metamorphic-results.json with `path`, `relations`,
`admissible` and `integrity_failures`, in the layout the E6 and E8 analyses read.

  python scripts/results_from_logs.py RUN_ID OUT_DIR --kind e6|e8

Job names map to artifact names: "datahub (pre, 1)" -> e6-datahub-pre-rep1,
"openmetadata (om-m1-..., 2, paths)" -> e8-openmetadata-om-m1-...-rep2. A job that
printed no relations produces no directory, so coverage checks see it as missing.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

# Must match the exempt tuple in metamorphic_native.main (checked by a test).
EXEMPT = ('inputs_in_start', 'inputs_omitted_complete', 'inputs_in_complete', 'matched_inputs_in_complete',
          'start_only')
JOB = re.compile(r'^(datahub|openmetadata) \(([^,]+), (\d+)(?:, .*)?\)$')
STAMP = re.compile(r'^\S+Z ')


def gh(path):
    return subprocess.run(['gh', 'api', path], capture_output=True, text=True, check=True).stdout


def derive(d):
    """Re-derive the harness integrity failures for one path from its stdout markers."""
    failures = []
    cal = d['calibration']
    if cal is None:
        failures.append('calibration skipped or not logged')
    elif cal.get('false_alarms'):
        failures.append('calibration inconsistent')
    if any(h.get('error') or not h.get('stable', False) for h in d['histories']):
        failures.append('history execution failed or did not stabilize')
    if any(r['verdict'] in ('not_testable', 'control_failed') for r in d['relations']):
        failures.append('required relation/control not testable or failed')
    for o in d['oracle']:
        step = o['history'][0]
        if not any(step.endswith(':' + x) for x in EXEMPT) and not o['match'] and o['expected']:
            failures.append(f'fresh-state oracle mismatch for {step}')
            break
    return failures


def parse(log):
    """Return {path: {'relations', 'integrity_failures', 'gate_messages', ...}}."""
    paths, gate = {}, []

    def entry(path):
        return paths.setdefault(path, {'relations': [], 'histories': [], 'oracle': [], 'calibration': None})
    for raw in log.splitlines():
        line = STAMP.sub('', raw)
        if line.startswith('MMREL '):
            r = json.loads(line[6:])
            entry(r['path'])['relations'].append({'relation': r['rel'], 'verdict': r['verdict']})
        elif line.startswith('MMHIST '):
            r = json.loads(line[7:])
            entry(r['path'])['histories'].append(r)
        elif line.startswith('MMCAL '):
            r = json.loads(line[6:])
            entry(r['path'])['calibration'] = r
        elif line.startswith('MMORACLE '):
            r = json.loads(line[9:])
            entry(r['path'])['oracle'].append(r)
        elif line.startswith('Harness integrity gate failed:'):
            gate.append(line.split(':', 1)[1].strip())
    out = {}
    for path, d in paths.items():
        if not d['relations']:
            continue
        out[path] = {'relations': d['relations'], 'integrity_failures': derive(d)}
    derived = sorted(f for v in out.values() for f in v['integrity_failures'])
    logged = sorted(f for g in gate for f in g.split('; '))
    if derived != logged:
        for v in out.values():
            v['integrity_failures'].append(f'log_inconsistent: gate messages {logged} vs derived {derived}')
    return out


def rebuild(run_id, out, kind, repo='hollylessthan/lineage-reconciliation-study'):
    jobs = json.loads(gh(f'repos/{repo}/actions/runs/{run_id}/jobs?per_page=100'))['jobs']
    written = []
    for job in jobs:
        m = JOB.match(job['name'])
        if not m:
            continue
        catalog, arm, rep = m.groups()
        artifact = f'{kind}-{catalog}-{arm}-rep{rep}'
        for path, data in parse(gh(f'repos/{repo}/actions/jobs/{job["id"]}/logs')).items():
            d = Path(out) / artifact / path
            d.mkdir(parents=True, exist_ok=True)
            (d / 'metamorphic-results.json').write_text(json.dumps({
                'path': path, 'relations': data['relations'],
                'admissible': not data['integrity_failures'],
                'integrity_failures': data['integrity_failures'],
                'source': {'run': run_id, 'job': job['id'], 'job_name': job['name'],
                           'conclusion': job['conclusion']}}, indent=2))
            written.append(f'{artifact}/{path}')
    return written


def main():
    p = argparse.ArgumentParser()
    p.add_argument('run_id')
    p.add_argument('out', type=Path)
    p.add_argument('--kind', required=True, choices=['e6', 'e8'])
    a = p.parse_args()
    for w in rebuild(a.run_id, a.out, a.kind):
        print(w)


if __name__ == '__main__':
    main()
