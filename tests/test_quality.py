"""Offline acceptance suite. Fixtures are fictional. No collection or deck production."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'shared'))
import unittest, tempfile, json, hashlib
from copy import deepcopy
import quality as q
from intake import check, REPORTS
COLLECTION=dict(annual_years=3,quarters=2,baseline_quarters=4,transcript_pages=0,**{'from':'2024-04-01'})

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
        for scope in ('industry','company'):
            with self.subTest(scope=scope):self.integrated(scope)
    def test_lean_gates(self):
        self.lean()
        self.integrated('industry',True)
    def lean(self):
        self.c.update(workflow_version=q.INDUSTRY_VERSION,scope='industry',
                      stages={k:dict.fromkeys('seconds tokens retrievals reused rejected rework'.split(),0) for k in q.LEAN_PHASES})
        for k in ('research','completeness'):self.r[k].update(reviewer='X',story_sha256=self.stamp)
    def test_lean_review(self):
        self.lean()
        stamp=q.storyboard(q.synthesis(self.s,self.c,self.sources,self.items,self.a,self.claims),self.items,self.b,['fp'],self.sources,self.claims,{})
        for k in ('research','completeness','presentation'):self.r[k]['story_sha256']=stamp
        q.approve(self.c,self.r,stamp)
        self.r['research']['story_sha256']='old'
        with self.assertRaisesRegex(ValueError,'Stale'):q.approve(self.c,self.r,stamp)
        self.r['research'].update(story_sha256=stamp,reviewer='Y')
        with self.assertRaisesRegex(ValueError,'one pre-production'):q.approve(self.c,self.r,stamp)
        self.r['research']['reviewer']=self.r['presentation']['reviewer']='X'
        with self.assertRaisesRegex(ValueError,'conflict'):q.approve(self.c,self.r,stamp,True)
        self.c['authors']['storyboard']='L'
        with self.assertRaisesRegex(ValueError,'storyboard'):q.roles(self.c)
        self.c['scope']='company'
        with self.assertRaisesRegex(ValueError,'industry studies only'):q.plan(self.c)
    def test_lean_intake(self):
        import route_material as rm, validate_research as v, csv
        from intake import MATERIAL
        self.lean()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);base=root/'processed'
            for name in ['raw','processed']:(root/name).mkdir()
            reports={}
            for entity in ('A','B'):
                reports[entity]={}
                for t in MATERIAL:
                    if entity=='B' and t=='guidance':
                        reports[entity][t]='gap: not published';continue
                    names=[t+' 1 History',t+' 4 Past financials'] if t=='deepDive' else [t]
                    ids=[]
                    for n,title in enumerate(names):
                        k=f'{entity}{t}{n}';(root/'raw'/k).write_text('funding observation for '+k)
                        rm.register(root,dict(id=k,title=entity+' '+title,publisher='StockScans',source_type='stockscans_report',issuer=entity,
                            url='mcp',publication_date='unknown',path='raw/'+k,read_status='retrieved'))
                        ids.append(k)
                    reports[entity][t]=ids if len(ids)>1 else ids[0]
            calls={'A':{'Q4 FY26':'AconcallSummary0','Q3 FY26':'gap: truncated, transcript unreadable'},
                   'B':{'Q4 FY26':'BconcallSummary0','unlisted 2':'gap: provider listed only 1 of 2 calls'}}
            self.s.update(confirmation=True,cutoff='2026-03-31',periods=dict(history='FY26',forward='FY29',collection=COLLECTION),
                          soic_material=dict(issuers=['A','B'],reports=reports,concalls=calls))
            def run(final=False):
                sources=rm.read_rows(base/'source_register.csv')
                return check(self.s,self.c,sources,[],base,final)
            with self.assertRaisesRegex(ValueError,'route_material'):run()
            summary=rm.route(root,budget=10**6)
            routes=rm.load_routes(base)
            self.assertEqual(routes['AdeepDive1']['owner'],'finance')
            self.assertEqual(routes['AdeepDive0']['owner'],'industry')
            self.assertEqual(routes['Aforensic0']['owner'],'finance')
            self.assertEqual(set(summary),{'industry','finance'})
            rm.route(root,budget=1)
            self.assertEqual(rm.load_routes(base),routes)
            jobs=run()
            self.assertEqual(sum(len(x) for x in jobs.values()),len(routes))
            with self.assertRaisesRegex(ValueError,'Unextracted'):run(True)
            for owner in ('industry','finance'):
                (base/f'intelligence_{owner}.json').write_text(json.dumps({k:dict(self.items['R'],finding=(root/r['path']).read_text(),
                    passage=(root/r['path']).read_text(),owner=owner) for k,r in routes.items() if r['owner']==owner}))
            self.assertEqual(rm.merge(root)['outstanding'],{})
            self.assertEqual(run(True),{})
            self.assertTrue(all(r['read_status']=='reviewed' for r in rm.read_rows(base/'source_register.csv')))
            reports['A']['segments']='gap:'
            with self.assertRaisesRegex(ValueError,'A segments'):run()
            reports['A']['segments']='Asegments0'
            del calls['B']['unlisted 2']
            with self.assertRaisesRegex(ValueError,'B concall quarters unverified'):run()
            calls['B']['unlisted 2']='gap: provider listed only 1 of 2 calls'
            calls['A']['Q3 FY26']='Asegments0'
            with self.assertRaisesRegex(ValueError,'A Q3 FY26 concall'):run()
            calls['A']['Q3 FY26']='gap: truncated, transcript unreadable'
            (root/'raw'/'S').write_text('lesson');rm.register(root,dict(id='S',title='session',publisher='SOIC',source_type='soic_session',
                issuer='NA',url='x',publication_date='unknown',path='raw/S',read_status='retrieved'))
            with self.assertRaisesRegex(ValueError,'documented educational lookups'):run()
            self.s['soic_material']['education']=[dict(question='why',reason='too short',query='funding',source='S')]
            with self.assertRaisesRegex(ValueError,'Explain why'):run()
            self.s['soic_material']['education'][0]['reason']='business overviews and deep dives describe firms but not deposit franchise economics'
            with self.assertRaisesRegex(ValueError,'route_material.py for S'):run()
            rm.route(root)
            self.assertEqual(rm.load_routes(base)['S']['owner'],'industry')
            self.assertIn('S',[x['source'] for x in run()['industry']])
            with self.assertRaisesRegex(ValueError,'Conflicting'):
                (root/'raw'/'S2').write_text('other');rm.register(root,dict(id='S',title='x',publisher='x',source_type='x',issuer='A',
                    url='x',publication_date='unknown',path='raw/S2',read_status='reviewed'))
    def concall(self,labels,complete,truncated=True):
        parts=[]
        for n,label in enumerate(labels[:complete+int(truncated)],1):
            parts+=[f'## Concall Summary — A Ltd, {label} [{n}]','',f'{label} discussion '*30,'']
        if truncated: parts+=['[Truncated at 40,000 characters. Ask for fewer companies or periods to see the rest.]','']
        return '\n'.join(parts+[f'[{n}] A Ltd — concall, {label} — https://assets.example/{n}.pdf' for n,label in enumerate(labels,1)])
    def collector(self,root,replies,**window):
        import stockscans_fetch as sf
        class Fake:
            def __init__(self):self.calls=[]
            def call(self,tool,**args):
                self.calls.append((tool,args))
                key=tool+':'+args.get('reportType','')+str(args.get('section',''))+args.get('period','')+str(args.get('offset',''))
                r=replies.get(key,replies.get(tool,key+' text '*20))
                return r(args) if callable(r) else r
        (root/'processed').mkdir(exist_ok=True);(root/'raw').mkdir(exist_ok=True)
        (root/'processed/research_spec.json').write_text(json.dumps(dict(cutoff='2026-03-31',questions=['why'],
            periods=dict(history='FY26',forward='FY29',collection=dict(COLLECTION,**window)),soic_material=dict(issuers=['A']))))
        return sf.Collector(root,Fake(),0)
    def test_collector(self):
        import stockscans_fetch as sf, route_material as rm
        labels=['Q2 FY27','Q1 FY27','Q4 FY26','Q3 FY26']
        replies={'getCompanyReport:businessOverview':'overview '*20,'getCompanyReport:growthCatalysts':'No growth catalysts report available.',
            'getCompanyReport:deepDive':'Companies: A\n\nSections (pass section=N for the rest):\n1. 1. History\n2. 2. Past financials\n3. 3. Risks\n\n### Section 1\n'+'history '*20,
            'getCompanyReport:deepDive2':'margins '*20,'getCompanyReport:deepDive3':'',
            'getSegments:annual':'0 hits. (no annual segment data for A Ltd. Single-segment companies do not report segments.)',
            'getConcallSummary':self.concall(labels,2),'readDocument':lambda a:'transcript remarks '*20+a['ssUrls'][0],
            'getManagementInterviews:':'interview '*20+' Showing 20. Pass offset 20 for more.','getManagementInterviews:20':'interview two '*20}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            run=self.collector(root,replies,quarters=4,transcript_pages=3)
            run.issuer('A');run.save()
            m=json.loads((root/'processed/research_spec.json').read_text())['soic_material']
            spec=m['reports']['A']
            self.assertTrue(spec['growthCatalysts'].startswith('gap: provider returned: No growth'))
            self.assertTrue(spec['segments']=='A_segments_quarterly')
            self.assertTrue(m['partial']['A']['segments'][0].startswith('annual provider returned: 0 hits'))
            self.assertEqual(spec['deepDive'],['A_deepDive_01','A_deepDive_02'])
            self.assertEqual(spec['concallSummary'],['A_concallSummary_Q2_FY27','A_concallSummary_Q1_FY27'])
            self.assertEqual(spec['managementInterviews'],['A_managementInterviews_2024-04-01_2026-03-31_p1','A_managementInterviews_2024-04-01_2026-03-31_p2'])
            self.assertEqual(list(m['concalls']['A'].values()),['A_concallSummary_Q2_FY27','A_concallSummary_Q1_FY27',
                'A_concall_transcript_Q4_FY26_p1-3','A_concall_transcript_Q3_FY26_p1-3'])
            self.assertEqual(len(m['partial']['A']['concallSummary']),3)
            self.assertIn('section 3 Risks returned no content',m['partial']['A']['deepDive'])
            rows={r['id']:r for r in rm.read_rows(root/'processed/source_register.csv')}
            self.assertEqual(rows['A_deepDive_02']['title'],'A deepDive 2 Past financials')
            self.assertIn('Truncated',rows['A_concall_response_4q']['limitations'])
            self.assertNotIn('Truncated',(root/rows['A_concallSummary_Q1_FY27']['path']).read_text())
            calls=len(run.codex.calls)
            again=sf.Collector(root,run.codex,0);again.issuer('A');again.save()
            self.assertEqual(len(run.codex.calls)-calls,0)
            self.assertTrue(json.loads((root/'processed/research_spec.json').read_text())['soic_material']['reports']['A']['growthCatalysts'].startswith('gap: provider returned: No growth'))
            retry=sf.Collector(root,run.codex,0,retry=True);retry.issuer('A')
            self.assertEqual(len(run.codex.calls)-calls,3)
            routes=rm.route(root)
            self.assertEqual(routes['finance']['sources'],4)
            self.assertEqual(rm.load_routes(root/'processed')['A_concall_transcript_Q4_FY26_p1-3']['report'],'concallRecovery')
        for case,reply,pages in (('one quarter only',self.concall(labels[:1],1,False),0),('one truncated quarter',self.concall(labels,0),0)):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                run=self.collector(Path(tmp),dict(replies,getConcallSummary=reply),quarters=4,transcript_pages=pages)
                run.concalls('A');run.save()
                m=json.loads((Path(tmp)/'processed/research_spec.json').read_text())['soic_material']
                quarters=m['concalls']['A']
                self.assertEqual(len(quarters),4)
                self.assertEqual(sum(not v.startswith('gap:') for v in quarters.values()),1 if case=='one quarter only' else 0)
                if case=='one truncated quarter': self.assertTrue(m['reports']['A']['concallSummary'].startswith('gap:'))
    def test_prefixed_empty_and_obsolete_series(self):
        import stockscans_fetch as sf, route_material as rm
        header='Companies: "A" → A Ltd (companyKey 1, A).\n\n'
        miss=header+'0 hits. (No completed Guidance Report on file.)'
        self.assertTrue(sf.empty(miss+'x'*700))
        self.assertFalse(sf.empty(header+'## Report\n'+'detail '*20+'\n0 hits.'))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            old=header+'## Segment data\n_Latest segment data is Q2 FY15; discontinued._'
            run=self.collector(root,{'getCompanyReport:guidance':miss,'getManagementInterviews':miss,
                'getSegments:annual':miss,'getSegments:quarterly':old,'getConcallSummary':miss,
                'searchDocuments':'0 hits.'},transcript_pages='all')
            only={'guidance','segments','managementInterviews','concallSummary'}
            run.issuer('A',only);run.save()
            self.assertTrue(any(t=='searchDocuments' for t,a in run.codex.calls))
            reports=json.loads((run.base/'research_spec.json').read_text())['soic_material']['reports']['A']
            self.assertTrue(all(reports[k].startswith('gap:') for k in only))
            self.assertIn('0 hits',reports['guidance'])
            self.assertTrue(any('before' in s for s in run.partial['A']['segments']))
            self.assertFalse(any(map(rm.routable,rm.read_rows(run.base/'source_register.csv'))))
            again=sf.Collector(root,run.codex,0);again.issuer('A',only)
            self.assertEqual(again.calls,0)
    def test_coverage_stop_and_reapproval(self):
        import collection_review as cr, route_material as rm
        from openpyxl import load_workbook
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            run=self.collector(root,{},quarter_labels=['Q1 FY26','Q2 FY26'],annual_labels=['FY25'])
            b=run.base
            spec=dict(run.spec,peers=['A'])
            cycle=dict(workflow_version=q.INDUSTRY_VERSION,status='collecting',scope='industry')
            cr.save(b/'research_spec.json',spec)
            result=cr.report(b,spec,cycle)
            pending=cr.load(b/result['queue'])
            self.assertIn('A / Quarterly P&L',pending)
            with self.assertRaisesRegex(ValueError,'approval'):rm.route(root)
            for item in pending.values():
                item.update(NSE='searched current period',BSE='checked issuer disclosures',
                            status='Not located',note='no match found')
            call=pending['A / Call Q1 FY26']
            call.update(status='Recovered',sources=['absent'])
            cr.save(b/'exchange_checks.json',pending)
            with self.assertRaisesRegex(ValueError,'verify original'):cr.report(b,spec,cycle)
            call.update(status='Not located',sources=[])
            cr.save(b/'exchange_checks.json',pending)
            first=Path(cr.report(b,spec,cycle)['file'])
            from contextlib import closing
            with closing(load_workbook(first,read_only=True)) as book:
                self.assertEqual(book.sheetnames,['Coverage','Evidence'])
                self.assertEqual(book.active['B1'].value,'A')
            with self.assertRaisesRegex(ValueError,'approval'):rm.merge(root)
            second=Path(cr.report(b,spec,cycle)['file'])
            self.assertTrue(first.exists())
            with self.assertRaises(ValueError):cr.approve(b,spec,cycle,first.name,'approved')
            cr.approve(b,spec,cycle,second.name,'keep A and proceed')
            rm.route(root)
            spec['soic_material']['issuers'].append('B')
            cr.save(b/'research_spec.json',spec)
            with self.assertRaisesRegex(ValueError,'approval'):rm.route(root)
    def test_actual_page_range(self):
        def reply(args):
            n=args['fromPage']
            return f'## Transcript · pages {n}-{min(n+6,12)} of 12\n'+'discussion '*30
        with tempfile.TemporaryDirectory() as tmp:
            run=self.collector(Path(tmp),{'readDocument':reply})
            self.assertEqual(run.read_transcript('https://example.org/a.pdf')[1:],(12,12,[]))
            self.assertEqual([a['fromPage'] for _,a in run.codex.calls],[1,8])
    def test_collector_edges(self):
        import stockscans_fetch as sf
        self.assertFalse(sf.refused('Sugar export quota rose.\nErrors in prior-period revenue were restated.'))
        self.assertTrue(sf.refused('Error: rate limit exceeded'))
        self.assertTrue(sf.refused('StockScans: too many requests, retry later.\n'+'request detail '*60))
        self.assertTrue(sf.refused('{"error": "internal server error"}'))
        self.assertFalse(sf.refused('## Forensic — A Ltd\nAn error in revenue recognition was restated; rate limits on exports. '+'detail '*60))
        self.assertFalse(sf.empty('Guidance for A Ltd\nManagement said no capex guidance is available this year. '+'detail '*20))
        heads=['Q4 FY2026','Q3 FY2026']
        body='\n'.join(f'## Concall Summary — A Ltd, {h} [{n}]\n\n'+'talk '*40 for n,h in enumerate(heads,1))
        refs='\n'.join(f'[{n}] A Ltd – concall, Q{5-n} FY26 – https://x/{n}.pdf' for n in (1,2))
        lost='\n'.join(f'## Concall Summary — A Ltd, {h} [{n}]\n\n'+'talk '*40 for n,h in enumerate(['Q2 FY27','Q1 FY27'],1))+'\n[Truncated at 40,000 characters.]'
        replies={'getCompanyReport:deepDive':'Sections (pass section=N for the rest):\n1. 1. History\n\n### Section 1\n'+'history '*20,
                 'getSegments':'segment table '*20,
                 'getManagementInterviews:':'interview '*30+'\nCEO: offset obligations of 150 crore\nShowing 12 of 12.'}
        for case,reply,expect in (('labels',body+'\n'+refs,['A_concallSummary_Q4_FY26','A_concallSummary_Q3_FY26']),
                                  ('lost references',lost,['A_concallSummary_Q2_FY27','gap: Q1 FY27 summary missing or truncated by provider; no transcript URL listed'])):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                run=self.collector(Path(tmp),dict(replies,getConcallSummary=reply))
                run.issuer('A');run.save()
                m=json.loads((Path(tmp)/'processed/research_spec.json').read_text())['soic_material']
                self.assertEqual(list(m['concalls']['A'].values()),expect)
                self.assertEqual(m['reports']['A']['segments'],'A_segments_annual')
                self.assertEqual(m['reports']['A']['managementInterviews'],'A_managementInterviews_2024-04-01_2026-03-31_p1')
                self.assertEqual(m['reports']['A']['deepDive'],'A_deepDive_01')
                if case=='lost references': self.assertIn('response truncated by provider',m['partial']['A']['concallSummary'])
        with tempfile.TemporaryDirectory() as tmp:
            run=self.collector(Path(tmp),dict(replies,getConcallSummary=body+'\n'+refs))
            run.issuer('A');run.issuer('B');run.save()
            m=json.loads((Path(tmp)/'processed/research_spec.json').read_text())['soic_material']
            self.assertTrue(m['reports']['B']['segments'].startswith('gap:') and m['reports']['B']['deepDive'].startswith('gap:'))
            rows={r['id']:r for r in __import__('route_material').read_rows(Path(tmp)/'processed/source_register.csv')}
            self.assertEqual((rows['A_deepDive_01']['issuer'],rows['A_deepDive_01']['title']),('A','A deepDive 1 History'))
    def test_transcripts(self):
        import stockscans_fetch as sf, route_material as rm
        def pages(total,dense=False,count=True):
            def reply(a):
                if a['fromPage']>total: return ''
                if dense and a['maxPages']>5: return 'x\n[Truncated at 40,000 characters. Ask for fewer companies or periods to see the rest.]'
                last=min(total,a['fromPage']+a['maxPages']-1)
                head=f'{a["ssUrls"][0]} ({total} pages)\n' if count else a['ssUrls'][0]+'\n'
                return head+''.join(f'page {p} remarks '*10+'\n' for p in range(a['fromPage'],last+1))
            return reply
        labels=['Q2 FY27','Q1 FY27','Q4 FY26','Q3 FY26']
        for case,reply,calls,limits in (('counted',pages(25),[(1,10),(11,10),(21,5)],'Full transcript, 25 of 25 pages'),
                                        ('dense',pages(8,True),[(1,10),(1,5),(6,3)],'Full transcript, 8 of 8 pages'),
                                        ('uncounted',pages(12,count=False),[(1,10),(11,10),(21,10)],'page count not reported')):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                run=self.collector(root,{'getConcallSummary':self.concall(labels,3),'readDocument':reply},quarters=4,transcript_pages='all')
                run.concalls('A');run.save()
                reads=[(a['fromPage'],a['maxPages']) for t,a in run.codex.calls if t=='readDocument']
                self.assertEqual(reads,calls)
                sid='A_concall_transcript_Q3_FY26_full'
                self.assertEqual(json.loads((root/'processed/research_spec.json').read_text())['soic_material']['concalls']['A']['Q3 FY26'],sid)
                row={r['id']:r for r in rm.read_rows(root/'processed/source_register.csv')}[sid]
                self.assertIn(limits,row['limitations'])
                self.assertTrue(rm.recovery(row))
                text=(root/row['path']).read_text()
                self.assertIn('page 1 remarks',text);self.assertIn(f'page {8 if case=="dense" else 12} remarks',text)
        lost='\n'.join(f'## Concall Summary — A Ltd, {h} [{n}]\n\n'+'talk '*40 for n,h in enumerate(['Q2 FY27','Q1 FY27'],1))+'\n[Truncated at 40,000 characters.]'
        hits=[('2026-10-26','Automated Earnings Call Transcript','q2'),('2026-08-10','Earnings Call Transcript','q1'),
              ('2026-05-21','Automated Earnings Call Transcript','auto'),('2026-05-20','Earnings Call Transcript','q4'),
              ('2026-02-12','Earnings Call Transcript','q3'),('2025-11-10','Earnings Call Transcript','old'),('2026-02-01','Earnings Call - Intimation','notice')]
        search='\n\n'.join(f'- {d} · A Ltd · {t}\n  > management said\n  https://x/{u}.pdf#page=3' for d,t,u in hits)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            replies={'getConcallSummary':lost,'searchDocuments':search,'readDocument':pages(3)}
            run=self.collector(root,replies,quarters=4,transcript_pages='all')
            run.concalls('A');run.save()
            quarters=json.loads((root/'processed/research_spec.json').read_text())['soic_material']['concalls']['A']
            self.assertEqual(quarters,{'Q2 FY27':'A_concallSummary_Q2_FY27','Q1 FY27':'A_concall_transcript_Q1_FY27_full',
                                       'Q4 FY26':'A_concall_transcript_Q4_FY26_full','Q3 FY26':'A_concall_transcript_Q3_FY26_full'})
            links={a['ssUrls'][0] for t,a in run.codex.calls if t=='readDocument'}
            self.assertEqual(links,{'https://x/q1.pdf','https://x/q4.pdf','https://x/q3.pdf'})
            search_args=next(a for t,a in run.codex.calls if t=='searchDocuments')
            self.assertEqual((search_args['docType'],search_args['dateTo']),('Earnings Call','2026-03-31'))
            n=len(run.codex.calls)
            sf.Collector(root,run.codex,0).concalls('A')
            self.assertEqual(len(run.codex.calls),n)
        with tempfile.TemporaryDirectory() as tmp:
            run=self.collector(Path(tmp),{'getConcallSummary':lost,'searchDocuments':'0 hits.','readDocument':pages(3)},quarters=4,transcript_pages='all')
            run.concalls('A');run.save()
            quarters=json.loads((Path(tmp)/'processed/research_spec.json').read_text())['soic_material']['concalls']['A']
            self.assertEqual(quarters['Q1 FY27'],'gap: Q1 FY27 summary missing or truncated by provider; no transcript URL listed or found by search')
            self.assertIn('transcript search found no further calls',quarters['unlisted 3'])
        self.assertEqual([sf.fiscal(__import__('datetime').date.fromisoformat(d)) for d in ('2026-02-12','2026-05-20','2026-08-10','2026-10-26')],
                         ['Q3 FY26','Q4 FY26','Q1 FY27','Q2 FY27'])
        for header,count in (('https://x/a.pdf · Pages 1–10 of 25','25'),('Page 1 of 31','31'),('https://x/a.pdf (18 pages)','18'),
                             ('The filing has 22 pages.','22'),('https://x/a.pdf\nManagement remarks\nNo count here\nOur annual report of 300 pages',None)):
            self.assertEqual(sf.pages_of(header+'\nremarks'),int(count) if count else None)
        self.assertTrue(sf.past_end('readDocument: Error: fromPage 31 exceeds the page count'))
        self.assertFalse(sf.past_end('readDocument: Error: rate limit exceeded, retry after 60 seconds'))
        with tempfile.TemporaryDirectory() as tmp:
            def limited(a):
                if a['fromPage']>1: raise sf.Stop('readDocument: Error: rate limit exceeded')
                return 'https://x/a.pdf\n'+'remarks '*50
            run=self.collector(Path(tmp),{'getConcallSummary':self.concall(labels,3),'readDocument':limited},quarters=4,transcript_pages='all')
            with self.assertRaises(sf.Stop):run.concalls('A')
    def test_provider_extract(self):
        self.lean()
        self.sources['O']['url']='mcp:stockscans/getFinancialStatements {}'
        with self.assertRaisesRegex(ValueError,'provider extracts as original'):q.synthesis(self.s,self.c,self.sources,self.items,self.a,self.claims)
        self.sources['O']['url']='https://assets.example/annual.pdf#page=6'
        q.synthesis(self.s,self.c,self.sources,self.items,self.a,self.claims)
    def test_merge_rebuild(self):
        import route_material as rm
        from coverage_check import FIELDS
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);base=root/'processed';base.mkdir()
            row=dict(question='why',entity='A',soic_ids='',report_ids='R',primary_ids='O',claim_ids='C',as_of='2026-03-31',
                     finding='f',status='supported',gap='NA',owner='industry')
            rm.write_rows(base/'coverage_industry.csv',FIELDS,[row,dict(row,entity='B')])
            (base/'analysis_industry.json').write_text(json.dumps(dict(findings=dict(claims_for_finance=[1]),
                contradictions=[dict(claim='x',status='resolved')],projects_omission='services industry')))
            for _ in range(2): rm.merge(root)
            a=json.loads((base/'analysis.json').read_text())
            self.assertEqual((len(a['contradictions']),a['contradictions'][0]['owner'],a['projects_omission']),(1,'industry','services industry'))
            self.assertEqual(a['findings']['industry']['claims_for_finance'],[1])
            rm.write_rows(base/'coverage_industry.csv',FIELDS,[row])
            self.assertEqual(rm.merge(root)['coverage_rows'],1)
            before=(base/'analysis.json').read_text()
            rm.write_rows(base/'coverage_finance.csv',FIELDS,[dict(row,owner='finance')])
            (base/'analysis_finance.json').write_text(json.dumps(dict(findings={'peer':1})))
            with self.assertRaisesRegex(ValueError,'one coverage owner'):rm.merge(root)
            self.assertEqual((base/'analysis.json').read_text(),before)
            rm.write_rows(base/'coverage_finance.csv',FIELDS,[dict(row,owner='industry',question='how')])
            with self.assertRaisesRegex(ValueError,'need owner finance'):rm.merge(root)
    def test_incremental_route(self):
        import route_material as rm
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'raw').mkdir()
            def add(issuer,report,size):
                k=f'{issuer}_{report}';(root/'raw'/k).write_text(k+'x'*size)
                rm.register(root,dict(id=k,title=f'{issuer} {report}',publisher='StockScans',source_type='stockscans_report',issuer=issuer,
                    url='mcp',publication_date='unknown',path='raw/'+k,read_status='retrieved'))
            add('A','forensic',100);rm.route(root,budget=500)
            for issuer in 'BCDE': add(issuer,'forensic',400)
            rm.route(root,budget=500)
            routes=rm.load_routes(root/'processed')
            loads={}
            for r in routes.values(): loads[r['owner']]=loads.get(r['owner'],0)+int(r['bytes'])
            self.assertEqual(routes['A_forensic']['owner'],'finance')
            self.assertEqual(len(loads),5)
            self.assertTrue(all(v<=500 for v in loads.values()))
            rm.route(root,assign=['C=finance-9'])
            self.assertEqual(rm.load_routes(root/'processed')['C_forensic']['owner'],'finance-9')
            with self.assertRaisesRegex(ValueError,'Unknown --assign'):rm.route(root,assign=['Z=finance'])
            self.assertEqual(set(rm.route(root,budget=10**6,rebalance=True)),{'finance'})
            rm.route(root,budget=500,rebalance=True)
            (root/'processed/intelligence_finance.json').write_text('{}')
            add('F','forensic',400);rm.route(root,budget=500)
            self.assertIn(rm.load_routes(root/'processed')['F_forensic']['owner'],{r['owner'] for k,r in rm.load_routes(root/'processed').items() if k!='F_forensic'})
    def test_omission_names(self):
        segment=self.s['framework']['segments_map']['bank']
        segment['candidates']['Free cash flow']=segment['candidates'].pop('FCF')
        segment['omissions']={'Free cash flow':'deposits fund lending'}
        self.s['framework']['excluded']={'Free cash flow':'deposits fund lending'}
        q.framework(self.s)
        segment['omissions']['Free cash flow']=''
        with self.assertRaisesRegex(ValueError,'Explain omitted measure'):q.framework(self.s)
    def test_preflight(self):
        import stockscans_fetch as sf
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            run=self.collector(root,{'getFinancialStatements':'Consolidated statement FY26 revenue '*10})
            (root/'processed/cycle.json').write_text('{}')
            base=root/'processed'
            self.assertFalse(sf.fresh(base,6))
            sf.preflight(root,run.codex);sf.preflight(root,run.codex)
            cycle=json.loads((base/'cycle.json').read_text())
            self.assertEqual((len(run.codex.calls),cycle['provider_calls'],cycle.get('source_cache_hits')),(2,2,0))
            self.assertEqual(list((root/'raw').rglob('*')),[])
            self.assertFalse((base/'source_register.csv').exists())
            self.assertEqual(len(cycle['provider_check']['response_sha256']),64)
            self.assertEqual(cycle['provider_check']['basis'],'consolidated')
            self.assertTrue(sf.fresh(base,6))
            cycle['provider_check']['timestamp']='2026-01-01T00:00:00+05:30';(base/'cycle.json').write_text(json.dumps(cycle))
            self.assertFalse(sf.fresh(base,6))
            def fail(tool,**args): raise sf.Stop('rate limit exceeded')
            run.codex.call=fail
            with self.assertRaises(sf.Stop):sf.preflight(root,run.codex)
            self.assertEqual(json.loads((base/'cycle.json').read_text())['provider_check']['status'],'failed')
            self.assertFalse(sf.fresh(base,6))
    def test_merge_tables(self):
        import route_material as rm, validate_research as v
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)/'processed';base.mkdir()
            row=dict(id='C1',kind='reported',sources='S',value='1')
            for owner,ids in (('finance',['C1']),('finance-2',['C2'])):
                rm.write_rows(base/f'financials_{owner}.csv',v.FINANCIALS.split(),[dict(row,id=i) for i in ids])
            self.assertEqual(rm.merge(Path(tmp))['financials'],2)
            self.assertEqual(sorted(r['id'] for r in rm.read_rows(base/'financials.csv')),['C1','C2'])
            rm.write_rows(base/'financials_finance-2.csv',v.FINANCIALS.split(),[row])
            with self.assertRaisesRegex(ValueError,'written by both'):rm.merge(Path(tmp))
    def test_funnel(self):
        import usage, route_material as rm
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            rm.write_rows(base/'routing.csv',rm.FIELDS,[dict(source_id=k,issuer='A',report='guidance',owner='finance',path='raw/'+k,bytes=10) for k in ('R1','R2','R3')])
            (base/'research_spec.json').write_text(json.dumps(dict(soic_material=dict(reports={'A':{'forensic':'gap: none'}},
                partial={'A':{'guidance':['R4 truncated by provider']}}))))
            data={'R1':dict(decision='test'),'R2':dict(decision='test'),'R3':dict(decision='duplicate')}
            synth={'F':dict(intelligence=['R1','R2'],tests={'R1':dict(result='supports'),'R2':dict(result='unverified')})}
            slides=[dict(topic='Margins',sources=['R1']),dict(topic='APPENDIX',sources=['R2'])]
            out=dict(main_cited=['R1'],appendix_cited=['R2'])
            f=usage.funnel(base,data,synth,slides,[2],out)
            self.assertEqual({k:f['guidance'][k] for k in ('retrieved','retrieval_gaps','extracted','selected_for_testing','verified','synthesised','cited_main','cited_appendix','duplicate')},
                dict(retrieved=3,retrieval_gaps=1,extracted=3,selected_for_testing=2,verified=1,synthesised=2,cited_main=1,cited_appendix=1,duplicate=1))
            self.assertEqual(f['forensic']['retrieval_gaps'],1)
            roles=[dict(role='finance',tokens=dict(input_tokens=15))]
            self.assertEqual(usage.calibration(base,roles)['finance']['bytes_per_input_token'],2.0)
    def test_integrated_company57(self):
        self.c.update(workflow_version='5.7.1',scope='company',
                      provider_check=dict(status='live',issuer='firm',live_call=True))
        self.c['authors'].update(finance='fin',management='mgr',business='biz')
        self.integrated('company',company57=True)

    def integrated(self,scope,lean=False,company57=False):
        import validate_research as v, route_material as rm
        from coverage_check import FIELDS
        from intake import MATERIAL
        import csv, io, contextlib
        with tempfile.TemporaryDirectory() as t:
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
            types={k:'gap: not covered' for k in (MATERIAL if lean or company57 else REPORTS)};types['guidance']='R'
            if company57: types.pop('deepDive')
            soic=dict(soic_material=dict(issuers=['firm'],reports={'firm':types},
                      concalls={'firm':{'Q4 FY24':'gap: no calls held','Q3 FY24':'gap: no calls held'}})) if lean or company57 else \
                dict(soic_discovery=dict(queries=['rates'],issuers=['firm'],reports={'firm':types},sessions=[],gaps=['missing']))
            save('research_spec',dict(self.s,boundary='firm',peers=['firm'],metrics=['NIM'],exclusions=[],
                periods=dict(history='FY24',forward='none disclosed',collection=dict(COLLECTION,**{'from':'2023-04-01'})),
                supply_universe=['firm'],cutoff=day,confirmation=True,**soic))
            analysis=dict(self.a,findings=['F'],assumptions=[],contradictions=[],datasets={},arguments={},
                projects_omission='no projects',management_omission='no promises')
            save('analysis',{k:v for k,v in analysis.items() if k!='synthesis'} if lean else analysis)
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
            if company57:
                import company57 as co
                spec=json.loads((p/'research_spec.json').read_text())
                spec['peers']={'direct':[]}
                spec['periods']['collection'].update(annual_years=1,annual_labels=['FY24'],
                    quarter_labels=['Q4 FY24','Q3 FY24'],transcript_pages='all')
                save('research_spec',spec)
                docs=co.documents(p,spec,dict(self.c,company='firm'))
                for entry in docs.values(): entry.update(status='Not located',note='Issuer and exchanges have no publication')
                docs['firm / annual_report / FY24'].update(status='Registered',sources=['O'],note='Reviewed full annual')
                rows[1].update(url='https://issuer.example/annual',period='FY24')
                table('source_register',v.SOURCES.split(),rows)
                save('documents',docs)
            if lean or company57: rm.route(root)
            self.r['research'].update(findings=['F'],limitations=[],retests=[],checks={},inputs_sha256=gate('inputs')['inputs_sha256'])
            if lean:
                request=dict(id='X',inputs=['C'],period='FY24',unit='%')
                pre={k:v for k,v in analysis.items() if k!='synthesis'}
                for change,error in ((dict(),'neither ledgered'),(dict(id='C'),'not a derived'),(dict(gap='input not published'),None)):
                    request.update(change)
                    if 'gap' in change: request['id']='X'
                    save('analysis',dict(pre,findings=dict(industry=dict(claims_for_finance=[request]))))
                    if error:
                        with self.assertRaisesRegex(ValueError,error):gate('inputs')
                    else: gate('inputs')
                save('analysis',analysis)
                self.r['research']['inputs_sha256']=gate('research')['inputs_sha256']
            else: save('review',self.r)
            gate('research')
            save('storyboard',self.b)
            stamp=gate('plan')['story_sha256']
            for k in ('research','completeness') if lean else ('completeness',):self.r[k]['story_sha256']=stamp
            save('review',self.r);gate('storyboard')
            row['value']='4';table('financials',v.FINANCIALS.split(),[row])
            with self.assertRaisesRegex(ValueError,'stale'):gate('storyboard')

if __name__=='__main__':unittest.main()
