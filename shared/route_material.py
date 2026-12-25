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
        require(type(w.get(k)) is int and w[k]>=low,'periods.collection.'+k)
    require(date.fromisoformat(w['from'])<=date.fromisoformat(spec['cutoff']),'periods.collection.from after cutoff')
    return w

def routable(row):
    return row['source_type'] in ('stockscans_report','broker','soic_session') or \
        (row['source_type']=='transcript' and 'concall transcript' in row['title'])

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
    """Append one source under the register lock. Re-registering identical content is a no-op."""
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
        rows.append(row)
        write_rows(path,columns(),rows)
    return row

def load_routes(base):
    return {r['source_id']:r for r in read_rows(Path(base)/'routing.csv')}

def report_of(row):
    special={'broker':'broker','soic_session':'education','transcript':'concallRecovery'}
    if row['source_type'] in special: return special[row['source_type']]
    return next((k for k in REPORT_KEYS if k in row['title']),'other')

def base_owner(row,report):
    if report=='deepDive':
        section=row['title'].split('deepDive',1)[1]
        return 'finance' if FINANCIAL_SECTION.search(section) else 'industry'
    return OWNERS.get(report,'industry')

def route(study,assign=(),budget=600000):
    """Each owner receives whole issuers. Split an owner only when its routed material exceeds the byte budget."""
    with locked(Path(study)/'processed'):
        return _route(Path(study),assign,budget)

def _route(study,assign,budget):
    base=study/'processed'
    sources=[r for r in read_rows(base/'source_register.csv') if routable(r)]
    existing=load_routes(base)
    overrides=dict(x.split('=',1) for x in assign)
    fresh={}
    for r in sources:
        report=report_of(r)
        size=(study/r['path']).stat().st_size if r['path']!='NA' else 0
        fresh[r['id']]=dict(source_id=r['id'],issuer=r['issuer'],report=report,owner=base_owner(r,report),path=r['path'],bytes=size)
    routes={}
    if not existing:
        for owner in sorted({x['owner'] for x in fresh.values()}):
            mine=[x for x in fresh.values() if x['owner']==owner]
            load={}
            for x in mine: load[x['issuer']]=load.get(x['issuer'],0)+x['bytes']
            n=max(1,math.ceil(sum(load.values())/budget))
            buckets=[[owner if i==0 else f'{owner}-{i+1}',0] for i in range(n)]
            chosen={}
            for issuer in sorted(load,key=lambda k:(-load[k],k)):
                b=min(buckets,key=lambda y:y[1]);b[1]+=load[issuer];chosen[issuer]=b[0]
            for x in mine: routes[x['source_id']]=dict(x,owner=chosen[x['issuer']])
    else:
        holder={(x['issuer'],x['owner'].split('-')[0]):x['owner'] for x in existing.values()}
        for k,x in fresh.items():
            routes[k]=dict(x,owner=existing[k]['owner']) if k in existing else dict(x,owner=holder.get((x['issuer'],x['owner']),x['owner']))
    for k,x in routes.items():
        if k in overrides: x['owner']=overrides[k]
        elif x['report'] in overrides: x['owner']=overrides[x['report']]
    write_rows(base/'routing.csv',FIELDS,sorted(routes.values(),key=lambda x:(x['owner'],x['issuer'],x['report'],x['source_id'])))
    summary={}
    for x in routes.values():
        s=summary.setdefault(x['owner'],dict(sources=0,bytes=0));s['sources']+=1;s['bytes']+=int(x['bytes'])
    return summary

def merge(study):
    """Fold intelligence_<owner>.json, coverage_<owner>.csv and analysis_<owner>.json into the shared records."""
    from coverage_check import FIELDS as COVERAGE
    study=Path(study);base=study/'processed'
    with locked(base):
        path=base/'intelligence.json'
        items=json.loads(path.read_text()) if path.exists() else {}
        claimed={}
        for f in sorted(base.glob('intelligence_*.json')):
            for k,v in json.loads(f.read_text()).items():
                require(k not in claimed,f'{k} extracted by both {claimed.get(k)} and {f.name}')
                claimed[k]=f.name;items[k]=v
        path.write_text(json.dumps(items,indent=1,ensure_ascii=False)+'\n')
        rows={(r['entity'],r['question']):r for r in read_rows(base/'coverage.csv')}
        owners={}
        for f in sorted(base.glob('coverage_*.csv')):
            for r in read_rows(f):
                require(list(r)==COVERAGE,'coverage headers in '+f.name)
                key=(r['entity'],r['question'])
                require(key not in owners,f'{key} covered by both {owners.get(key)} and {f.name}')
                owners[key]=f.name;rows[key]=r
        if rows: write_rows(base/'coverage.csv',COVERAGE,list(rows.values()))
        a=base/'analysis.json'
        analysis=json.loads(a.read_text()) if a.exists() else dict(findings={},contradictions=[],assumptions=[],datasets={},arguments={})
        if not isinstance(analysis.get('findings'),dict): analysis['findings']={}
        for f in sorted(base.glob('analysis_*.json')):
            part=json.loads(f.read_text())
            analysis['findings'][f.stem.split('_',1)[1]]=part.get('findings',part)
            analysis['contradictions']=[x for x in analysis.get('contradictions',[]) if x.get('owner')!=f.stem.split('_',1)[1]]+part.get('contradictions',[])
        a.write_text(json.dumps(analysis,indent=1,ensure_ascii=False)+'\n')
        tables={name:merge_table(base,name,key) for name,key in (('financials','id'),('projects','claim_id'))}
        reg=base/'source_register.csv'
        sources=read_rows(reg)
        for r in sources:
            if r['id'] in items and r['read_status']=='retrieved': r['read_status']='reviewed'
        if sources: write_rows(reg,columns(),sources)
    outstanding={}
    for k,x in load_routes(base).items():
        if k not in items: outstanding.setdefault(x['owner'],[]).append(k)
    return dict(extracted=len(items),coverage_rows=len(rows),outstanding={k:len(v) for k,v in outstanding.items()},**tables)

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
    write_rows(base/(name+'.csv'),cols,list(rows.values()))
    return len(rows)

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
    r.add_argument('--assign',action='append',default=[],metavar='SOURCE_OR_REPORT=OWNER')
    r.add_argument('--budget',type=int,default=600000,help='Routed bytes per owner before splitting by issuer')
    m=sub.add_parser('merge');m.add_argument('study',type=Path)
    a=sub.add_parser('add',help='Register a file a worker saved under raw/')
    a.add_argument('study',type=Path);a.add_argument('path')
    for k in ('id','title','publisher','source_type','issuer','url','publication_date'): a.add_argument('--'+k.replace('_','-'),required=True)
    for k in ('period','basis','audit_status','supersession','limitations'): a.add_argument('--'+k.replace('_','-'),default='NA')
    a.add_argument('--reviewed',action='store_true')
    k=sub.add_parser('mark',help='Mark structured extracts or originals as reviewed after use')
    k.add_argument('study',type=Path);k.add_argument('ids',nargs='+')
    ns=cli.parse_args()
    if ns.command=='route': out=route(ns.study,ns.assign,ns.budget)
    elif ns.command=='merge': out=merge(ns.study)
    elif ns.command=='mark': out=mark(ns.study,ns.ids)
    else:
        row={k:getattr(ns,k) for k in ('id','title','publisher','source_type','issuer','url','publication_date','period','basis','audit_status','supersession','limitations')}
        out=register(ns.study,dict(row,path=ns.path,read_status='reviewed' if ns.reviewed else 'retrieved'))
    print(json.dumps(out,ensure_ascii=False))

if __name__=='__main__':
    main()
