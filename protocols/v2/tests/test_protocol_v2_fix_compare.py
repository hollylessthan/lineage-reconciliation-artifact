import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import protocol_v2_fix_compare as fc  # noqa: E402

PATCHED = {'datahub': ['dh-dbt', 'dh-view'], 'openmetadata': ['om-dbt-override', 'om-view']}
CONTROL = {'datahub': ['dh-view-incremental', 'dh-ol'], 'openmetadata': ['om-dbt-default', 'om-ol']}


def write(root, catalog, arm, rep, path, verdicts, admissible=True):
    d = Path(root) / f'e6-{catalog}-{arm}-rep{rep}' / path
    d.mkdir(parents=True)
    (d / 'metamorphic-results.json').write_text(json.dumps({
        'path': path, 'admissible': admissible,
        'relations': [{'relation': k, 'verdict': v} for k, v in verdicts.items()]}))


def full(root, catalogs=('datahub', 'openmetadata'), reps=(1, 2, 3), skip=(), post_mr1b='holds',
         control_post='holds', drop_mr1b=False):
    """Complete frozen-plan fixture; `skip` removes (catalog, path) from both arms."""
    for catalog in catalogs:
        for rep in reps:
            for path in PATCHED[catalog]:
                if (catalog, path) in skip:
                    continue
                pre = {'MR1a': 'holds', 'MR1b': 'violation', 'MR7': 'holds'}
                post = {'MR1a': 'holds', 'MR1b': post_mr1b, 'MR7': 'differs' if 'dbt' in path else 'holds'}
                if drop_mr1b:
                    pre.pop('MR1b')
                    post.pop('MR1b')
                write(root, catalog, 'pre', rep, path, pre)
                write(root, catalog, 'post', rep, path, post)
            for path in CONTROL[catalog]:
                if (catalog, path) in skip:
                    continue
                write(root, catalog, 'pre', rep, path, {'MR4a': 'holds'})
                write(root, catalog, 'post', rep, path, {'MR4a': control_post})


def edit(path, fn):
    d = json.loads(path.read_text())
    fn(d)
    path.write_text(json.dumps(d))


class FixCompareTests(unittest.TestCase):
    def run_compare(self, catalogs=('datahub', 'openmetadata'), **kw):
        with tempfile.TemporaryDirectory() as t:
            full(t, **kw)
            return fc.compare(fc.load(t), catalogs)

    def test_expected_fix_with_entailed_mr7(self):
        rows, issues = self.run_compare()
        self.assertEqual(issues, [])
        self.assertTrue(all(r['met'] for r in rows))

    def test_fix_not_effective(self):
        rows, _ = self.run_compare(post_mr1b='violation')
        self.assertFalse(all(r['met'] for r in rows))

    def test_regression_in_control(self):
        rows, _ = self.run_compare(control_post='violation')
        bad = {(r['path'], r['relation']) for r in rows if not r['met']}
        self.assertEqual(bad, {('dh-view-incremental', 'MR4a'), ('dh-ol', 'MR4a'),
                               ('om-dbt-default', 'MR4a'), ('om-ol', 'MR4a')})

    # Regression tests for the coverage hole: evidence absent from both arms must not pass.
    def test_both_arms_omit_mr1b(self):
        rows, issues = self.run_compare(drop_mr1b=True)
        self.assertTrue(all(r['met'] for r in rows))  # every present relation looks fine...
        self.assertTrue(any('MR1b observed in 0 pairs' in i for i in issues))  # ...coverage does not

    def test_both_arms_omit_control_path(self):
        _, issues = self.run_compare(skip={('openmetadata', 'om-ol')})
        self.assertTrue(any(i.startswith('openmetadata om-ol: 0 admissible pairs') for i in issues))

    def test_both_arms_omit_patched_path(self):
        _, issues = self.run_compare(skip={('datahub', 'dh-view')})
        self.assertTrue(any(i.startswith('datahub dh-view: 0 admissible pairs') for i in issues))

    def test_missing_catalog(self):
        with tempfile.TemporaryDirectory() as t:
            full(t, catalogs=('datahub',))
            _, issues = fc.compare(fc.load(t), ('datahub', 'openmetadata'))
        self.assertTrue(any(i.startswith('openmetadata ') for i in issues))

    def test_too_few_repetitions(self):
        with tempfile.TemporaryDirectory() as t:
            full(t, reps=(1, 2))
            _, issues = fc.compare(fc.load(t))
        self.assertTrue(any('2 admissible pairs < 3' in i for i in issues))

    def test_mr1b_missing_in_one_pair(self):
        with tempfile.TemporaryDirectory() as t:
            full(t)
            for arm in ('pre', 'post'):
                edit(Path(t) / f'e6-datahub-{arm}-rep2' / 'dh-dbt' / 'metamorphic-results.json',
                     lambda d: d.update(relations=[r for r in d['relations'] if r['relation'] != 'MR1b']))
            _, issues = fc.compare(fc.load(t))
        self.assertTrue(any('datahub dh-dbt: MR1b observed in 2 pairs' in i and '[2]' in i for i in issues))

    def test_inadmissible_pair_does_not_count(self):
        with tempfile.TemporaryDirectory() as t:
            full(t)
            edit(Path(t) / 'e6-openmetadata-post-rep3' / 'om-view' / 'metamorphic-results.json',
                 lambda d: d.update(admissible=False))
            _, issues = fc.compare(fc.load(t))
        self.assertTrue(any('om-view: 2 admissible pairs < 3' in i for i in issues))
        self.assertTrue(any('inadmissible arm' in i for i in issues))

    def test_one_arm_missing(self):
        with tempfile.TemporaryDirectory() as t:
            full(t)
            target = Path(t) / 'e6-datahub-post-rep1' / 'dh-ol' / 'metamorphic-results.json'
            target.unlink()
            _, issues = fc.compare(fc.load(t))
        self.assertTrue(any('dh-ol rep1: missing post arm' in i for i in issues))

    def test_cli_exits_nonzero_on_missing_coverage(self):
        with tempfile.TemporaryDirectory() as t:
            full(t, drop_mr1b=True)
            out = subprocess.run([sys.executable, fc.__file__, t], capture_output=True, text=True)
        self.assertEqual(out.returncode, 1)


if __name__ == '__main__':
    unittest.main()
