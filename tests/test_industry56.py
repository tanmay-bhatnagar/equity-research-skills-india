import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'shared'))
import industry56 as ind
import quality
import stockscans_fetch


class Industry56(unittest.TestCase):
    def test_baseline_permits_extensions_not_rewrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root/'processed'
            base.mkdir()
            (root/'raw').mkdir()
            rows = 'id,value\noriginal,1\n'
            (base/'frozen_financials.csv').write_text(rows)
            (base/'source_register.csv').write_text('id\n')
            (base/'research_spec.json').write_text('{}')
            data = dict(collection_review={'approval': 'yes'}, provider_check={'status': 'live'})
            cycle = dict(data, workflow_version=ind.VERSION, run_type='offline',
                         restart='extraction', fetches=[], provider_calls=0)
            data['sha256'] = {f.relative_to(root).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
                              for f in base.iterdir()}
            (base/'frozen.json').write_text(json.dumps(data))
            (base/'financials.csv').write_text(rows+'derived,2\n')
            ind.frozen(root, cycle)
            (base/'financials.csv').write_text('id,value\noriginal,2\n')
            with self.assertRaisesRegex(ValueError, 'claim changed'):
                ind.frozen(root, cycle)
            (base/'research_spec.json').write_text('{"changed":true}')
            with self.assertRaisesRegex(ValueError, 'input changed'):
                ind.frozen(root, cycle)

    def test_offline_provider_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / 'processed'
            base.mkdir()
            ind.allow_provider(tmp)
            marker = base / 'frozen.json'
            marker.write_text('{}')
            with self.assertRaisesRegex(SystemExit, 'Frozen'):
                stockscans_fetch.preflight(tmp, None)
            with self.assertRaisesRegex(ValueError, 'offline'):
                ind.frozen(tmp, {'workflow_version': ind.VERSION, 'run_type': 'full'})
            marker.unlink()
            (base/'cycle.json').write_text(json.dumps({'run_type': 'offline'}))
            with self.assertRaises(SystemExit):
                ind.allow_provider(tmp)
        self.assertTrue(quality.lean(dict(workflow_version=ind.VERSION)))
        with self.assertRaises(ValueError):
            quality.lean(dict(workflow_version=ind.VERSION, scope='company'))

    def test_broker_and_gap_coverage(self):
        spec = dict(questions={'q': 'What changed?'})
        sources = {'b': dict(source_type='broker', path='raw/a', read_status='reviewed')}
        report = dict(locator='Note A', status='received', source='b')
        check = dict(status='partial', search='Figure index', answer='One period',
                     limitations='No history', sources=['b'], alternatives='No comparable series')
        analysis = dict(broker_discovery=dict(search='Sector and peers', reports=[report]),
                        broker_reviews={}, question_checks={'q': check})
        with self.assertRaisesRegex(ValueError, 'every registered'):
            ind.evidence(spec, sources, analysis)
        analysis['broker_reviews']['b'] = dict(owner='industry', sections='pp 1-8',
            exhibits='Figure 2', insights='Change in mix', disposition='q', limitations='One year')
        ind.evidence(spec, sources, analysis)
        report['status'] = 'not shortlisted'
        with self.assertRaisesRegex(ValueError, 'sampling'):
            ind.evidence(spec, sources, analysis)
        del check['alternatives']
        with self.assertRaisesRegex(ValueError, 'alternatives'):
            ind.evidence(spec, sources, analysis, offline=True)

    def test_integrated_exhibit_and_export_review(self):
        link = dict(page=1, findings=['a', 'b'], relationship='Gap', encoding='Signed bars')
        board = dict(teaching=dict(opening='Map', conclusion='Conditions', glossary='First use',
                     qualifications='Caption', synthesis=[link]),
                     pages=[dict(title='Gap', findings=['a', 'b'], visual_test='See reversal')])
        ind.plan(board)
        review = dict(completeness=dict(inspection=dict(missed_evidence='Checked figures',
            integration='Combined', accessibility='Terms defined')), presentation=dict(inspection={}))
        with self.assertRaisesRegex(ValueError, 'visual_effectiveness'):
            ind.plan(board, review, True)
        link['findings'] = ['a']
        with self.assertRaisesRegex(ValueError, 'distinct'):
            ind.plan(board)
