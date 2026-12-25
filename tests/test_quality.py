"""Offline acceptance suite. Fixtures are fictional. No collection or deck production."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'shared'))
import unittest, tempfile, json, hashlib
from copy import deepcopy
import quality as q
from intake import check, REPORTS

class Quality(unittest.TestCase):
    def setUp(self):
        self.c=dict(workflow_version=q.VERSION,provider_check=dict(status='live'),restart='collection',run_type='full',fetches=[],
                    authors=dict(lead='L',synthesis='S',producer='P',storyboard='S'),baseline_reason='first study',
                    stages={k:dict.fromkeys('seconds tokens retrievals reused rejected rework'.split(),0) for k in q.PHASES})
        self.s=dict(questions=['why'],framework=dict(economics='earning mechanism',segments='one',comparability='same unit',jurisdictions='local',
                    branches=dict(why=dict(driver='interest',test='funding spread',metrics={'NIM':'core profitability'})),excluded={'FCF':'deposits fund lending'},
                    segments_map=dict(bank=dict(exposures=['deposits'],questions=['why'],candidates=dict(NIM=dict(requires=['deposits'],avoid=[]),
                    FCF=dict(requires=[],avoid=['deposits'])),omissions=dict(FCF='funding')))))
        self.sources={k:dict(id=k,read_status='reviewed',source_type=t) for k,t in [('R','stockscans_report'),('O','annual_report')]}
        self.items=dict(R=dict(question='why',locator='p2',passage='deposit costs rose',finding='spread fell',implication='returns at risk',
                              limitation='short period',decision='test',reason='material',check='check annual funding',owner='finance'))
        self.a=dict(synthesis=dict(F=dict(question='why',conclusion='higher costs',mechanism='repricing',comparison='peers slower',
            magnitude='one point',change='down',countercase='rate cuts',implications='lower margin',monitor='renewals',
            reconciliation='annual confirms',intelligence=['R'],originals=['O'],claims=['C'],material=True,status='supported',
            tests={'R':dict(result='supports',explanation='annual p6')})))
        self.claims={'C':{'sources':'O'}}
        self.b=dict(pages=[dict(title='Margins fell',transition='effect on profit',raises=['why'],findings=['F'],sources=['O','R'],
            claims=['C'],charts=['margin'],tables=[],uses={k:dict(locator='p6',contribution=k+' shows funding cost') for k in self.sources})],
            closure=dict(why=dict(page=1,answer='deposit repricing')),exhibits=dict(F=dict(choice='chart',id='margin',reason='time series',chart_alternative='line')),regression={})
        self.r={k:dict(reviewer=k,verdict='pass',inspection={t:'examined '+t+' using O' for t in checks.split()},
            challenges=[dict(issue='wrong basis?',resolution='annual',retest='checked p6',closed=True)]) for k,checks in
            [('research','originals calculations reconciliation'),('completeness','sources omissions economics visuals closure regression newcomer'),
             ('presentation','visuals numbers citations navigation parity')]}
        self.r['research']['inputs_sha256']='approved'
        self.slides=[dict(self.b['pages'][0],topic='Margins fell')]
        self.stamp=self.board()
        for k in ('completeness','presentation'):self.r[k]['story_sha256']=self.stamp
        self.r['presentation']['approval_sha256']=q.sha(self.r['completeness'])
    def board(self):
        f=q.synthesis(self.s,self.c,self.sources,self.items,self.a,self.claims)
        return q.storyboard(f,self.items,self.b,self.r,self.sources,self.claims,{})
    def test_approved(self):
        for scope in ('industry','company'):
            self.c['scope']=scope
            q.approve(self.c,self.r,self.board(),True)
            q.match(self.b['pages'],self.slides)
    def test_economics(self):
        examples=[('cyclical','furnace','spread'),('bank','deposits','NIM'),('services','labour','utilisation'),
            ('consumer','distribution','volume'),('pharma','drug trials','pipeline'),('platform','network','retention')]
        candidates={m:dict(requires=[e],avoid=[]) for name,e,m in examples}
        for n,e,m in examples:
            with self.subTest(n=n):
                self.assertEqual(q.select([e],candidates),{m})
        self.assertEqual(q.select(['network','labour'],candidates),{'retention','utilisation'})
        self.s['framework']['branches']['why']['metrics']={'FCF':'wrong for deposits'}
        self.s['framework']['excluded']={}
        with self.assertRaisesRegex(ValueError,'Segment mismatch'):self.board()
    def test_intake(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ['raw','processed']:(root/name).mkdir()
            base=root/'processed'
            reg=[]; groups={}; rows=[]; ledger={}
            for n in range(6):
                entity=str(n);groups[entity]={}
                for t in REPORTS:
                    if n==5 and t=='guidance':
                        groups[entity][t]='gap: unpublished';continue
                    k=entity+t;groups[entity][t]=k
                    data='funding observation for '+k
                    path='raw/'+k
                    (root/path).write_text(data)
                    reg.append(dict(self.sources['R'],id=k,path=path,title=t,issuer=entity,sha256=hashlib.sha256(data.encode()).hexdigest()))
                    ledger[k]=dict(self.items['R'],finding=data,passage=data)
                rows.append(dict(entity=entity,question='why',owner='finance',finding='one generic finding',report_ids='|'.join(x for x in groups[entity].values() if not x.startswith('gap:')),soic_ids='',gap='no sessions'))
            self.s.update(confirmation=True,soic_discovery=dict(queries=['economics'],issuers=list(groups),reports=groups,sessions=[],gaps=['missing']))
            self.assertEqual(len(reg),29)
            def run(data):
                (base/'intelligence.json').write_text(json.dumps(data))
                return check(self.s,self.c,reg,rows,base)
            with self.assertRaisesRegex(ValueError,'Missing individual'):run({})
            with self.assertRaisesRegex(ValueError,'Repeated generic'):run({k:dict(v,finding='same') for k,v in ledger.items()})
            self.assertTrue(run(ledger))
            ledger['0guidance']['passage']='invented'
            with self.assertRaisesRegex(ValueError,'Passage absent'):run(ledger)
    def test_unread(self):
        del self.items['R']['locator']
        with self.assertRaisesRegex(ValueError,'locator'):self.board()
    def test_bulk(self):
        self.sources['X']=dict(self.sources['R'])
        self.items['X']=dict(self.items['R'],finding='different',decision='exclude')
        p=self.b['pages'][0];p['sources'].append('X');p['uses']['X']=dict(p['uses']['R'],contribution='unrelated mechanism')
        with self.assertRaisesRegex(ValueError,'Unrelated citation'):self.board()
    def test_lost(self):
        self.a['synthesis']['G']=dict(self.a['synthesis']['F'],conclusion='new')
        self.b['exhibits']['G']=dict(self.b['exhibits']['F'],choice='omit')
        with self.assertRaisesRegex(ValueError,'Lost finding'):self.board()
    def test_no_chart_considered(self):
        del self.b['exhibits']['F']['chart_alternative']
        with self.assertRaisesRegex(ValueError,'chart_alternative'):self.board()
    def test_chart_lost(self):
        self.slides[0]['charts']=[]
        with self.assertRaisesRegex(ValueError,'drift charts'):q.match(self.b['pages'],self.slides)
    def test_no_answer(self):
        self.b['pages'][0]['raises'].append('why now')
        with self.assertRaisesRegex(ValueError,'Open question'):self.board()
    def test_review(self):
        self.r['completeness']['inspection']={}
        with self.assertRaisesRegex(ValueError,'sources'):q.approve(self.c,self.r,self.stamp)
    def test_self_review(self):
        self.r['presentation']['reviewer']='P'
        with self.assertRaisesRegex(ValueError,'conflict'):q.approve(self.c,self.r,self.stamp,True)
    def test_stale(self):
        self.r['research']['inputs_sha256']='recalculated'
        with self.assertRaisesRegex(ValueError,'Stale'):q.approve(self.c,self.r,self.board())
    def test_restart(self):
        self.c.update(run_type='revision')
        with self.assertRaisesRegex(ValueError,'collection'):q.plan(self.c)
        self.c.update(restart='production')
        self.assertEqual(q.plan(self.c),['production','delivery'])
        for phase in ('collection','production','delivery'):
            self.c['stages'][phase]['retrievals']=1
            with self.assertRaisesRegex(ValueError,'collection'):q.telemetry(self.c)
            self.c['stages'][phase]['retrievals']=0
    def test_regression(self):
        self.assertEqual(q.benchmark(['A','B'],['A']),'review losses')
        with self.assertRaisesRegex(ValueError,'Unexamined'):q.regression(['prior trend'],{},[1])
        q.regression(['prior trend'],{'prior trend':dict(action='replace',reason='better scale',page=1)},[1])

    def test_generic_citation(self):
        self.b['pages'][0]['uses']['R']=self.b['pages'][0]['uses']['O']
        with self.assertRaisesRegex(ValueError,'Generic bulk'):self.board()
    def test_retest(self):
        self.r['completeness']['challenges'][0]['closed']=False
        with self.assertRaisesRegex(ValueError,'Unresolved'):q.approve(self.c,self.r,self.stamp)
    def test_unsupported_source(self):
        self.a['synthesis']['F']['originals']=[]
        with self.assertRaisesRegex(ValueError,'Missing original'):self.board()
    def test_integrated_gates(self):
        import validate_research as v
        from coverage_check import FIELDS
        import csv, io, contextlib
        for scope in ('industry','company'):
            with self.subTest(scope=scope), tempfile.TemporaryDirectory() as t:
                root=Path(t)
                p=root/'processed';p.mkdir();(root/'raw').mkdir()
                def save(name,data):(p/(name+'.json')).write_text(json.dumps(data))
                def table(name,cols,rows):
                    with (p/(name+'.csv')).open('w',newline='') as stream:
                        w=csv.DictWriter(stream,cols,restval='NA')
                        w.writeheader();w.writerows(rows)
                def gate(name):
                    capture=io.StringIO()
                    with contextlib.redirect_stdout(capture):v.check(root,name)
                    return dict(x.split() for x in capture.getvalue().splitlines() if '_sha256 ' in x)
                day='2024-03-31'
                save('cycle',dict(self.c,cycle_id='cycle',stage=2,status='analysing',last_user_instruction='test',
                    prior_archive_path=None,start_timestamp=day+'T12:00:00+05:30',scope=scope,workers=['lead'],
                    company='firm',thesis_path=None,review_path='processed/review.json',discussion_path=None,
                    output_paths=['processed/review.json']))
                types={k:'gap: unavailable' for k in REPORTS};types['guidance']='R'
                save('research_spec',dict(self.s,boundary='firm',peers=['firm'],metrics=['NIM'],exclusions=[],
                    periods=dict(history='FY24',forward='none disclosed'),supply_universe=['firm'],cutoff=day,
                    confirmation=True,soic_discovery=dict(queries=['rates'],issuers=['firm'],reports={'firm':types},sessions=[],gaps=['missing'])))
                save('analysis',dict(self.a,findings=['F'],assumptions=[],contradictions=[],datasets={},arguments={},
                    projects_omission='no projects',management_omission='no promises'))
                save('intelligence',self.items)
                rows=[]
                for k,x in self.sources.items():
                    f=root/'raw'/k;f.write_text('deposit costs rose' if k=='R' else 'annual')
                    rows.append(dict(x,issuer='firm',publication_date=day,title='guidance' if k=='R' else 'annual',
                                path='raw/'+k,sha256=v.digest(f)))
                table('source_register',v.SOURCES.split(),rows)
                table('management_delivery',v.MANAGEMENT.split(),[])
                row=dict(id='C',kind='reported',sources='O',locator='p2',period='FY24',unit='%',value='3',
                         decimals='0',status='actual',period_end=day,as_of=day,tier='1')
                table('financials',v.FINANCIALS.split(),[row])
                table('coverage',FIELDS,[dict(question='why',entity='firm',soic_ids='',report_ids='R',primary_ids='O',
                    claim_ids='C',as_of=day,finding='funding',status='supported',gap='no lesson',owner='finance')])
                self.r['research'].update(findings=['F'],limitations=[],retests=[],checks={},inputs_sha256=gate('inputs')['inputs_sha256'])
                save('review',self.r);gate('research')
                save('storyboard',self.b)
                stamp=gate('plan')['story_sha256']
                self.r['completeness']['story_sha256']=stamp
                save('review',self.r);gate('storyboard')
                row['value']='4';table('financials',v.FINANCIALS.split(),[row])
                with self.assertRaisesRegex(ValueError,'stale'):gate('storyboard')

if __name__=='__main__':unittest.main()
