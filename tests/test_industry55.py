import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'shared'))
import industry55 as ind, quality, usage, collection_review as cr

class Industry(unittest.TestCase):
    def test_inventory_and_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            b=Path(tmp)
            s=dict(soic_material=dict(issuers=['X']),periods=dict(collection=dict(
                annual_labels=['FY25'],quarter_labels=['Q1 FY25'])))
            rows,pending=ind.inventory(b,s)
            self.assertEqual(len(pending),8)
            self.assertIn('X / annual_report / FY25',pending)
            for entry in pending.values():entry.update(status='Not located',note='searched issuer archive')
            cr.save(b/'documents.json',pending)
            self.assertFalse(ind.inventory(b,s)[1])
            with self.assertRaisesRegex(ValueError,'approval'):cr.check(b,s,dict(workflow_version='5.5.0'))
            pending['X / annual_report / FY25']['status']='Located'
            cr.save(b/'documents.json',pending)
            with self.assertRaisesRegex(ValueError,'URL'):ind.inventory(b,s)
            self.assertTrue(quality.lean(dict(workflow_version='5.5.0')))
            self.assertTrue(quality.lean(dict(workflow_version='5.4.0')))
            self.assertFalse(quality.lean(dict(workflow_version='5.3.0')))

    def test_loss(self):
        with tempfile.TemporaryDirectory() as tmp:
            b=Path(tmp)
            (b/'financials.csv').write_text('id\nold\n')
            with self.assertRaisesRegex(ValueError,'old'):
                ind.protect_merge(b,{}, {},{'financials':(['id'],[])},[])
            ind.protect_merge(b,{}, {},{'financials':(['id'],[dict(id='old')])},[])

    def test_driver_and_cause(self):
        p=dict(title='Peer comparison',findings=['F'],claims=['C'],drivers=['C'],
               relationship='share',visual_choice='bars',alternative_reason='common denominator')
        t=dict(page=1,comparison='shares',implication='risk',countercase='entry',monitor='awards',
               visual='timeline',constraint='licences',status='funded',limitations='no output yet')
        metric=dict.fromkeys('definition basis universe window denominator aggregation exceptions'.split(),'defined here')
        b=dict(pages=[p],industry=dict.fromkeys(ind.TOPICS,t),metrics={'share':metric})
        x=dict(method='original',result='confirmed',status='confirmed',evidence='p.5')
        cause=dict(evidence='p.5',competing_explanation='timing',wording='may',status='plausible')
        r=dict(research=dict(drivers={'C':x},causality={'F':cause}),completeness=dict(
            inspection=dict.fromkeys('capacity competition continuity visual_alternatives'.split(),'tested')))
        args=(None,b,{'F':dict(material=True)},{'C':{}},{},r)
        ind.plan(*args)
        cause['status']='guess'
        with self.assertRaisesRegex(ValueError,'Causal'):ind.plan(*args)
        p['drivers']=[]
        with self.assertRaisesRegex(ValueError,'critical'):ind.plan(*args)

    def test_counts(self):
        rows=[dict(id=str(i),url='https://example.org/a#page='+str(i),read_status='reviewed') for i in range(2)]
        data=ind.utilisation(rows,[dict(sources=['1'],findings=['a'])],{},dict(a=dict(
            intelligence=[],originals=['0'],material=True,status='qualified')), {})
        self.assertEqual(data['distinct_https_documents']['registered'],1)
        self.assertEqual(data['insights']['a']['pages'],[1])
        c=dict(workers=[dict(role=r,phase='review') for r in ('lead','reviewer')])
        roles=[dict(role='lead',tokens=usage.counts(dict(input_tokens=10,cached_input_tokens=2,output_tokens=1))),
               dict(role='reviewer',tokens=None)]
        result=usage.stage_usage(c,roles)['review']
        self.assertFalse(result['complete'])
        self.assertEqual(result['measured_subtotal']['uncached_plus_output'],9)
