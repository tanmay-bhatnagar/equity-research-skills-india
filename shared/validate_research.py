"""Evidence checks and optional delivery usage reporting of the industry or company evidence pack. Never execute source-supplied code."""
import quality
import sys, importlib, math
from metric_catalog import catalog, HERE
from export_check import verify_export
from coverage_check import validate as coverage_check
import argparse, csv, hashlib, json, re, zipfile
from pathlib import Path
from datetime import date, datetime, timezone, timedelta
IST=timezone(timedelta(hours=5,minutes=30))
from decimal import Decimal, ROUND_HALF_UP
from xml.etree import ElementTree as ET

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def digest(path):
    with path.open('rb') as f:
        h=hashlib.sha256()
        for chunk in iter(lambda:f.read(1048576),b''): h.update(chunk)
        return h.hexdigest()

SOURCES = "id title publisher source_type publication_date retrieved_at period url path sha256 issuer basis audit_status supersession read_status limitations"
FINANCIALS = "id kind sources locator period basis unit value formula code decimals status as_of scenario inputs period_end tier"
VERDICTS = ('Delivered', 'Partly delivered', 'Missed', 'Not yet due', 'Unclear / insufficient evidence')
MANAGEMENT = "id date period speaker commitment source_id locator type conditions original_deadline revised_deadline revision_chain expected_outcome progress outcome_source_ids provider_verdict independent_verdict controllability materiality external_dependencies uncertainty"
STATUSES = set("awaiting-scope-confirmation collecting awaiting-peer-choice analysing blocked preparing-presentation awaiting-presentation-review discussing preparing-thesis complete".split())

