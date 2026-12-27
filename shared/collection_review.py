"""Industry lead: inspect collected coverage, reconcile exchange checks and stop for peer approval."""
import argparse, hashlib, json, re
from datetime import datetime
from pathlib import Path
from route_material import IST, read_rows, require, windows
from quality import sha

def load(path):
    return json.loads(path.read_text(encoding='utf8'))

def save(path,data):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,indent=1,ensure_ascii=False)+'\n',encoding='utf8')
    tmp.replace(path)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def scope(spec):
    m=spec['soic_material']
    return sha([spec[key] for key in ('peers','periods','cutoff')]+[m['issuers'],m.get('removed_issuers',[])])

def check(base,spec,cycle):
    review=cycle.get('collection_review',{})
    if not review and cycle.get('workflow_version') not in ('5.4.0','5.5.0','5.6.0'): return
    # Already-extracted legacy packs remain reviewable without retroactive approval.
    if (cycle.get('workflow_version')=='5.4.0' and 'collection_review' not in cycle and 'quarter_labels' not in windows(spec)
            and cycle.get('status') not in ('collecting','awaiting-coverage-review')): return
    require(review.get('approval') and review.get('scope')==scope(spec),
            'Stop: coverage workbook and explicit approval of this peer set required')
    require(digest(base/review['file'])==review['sha256'],'Coverage workbook changed; repeat review')
    require(review['fallback']==fallback_hash(base),'Exchange checks changed; repeat review')
    if cycle.get('workflow_version') in ('5.5.0','5.6.0'):
        require(review.get('documents')==digest(base/'documents.json'),'Document inventory changed; repeat review')

def fallback_hash(base):
    path=base/'exchange_checks.json'
    return digest(path) if path.exists() else None

def periods(text,section,metrics):
    body=re.split(r'^### '+re.escape(section)+r'\s*$',text,flags=re.M)
    if len(body)<2:return set()
    table={}
    for line in body[1].split('\n### ')[0].splitlines():
        if line.startswith('|'):
            key,*values=map(str.strip,line.strip('|').split('|'))
            table[key]=values
    labels=next(iter(table.values()),[])
    return {p for i,p in enumerate(labels) if all(i<len(table.get(m,[])) and
            re.search(r'\d',table[m][i]) for m in metrics)}

def inspect(base,spec):
    from stockscans_fetch import empty, stale_segment, TRUNCATED, tag
    from datetime import date
    w=windows(spec)
    qs=w['quarter_labels']; years=w['annual_labels']
    require(len(set(qs))==len(qs)==w['quarters'] and years and len(set(years))==len(years),
            'Specify distinct display quarter_labels and annual_labels')
    m=spec['soic_material']
    require(m['issuers'] and len(set(m['issuers']))==len(m['issuers'])==len(spec['peers'])
            and not set(m['issuers']).intersection(m.get('removed_issuers',[])),
            'Match active peers to distinct issuer keys and exclude withdrawn issuers')
    reg={r['id']:r for r in read_rows(base/'source_register.csv')}
    def read(sid):
        row=reg.get(sid)
        if not row or row['path']=='NA':return ''
        path=base.parent/row['path']
        if not path.is_file():return ''
        require(digest(path)==row['sha256'],'Changed evidence '+sid)
        return path.read_text(encoding='utf8') if path.suffix=='.txt' else ''
    rows=[]
    for k in m['issuers']:
        reports=m.get('reports',{}).get(k,{})
        def add(item,state,detail='',ids=()):
            rows.append([k,item,state,detail,' | '.join(ids)])
        for item in ('businessOverview','growthCatalysts','forensic','guidance','deepDive','managementInterviews','segments'):
            value=reports.get(item,[])
            ids=value if isinstance(value,list) else [value]
            for suffix in (['annual','quarterly'] if item=='segments' else ['']):
                keys=[s for s in ids if s in reg and suffix in s]
                texts=[read(s) for s in keys]
                notes=m.get('partial',{}).get(k,{}).get(item,[])
                if suffix:notes=[n for n in notes if suffix in n]
                state='Found'
                if not texts or any(empty(t) for t in texts):state='Missing'
                elif suffix and any(stale_segment(t,date.fromisoformat(w['from'])) for t in texts):state='Stale'
                elif notes or any(TRUNCATED.search(t) for t in texts):state='Partial'
                detail='; '.join(notes) or (value if isinstance(value,str) and value.startswith('gap:') else '')
                if item=='deepDive':detail=f'{len(keys)} sections. '+detail
                if item=='managementInterviews' and texts:
                    hit=re.search(r'Management interviews .*? of (\d+)',texts[0])
                    if hit:detail=hit[1]+' interviews. '+detail
                add((item+' '+suffix).strip(),state,detail,keys)
        for q in qs:
            sid=m.get('concalls',{}).get(k,{}).get(q,'gap: not returned in window')
            row=reg.get(sid,{})
            text=read(sid)
            evidence=[sid] if row else []
            state='Missing'
            if row.get('issuer')==k and text and not TRUNCATED.search(text):
                if row['source_type']=='transcript' and row['period']==q:
                    def page_set(body):
                        return {int(n) for n in re.findall(r'^### p\.(\d+)',body,re.M)}
                    pages=page_set(text)
                    from stockscans_fetch import pages_of
                    count=pages_of(text)
                    for other,r in reg.items():
                        if (other!=sid and r['issuer']==k and r['source_type']=='transcript'
                                and r['url'].split('#')[0]==row['url'].split('#')[0]):
                            extra=page_set(read(other))-pages
                            if extra:
                                evidence.append(other)
                                pages.update(extra)
                    state='Transcript' if count and pages==set(range(1,count+1)) else 'Partial'
                elif 'concallSummary' in row['title'] and q in row['title']:state='Summary'
            add('Call '+q,state,sid if sid.startswith('gap:') else
                'Check page continuity or truncated text' if state=='Partial' else row.get('limitations',''),evidence)
        for item,section,metrics,labels in [
            ('Quarterly P&L','Quarterly Results',['Revenue','PAT'],qs),
            ('Annual P&L','Profit & Loss',['Revenue','PAT'],years),
            ('Balance sheet','Balance Sheet',['Total Assets'],years),
            ('Cash flow','Cash Flow',['Operating Cash Flow'],years)]:
            quarterly=labels is qs
            n=(w['quarters']+w['baseline_quarters']+3)//4 if quarterly else w['annual_years']
            sid=f'{k}_statements_{"quarterly" if quarterly else "annual"}_{n}y'
            text=read(sid)
            present=periods(text,section,metrics)
            missing=[x for x in labels if x not in present]
            state='Missing' if len(missing)==len(labels) else 'Partial' if missing or TRUNCATED.search(text) else 'Found'
            add(item,state,', '.join(metrics)+': '+('missing '+', '.join(missing) if missing else ', '.join(labels)),[sid] if text else [])
        sid='valuation_'+tag(sorted(m['issuers']))
        text=read(sid)
        match=re.search('"'+re.escape(k)+r'"\s*→\s*(.*?) \(companyKey',text)
        ok=match and '| '+match[1]+' |' in text
        add('Valuation','Found' if ok else 'Missing','Peer snapshot',[sid] if text else [])
    return rows

