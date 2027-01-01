"""Check SOIC intake before assigning research. Print only outstanding work."""
import argparse, csv, json
from pathlib import Path
from coverage_check import FIELDS
from study_records import active, COMPANY_REPORTS, COMPANY_OWNERS

REPORTS = COMPANY_REPORTS + ('deepDive',)
EXTRAS = ('concallSummary','managementInterviews','segments')
MATERIAL = REPORTS + EXTRAS
COMPANY_MATERIAL = COMPANY_REPORTS + EXTRAS

def require(ok, error):
    if not ok:
        raise ValueError(error)

def material(spec, cycle, sources, matrix, base, final=False):
    """Shared intake: SOIC written material per issuer, routed to one owner each."""
    import quality
    from route_material import load_routes, read_rows, routable, windows
    m = spec['soic_material']
    if active(cycle):
        from company57 import universe
        require(universe(spec,cycle)==cycle['provider_check'].get('issuer') and cycle['provider_check'].get('live_call'),
                'Live focal statement check required')
        require(set(m.get('concalls',{}))==set(m['issuers']), 'Missing or unapproved concall issuer')
        for entity, calls in m['concalls'].items():
            require(set(calls)==set(windows(spec)['quarter_labels']),entity+' mismatched quarters')
            for label,sid in calls.items():
                if sid.startswith('gap:'): continue
                r=next((r for r in sources if r['id']==sid),{})
                require((r.get('source_type')=='transcript' and r.get('period')==label)
                        or r.get('title','').endswith('concallSummary '+label),entity+' wrong quarter '+label)
    elif cycle.get('workflow_version')=='5.5.0' or 'collection_review' in cycle or cycle.get('status') in ('collecting','awaiting-coverage-review') or 'quarter_labels' in windows(spec):
        from collection_review import check
        check(base,spec,cycle)
    require(cycle['provider_check']['status']=='live' and spec.get('confirmation'), 'Confirm scope and live provider first')
    catalog = {r['id']:r for r in sources}
    education = quality.education(spec, catalog)
    require(isinstance(m.get('issuers'),list) and m['issuers'] and set(m['issuers'])==set(m.get('reports',{})),
            'Report coverage differs from approved issuer list')
    expected = windows(spec)['quarters']
    for entity in m['issuers']:
        calls = m.get('concalls',{}).get(entity)
        require(isinstance(calls,dict) and len(calls)==expected, f'{entity} concall quarters unverified: expected {expected}')
        for quarter, value in calls.items():
            row = catalog.get(value,{})
            require((isinstance(value,str) and value.startswith('gap:') and len(value[4:].split())>=2) or (row.get('issuer')==entity and
                    ((row['source_type']=='stockscans_report' and 'concallSummary' in row['title']) or row['source_type']=='transcript')),
                    f'{entity} {quarter} concall missing or unexplained')
    for entity, types in m['reports'].items():
        if active(cycle):
            require('deepDive' not in types, 'Company report selection excludes Deep Dive')
        for name in (COMPANY_MATERIAL if active(cycle) else MATERIAL):
            value = types.get(name)
            gap = isinstance(value,str) and value.startswith('gap:') and len(value[4:].split())>=2
            ids = value if isinstance(value,list) else [value]
            require(gap or (ids and all(isinstance(k,str) and catalog.get(k,{}).get('source_type')=='stockscans_report'
                    and catalog[k]['issuer']==entity and name in catalog[k]['title'] for k in ids)),
                    f'{entity} {name} missing, mislabelled or unexplained')
    routes = load_routes(base)
    if active(cycle):
        require(all(r['owner'] in COMPANY_OWNERS and r['report']!='deepDive' and sid in catalog and r['issuer']==catalog[sid]['issuer']
                    and r['path']==catalog[sid]['path'] for sid,r in routes.items()),'Invalid company assignment')
        require(len(routes)==len(read_rows(base/'routing.csv')), 'Duplicate owner')
        if final:
            require(set(m['issuers']) <= {r['entity'] for r in matrix},'Missing approved company or peer coverage')
    removed=set(m.get('removed_issuers',[]))-set(m['issuers'])
    require(not any(r['issuer'] in removed for r in routes.values()),'Rebuild routing after peer changes')
    unrouted = {k for k,r in catalog.items() if routable(r) and r['issuer'] not in removed
                and not (active(cycle) and 'deepDive' in r['title'])} - routes.keys()
    require(not unrouted, 'Run route_material.py for '+', '.join(sorted(unrouted)))
    path = base/'intelligence.json'
    packet = json.loads(path.read_text()) if path.exists() else {}
    quality.intelligence(spec,cycle,catalog,packet,base.parent,partial=not final)
    jobs = {}
    for sid, route in routes.items():
        require(sid in catalog, 'Routed source missing from register '+sid)
        if sid not in packet:
            require(not final, 'Unextracted routed material '+sid)
            jobs.setdefault(route['owner'],[]).append(dict(source=sid,task='extract',report=route['report'],issuer=route['issuer'],path=route['path']))
    for row in matrix:
        require(all(row[x].strip() for x in ('entity','question','owner','finding')), 'Incomplete intake row')
        for sid in filter(None, map(str.strip,row['soic_ids'].split('|'))):
            require(sid in education and catalog[sid]['read_status']=='reviewed', 'soic_ids accepts only reviewed educational lookups: '+sid)
        for sid in filter(None, map(str.strip,row['report_ids'].split('|'))):
            require(catalog.get(sid,{}).get('source_type')=='stockscans_report' and catalog[sid]['read_status']=='reviewed', 'Wrong or unread source '+sid)
        if not row['report_ids'].strip():
            require(row['gap'].strip(), 'Explain missing SOIC report')
        if row['status']=='unresolved':
            jobs.setdefault(row['owner'],[]).append(dict(task='resolve',entity=row['entity'],question=row['question'],gap=row['gap']))
    return jobs

