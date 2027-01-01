"""Route SOIC written material to one owning researcher, register evidence safely and merge separate worker returns.
Reads register metadata only, never source content."""
import argparse, csv, fcntl, hashlib, json, math, os, re, tempfile
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST=timezone(timedelta(hours=5,minutes=30))
FIELDS='source_id issuer report owner path bytes'.split()
REPORT_KEYS=('businessOverview','growthCatalysts','guidance','forensic','deepDive','concallSummary','managementInterviews','segments')
OWNERS={'forensic':'finance','guidance':'finance','segments':'finance','businessOverview':'industry','growthCatalysts':'industry',
        'deepDive':'industry','concallSummary':'industry','concallRecovery':'industry','managementInterviews':'industry',
        'broker':'industry','education':'industry'}
FINANCIAL_SECTION=re.compile(r'financ|revenue|margin|balance sheet|cash|capital|working|accounting|forensic|valuation|return',re.I)
WINDOWS={'annual_years':1,'quarters':1,'baseline_quarters':0,'transcript_pages':0}

def require(ok,msg):
    if not ok: raise ValueError(msg)

def windows(spec):
    """Collection windows confirmed in research_spec.json periods.collection. No silent defaults."""
    from datetime import date
    w=spec['periods'].get('collection')
    require(isinstance(w,dict),'Record periods.collection: annual_years, quarters, baseline_quarters, from, transcript_pages')
    for k,low in WINDOWS.items():
        require((k=='transcript_pages' and w.get(k)=='all') or (type(w.get(k)) is int and w[k]>=low),
                'periods.collection.'+k+(' ("all", or pages per quarter, 0 for gaps)' if k=='transcript_pages' else ''))
    require(date.fromisoformat(w['from'])<=date.fromisoformat(spec['cutoff']),'periods.collection.from after cutoff')
    return w

RECOVERY='_concall_transcript_'

def recovery(row):
    return row['source_type']=='transcript' and RECOVERY in row['id'] and 'recovers a truncated concall summary' in row['limitations']

def routable(row):
    return row['source_type'] in ('stockscans_report','broker','soic_session') or recovery(row)

def review_scope(base):
    if not (base/'cycle.json').exists():return set()
    c=json.loads((base/'cycle.json').read_text())
    if c.get('workflow_version') not in ('5.4.0','5.5.0'):return set()
    from collection_review import check
    spec=json.loads((base/'research_spec.json').read_text())
    check(base,spec,c)
    return set(spec['soic_material'].get('removed_issuers',[]))-set(spec['soic_material']['issuers'])

def columns():
    from validate_research import SOURCES
    return SOURCES.split()

@contextmanager
def locked(base):
    base.mkdir(parents=True,exist_ok=True)
    with (base/'.register.lock').open('w') as handle:
        fcntl.flock(handle,fcntl.LOCK_EX)
        yield

def read_rows(path):
    if not path.exists(): return []
    with path.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))

