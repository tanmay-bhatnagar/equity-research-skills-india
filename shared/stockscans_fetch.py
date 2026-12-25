"""Fetch SOIC written material through a local Codex app-server connected to the StockScans MCP.
Saves each response under raw/stockscans/, registers it and records gaps. Cached files are never fetched twice."""
import argparse, json, os, queue, re, shutil, subprocess, threading, time
from datetime import date, timedelta
from pathlib import Path
from route_material import register, route, locked, safe, read_rows, write_rows, columns, REPORT_KEYS

STOP=re.compile(r'rate limit|unauthori[sz]ed|expired token|^error|too many requests|timed out|quota',re.I|re.M)
EMPTY=re.compile(r'\bno\b.{0,40}\b(found|available|coverage)\b|not (yet )?(available|covered)',re.I)
SECTIONS=re.compile(r'Sections \(pass section=N[^\n]*\n((?:\s*\d+\.[^\n]*\n)+)')

class Stop(Exception):
    """Provider refused or failed. Tell Tanmay before retrying."""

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

class Collector:
    def __init__(self,study,codex,pause):
        self.study,self.codex,self.pause=Path(study),codex,pause
        self.base=self.study/'processed'
        self.spec=json.loads((self.base/'research_spec.json').read_text())
        self.calls=self.hits=0
        self.found={}
    def fetch(self,name,tool,args,issuer,report,title=None,source_type='stockscans_report',status='retrieved',limits='NA'):
        rel=f'raw/stockscans/{safe(name)}.txt'
        file=self.study/rel
        if file.exists():
            self.hits+=1
        else:
            if self.calls: time.sleep(self.pause)
            text=self.codex.call(tool,**args)
            self.calls+=1
            if len(text.strip())<80 or (len(text)<600 and EMPTY.search(text)):
                self.found.setdefault(issuer,{}).setdefault(report,[]).append('gap: '+(text.strip().splitlines() or ['empty reply'])[0][:160])
                return None
            file.parent.mkdir(parents=True,exist_ok=True)
            file.write_text(text,encoding='utf-8')
        sid=safe(name)
        register(self.study,dict(id=sid,title=title or f'{issuer} {report}',publisher='StockScans',source_type=source_type,
            publication_date='unknown',period='NA',url=f'mcp:stockscans/{tool} '+json.dumps(args,sort_keys=True),path=rel,
            issuer=issuer,basis='NA',audit_status='NA',supersession='NA',read_status=status,limitations=limits))
        self.found.setdefault(issuer,{}).setdefault(report,[]).append(sid)
        return file.read_text(encoding='utf-8')
    def issuer(self,k,only,years):
        cutoff=date.fromisoformat(self.spec['cutoff'])
        want=lambda r:not only or r in only
        if want('statements'):
            for period,n in (('annual',years),('quarterly',2)):
                self.fetch(f'{k}_statements_{period}','getFinancialStatements',dict(companyKey=k,period=period,years=n),k,
                           'statements',title=f'{k} financial statements {period}',source_type='structured extract')
        for report in ('businessOverview','growthCatalysts','guidance','forensic'):
            if want(report):
                self.fetch(f'{k}_{report}','getCompanyReport',dict(companyKeys=[k],reportType=report),k,report)
        if want('deepDive'):
            first=self.fetch(f'{k}_deepDive_01','getCompanyReport',dict(companyKeys=[k],reportType='deepDive'),k,'deepDive',
                             title=f'{k} deepDive 1')
            contents=SECTIONS.search(first or '')
            if first and not contents:
                self.retitle(f'{k}_deepDive_01',f'{k} deepDive contents',"Contents not parsed; later sections not fetched")
            for line in (contents[1].strip().splitlines() if contents else []):
                n,label=line.strip().split('.',1)
                label=re.sub(r'^\s*\d+\.\s*','',label).strip()
                if int(n)==1: self.retitle(f'{k}_deepDive_01',f'{k} deepDive 1 {label}')
                else: self.fetch(f'{k}_deepDive_{int(n):02d}','getCompanyReport',dict(companyKeys=[k],reportType='deepDive',section=int(n)),
                                 k,'deepDive',title=f'{k} deepDive {n} {label}')
        if want('concallSummary'):
            self.fetch(f'{k}_concallSummary','getConcallSummary',dict(companyKeys=[k],numQuarters=8),k,'concallSummary')
        if want('managementInterviews'):
            self.fetch(f'{k}_managementInterviews','getManagementInterviews',dict(companyKeys=[k],dateFrom=str(cutoff-timedelta(days=730)),
                       dateTo=str(cutoff)),k,'managementInterviews',limits='First 20 interviews in the two years to cutoff')
        if want('segments'):
            for period in ('annual','quarterly'):
                self.fetch(f'{k}_segments_{period}','getSegments',dict(companyKey=k,period=period),k,'segments',title=f'{k} segments {period}')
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
            path.write_text(json.dumps(spec,indent=1,ensure_ascii=False)+'\n')
            c=self.base/'cycle.json'
            if c.exists():
                cycle=json.loads(c.read_text())
                for key,n in (('provider_calls',self.calls),('source_cache_hits',self.hits)):
                    cycle[key]=(cycle.get(key) or 0)+n
                c.write_text(json.dumps(cycle,indent=1,ensure_ascii=False)+'\n')

def collect(ns):
    codex=connect(ns)
    run=Collector(ns.study,codex,ns.sleep)
    issuers=ns.issuers.split(',') if ns.issuers else run.spec['soic_material']['issuers']
    only=set(ns.only.split(',')) if ns.only else None
    try:
        for k in issuers: run.issuer(k,only,ns.years)
        if not only or 'valuation' in only:
            run.fetch('valuation','getValuation',dict(companyKeys=issuers),'peer set','valuation',
                      title='Peer valuation snapshot',source_type='structured extract')
    except Stop as e:
        print(json.dumps(dict(stopped=str(e),calls=run.calls,cache_hits=run.hits)))
        raise SystemExit(2)
    finally:
        run.save();codex.close()
    gaps={k:[r for r,ids in v.items() if all(x.startswith('gap:') for x in ids)] for k,v in run.found.items()}
    print(json.dumps(dict(calls=run.calls,cache_hits=run.hits,gaps={k:v for k,v in gaps.items() if v},
                          routing=route(ns.study,budget=ns.budget)),ensure_ascii=False))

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
    c=sub.add_parser('collect',help='Fetch the approved SOIC material for every issuer in soic_material')
    c.add_argument('study',type=Path);c.add_argument('--issuers');c.add_argument('--only',help='e.g. forensic,deepDive,statements,valuation')
    c.add_argument('--years',type=int,default=4);c.add_argument('--sleep',type=float,default=2.1);c.add_argument('--budget',type=int,default=600000)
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
    else: {'collect':collect,'search':search,'read':read}[ns.command](ns)

if __name__=='__main__':
    main()