def check(spec, cycle, sources, matrix, base=None, final=False):
    import quality
    if quality.written(cycle):
        return material(spec, cycle, sources, matrix, base, final)
    modern=cycle.get('workflow_version')==quality.VERSION
    if modern:
        packet=json.loads((base/'intelligence.json').read_text())
        quality.intelligence(spec,cycle,{r['id']:r for r in sources},packet,base.parent)
    discovery = spec['soic_discovery']
    require(cycle['provider_check']['status']=='live' and spec.get('confirmation'), 'Confirm scope and live provider first')
    require(discovery.get('queries') or discovery.get('unavailable_reason'), 'Record SOIC discovery')
    reviewed = {r['id']:r['source_type'] for r in sources if r['read_status']=='reviewed' and r['path']!='NA'}
    require(isinstance(discovery['issuers'],list) and discovery['issuers'], 'Missing named research universe')
    reports = discovery['reports']
    catalog={r['id']:r for r in sources}
    retained=set()
    require(set(discovery['issuers']) == set(reports), 'Report coverage differs from approved issuer list')
    for entity, types in reports.items():
        for name in REPORTS:
            source = types.get(name)
            require(isinstance(source,str) and (reviewed.get(source)=='stockscans_report' or
                    (source.startswith('gap:') and source[4:].strip())), f'{entity} {name} missing or unread')
            if source in reviewed:
                require(catalog[source]['issuer']==entity and name in catalog[source]['title'],
                        f'Check issuer and report type for {source}')
                retained.add(source)
        ids=[types[k] for k in REPORTS if types[k] in reviewed]
        require(len(ids)==len(set(ids)), 'Do not count the same report twice for '+entity)
    sessions = discovery['sessions']
    require(sessions or discovery.get('gaps'), 'Explain absence of relevant SOIC sessions')
    used = set()
    for s in sessions:
        require(all(str(s.get(k) or '').strip() for k in ('session','locator','argument','test','source')), 'Incomplete SOIC passage')
        require(reviewed.get(s['source'])=='soic_session','Unreviewed SOIC source')
        used.add(s['source'])
    referenced=set()
    covered=set()
    jobs={}
    for row in matrix:
        require(all(row[x].strip() for x in ('entity','question','owner','finding')), 'Incomplete intake row')
        for key in ('soic_ids','report_ids'):
            for sid in filter(None, map(str.strip,row[key].split('|'))):
                require(reviewed.get(sid)==('soic_session' if key=='soic_ids' else 'stockscans_report'), 'Wrong or unread source '+sid)
                if key=='report_ids':
                    referenced.add(sid)
                if key=='soic_ids':
                    require(sid in used, 'Missing session argument for '+sid)
                    covered.add(sid)
        if not row['soic_ids'] or not row['report_ids']:
            require(row['gap'].strip(),'Explain missing stream')
        if row['gap'].strip():
            jobs.setdefault(row['owner'],[]).append({k:row[k] for k in ('entity','question','gap','soic_ids','report_ids')})
    require(matrix and used <= covered, 'Map relevant sessions to coverage.csv')
    omitted=discovery.get('excluded_reports',{})
    require(all(str(omitted.get(k) or '').strip() for k in retained-referenced),
            'Map each reviewed report to a finding or explain its exclusion')
    if modern:
        for sid,x in packet.items():
            if x['decision']=='test':
                jobs.setdefault(x['owner'],[]).append(dict(source=sid,question=x['question'],check=x['check']))
    return jobs

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('study',type=Path)
    cli.add_argument('--owner')
    args=cli.parse_args()
    base=args.study/'processed'
    def read(name):
        return json.loads((base/(name+'.json')).read_text())
    def rows(name):
        if name=='coverage' and not (base/'coverage.csv').exists() and 'soic_material' in read('research_spec'):
            return []
        with (base/(name+'.csv')).open(encoding='utf-8-sig', newline='') as f:
            reader=csv.DictReader(f)
            if name=='coverage':
                require(reader.fieldnames==FIELDS,'coverage headers')
            return list(reader)
    try: jobs=check(read('research_spec'),read('cycle'),rows('source_register'),rows('coverage'),base)
    except (ValueError,KeyError,TypeError) as e: cli.error(f'{type(e).__name__}: {e}')
    print(json.dumps(jobs.get(args.owner,[]) if args.owner else {k:len(v) for k,v in jobs.items()},ensure_ascii=False))

if __name__=='__main__':
    main()