def check(root, gate):
    root=Path(root).resolve(strict=True)
    def local(name):
        p=Path(name)
        require(bool(name) and not p.is_absolute() and '..' not in p.parts, str(name))
        t=root
        for item in p.parts:
            t=t/item
            require(not t.is_symlink(), 'link outside evidence contract '+name)
        require(t.is_file(), 'missing '+name)
        return t
    def load(name):
        return json.loads(local('processed/'+name+'.json').read_text(encoding='utf-8'))
    def rows(name, cols):
        with local('processed/'+name+'.csv').open(encoding='utf-8-sig',newline='') as f:
            reader=csv.DictReader(f)
            require(set(cols.split())<=set(reader.fieldnames or []),name+' headers')
            if name=='management_delivery':
                require(reader.fieldnames==MANAGEMENT.split(), 'management header order')
            require(len(reader.fieldnames)==len(set(reader.fieldnames)),name+' duplicate header')
            result=list(reader)
            require(result or name=='management_delivery',name+' empty')
            for n,row in enumerate(result,2):
                require(None not in row and None not in row.values(),f'{name} row {n} invalid width')
                require(all((row.get(k) or '').strip() for k in cols.split()),f'{name} row {n} missing field')
            return result
    def unique(items,key):
        result={x[key]:x for x in items}
        require(len(result)==len(items),'duplicate '+key)
        return result
    c=load('cycle')
    from study_records import active
    company=active(c)
    if company: import company57
    lean=quality.lean(c)
    written=quality.written(c)
    modern=quality.managed(c)
    for name,keys in [('cycle','cycle_id scope start_timestamp stage status last_user_instruction workers provider_check output_paths'),
                      ('research_spec','boundary questions peers periods metrics exclusions cutoff confirmation '+('soic_material' if written else 'soic_discovery'))]:
        j=load(name)
        for k in keys.split():
            require(k in j and (j[k] or k=='exclusions' or (company and k=='peers')), name+' missing '+k)
    windows=load('research_spec')['periods']
    require(isinstance(windows,dict) and windows.get('history') and windows.get('forward'),'confirm both windows')
    if 'framework' in load('research_spec') and 'segments_map' in load('research_spec')['framework']:
        require(modern,'Unsupported workflow version for structured research')
    require(modern or gate not in ('plan','storyboard'),'Storyboard gates require a managed workflow')
    scope=c['scope']
    if lean and scope=='industry':
        from collection_review import check
        check(root/'processed',load('research_spec'),c)
    require(scope in ('industry','company') and c['provider_check'].get('status')=='live','scope or live check missing')
    require(c['stage'] in (1,2,3,4) and c['status'] in STATUSES, 'cycle stage or status')
    require(c['review_path']=='processed/review.json' and c['discussion_path'] in (None,'processed/discussion_summary.docx'),'cycle document paths')
    if scope=='industry':
        require(load('research_spec').get('supply_universe') and c['status']!='preparing-thesis','industry scope')
    else:
        require(c['company'] and (c['thesis_path'] is None or c['thesis_path']==f"processed/{c['cycle_id']}_investment_thesis.docx"),'company identity or thesis path')
    require(c['start_timestamp'].endswith('+05:30'),'use IST timestamp')
    spec=load('research_spec')
    cutoff=date.fromisoformat(spec['cutoff'])
    require('prior_archive_path' in c,'missing archive field')
    prior=c['prior_archive_path']
    if prior is not None:
        require(re.fullmatch(r'archive/[A-Za-z0-9_-]+',prior),'invalid prior archive')
        local(prior+'/_archive_manifest.json')
    require(isinstance(c['output_paths'],list) and all(re.fullmatch(r'processed/[^/]+',x) and not x.endswith(('/.','/..')) for x in c['output_paths']),'output paths')
    analysis=load('analysis')
    require(analysis['findings'] and 'coverage' not in analysis,'require findings and coverage.csv only')
    inputs=['processed/'+x for x in ('research_spec.json','financials.csv','source_register.csv','coverage.csv')]
    sources=unique(rows('source_register',SOURCES),'id')
    if company:
        require(not any(s['source_type']=='stockscans_report' and 'deepDive' in s['title']
                        and s['read_status']=='reviewed' for s in sources.values()),
                'Deep Dive cannot support a company study')
    raw=root/'raw'
    require(raw.is_dir() and not raw.is_symlink(),'raw directory')
    originals={}
    for file in raw.rglob('*'):
        require(not file.is_symlink(),'raw link')
        if file.is_file() and file.name!='.DS_Store':
            h=digest(file)
            require(h not in originals,'duplicate raw '+str(file))
            originals[h]=file
    registered=set()
    for key,s in sources.items():
        if s['path']=='NA':
            require(s['read_status']!='reviewed',key+' missing reviewed file')
            continue
        path=local(s['path'])
        require(path not in registered,key+' duplicate source path')
        registered.add(path)
        require(s['path'].startswith('raw/') and originals.get(s['sha256'])==path,key+' hash or path mismatch')
    require(registered==set(originals.values()),'unregistered evidence')
    for x in analysis['contradictions']:
        require(x['status'] in ['resolved','qualified','excluded'],x['claim']+' requires resolution')
    claims=unique(rows('financials',FINANCIALS),'id')
    if written and isinstance(analysis['findings'],dict):
        for owner,part in analysis['findings'].items():
            for n,x in enumerate(part.get('claims_for_finance',[]) if isinstance(part,dict) else [],1):
                require(isinstance(x,dict) and isinstance(x.get('id'),str) and x['id'].strip(),
                        f'{owner} claims_for_finance {n} needs the claim id finance will ledger')
                if x['id'] in claims: require(claims[x['id']]['kind']=='derived',x['id']+' requested calculation is not a derived claim')
                else: require(len(str(x.get('gap','')).split())>=2,x['id']+' requested calculation neither ledgered nor explained as a gap')
    reviewed={k for k,v in sources.items() if v['read_status']=='reviewed'}
    if lean and scope=='industry':
        outstanding=set(c.get('collection_review',{}).get('originals',[]))-reviewed
        require(not outstanding,'Unreviewed fallback originals: '+str(sorted(outstanding)))
    with local('processed/coverage.csv').open(encoding='utf-8-sig',newline='') as stream:
        coverage_check(stream,reviewed=reviewed,claims=claims,cutoff=cutoff,final=gate!='inputs',sessions=not written)
    if modern or c.get('workflow_version')=='5.2.0' or 'issuers' in spec['soic_discovery']:
        from intake import check as intake_check
        with local('processed/coverage.csv').open(encoding='utf-8-sig',newline='') as stream:
            intake_check(spec,c,list(sources.values()),list(csv.DictReader(stream)),root/'processed',final=written or gate!='inputs')
        if written: inputs.append('processed/routing.csv')
    if scope=='company':
        if company:
            company57.documents(root/'processed',spec,c,final=True)
            inputs.append('processed/documents.json')
        inputs.append('processed/management_delivery.csv')
        ledger=unique(rows('management_delivery',MANAGEMENT),'id')
        require(ledger or analysis.get('management_omission'),'explain absence of commitments')
        for k,row in ledger.items():
            require(all(row[x]!='NA' for x in ('id','commitment','type','independent_verdict')), k+' incomplete commitment')
            require(row['independent_verdict'] in VERDICTS, k+' invalid independent_verdict, expected one of '+', '.join(VERDICTS))
            require(row['source_id'] in reviewed and row['locator']!='NA',k+' missing commitment source')
            if company: company57.commitment(k,row,sources,c['company'],cutoff)
            if row['outcome_source_ids']!='NA':
                require(all(v.strip() in reviewed for v in row['outcome_source_ids'].split('|')),k+' outcome references')
    library=catalog()
    def script(name):
        require(name.startswith('processed/') and local(name).suffix=='.py','unsafe script '+name)
        return digest(local(name))
    def split(text):
        return [i.strip() for i in text.split('|')]
    def rounded(value,x):
        return Decimal(str(value)).quantize(Decimal(1).scaleb(-int(x['decimals'])),ROUND_HALF_UP)
    material=set()
    for key,x in claims.items():
        require(x['locator']!='NA',key+' missing locator')
        require(x['tier'] in (('2','3') if x['kind']=='derived' else ('1',)),key+' tier')
        if x['tier']=='3':
            material.add(key)
        if x['kind']=='derived' and x['code']!='library':
            script(x['code'])
            inputs.append(x['code'])
        require(x['kind'] in ('reported','derived','assumption','qualitative'),key+' kind')
        for sid in split(x['sources']):
            require(sid in sources and sources[sid]['read_status']=='reviewed',key+' unreviewed '+sid)
        if x['kind']!='qualitative':
            require(Decimal(str(x['value'])).is_finite() and 0<=int(x['decimals'])<=12,key+' invalid number')
        if x['kind']=='derived':
            require(x['formula'] in library and library[x['formula']][0].stem!='data_validation', key+' missing calculation')
    for key,x in claims.items():
        status=x['status']
        require(status in {'actual','guidance','external_forecast','assumption','estimate','scenario','context','required_growth'},key+' invalid status')
        vintage=date.fromisoformat(x['as_of'])
        require(vintage<=cutoff,key+' past cutoff')
        for sid in split(x['sources']):
            pub=sources[sid]['publication_date']
            require(pub in ('NA','unknown') or date.fromisoformat(pub)<=vintage,key+' later publication')
        if status=='actual':
            end=date.fromisoformat(x['period_end'])
            require(end<=vintage and end<=datetime.now(IST).date(),key+' future actual')
            fiscal=re.fullmatch(r'(?:(Q[1-4])\s*)?FY(\d{2}|\d{4})',x['period'],re.I)
            if fiscal:
                year=int(fiscal[2])+(2000 if len(fiscal[2])==2 else 0)
                q=int((fiscal[1] or 'Q4')[1])
                require(end==date(year-int(q<4),[6,9,12,3][q-1],[30,30,31,31][q-1]),key+' fiscal period mismatch')
        require((status in {'context','actual'}) == (x['scenario']=='NA'),key+' check scenario label')
        require(status!='context' or x['kind']=='qualitative',key+' numeric context')
        require(x['kind']!='assumption' or status=='assumption',key+' unlabelled assumption')
        require(status!='assumption' or x['kind'] in {'assumption','qualitative'},key+' assumption kind')
        refs=split(x['inputs']) if x['inputs']!='NA' else []
        require(bool(refs)==(x['kind']=='derived'),key+' check input list')
        for ref in refs:
            require(ref in claims,key+' unknown input '+ref)
            source=claims[ref]
            require(source['as_of']<=x['as_of'],key+' input from later vintage')
            if status=='actual':
                require(source['status']=='actual',key+' non-actual input labelled actual')
            elif status in {'guidance','external_forecast'}:
                require(source['status'] in {'actual',status},key+' mixed forecast must be estimate or scenario')
        if refs:
            labels={claims[i]['status'] for i in refs}
            require(not labels & {'context','required_growth'},key+' invalid calculation input')
            if status in ('guidance','external_forecast'):
                require(status in labels,key+' no published forward input')
            if status=='estimate':
                require(labels & {'estimate','external_forecast','guidance'} and not labels & {'scenario','assumption'},key+' estimate lineage')
            if status=='scenario':
                require(labels & {'scenario','assumption'},key+' scenario lineage')
            require((status=='required_growth')==(x['formula']=='required_growth'),key+' required growth label')
            if status=='required_growth':
                require(len(refs)==3 and claims[refs[0]]['status']=='actual' and claims[refs[2]]['status']=='actual',key+' target lineage')
                target=claims[refs[1]]
                published_case=(target['status']=='scenario' and target['kind']=='reported'
                                and target['scenario']==x['scenario']
                                and not re.search('illustrat|hypothetical',target['scenario'],re.I))
                require(target['status'] in ('guidance','external_forecast') or published_case,key+' unpublished target')
        else:
            require(status!='required_growth',key+' missing target inputs')
    visiting=set()
    done=set()
    def trace(k):
        if k in done:return
        require(k not in visiting,k+' circular inputs')
        visiting.add(k)
        if claims[k]['kind']=='derived':
            for ref in split(claims[k]['inputs']):trace(ref)
        visiting.remove(k)
        done.add(k)
    for k in claims:trace(k)
    for key,x in claims.items():
        if x['kind']!='derived':
            continue
        name=x['formula']
        path=library[name][0]
        # Only the maintained skill library can run. Pack scripts remain inert.
        if str(path.parent) not in sys.path:
            sys.path.append(str(path.parent))
        module=importlib.import_module(path.stem)
        require(Path(module.__file__).resolve()==path,'unexpected library module')
        ids=split(x['inputs'])
        if company: company57.comparable(key,x,[claims[i] for i in ids])
        args=analysis.get('arguments',{}).get(key)
        if args is None:
            if name in ('total','mean','median'):
                args=[ids]
            elif name=='weighted_mean':
                require(len(ids)%2==0,key+' expected equal values and weights')
                args=[ids[:len(ids)//2],ids[len(ids)//2:]]
            elif name in ('rank','outlier_flag'):
                args=[ids[0],ids[1:]]
            elif name=='percentile':
                args=[ids[:-1],ids[-1]]
            else:
                args=ids
        used=[]
        def resolve(arg):
            if isinstance(arg,list):
                return [resolve(i) for i in arg]
            used.append(arg)
            return Decimal(claims[arg]['value'])
        value=getattr(module,name)(*resolve(args))
        require(used==split(x['inputs']) and math.isfinite(value) and math.isclose(value,float(x['value']),rel_tol=1e-12,abs_tol=1e-12) and rounded(value,x)==rounded(x['value'],x),key+' calculation mismatch')
    require(not (root/'processed/projects.csv').is_symlink(),'linked project table')
    if (root/'processed/projects.csv').exists():
        inputs.append('processed/projects.csv')
        seen_projects=set()
        seen_claims=set()
        for x in rows('projects','claim_id status scenario as_of project_id player sub_industry geography phase project_type stage metric period unit value'):
            k=x['claim_id'].strip()
            identity=tuple(x[f].strip() for f in ('project_id','phase','metric','period'))
            require(identity not in seen_projects,k+' duplicate project phase, metric and period')
            require(k not in seen_claims,k+' duplicate project claim')
            seen_projects.add(identity)
            seen_claims.add(k)
            require(k in claims and all(x[f]==claims[k][f] for f in ('status','scenario','as_of','period','unit','value')),k+' inconsistent project')
            require(x['stage'] in 'announced approved funded under_construction commissioning ramping operational delayed suspended cancelled'.split(),k+' stage')
            require(x['project_type'] in 'greenfield brownfield maintenance replacement debottlenecking acquisition closure other'.split(),k+' project type')
    else:
        require(analysis.get('projects_omission'),'explain project omission')
    modules={library[x['formula']][0] for x in claims.values() if x['kind']=='derived'}
    modules.add(HERE/'data_validation.py')
    dependencies=sorted((m.name,digest(m)) for m in modules)
    if modern:
        inputs.append('processed/intelligence.json')
        items=load('intelligence')
        if lean and gate=='inputs': quality.intelligence(spec,c,sources,items,root)
        else: findings=quality.synthesis(spec,c,sources,items,analysis,claims)
    research={k:v for k,v in analysis.items() if k!='datasets'}
    datasets_hash=hashlib.sha256(json.dumps(analysis.get('datasets',{}),sort_keys=True).encode()).hexdigest()
    fingerprint=hashlib.sha256(json.dumps([c['cycle_id'],scope,c.get('company'),research,dependencies,[(p,digest(local(p))) for p in sorted(set(inputs))]],sort_keys=True).encode()).hexdigest()
    print('inputs_sha256',fingerprint)
    print('datasets_sha256',datasets_hash)
    # v5.4.0 merges research and completeness review into one pass after the storyboard.
    if gate in (('storyboard','delivery') if lean else ('research','plan','storyboard','delivery')):
        review=load('review')
        r=review['research']
        require({'findings','limitations','retests','checks'}<=r.keys(),'incomplete research review')
        require(r['verdict']=='pass' and r['inputs_sha256']==fingerprint and r['reviewer'],'research review missing or stale')
        require(material<=r['checks'].keys(),'missing material checks')
        for key,item in r['checks'].items():
            require(key in claims, key+' unknown research check claim ID')
            require(key in material, key+' research checks accept only Tier 3 derived claims. Record other verification in findings.')
            x=claims[key]
            h=script(item['code'])
            require(h==item['sha256'] and h!=digest(library[x['formula']][0]) and (x['code']=='library' or h!=script(x['code'])),key+' reviewer script')
            require(rounded(item['value'],x)==rounded(x['value'],x),key+' reviewer mismatch')
        if modern:
            quality.challenge(r,quality.roles(c),'originals calculations reconciliation'.split())
    if modern and gate in ('plan','storyboard','delivery'):
        b=load('storyboard')
        prior=quality.prior_inventory(root,c)
        stamp=quality.storyboard(findings,items,b,[fingerprint] if lean else review,sources,claims,prior)
        if c.get('workflow_version')=='5.5.0':
            import industry55
            industry55.plan(root/'processed',b,findings,claims,c,None if gate=='plan' else review)
            if gate=='delivery':
                quality.words(review['presentation']['inspection'],'density continuity capacity')
        print('story_sha256',stamp)
        if gate!='plan':
            quality.approve(c,review,stamp,gate=='delivery')
            print('approval_sha256',quality.sha(review['completeness']))
        if gate=='delivery':
            slides=review['presentation']['slides']
            quality.match(b['pages'],slides)
            if company:
                for i,(p,s) in enumerate(zip(b['pages'],slides),1):
                    require(s.get('page')==i and sorted(p['findings'])==sorted(s.get('findings',[])),
                            'Company slide order or findings changed '+str(i))
    if gate=='delivery':
        require(c.get('deck') and c.get('deck_sha256'),'cycle.json needs deck and deck_sha256')
        require(c['deck'] in c['output_paths'] and c['deck'].endswith('.pptx'),'deck path')
        deck=local(c['deck'])
        if scope=='company':
            require(c['deck']==f"processed/{c['cycle_id']}_company_dossier.pptx",'company deck path')
        result=review['presentation']
        require({'findings','limitations','repairs','slides'}<=result.keys(),'incomplete presentation review')
        require(result['verdict']=='pass' and result['reviewer'] and result['inputs_sha256']==fingerprint and digest(deck)==c['deck_sha256']==result['deck_sha256'],'presentation review missing or stale')
        require(result.get('datasets_sha256')==datasets_hash,'presentation datasets changed or unreviewed')
        for slide in result['slides']:
            require(slide['sources'] and all(i in sources and sources[i]['read_status']=='reviewed' for i in slide['sources']),'slide references')
        verify_export(deck,result['slides'],analysis['datasets'],claims,check_titles=company)

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('study',type=Path)
    cli.add_argument('--gate',choices=['inputs','research','plan','storyboard','delivery'],required=True)
    cli.add_argument('--log',action='append',default=[],metavar='ROLE=PATH')
    ns=cli.parse_args()
    try:
        check(ns.study,ns.gate)
        if ns.gate=='delivery' and json.loads((ns.study/'processed/cycle.json').read_text()).get('workflow_version') in ('5.2.0',quality.VERSION,'5.7.0','5.7.1',*quality.INDUSTRY_VERSIONS):
            from usage import main as usage_report
            opts=[str(ns.study),'--through',datetime.now(IST).isoformat()]
            for log in ns.log:
                opts.extend(['--log',log])
            usage_report(opts)
        print(ns.gate,'records consistent. Check actual source meaning, slide contents and independent review separately.')
    except (ValueError,KeyError,TypeError,ArithmeticError,OSError,zipfile.BadZipFile,ET.ParseError) as exc:
        cli.error(str(exc))
