"""Fetch SOIC written material through a local Codex app-server connected to the StockScans MCP.
Saves each response under raw/, registers it and records every whole, partial and quarter-level gap.
Collection reuses cached files; the preflight never does."""
import argparse, json, math, os, queue, re, shutil, subprocess, threading, time
from datetime import date, datetime, timedelta
from pathlib import Path
from route_material import register, route, locked, safe, read_rows, write_rows, columns, windows, IST, REPORT_KEYS

STOP=re.compile(r'rate limit|unauthori[sz]ed|expired token|^error|too many requests|timed out|quota',re.I|re.M)
EMPTY=re.compile(r'\b0 hits\b|\bno\b.{0,40}\b(found|available|coverage)\b|not (yet )?(available|covered)',re.I)
TRUNCATED=re.compile(r'^\[Truncated at [^\]]*\]',re.M)
SECTIONS=re.compile(r'Sections \(pass section=N[^\n]*\n((?:\s*\d+\.[^\n]*\n)+)')
CALL=re.compile(r'^## Concall Summary\b[^\n]*?(Q[1-4] FY\d{2,4})[^\n]*$',re.M)
REFERENCE=re.compile(r'^\[\d+\][^\n]*?concall,\s*(Q[1-4] FY\d{2,4})\s*—\s*(\S+)\s*$',re.M)
NEXT=re.compile(r'offset\D{0,20}(\d+)',re.I)

class Stop(Exception):
    """Provider refused or failed. Alert the user before retrying."""

