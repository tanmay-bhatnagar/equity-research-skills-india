"""Check SOIC synthesis before assigning research. Print only outstanding work."""
import argparse, csv, json
from pathlib import Path
from coverage_check import FIELDS

REPORTS = ('businessOverview','growthCatalysts','guidance','forensic','deepDive')

def require(ok, error):
    if not ok:
        raise ValueError(error)

def check(spec, cycle, sources, matrix, base=None):
    import quality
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
        with (base/(name+'.csv')).open(encoding='utf-8-sig', newline='') as f:
            reader=csv.DictReader(f)
            if name=='coverage':
                require(reader.fieldnames==FIELDS,'coverage headers')
            return list(reader)
    jobs=check(read('research_spec'),read('cycle'),rows('source_register'),rows('coverage'),base)
    print(json.dumps(jobs.get(args.owner,[]) if args.owner else {k:len(v) for k,v in jobs.items()},ensure_ascii=False))

if __name__=='__main__':
    main()