def reconcile(base,rows):
    path=base/'exchange_checks.json'
    checks=load(path) if path.exists() else {}
    reg={r['id']:r for r in read_rows(base/'source_register.csv')}
    pending={}
    for row in rows:
        k,item,state=row[:3]
        key=k+' / '+item
        if state in ('Found','Summary','Transcript'):
            row.extend(['','','',''])
            continue
        entry=checks.get(key,{})
        if not entry:
            pending[key]=dict(NSE='',BSE='',status='',sources=[],note='')
            row.extend(['Unchecked','','',''])
            continue
        status=entry['status']
        require(status in ('Recovered','Alternative','Not disclosed','Not located','Access failed'),key+' invalid outcome')
        for field in ('NSE','BSE','note'):
            require(len(entry[field].split())>=2,key+' document '+field)
        ids=entry['sources']
        require(isinstance(ids,list) and (ids or status in ('Not located','Access failed')),key+' cite evidence')
        for sid in ids:
            r=reg.get(sid,{})
            require(r.get('issuer')==k and r['source_type'] not in ('stockscans_report','soic_session')
                    and r['url'].startswith('https://') and r['path'].startswith('raw/')
                    and digest(base.parent/r['path'])==r['sha256'],key+' verify original '+sid)
        if item.startswith('Call ') and status=='Recovered':
            require(any(reg[s]['source_type']=='transcript' and reg[s]['period']==item[5:] for s in ids),
                    key+' needs a matching transcript, not slides')
        row.extend([status,entry['note'],' | '.join(ids),entry['NSE']+' / '+entry['BSE']])
    return pending

