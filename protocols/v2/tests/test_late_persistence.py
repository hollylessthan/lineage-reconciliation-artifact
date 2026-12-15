import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

import late_persistence as lp  # noqa: E402
import metamorphic_core as core  # noqa: E402
import metamorphic_native as mn  # noqa: E402

GRAPHS = {'r0': {('a', 'out'), ('b', 'out')}, 'r1': {('a', 'out'), ('c', 'out')}, 'empty': set()}


def replay(history, skip_empty):
    state = set()
    for step in history:
        if step[0] == 'clear':
            state = set()
        elif step[0] == 'rev' and not (skip_empty and not GRAPHS[step[1]]):
            state = set(GRAPHS[step[1]])
    return state


class FakeCatalog(mn.Adapter):
    """Replace path that skips empty declarations; optionally 'repairs' them later."""
    supports_clear = True
    repaired = False
    state_attrs = ('hist',)

    def __init__(self, *a):
        super().__init__(*a)
        self.hist = {}

    def read(self, ns):
        h = [tuple(s.split(':')) for s in self.hist[ns]]
        return replay(h, skip_empty=not self.repaired), {}


class Classify(unittest.TestCase):
    def test_classes(self):
        self.assertEqual(lp.classify(None, [['a', 'out']], True), lp.UNOBSERVED)
        self.assertEqual(lp.classify([['a', 'out']], [['a', 'out']], True), lp.PERSISTED)
        self.assertEqual(lp.classify([['a', 'out']], [], True), lp.CHANGED)
        self.assertEqual(lp.classify([['a', 'out']], [['a', 'out']], False), lp.INCONCLUSIVE)
        self.assertEqual(lp.classify([['a', 'out']], None, True, 'boom'), lp.INCONCLUSIVE)

    def test_unstable_initial_history_is_not_promoted(self):
        log = [{'phase': 'relations', 'history': ['rev:r0'], 'stable': False,
                'late': {'class': lp.UNOBSERVED}}]
        self.assertIsNone(lp.late_states(log, 'late')[('rev:r0',)])

    def test_duplicate_history_rejected(self):
        h = {'phase': 'relations', 'history': ['rev:r0'], 'late': {'class': lp.PERSISTED, 'edges': []}}
        with self.assertRaises(ValueError):
            lp.late_states([h, h], 'late')

    def test_deadline_is_global(self):
        res = [{'histories': [{'stable_at': 100.0}, {'stable_at': 250.0}]}, {'histories': [{'stable_at': 400.0}]}]
        self.assertEqual(lp.deadline(res, 600), 1000.0)
        self.assertEqual(lp.deadline([{'histories': [{}]}], 600), 0)


class EndToEnd(unittest.TestCase):
    def run_path(self, repaired):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            adapter = FakeCatalog('http://127.0.0.1:1', d, {})
            log, rows = [], None

            def fresh(h):
                ns = f'ns{len(log):03d}'
                adapter.hist[ns] = core.fmt(h)
                state = adapter.read(ns)[0]
                log.append({'ns': ns, 'history': core.fmt(h), 'edges': sorted(map(list, state)), 'stable': True,
                            'phase': 'relations', 'stable_at': 0.0})
                return frozenset(state)
            rows = core.evaluate(mn.relations_for(adapter), adapter.contract, fresh)
            (d / 'metamorphic-results.json').write_text(json.dumps(
                {'path': 'fake', 'relations': rows, 'histories': log}))
            (d / 'adapter-state.json').write_text(json.dumps({'hist': adapter.hist}))
            mn.ADAPTERS['fake'] = type('F', (FakeCatalog,), {'repaired': repaired})
            try:
                return rows, lp.check_path(d, lp.load(d), 'http://127.0.0.1:1', 'late', 0, 5, 0)
            finally:
                del mn.ADAPTERS['fake']

    def test_persistent_violation(self):
        rows, rep = self.run_path(repaired=False)
        self.assertEqual({r['relation']: r['verdict'] for r in rows}['MR1b'], 'violation')
        self.assertEqual(rep['verdict_changes'], [])
        self.assertEqual(set(rep['history_classes']), {lp.PERSISTED})

    def test_late_withdrawal_changes_verdict(self):
        rows, rep = self.run_path(repaired=True)
        changed = {c['relation']: c for c in rep['verdict_changes']}
        self.assertIn('MR1b', changed)
        self.assertEqual(changed['MR1b']['original'], 'violation')
        self.assertEqual(changed['MR1b']['late'], 'holds')
        self.assertIn(lp.CHANGED, rep['history_classes'])


class IndexLayer(unittest.TestCase):
    def run_label(self, cls, label):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            adapter = cls('http://127.0.0.1:1', d, {})
            log = []

            def fresh(h):
                ns = f'ns{len(log):03d}'
                adapter.hist[ns] = core.fmt(h)
                state = adapter.read(ns)[0]
                log.append({'ns': ns, 'history': core.fmt(h), 'edges': sorted(map(list, state)), 'stable': True,
                            'phase': 'relations', 'stable_at': 0.0})
                return frozenset(state)
            rows = core.evaluate(mn.relations_for(adapter), adapter.contract, fresh)
            (d / 'metamorphic-results.json').write_text(json.dumps(
                {'path': 'fake', 'relations': rows, 'histories': log, 'admissible': True}))
            (d / 'adapter-state.json').write_text(json.dumps({'hist': adapter.hist}))
            mn.ADAPTERS['fake'] = cls
            try:
                return lp.check_path(d, lp.load(d), 'http://127.0.0.1:1', label, 0, 5, 0)
            finally:
                del mn.ADAPTERS['fake']

    def test_index_not_applicable(self):
        rep = self.run_label(FakeCatalog, 'late-index')
        self.assertTrue(rep['not_applicable'])

    def test_index_layer_lagging_withdrawal(self):
        class Indexed(FakeCatalog):
            def read_index(self, ns):  # index still shows edges the store has withdrawn
                h = [tuple(s.split(':')) for s in self.hist[ns]]
                return replay(h, skip_empty=True), {}
        Indexed.repaired = True  # authoritative store withdraws correctly
        rep = self.run_label(Indexed, 'restart-index')
        self.assertEqual(rep['layer'], 'index')
        self.assertIn('MR1b', {c['relation'] for c in rep['verdict_changes']})


if __name__ == '__main__':
    unittest.main()
