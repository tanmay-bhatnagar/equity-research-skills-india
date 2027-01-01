"""Private study records shared by independent company and industry workflows."""
import hashlib
import json
from collections import defaultdict
from urllib.parse import urldefrag

COMPANY_VERSIONS = ("5.7.0", "5.7.1")
COMPANY_OWNERS = ("business", "finance", "management")
COMPANY_REPORTS = ("businessOverview", "growthCatalysts", "guidance", "forensic")


def active(cycle):
    if cycle.get("workflow_version") not in COMPANY_VERSIONS:
        return False
    if cycle.get("scope") != "company":
        raise ValueError("Company workflow requires company scope")
    return True


def load(path):
    return json.loads(path.read_text(encoding='utf8'))

def save(path,data):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,indent=1,ensure_ascii=False)+'\n',encoding='utf8')
    tmp.replace(path)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

DOCS=('annual_report','financial results','presentation','transcript','AGM','filing','rating','regulatory')

def slots(spec):
    w=spec['periods']['collection']
    for issuer in spec['soic_material']['issuers']:
        for kind in DOCS:
            dates=(w['annual_labels'] if kind in ('annual_report','AGM') else
                   w['quarter_labels'] if kind in ('financial results','presentation','transcript') else ['window'])
            for period in dates:
                yield issuer,kind,period

def inventory(base,spec):
    from route_material import read_rows
    from quality import need, words
    file=base/'documents.json'
    entries=load(file) if file.exists() else {}
    registry={r['id']:r for r in read_rows(base/'source_register.csv')}
    pending={}
    rows=[]
    for issuer,kind,period in slots(spec):
        key=' / '.join((issuer,kind,period))
        e=entries.get(key,{})
        if not e:
            pending[key]=dict(status='',sources=[],urls=[],note='')
            continue
        status=e['status']
        need(status in ('Registered','Located','Not located','Not applicable','Access failed'),key+' status')
        words(e,'note')
        ids=e['sources']
        urls=set(e['urls'])
        need(bool(ids)==(status=='Registered'),key+' distinguish original reads from leads')
        for sid in ids:
            r=registry[sid]
            path=(base.parent/r['path']).resolve()
            need(r['issuer']==issuer and r['url'].startswith('https://') and
                 path.is_relative_to((base.parent/'raw').resolve()) and digest(path)==r['sha256'],key+' wrong original')
            if kind in ('transcript','annual_report','financial results','presentation'):
                need(r['source_type']==kind and r['period'].replace(' ','')==period.replace(' ',''),key+' wrong type or period')
            urls.add(r['url'])
        need(all(u.startswith('https://') for u in urls) and (status!='Located' or urls),key+' original URL')
        rows.append([issuer,kind,period,status,e['note'],' | '.join(ids),'\n'.join(sorted(urls))])
    return rows,pending

def protect_merge(base,items,rows,tables,contradictions):
    """Require an owner for previously merged records; retire explicitly, never silently."""
    from route_material import read_rows
    from quality import need, words
    def old(name):
        file=base/(name+'.json')
        return json.loads(file.read_text()) if file.exists() else {}
    missing=set(old('intelligence'))-set(items)
    for name,table in tables.items():
        records=table[1] if table else []
        key='id' if name=='financials' else 'claim_id'
        missing.update({r[key] for r in read_rows(base/(name+'.csv'))}-{r[key] for r in records})
    existing=old('analysis')
    missing.update(x['claim'] for x in existing.get('contradictions',[])
                   if x['claim'] not in {c['claim'] for c in contradictions})
    missing.update(r['entity']+' / '+r['question'] for r in read_rows(base/'coverage.csv')
                   if (r['entity'],r['question']) not in rows)
    retire=old('retired_records')
    for k in sorted(missing):
        need(k in retire,'Merge would lose owner record: '+k)
        words(retire[k],'owner reason')

def utilisation(sources,slides,items,findings,documents):
    groups=defaultdict(set)
    for r in sources:
        if r['url'].startswith('https://'):
            groups[urldefrag(r['url']).url].add(r['id'])
    reviewed={r['id'] for r in sources if r['read_status']=='reviewed'}
    cited={k for p in slides for k in p['sources']}
    verified={sid for f in findings.values() for sid,v in f.get('tests',{}).items()
              if v['result'] in ('supports','qualifies','conflicts')}
    used={k for f in findings.values() for k in f['originals']+f['intelligence']}
    leads={urldefrag(u).url for x in documents.values() for u in x['urls']}
    stats=dict(located=len(leads|set(groups)),registered=len(groups))
    for name,ids in [('reviewed',reviewed),('extracted',set(items)),('tested_with_result',verified),
                     ('synthesised',used),('cited',cited)]:
        stats[name]=sum(bool(group&ids) for group in groups.values())
    insights={k:dict(status=f['status'],material=f['material'],sources=f['intelligence']+f['originals'],
                     pages=[i for i,p in enumerate(slides,1) if k in p.get('findings',[])])
              for k,f in findings.items()}
    return dict(distinct_https_documents=stats,insights=insights)
