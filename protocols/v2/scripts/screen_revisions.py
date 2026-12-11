"""Screen real Git history for literal dbt reference changes; not a gold oracle.

This program never executes repository code. Candidates require compilation and
manual audit before becoming benchmark cases. Use the Jinja AST
parser rather than regex matching comments or dynamic Jinja text.
"""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import subprocess


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), *args], check=True,
                          capture_output=True, text=True, timeout=45).stdout


def references(sql):
    from jinja2 import Environment, nodes
    ast = Environment(extensions=['jinja2.ext.do', 'jinja2.ext.loopcontrols']).parse(sql)
    refs = set()
    for call in ast.find_all(nodes.Call):
        if not isinstance(call.node, nodes.Name) or call.node.name not in ('ref', 'source'):
            continue
        if not all(isinstance(arg, nodes.Const) and isinstance(arg.value, str) for arg in call.args):
            continue  # Dynamic references are outside this selection screen, never gold.
        args = [arg.value for arg in call.args]
        if call.node.name == 'source' and len(args) == 2:
            refs.add(('source', args[0], args[1], ''))
        elif call.node.name == 'ref' and len(args) in (1, 2):
            version = next((kw.value.value for kw in call.kwargs
                            if kw.key in ('version', 'v') and isinstance(kw.value, nodes.Const)), '')
            refs.add(('ref', args[0] if len(args) == 2 else '', args[-1], str(version)))
    return refs


def screen(name, repo, limit, commits):
    head = git(repo, 'rev-parse', 'HEAD').strip()
    history = git(repo, 'log', '--first-parent', f'-n{commits}', '--format=%H %P',
                  head, '--', 'models').splitlines()
    chosen, exclusions = [], []
    for line in history:
        ids = line.split()
        if len(ids) < 2:
            continue
        child, parent = ids[:2]
        paths = git(repo, 'diff', '--name-only', '--diff-filter=AMDR', parent, child,
                    '--', 'models').splitlines()
        for path in sorted(p for p in paths if p.endswith('.sql')):
            old_exists = subprocess.run(['git','-C',str(repo),'cat-file','-e',f'{parent}:{path}'],capture_output=True).returncode == 0
            new_exists = subprocess.run(['git','-C',str(repo),'cat-file','-e',f'{child}:{path}'],capture_output=True).returncode == 0
            before = git(repo, 'show', f'{parent}:{path}') if old_exists else ''
            after = git(repo, 'show', f'{child}:{path}') if new_exists else ''
            try:
                old, new = references(before), references(after)
            except Exception as exc:
                exclusions.append({'commit': child, 'path': path,
                    'reason': 'static_extractor_cannot_resolve', 'detail': str(exc)[:300]})
                continue
            if old == new:
                continue
            chosen.append({'repository': name, 'parent': parent, 'commit': child,
                'path': path, 'change_kind': ('modified' if old_exists and new_exists else 'added' if new_exists else 'deleted'),
                'before_refs': sorted(old), 'after_refs': sorted(new),
                'added': sorted(new-old), 'removed': sorted(old-new),
                'before_sha256': hashlib.sha256(before.encode()).hexdigest(),
                'after_sha256': hashlib.sha256(after.encode()).hexdigest(),
                'commit_url': f'https://github.com/{name}/commit/{child}',
                'status': 'candidate_requires_native_dbt_parse_and_manual_audit'})
            break  # One candidate per commit, independent of the number of changed models.
        if len(chosen) >= limit:
            break
    return {'repository': name, 'head': head, 'history_limit': commits,
            'history_entries_available': len(history), 'candidates': chosen,
            'exclusions': exclusions}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--repo', action='append', required=True, help='owner/repo=/local/path')
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--per-repo', type=int, default=4)
    p.add_argument('--max-commits', type=int, default=300)
    a = p.parse_args()
    if a.per_repo < 1 or a.max_commits < 1:
        p.error('Limits must be positive')
    repos = []
    for arg in a.repo:
        name, path = arg.split('=', 1)
        repos.append(screen(name, Path(path).resolve(), a.per_repo, a.max_commits))
    result = {'method': 'deterministic_first_parent_literal_reference_change_screen',
        'parser': {'package': 'Jinja2', 'version': importlib.metadata.version('Jinja2')},
        'limits': 'SQL files under models/, including additions/deletions (not renames as semantic continuity); static refs are selection evidence, not compiler-validated lineage. No repository code executed.',
        'repositories': repos}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({r['repository']: len(r['candidates']) for r in repos}))


if __name__ == '__main__':
    main()
