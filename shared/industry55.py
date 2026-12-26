"""Industry-only inventory, synthesis, continuity and independent challenge gates."""
import json
from collections import defaultdict
from urllib.parse import urldefrag
from quality import need, words

VERSION='5.5.0'
TOPICS=('structure','competition','profit_migration','constraints','outlook','capacity')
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
    from collection_review import load,digest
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

def plan(base,b,findings,claims,cycle,review=None):
    pages=b['pages']
    main=next((i for i,p in enumerate(pages) if p['title'].upper().startswith('APPENDIX')),len(pages))
    def page(n):
        need(type(n)==int and 1<=n<=main,'Industry synthesis belongs in the main narrative')
        return pages[n-1]
    for key in TOPICS:
        item=b['industry'][key]
        words(item,'comparison implication countercase monitor')
        need(page(item['page'])['findings'],'Link industry comparison to evidence')
    capacity=b['industry']['capacity']
    words(capacity,'visual constraint status limitations')
    need(capacity['visual'] in ('timeline','diagram','chart','not applicable'),'Choose a capacity visual')
    if capacity['visual']=='not applicable':words(capacity,'alternative')
    drivers=set()
    for n,p in enumerate(pages[:main],1):
        if not p['findings']:continue
        words(p,'relationship visual_choice alternative_reason')
        if p['claims']:
            keys=set(p['drivers'])
            need(keys and keys<=set(p['claims']),f'Identify critical claims on page {n}')
            drivers.update(keys)
    need(b['metrics'],'Define comparable metrics')
    for x in b['metrics'].values():
        words(x,'definition basis universe window denominator aggregation exceptions')
    if cycle.get('comparison_map') or cycle.get('prior_archive_path'):
        prior=b['continuity']
        need(prior['insights'] and prior['metrics'],'Compare economic insights and metric definitions')
        if cycle.get('comparison_map'):
            old=cycle['comparison_map'].replace('slide_map','storyboard')
            need(old!=cycle['comparison_map'] and '..' not in old and old.startswith('processed/'),'Use paired baseline filenames')
            path=(base.parent/old).resolve()
            need(path.is_relative_to(base.resolve()),'Invalid baseline path')
            baseline=json.loads(path.read_text())
            need(set(baseline.get('metrics',{}))<=set(prior['metrics']),'Prior metric missing')
            need({f for p in baseline['pages'] for f in p['findings']}<=set(prior['insights']),'Prior insight missing')
        for x in prior['metrics'].values():
            words(x,'before after reason comparable_series')
        for x in prior['insights'].values():
            words(x,'conclusion reason')
            need(x['action'] in ('retain','replace','retire'),'Prior insight disposition')
            if x['action']!='retire':need(x['page'] in range(1,len(pages)+1),'Missing successor page')
    if review is None:return
    for key in drivers:
        x=review['research']['drivers'][key]
        words(x,'method evidence result')
        need(x['status'] in ('confirmed','qualified','unresolved'),'Material number verification')
        if x['status']!='confirmed':words(x,'limitation')
    for key,f in findings.items():
        if not f['material']:continue
        x=review['research']['causality'][key]
        words(x,'evidence competing_explanation wording')
        need(x['status'] in ('established','supported','plausible','unresolved','descriptive'),'Causal strength')
    words(review['completeness']['inspection'],'capacity competition continuity visual_alternatives')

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