def workbook(path,rows,caption,documents=None):
    from openpyxl import Workbook
    from openpyxl.styles import Font,PatternFill,Alignment
    from openpyxl.utils import get_column_letter
    book=Workbook()
    sheet=book.active
    sheet.title='Coverage'
    keys=list(dict.fromkeys(r[0] for r in rows))
    sheet.append([caption]+keys)
    calls=[[r for r in rows if r[0]==k and r[1].startswith('Call ')] for k in keys]
    sheet.append(['Calls covered / requested']+[
        f"{sum(r[2] in ('Summary','Transcript') or r[5]=='Recovered' for r in group)} / {len(group)}"
        for group in calls])
    for item in dict.fromkeys(r[1] for r in rows):
        sheet.append([item]+[r[2]+(' / '+r[5] if r[5] else '') for r in rows if r[1]==item])
    detail=book.create_sheet('Evidence')
    detail.append(['Company','Item','Provider / call','Period or limitation','Source IDs','Fallback','Outcome','Original IDs','Checks / references'])
    for r in rows:detail.append(r)
    layouts=[(sheet,[32]+[21]*len(keys)),(detail,[16,28,18,54,38,20,54,32,60])]
    if documents:
        docs=book.create_sheet('Originals')
        docs.append(['Company','Document','Period','Availability','Scope / limitation','Registered IDs','Links (located ≠ read)'])
        for r in documents:docs.append(r)
        layouts.append((docs,[16,24,15,22,60,42,65]))
    for ws,widths in layouts:
        ws.freeze_panes='B2'
        ws.auto_filter.ref=ws.dimensions
        for i,width in enumerate(widths,1):ws.column_dimensions[get_column_letter(i)].width=width
        for i,line in enumerate(ws.rows,1):
            ws.row_dimensions[i].height=44 if ws==sheet or i==1 else min(405,max(90,15*max(
                1+len(str(c.value))//(w-4) for c,w in zip(line,widths))))
            for cell in line:
                cell.data_type='s'
                cell.font=Font(name='Arial',size=10,bold=i==1 or cell.column==1,color='FFFFFF' if i==1 else '153248')
                cell.alignment=Alignment(wrap_text=True,vertical='center')
                color='143650' if i==1 else 'F0F5F9' if i%2==0 else 'FFFFFF'
                if ws!=sheet and cell.column==len(widths) and str(cell.value).startswith('https://') and '\n' not in cell.value:
                    cell.hyperlink=cell.value
                if i>1 and (ws==sheet and i>2 or ws==detail and cell.column==3 or ws.title=='Originals' and cell.column==4):
                    if str(cell.value).startswith(('Missing','Partial','Stale','Not ','Access','Located')):color='FFE5CE'
                    elif cell.column>1:color='DCF2E9'
                cell.fill=PatternFill('solid',fgColor=color)
    with path.open('xb') as out:book.save(out)

def report(base,spec,cycle,snapshot=False):
    rows=inspect(base,spec)
    pending=reconcile(base,rows)
    documents=[]
    if cycle.get('workflow_version') in ('5.5.0','5.6.0'):
        from industry55 import inventory
        documents,missing=inventory(base,spec)
        if missing:
            save(base/'documents_pending.json',missing)
            if pending:save(base/'exchange_pending.json',pending)
            cycle.update(status='collecting',collection_review={})
            save(base/'cycle.json',cycle)
            return dict(status='original inventory required',items=len(missing),queue='documents_pending.json',exchange=len(pending))
    if pending and not snapshot:
        save(base/'exchange_pending.json',pending)
        cycle.update(status='collecting',collection_review={})
        save(base/'cycle.json',cycle)
        return dict(status='exchange fallback required',items=len(pending),queue='exchange_pending.json')
    name=datetime.now(IST).strftime('%Y_%m_%d_%H%M%S_%f_coverage.xlsx')
    path=base/name
    workbook(path,rows,('Snapshot ' if snapshot else 'Peer review ')+spec['cutoff'],documents)
    if not snapshot:
        originals=sorted({sid for r in rows if r[7] for sid in r[7].split(' | ')})
        cycle.update(status='awaiting-coverage-review',collection_review=dict(file=name,sha256=digest(path),originals=originals,
                     scope=scope(spec),inventory=sha(rows),fallback=fallback_hash(base)))
        if documents:cycle['collection_review']['documents']=digest(base/'documents.json')
        cycle.setdefault('output_paths',[]).append('processed/'+name)
        save(base/'cycle.json',cycle)
    return dict(file=str(path),status='snapshot only' if snapshot else 'STOP: awaiting user coverage review')

def approve(base,spec,cycle,name,decision):
    review=cycle['collection_review']
    require(cycle['status']=='awaiting-coverage-review' and name==review['file'] and decision.strip(),
            'Record explicit user approval of the latest workbook')
    rows=inspect(base,spec)
    require(not reconcile(base,rows) and sha(rows)==review['inventory'],'Collection changed; regenerate workbook')
    if cycle.get('workflow_version') in ('5.5.0','5.6.0'):
        from industry55 import inventory
        require(not inventory(base,spec)[1],'Incomplete original inventory')
    review.update(approval=decision,approved_at=datetime.now(IST).isoformat())
    check(base,spec,cycle)
    cycle.update(status='analysing')
    save(base/'cycle.json',cycle)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('study',type=Path)
    parser.add_argument('--approve',metavar='WORKBOOK')
    parser.add_argument('--decision',default='')
    args=parser.parse_args()
    base=args.study/'processed'
    spec=load(base/'research_spec.json')
    cycle=load(base/'cycle.json')
    try:
        require(cycle['scope']=='industry' and cycle['workflow_version'] in ('5.4.0','5.5.0','5.6.0'),'Industry v5.4–v5.6 only')
        require(cycle['status'] in ('collecting','awaiting-coverage-review'),'Not at collection review')
        if args.approve:approve(base,spec,cycle,args.approve,args.decision)
        else:print(json.dumps(report(base,spec,cycle)))
    except (ValueError,KeyError,OSError) as exc:parser.error(str(exc))