class Codex:
    def __init__(self,binary,server='stockscans',timeout=300):
        self.server,self.timeout,self.n=server,timeout,10
        self.p=subprocess.Popen([binary,'app-server'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL,text=True,bufsize=1)
        self.lines=queue.Queue()
        threading.Thread(target=lambda:[self.lines.put(x) for x in self.p.stdout],daemon=True).start()
        self.request('initialize',{'clientInfo':{'name':'equity-research','title':'equity-research','version':'1'},
                                   'capabilities':{'experimentalApi':True}})
        self.send({'method':'initialized','params':{}})
        self.thread=self.request('thread/start',{'ephemeral':True,'cwd':os.getcwd()})['thread']['id']
    def send(self,d):
        print(json.dumps(dict(d,jsonrpc='2.0')),file=self.p.stdin,flush=True)
    def request(self,method,params):
        self.n+=1
        self.send({'method':method,'params':params,'id':self.n})
        deadline=time.monotonic()+self.timeout
        while True:
            try: v=json.loads(self.lines.get(timeout=max(1,deadline-time.monotonic())))
            except queue.Empty: raise Stop(method+' timed out')
            if v.get('id')==self.n:
                if 'error' in v: raise Stop(str(v['error'])[:400])
                return v['result']
    def tools(self):
        return next(s for s in self.request('mcpServerStatus/list',{})['data'] if s['name']==self.server)['tools']
    def call(self,tool,**args):
        v=self.request('mcpServer/tool/call',{'threadId':self.thread,'server':self.server,'tool':tool,'arguments':args})
        text='\n'.join(x.get('text','') for x in v.get('content',[]))
        if v.get('isError') or STOP.search(text[:400]): raise Stop(f'{tool}: {text[:400]}')
        return text
    def close(self):
        self.p.terminate()

def connect(ns):
    binary=ns.codex or os.environ.get('STOCKSCANS_CODEX') or shutil.which('codex')
    if not binary: raise SystemExit('Set --codex or STOCKSCANS_CODEX to a Codex CLI connected to the StockScans MCP')
    return Codex(binary,ns.server)

def empty(text):
    return len(text.strip())<80 or (len(text)<600 and bool(EMPTY.search(text)))

class Collector:
    def __init__(self,study,codex,pause):
        self.study,self.codex,self.pause=Path(study),codex,pause
        self.base=self.study/'processed'
        self.spec=json.loads((self.base/'research_spec.json').read_text())
        self.win=windows(self.spec)
        self.cutoff=date.fromisoformat(self.spec['cutoff'])
        self.calls=self.hits=0
        self.found,self.partial,self.quarters={},{},{}
    def gap(self,issuer,report,reason,partial=False):
        target=self.partial if partial else self.found
        target.setdefault(issuer,{}).setdefault(report,[]).append(reason if partial else 'gap: '+reason)
    def live(self,tool,args):
        if self.calls: time.sleep(self.pause)
        self.calls+=1
        return self.codex.call(tool,**args)
    def save_source(self,rel,text,row):
        file=self.study/rel
        if not file.exists():
            file.parent.mkdir(parents=True,exist_ok=True)
            file.write_text(text,encoding='utf-8')
        return register(self.study,dict(dict(publisher='StockScans',publication_date='unknown',period='NA',basis='NA',audit_status='NA',
                                             supersession='NA',read_status='retrieved',limitations='NA'),**row,path=rel))
    def fetch(self,name,tool,args,issuer,report,title=None,source_type='stockscans_report',limits='NA',track=True):
        sid=safe(name)
        rel=f'raw/stockscans/{sid}.txt'
        if (self.study/rel).exists():
            self.hits+=1
            text=(self.study/rel).read_text(encoding='utf-8')
        else:
            text=self.live(tool,args)
            if empty(text):
                if track: self.gap(issuer,report,(text.strip().splitlines() or ['empty reply'])[0][:200])
                return None
        if TRUNCATED.search(text):
            limits='Truncated by provider' if limits=='NA' else limits+'; truncated by provider'
            self.gap(issuer,report,f'{sid} truncated by provider',True)
        self.save_source(rel,text,dict(id=sid,title=title or f'{issuer} {report}',source_type=source_type,issuer=issuer,
                                       url=f'mcp:stockscans/{tool} '+json.dumps(args,sort_keys=True),limitations=limits))
        if track: self.found.setdefault(issuer,{}).setdefault(report,[]).append(sid)
        return text
    def issuer(self,k,only=None):
        want=lambda r:not only or r in only
        w=self.win
        if want('statements'):
            for period,n in (('annual',w['annual_years']),('quarterly',math.ceil((w['quarters']+w['baseline_quarters'])/4))):
                self.fetch(f'{k}_statements_{period}','getFinancialStatements',dict(companyKey=k,period=period,years=n),k,
                           'statements',title=f'{k} financial statements {period}',source_type='structured extract')
        for report in ('businessOverview','growthCatalysts','guidance','forensic'):
            if want(report): self.fetch(f'{k}_{report}','getCompanyReport',dict(companyKeys=[k],reportType=report),k,report)
        if want('deepDive'): self.deep_dive(k)
        if want('concallSummary'): self.concalls(k)
        if want('managementInterviews'): self.interviews(k)
        if want('segments'):
            for period in ('annual','quarterly'):
                self.fetch(f'{k}_segments_{period}','getSegments',dict(companyKey=k,period=period),k,'segments',title=f'{k} segments {period}')
    def deep_dive(self,k):
        first=self.fetch(f'{k}_deepDive_01','getCompanyReport',dict(companyKeys=[k],reportType='deepDive'),k,'deepDive',title=f'{k} deepDive 1')
        if first is None: return
        contents=SECTIONS.search(first)
        if not contents:
            self.retitle(f'{k}_deepDive_01',f'{k} deepDive contents','Contents not parsed; later sections not fetched')
            self.gap(k,'deepDive','contents not parsed; later sections not fetched',True)
            return
        for line in contents[1].strip().splitlines():
            n,label=line.strip().split('.',1)
            label=re.sub(r'^\s*\d+\.\s*','',label).strip()
            if int(n)==1:
                self.retitle(f'{k}_deepDive_01',f'{k} deepDive 1 {label}')
            elif self.fetch(f'{k}_deepDive_{int(n):02d}','getCompanyReport',dict(companyKeys=[k],reportType='deepDive',section=int(n)),
                            k,'deepDive',title=f'{k} deepDive {n} {label}',track=False) is None:
                self.gap(k,'deepDive',f'section {n} {label} returned no content',True)
            else:
                self.found[k]['deepDive'].append(safe(f'{k}_deepDive_{int(n):02d}'))
    def concalls(self,k):
        """Verify every expected quarter. Split complete summaries; recover truncated quarters from transcript pages."""
        q,pages=self.win['quarters'],self.win['transcript_pages']
        name=f'{k}_concall_response'
        rel=f'raw/stockscans/{name}.txt'
        args=dict(companyKeys=[k],numQuarters=q)
        if (self.study/rel).exists():
            self.hits+=1;text=(self.study/rel).read_text(encoding='utf-8')
        else:
            text=self.live('getConcallSummary',args)
        quarters={}
        if empty(text):
            self.gap(k,'concallSummary','provider returned no concall summaries')
            self.quarters[k]={f'quarter {i+1}':'gap: provider returned no concall summaries' for i in range(q)}
            return
        cut=TRUNCATED.search(text)
        self.save_source(rel,text,dict(id=safe(name),title=f'{k} concall summaries full response',source_type='structured extract',
                                       issuer=k,url='mcp:stockscans/getConcallSummary '+json.dumps(args,sort_keys=True),
                                       limitations='Truncated by provider' if cut else 'NA'))
        refs=REFERENCE.findall(text)
        heads=list(CALL.finditer(text))
        first_ref=re.search(r'^\[\d+\]',text,re.M)
        body_end=min(x.start() for x in (cut,first_ref) if x) if (cut or first_ref) else len(text)
        complete={}
        for i,h in enumerate(heads):
            end=heads[i+1].start() if i+1<len(heads) else body_end
            if h.start()>=body_end or (cut and i+1==len([x for x in heads if x.start()<body_end])): continue
            complete[h[1]]=text[h.start():end].rstrip()+'\n'
        listed=refs or [(label,'NA') for label in complete]
        for label,url in listed[:q]:
            tag=label.replace(' ','_')
            if label in complete:
                sid=safe(f'{k}_concallSummary_{tag}')
                self.save_source(f'raw/stockscans/{sid}.txt',complete[label],dict(id=sid,title=f'{k} concallSummary {label}',
                    source_type='stockscans_report',issuer=k,url='mcp:stockscans/getConcallSummary '+json.dumps(args,sort_keys=True),
                    limitations='Verbatim quarter section of the full response'))
                self.found.setdefault(k,{}).setdefault('concallSummary',[]).append(sid)
                quarters[label]=sid
            elif pages and url!='NA':
                quarters[label]=self.recover(k,label,url,pages)
            else:
                quarters[label]=f'gap: summary missing or truncated by provider; transcript {url}'
            if label not in complete:
                self.gap(k,'concallSummary',f'{label} summary missing or truncated',True)
        for i in range(len(listed),q):
            quarters[f'unlisted {i+1}']=f'gap: provider listed only {len(listed)} of {q} calls'
        if not complete: self.gap(k,'concallSummary','no complete quarter summary returned')
        self.quarters[k]=quarters
    def recover(self,k,label,url,pages):
        sid=safe(f'{k}_concall_transcript_{label.replace(" ","_")}_p1-{pages}')
        rel=f'raw/originals/{sid}.txt'
        if (self.study/rel).exists(): self.hits+=1;text=None
        else:
            text=self.live('readDocument',dict(ssUrls=[url],fromPage=1,maxPages=pages))
            if empty(text): return f'gap: transcript unreadable; {url}'
        self.save_source(rel,text,dict(id=sid,title=f'{k} concall transcript {label}',publisher=k,source_type='transcript',issuer=k,
                                       period=label,url=url,limitations=f'Pages 1-{pages} only; recovers a truncated concall summary'))
        return sid
    def interviews(self,k,max_pages=10):
        offset,page=0,1
        while True:
            args=dict(companyKeys=[k],dateFrom=self.win['from'],dateTo=str(self.cutoff))
            if offset: args['offset']=offset
            text=self.fetch(f'{k}_managementInterviews_p{page}','getManagementInterviews',args,k,'managementInterviews',
                            title=f'{k} managementInterviews page {page}',track=page==1)
            if text is None: break
            if page>1: self.found[k]['managementInterviews'].append(safe(f'{k}_managementInterviews_p{page}'))
            more=[int(x) for x in NEXT.findall(text[-600:])]
            if not more or max(more)<=offset: break
            if page==max_pages:
                self.gap(k,'managementInterviews',f'more interviews beyond {max_pages} pages',True);break
            offset,page=max(more),page+1
    def retitle(self,sid,title,limits=None):
        with locked(self.base):
            rows=read_rows(self.base/'source_register.csv')
            for r in rows:
                if r['id']==sid:
                    r['title']=title
                    if limits: r['limitations']=limits
            write_rows(self.base/'source_register.csv',columns(),rows)
    def save(self):
        with locked(self.base):
            path=self.base/'research_spec.json'
            spec=json.loads(path.read_text())
            m=spec['soic_material']
            reports=m.setdefault('reports',{})
            for k,found in self.found.items():
                for report,ids in found.items():
                    if report not in REPORT_KEYS: continue
                    keep=[x for x in ids if not x.startswith('gap:')]
                    reports.setdefault(k,{})[report]=keep[0] if len(keep)==1 else keep or ids[0]
            for k,v in self.quarters.items(): m.setdefault('concalls',{})[k]=v
            for k,v in self.partial.items():
                for report,reasons in v.items():
                    old=m.setdefault('partial',{}).setdefault(k,{}).get(report,[])
                    m['partial'][k][report]=old+[x for x in reasons if x not in old]
            path.write_text(json.dumps(spec,indent=1,ensure_ascii=False)+'\n')
            bump(self.base,self.calls,self.hits)

def bump(base,calls,hits,check=None):
    c=base/'cycle.json'
    cycle=json.loads(c.read_text()) if c.exists() else {}
    for key,n in (('provider_calls',calls),('source_cache_hits',hits)):
        cycle[key]=(cycle.get(key) or 0)+n
    if check: cycle['provider_check']=check
    c.write_text(json.dumps(cycle,indent=1,ensure_ascii=False)+'\n')

def preflight(study,codex,issuer=None):
    """Always a live statement request. Records provider_check; never satisfied from cache."""
    study=Path(study);base=study/'processed'
    spec=json.loads((base/'research_spec.json').read_text())
    k=issuer or spec['soic_material']['issuers'][0]
    now=datetime.now(IST)
    try: text=codex.call('getFinancialStatements',companyKey=k,period='annual',years=1)
    except Stop as e:
        with locked(base): bump(base,1,0,dict(status='failed',provider='StockScans MCP',timestamp=now.isoformat(timespec='seconds'),issuer=k,error=str(e)))
        raise
    if empty(text):
        with locked(base): bump(base,1,0,dict(status='unverified',provider='StockScans MCP',timestamp=now.isoformat(timespec='seconds'),issuer=k,
                                              error='No statement returned; check another confirmed peer'))
        raise Stop(f'No statement returned for {k}; try another confirmed peer')
    sid=safe(f'preflight_{k}_{now:%Y%m%d_%H%M%S_%f}')
    rel=f'raw/stockscans/preflight/{sid}.txt'
    (study/rel).parent.mkdir(parents=True,exist_ok=True)
    (study/rel).write_text(text,encoding='utf-8')
    register(study,dict(id=sid,title=f'{k} live preflight statement',publisher='StockScans',source_type='structured extract',publication_date='unknown',
        period='annual',url='mcp:stockscans/getFinancialStatements '+json.dumps(dict(companyKey=k,period='annual',years=1)),path=rel,issuer=k,
        basis='NA',audit_status='NA',supersession='NA',read_status='retrieved',limitations='Preflight only'))
    basis=next((b for b in ('consolidated','standalone') if b in text.lower()),'unknown')
    with locked(base):
        bump(base,1,0,dict(status='live',provider='StockScans MCP',timestamp=now.isoformat(timespec='seconds'),issuer=k,period='annual',
                           basis=basis,source_id=sid,live_call=True))
    return sid,text

def fresh(base,hours):
    c=json.loads((base/'cycle.json').read_text()) if (base/'cycle.json').exists() else {}
    p=c.get('provider_check') or {}
    if p.get('status')!='live' or not p.get('live_call'): return False
    return datetime.now(IST)-datetime.fromisoformat(p['timestamp'])<=timedelta(hours=hours)

def collect(ns):
    base=Path(ns.study)/'processed'
    if not fresh(base,ns.max_age_hours):
        raise SystemExit('Run stockscans_fetch.py preflight first: collection needs a live statement check from this run')
    codex=connect(ns)
    run=Collector(ns.study,codex,ns.sleep)
    issuers=ns.issuers.split(',') if ns.issuers else run.spec['soic_material']['issuers']
    only=set(ns.only.split(',')) if ns.only else None
    try:
        for k in issuers: run.issuer(k,only)
        if not only or 'valuation' in only:
            run.fetch('valuation','getValuation',dict(companyKeys=issuers),'peer set','valuation',
                      title='Peer valuation snapshot',source_type='structured extract',track=False)
    except Stop as e:
        print(json.dumps(dict(stopped=str(e),calls=run.calls,cache_hits=run.hits)))
        raise SystemExit(2)
    finally:
        run.save();codex.close()
    gaps={k:[r for r,ids in v.items() if all(x.startswith('gap:') for x in ids)] for k,v in run.found.items()}
    print(json.dumps(dict(calls=run.calls,cache_hits=run.hits,gaps={k:v for k,v in gaps.items() if v},partial=run.partial,
                          quarter_gaps={k:[q for q,v in m.items() if v.startswith('gap:')] for k,m in run.quarters.items()},
                          routing=route(ns.study,budget=ns.budget)),ensure_ascii=False))

def educate(ns):
    """Optional: one targeted SOIC lesson search when the written reports leave an industry mechanism unexplained."""
    study=Path(ns.study);base=study/'processed'
    spec=json.loads((base/'research_spec.json').read_text())
    if ns.question not in spec['questions'] or len(ns.reason.split())<6:
        raise SystemExit('Name a confirmed question and explain which reports were checked and what they leave unexplained')
    args={k:v for k,v in dict(query=ns.query,sessionId=ns.session,limit=ns.limit).items() if v}
    sid=safe('education_'+(ns.session or '')+'_'+ns.query)
    rel=f'raw/stockscans/education/{sid}.txt'
    if not (study/rel).exists():
        codex=connect(ns)
        try: text=codex.call('searchSoic',**args)
        finally: codex.close()
        (study/rel).parent.mkdir(parents=True,exist_ok=True)
        (study/rel).write_text(text,encoding='utf-8')
        with locked(base): bump(base,1,0)
    register(study,dict(id=sid,title=f'SOIC education: {ns.query}',publisher='SOIC',source_type='soic_session',publication_date='unknown',
        period='NA',url='mcp:stockscans/searchSoic '+json.dumps(args,sort_keys=True),path=rel,issuer='NA',basis='NA',audit_status='NA',
        supersession='NA',read_status='retrieved',limitations='Analyst teaching view, not company evidence'))
    with locked(base):
        spec=json.loads((base/'research_spec.json').read_text())
        entries=spec['soic_material'].setdefault('education',[])
        if not any(e['source']==sid for e in entries):
            entries.append(dict(question=ns.question,reason=ns.reason,query=ns.query,source=sid))
        (base/'research_spec.json').write_text(json.dumps(spec,indent=1,ensure_ascii=False)+'\n')
    print(json.dumps(dict(source=sid,path=rel,bytes=(study/rel).stat().st_size,routing=route(study))))

def search(ns):
    codex=connect(ns)
    args=dict(query=ns.query,sort=ns.sort,limit=ns.limit)
    for key,v in (('companyKeys',ns.issuers and ns.issuers.split(',')),('docType',ns.doc_type),('dateFrom',ns.date_from),('dateTo',ns.date_to)):
        if v: args[key]=v
    try: print(codex.call('searchDocuments',**args))
    finally: codex.close()

def read(ns):
    """Page-level reads of original filings. Register what was read, never the whole document."""
    sid=safe(ns.id or f'{ns.issuer}_{ns.source_type}_{ns.date}_p{ns.from_page}')
    rel=f'raw/originals/{sid}.txt'
    file=Path(ns.study)/rel
    if not file.exists():
        codex=connect(ns)
        try: text=codex.call('readDocument',ssUrls=[ns.url],fromPage=ns.from_page,maxPages=ns.pages)
        finally: codex.close()
        file.parent.mkdir(parents=True,exist_ok=True)
        file.write_text(text,encoding='utf-8')
    row=register(ns.study,dict(id=sid,title=ns.title,publisher=ns.issuer,source_type=ns.source_type,publication_date=ns.date,
        period=ns.period,url=ns.url,path=rel,issuer=ns.issuer,basis='NA',audit_status='NA',supersession='NA',read_status='reviewed',
        limitations=f'Pages {ns.from_page}-{ns.from_page+ns.pages-1} only'))
    print(json.dumps(dict(id=row['id'],path=rel,bytes=file.stat().st_size)))

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--codex',help='Codex CLI binary; else STOCKSCANS_CODEX or PATH')
    cli.add_argument('--server',default='stockscans')
    sub=cli.add_subparsers(dest='command',required=True)
    sub.add_parser('tools',help='List StockScans tools without using quota')
    p=sub.add_parser('preflight',help='Live statement check; always calls the provider')
    p.add_argument('study',type=Path);p.add_argument('--issuer')
    c=sub.add_parser('collect',help='Fetch the approved SOIC material for every issuer in soic_material')
    c.add_argument('study',type=Path);c.add_argument('--issuers');c.add_argument('--only',help='e.g. forensic,deepDive,statements,valuation')
    c.add_argument('--sleep',type=float,default=2.1);c.add_argument('--budget',type=int,default=600000)
    c.add_argument('--max-age-hours',type=float,default=6)
    e=sub.add_parser('educate',help='Optional targeted SOIC lesson search for an unexplained industry mechanism')
    e.add_argument('study',type=Path);e.add_argument('--question',required=True);e.add_argument('--reason',required=True)
    e.add_argument('--query',required=True);e.add_argument('--session');e.add_argument('--limit',type=int,default=3)
    s=sub.add_parser('search',help='Locate filing passages before a page read; prints results only')
    s.add_argument('study',type=Path);s.add_argument('--query',required=True);s.add_argument('--issuers');s.add_argument('--doc-type')
    s.add_argument('--date-from');s.add_argument('--date-to');s.add_argument('--sort',default='relevance');s.add_argument('--limit',type=int,default=8)
    r=sub.add_parser('read',help='Read and register specific pages of one filing')
    r.add_argument('study',type=Path);r.add_argument('--url',required=True);r.add_argument('--from-page',type=int,required=True)
    r.add_argument('--pages',type=int,default=2);r.add_argument('--issuer',required=True);r.add_argument('--source-type',required=True)
    r.add_argument('--title',required=True);r.add_argument('--date',required=True);r.add_argument('--period',default='NA');r.add_argument('--id')
    ns=cli.parse_args()
    if ns.command=='tools':
        codex=connect(ns)
        try: print(json.dumps(sorted(codex.tools())))
        finally: codex.close()
    elif ns.command=='preflight':
        codex=connect(ns)
        try: sid,text=preflight(ns.study,codex,ns.issuer)
        except Stop as e: raise SystemExit(f'Provider check failed, stop and alert the user: {e}')
        finally: codex.close()
        print('\n'.join(text.splitlines()[:25]))
        print(json.dumps(dict(provider_check='live',source_id=sid)))
    else: {'collect':collect,'educate':educate,'search':search,'read':read}[ns.command](ns)

if __name__=='__main__':
    main()
