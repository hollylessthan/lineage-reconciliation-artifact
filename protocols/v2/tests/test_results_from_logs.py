import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import results_from_logs as rl  # noqa: E402

def block(path, oracle_match=True, stable=True):
    return "\n".join([
        f'2026-12-08T22:40:00.0Z MMHIST {{"path": "{path}", "ns": "n1", "history": ["rev:r1"], "edges": [], "stable": {str(stable).lower()}}}',
        f'2026-12-08T22:40:00.1Z MMREL {{"path": "{path}", "rel": "MR1b", "verdict": "violation", "a": [], "b": []}}',
        f'2026-12-08T22:40:00.2Z MMCAL {{"path": "{path}", "trials": [], "false_alarms": 0, "rate": null}}',
        f'2026-12-08T22:40:00.3Z MMORACLE {{"path": "{path}", "history": ["rev:r1"], "observed": [], '
        f'"expected": [["a", "out"]], "match": {str(oracle_match).lower()}}}'])


# stderr gate message printed BEFORE the path's stdout markers, as GitHub logs showed
LOG = ("2026-12-08T22:39:59.0Z Harness integrity gate failed: fresh-state oracle mismatch for rev:r1\n"
       + block("dh-dbt", oracle_match=False) + "\n" + block("dh-view"))


class ResultsFromLogsTests(unittest.TestCase):
    def test_gate_derived_per_path_regardless_of_stderr_order(self):
        out = rl.parse(LOG)
        self.assertEqual(out['dh-dbt']['integrity_failures'], ['fresh-state oracle mismatch for rev:r1'])
        self.assertEqual(out['dh-view']['integrity_failures'], [])
        self.assertEqual(out['dh-dbt']['relations'], [{'relation': 'MR1b', 'verdict': 'violation'}])

    def test_unstable_history_fails(self):
        out = rl.parse(block("p", stable=False) +
                       "\n2026-12-08T22:41:00Z Harness integrity gate failed: history execution failed or did not stabilize")
        self.assertEqual(out['p']['integrity_failures'], ['history execution failed or did not stabilize'])

    def test_gate_message_without_derivable_failure_fails_closed(self):
        out = rl.parse("2026-12-08T22:39:59Z Harness integrity gate failed: calibration inconsistent\n" + block("p"))
        self.assertTrue(any(f.startswith('log_inconsistent') for f in out['p']['integrity_failures']))

    def test_exempt_tuple_matches_harness(self):
        src = (Path(rl.__file__).parent / 'metamorphic_native.py').read_text()
        self.assertIn('exempt = ' + repr(rl.EXEMPT), src)

    def test_job_names(self):
        self.assertEqual(rl.JOB.match('datahub (pre, 1)').groups(), ('datahub', 'pre', '1'))
        self.assertEqual(rl.JOB.match('openmetadata (om-m1-no-override-delete, 2, om-dbt-override om-view)').groups(),
                         ('openmetadata', 'om-m1-no-override-delete', '2'))
        self.assertIsNone(rl.JOB.match('plan'))


if __name__ == '__main__':
    unittest.main()