def write_rows(path,cols,rows):
    fd,tmp=tempfile.mkstemp(dir=path.parent,suffix='.tmp')
    with os.fdopen(fd,'w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,cols,restval='NA')
        w.writeheader();w.writerows(rows)
    os.replace(tmp,path)

def safe(text):
    return re.sub(r'[^A-Za-z0-9._-]+','_',text).strip('_')[:80]

def register(study,row):
    """Append one source under the register lock. Re-registering identical content is a no-op and returns the existing row,
    so callers must use the returned id and path."""
    study=Path(study);base=study/'processed'
    file=(study/row['path']).resolve()
    require(row['path'].startswith('raw/') and file.is_relative_to((study/'raw').resolve()) and file.is_file(),'Register files under raw/ only')
    row=dict(row,sha256=hashlib.sha256(file.read_bytes()).hexdigest())
    row.setdefault('retrieved_at',datetime.now(IST).isoformat(timespec='seconds'))
    with locked(base):
        path=base/'source_register.csv'
        rows=read_rows(path)
        for r in rows:
            if r['id']==row['id'] or r['path']==row['path']:
                require(r['id']==row['id'] and r['path']==row['path'] and r['sha256']==row['sha256'],'Conflicting source '+row['id'])
                return r
        same=next((r for r in rows if r['sha256']==row['sha256']),None)
        if same: return same
        rows.append(row)
        write_rows(path,columns(),rows)
    return row

def load_routes(base):
    return {r['source_id']:r for r in read_rows(Path(base)/'routing.csv')}

def report_of(row):
    special={'broker':'broker','soic_session':'education'}
    if row['source_type'] in special: return special[row['source_type']]
    if recovery(row): return 'concallRecovery'
    if 'deepDive' in row['title']: return 'deepDive'
    return next((k for k in REPORT_KEYS if k in row['title']),'other')

def base_owner(row,report):
    if report=='deepDive':
        section=row['title'].split('deepDive',1)[1]
        return 'finance' if FINANCIAL_SECTION.search(section) else 'industry'
    return OWNERS.get(report,'industry')

def route(study,assign=(),budget=600000,rebalance=False):
    """Each owner receives whole issuers. Split an owner only when its routed material exceeds the byte budget.
    Later runs keep existing owners. Sector-wide material (issuer NA) goes to the primary owner. New issuers go to the least-loaded
    bucket, opening a new one past the budget only before any researcher has written an intelligence file."""
    with locked(Path(study)/'processed'):
        return _route(Path(study),assign,budget,rebalance)

def family(owner):
    return owner.split('-')[0]

def _route(study,assign,budget,rebalance):
    base=study/'processed'
    from study_records import active, COMPANY_OWNERS as company_owners
    company=active(json.loads((base/'cycle.json').read_text())) if (base/'cycle.json').exists() else False
    removed=review_scope(base)
    sources=[r for r in read_rows(base/'source_register.csv') if routable(r) and r['issuer'] not in removed]
    existing={} if rebalance else load_routes(base)
    overrides=dict(x.split('=',1) for x in assign)
    fresh={}
    for r in sources:
        report=report_of(r)
        if company and report=="deepDive":
            continue
        size=(study/r['path']).stat().st_size if r['path']!='NA' else 0
        fresh[r['id']]=dict(source_id=r['id'],issuer=r['issuer'],report=report,owner=base_owner(r,report),path=r['path'],bytes=size)
    if company:
        for x in fresh.values():
            if x['report'] in ('guidance','forensic','managementInterviews','concallSummary','concallRecovery'):
                x['owner']='management'
            elif x['owner']=='industry':
                x['owner']='business'
        # Split reading into batches within each fixed role, never spawn extra roles.
        budget=max(budget,1+sum(x['bytes'] for x in fresh.values()))
    issuers={x['issuer'] for x in fresh.values()}
    for key in overrides:
        require(key in fresh or key in issuers or key in OWNERS or key in REPORT_KEYS,'Unknown --assign key '+key)
    routes={k:dict(x,owner=existing[k]['owner']) for k,x in fresh.items() if k in existing}
    pending=[x for k,x in fresh.items() if k not in existing]
    for owner in sorted({x['owner'] for x in pending}):
        mine=[x for x in pending if x['owner']==owner]
        load={}
        for x in mine: load[x['issuer']]=load.get(x['issuer'],0)+x['bytes']
        buckets,holder={},{}
        for x in routes.values():
            if family(x['owner'])==owner:
                buckets[x['owner']]=buckets.get(x['owner'],0)+int(x['bytes'])
                holder.setdefault(x['issuer'],x['owner'])
        growing=bool(buckets)
        started=any(base.glob('intelligence_*.json'))
        if not growing:
            n=max(1,math.ceil(sum(load.values())/budget))
            buckets={owner if i==0 else f'{owner}-{i+1}':0 for i in range(n)}
        for issuer in sorted(load,key=lambda k:(-load[k],k)):
            b=holder.get(issuer) or (owner if issuer=='NA' and owner in buckets else min(buckets,key=lambda y:(buckets[y],y)))
            if growing and not started and issuer!='NA' and issuer not in holder and buckets[b] and buckets[b]+load[issuer]>budget:
                i=len(buckets)+1
                while f'{owner}-{i}' in buckets: i+=1
                b=f'{owner}-{i}';buckets[b]=0
            buckets[b]+=load[issuer]
            for x in mine:
                if x['issuer']==issuer: routes[x['source_id']]=dict(x,owner=b)
    for k,x in routes.items():
        target=overrides.get(k) or overrides.get(x['report'])
        if not target and x['issuer'] in overrides and family(overrides[x['issuer']])==family(x['owner']): target=overrides[x['issuer']]
        if target: x['owner']=target
        if company: require(x['owner'] in company_owners, 'Unknown company owner')
    write_rows(base/'routing.csv',FIELDS,sorted(routes.values(),key=lambda x:(x['owner'],x['issuer'],x['report'],x['source_id'])))
    summary={}
    for x in routes.values():
        s=summary.setdefault(x['owner'],dict(sources=0,bytes=0));s['sources']+=1;s['bytes']+=int(x['bytes'])
    return summary

PART_KEYS=('findings','contradictions','arguments','projects_omission')

def merge(study):
    """Rebuild the shared intelligence, coverage, analysis findings, financials and projects from the per-owner files.
    Validates everything before writing, so a failed merge leaves the shared records untouched."""
    from coverage_check import FIELDS as COVERAGE
    study=Path(study);base=study/'processed'
    review_scope(base)
    from study_records import active
    company=active(json.loads((base/'cycle.json').read_text())) if (base/'cycle.json').exists() else False
    owner_of=lambda f:f.stem.split('_',1)[1]
    with locked(base):
        items,claimed={},{}
        routes=load_routes(base) if company else {}
        for f in sorted(base.glob('intelligence_*.json')):
            for k,v in json.loads(f.read_text()).items():
                require(k not in claimed,f'{k} extracted by both {claimed.get(k)} and {f.name}')
                if company:
                    require(routes.get(k,{}).get('owner')==owner_of(f),'Wrong extraction owner '+k)
                claimed[k]=f.name;items[k]=v
        rows,owners={},{}
        for f in sorted(base.glob('coverage_*.csv')):
            for r in read_rows(f):
                require(list(r)==COVERAGE,'coverage headers in '+f.name)
                require(r['owner']==owner_of(f),f'{f.name} rows need owner {owner_of(f)}')
                key=(r['entity'],r['question'])
                require(key not in owners,f'{key} covered by both {owners.get(key)} and {f.name}; each question has one coverage owner')
                owners[key]=f.name;rows[key]=r
        a=base/'analysis.json'
        analysis=json.loads(a.read_text()) if a.exists() else dict(assumptions=[],datasets={})
        findings,contradictions,arguments,omissions={},[],{},[]
        for f in sorted(base.glob('analysis_*.json')):
            owner,part=owner_of(f),json.loads(f.read_text())
            require(isinstance(part.get('findings',{}),dict),f.name+' findings must be an object')
            findings[owner]=dict(part.get('findings',{}),**{k:v for k,v in part.items() if k not in PART_KEYS})
            contradictions+=[dict(x,owner=owner) for x in part.get('contradictions',[])]
            for k,v in part.get('arguments',{}).items():
                require(k not in arguments,f'arguments for {k} written by two owners');arguments[k]=v
            if part.get('projects_omission'): omissions.append(part['projects_omission'])
        if findings:
            analysis.update(findings=findings,contradictions=contradictions,arguments=arguments)
            if omissions: analysis['projects_omission']=' '.join(omissions)
            else: analysis.pop('projects_omission',None)
        tables={name:merge_table(base,name,key) for name,key in (('financials','id'),('projects','claim_id'))}
        if company or ((base/'cycle.json').exists() and json.loads((base/'cycle.json').read_text()).get('workflow_version')=='5.5.0'):
            from study_records import protect_merge
            protect_merge(base,items,rows,tables,contradictions)
        if claimed: (base/'intelligence.json').write_text(json.dumps(items,indent=1,ensure_ascii=False)+'\n')
        if rows: write_rows(base/'coverage.csv',COVERAGE,list(rows.values()))
        if findings: a.write_text(json.dumps(analysis,indent=1,ensure_ascii=False)+'\n')
        for name,table in tables.items():
            if table: write_rows(base/(name+'.csv'),*table)
        reg=base/'source_register.csv'
        sources=read_rows(reg)
        for r in sources:
            if r['id'] in items and r['read_status']=='retrieved': r['read_status']='reviewed'
        if sources: write_rows(reg,columns(),sources)
    outstanding={}
    for k,x in load_routes(base).items():
        if k not in items: outstanding.setdefault(x['owner'],[]).append(k)
    return dict(extracted=len(items),coverage_rows=len(rows),outstanding={k:len(v) for k,v in outstanding.items()},
                **{k:len(v[1]) if v else None for k,v in tables.items()})

def merge_table(base,name,key):
    """Owners write NAME_OWNER.csv; the shared NAME.csv is rebuilt from them. One owner per row ID."""
    parts=sorted(base.glob(name+'_*.csv'))
    if not parts: return None
    cols,rows,owner=[],{},{}
    for f in parts:
        for r in read_rows(f):
            cols+=[c for c in r if c not in cols]
            require(r[key] not in owner,f'{name} {r[key]} written by both {owner.get(r[key])} and {f.name}')
            owner[r[key]]=f.name;rows[r[key]]=r
    return cols,list(rows.values())

def mark(study,ids):
    base=Path(study)/'processed'
    with locked(base):
        rows=read_rows(base/'source_register.csv')
        known={r['id'] for r in rows}
        require(set(ids)<=known,'Unknown source '+', '.join(sorted(set(ids)-known)))
        for r in rows:
            if r['id'] in ids:
                require(r['source_type'] not in ('stockscans_report','broker'),'Extract '+r['id']+' through merge instead')
                r['read_status']='reviewed'
        write_rows(base/'source_register.csv',columns(),rows)
    return dict(reviewed=sorted(ids))

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest='command',required=True)
    r=sub.add_parser('route');r.add_argument('study',type=Path)
    r.add_argument('--assign',action='append',default=[],metavar='SOURCE_ISSUER_OR_REPORT=OWNER')
    r.add_argument('--budget',type=int,default=600000,help='Routed bytes per owner before splitting by issuer')
    r.add_argument('--rebalance',action='store_true',help='Recompute every owner before researchers start')
    m=sub.add_parser('merge');m.add_argument('study',type=Path)
    a=sub.add_parser('add',help='Register a file a worker saved under raw/')
    a.add_argument('study',type=Path);a.add_argument('path')
    for k in ('id','title','publisher','source_type','issuer','url','publication_date'): a.add_argument('--'+k.replace('_','-'),required=True)
    for k in ('period','basis','audit_status','supersession','limitations'): a.add_argument('--'+k.replace('_','-'),default='NA')
    a.add_argument('--reviewed',action='store_true')
    k=sub.add_parser('mark',help='Mark structured extracts or originals as reviewed after use')
    k.add_argument('study',type=Path);k.add_argument('ids',nargs='+')
    ns=cli.parse_args()
    try:
        if ns.command=='route': out=route(ns.study,ns.assign,ns.budget,ns.rebalance)
        elif ns.command=='merge': out=merge(ns.study)
        elif ns.command=='mark': out=mark(ns.study,ns.ids)
        else:
            row={k:getattr(ns,k) for k in ('id','title','publisher','source_type','issuer','url','publication_date','period','basis','audit_status','supersession','limitations')}
            out=register(ns.study,dict(row,path=ns.path,read_status='reviewed' if ns.reviewed else 'retrieved'))
            if out['path']!=ns.path: raise ValueError(f'{ns.path} is identical to registered {out["id"]}; cite that ID and remove the copy')
    except (ValueError,KeyError,OSError,json.JSONDecodeError) as e:
        cli.error(f'{type(e).__name__}: {e}')
    print(json.dumps(out,ensure_ascii=False))

if __name__=='__main__':
    main()
