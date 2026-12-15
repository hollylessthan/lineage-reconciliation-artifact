"""Guard validity boundaries introduced by the native comparison."""
import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).parents[1] / 'scripts'))
import pilot
import openmetadata_pilot as om
import audit_followup as audit


class FollowupTests(unittest.TestCase):
    def test_empty_observation_archive_cannot_establish_initial_state(self):
        with self.assertRaisesRegex(ValueError, 'Too few observations'):
            audit.check_samples([], 'openmetadata', {})

    def test_settings_have_distinct_native_meaning(self):
        sink = {'type': 'file', 'config': {'filename': '/tmp/test.json'}}
        cfg = lambda mode: pilot.config('/tmp/manifest.json', 'DEV', mode, sink)['source']['config']
        self.assertFalse(cfg('default')['stateful_ingestion']['enabled'])
        self.assertTrue(cfg('stateful')['stateful_ingestion']['remove_stale_metadata'])
        self.assertFalse(cfg('nonincremental')['incremental_lineage'])
        self.assertEqual(cfg('combined')['write_semantics'], 'OVERRIDE')
        self.assertTrue(cfg('combined')['stateful_ingestion']['enabled'])

    def test_native_om_identity_mapping_and_unknown_endpoint(self):
        entities = {n: {'id': 'id-' + n} for n in pilot.MODEL_NAMES}
        def response(server, method, path, body=None):
            name = path.split('id-')[1].split('?')[0]
            if path.startswith('/tables/'):
                return {'id': 'id-' + name, 'deleted': False}
            return {'entity': {'id': 'id-' + name}, 'upstreamEdges':
                    [{'fromEntity': 'id-a', 'toEntity': 'id-out'}] if name == 'out' else []}
        with patch.object(om, 'api', side_effect=response):
            edges, raw = om.snapshot('http://localhost', entities)
        self.assertEqual(edges, {('a', 'out')})
        sample = {'raw': raw}
        self.assertEqual(audit.om_edges(sample, entities), edges)
        raw['out']['lineage']['upstreamEdges'][0]['fromEntity'] = 'unknown'
        with self.assertRaisesRegex(ValueError, 'Unknown'):
            audit.om_edges(sample, entities)

    def test_om_missing_lineage_field_is_not_empty_graph(self):
        entities = {n: {'id': 'id-' + n} for n in pilot.MODEL_NAMES}
        def response(server, method, path, body=None):
            return {'id': 'id-a', 'deleted': False} if path.startswith('/tables/') else {'entity': {'id': 'id-a'}}
        with patch.object(om, 'api', side_effect=response), self.assertRaisesRegex(RuntimeError, 'Unexpected native'):
            om.snapshot('http://localhost', entities)

    def test_auditor_rejects_short_nonconvergence_window(self):
        import tempfile
        entities = {n: {'id': 'id-' + n} for n in pilot.MODEL_NAMES}
        raw = {n: {'table': {'id': 'id-' + n}, 'lineage': {'entity': {'id': 'id-' + n}, 'upstreamEdges': []}}
               for n in pilot.MODEL_NAMES}
        samples = [{'raw': raw, 'edges': [], 'elapsed_seconds': t} for t in (0, 1, 12)]
        result = {'exact': False, 'extra': [], 'missing': [['a', 'out']],
                  'observed_edges': [], 'stable_exact': False}
        with tempfile.TemporaryDirectory() as d:
            pilot.save(Path(d) / 'observations.json', samples)
            with self.assertRaisesRegex(ValueError, 'shorter than 60'):
                audit.check(Path(d), result, {('a', 'out')}, 'openmetadata', entities)

    def test_auditor_rejects_changed_compiler_artifact(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            pilot.save(root / 'execution-identity.json', {'manifest_sha256': {'r0': 'wrong'}})
            pilot.save(root / 'projects/r0/target/manifest.json', {})
            with self.assertRaisesRegex(ValueError, 'artifact hash mismatch'):
                audit.audit(root, 'datahub')

    def test_auditor_rejects_hashed_input_that_contradicts_oracle(self):
        import hashlib
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root / 'projects/r0/target/manifest.json'
            # Four legitimate identities, but all dependency declarations lost.
            pilot.save(path, {'nodes': {f'model.fixture.{n}': {'resource_type': 'model',
                'name': n, 'depends_on': {'nodes': []}} for n in pilot.MODEL_NAMES}})
            pilot.save(root / 'execution-identity.json', {'manifest_sha256': {
                'r0': hashlib.sha256(path.read_bytes()).hexdigest()}})
            with self.assertRaisesRegex(ValueError, 'contradicts manual oracle'):
                audit.audit(root, 'datahub')


if __name__ == '__main__':
    unittest.main()
