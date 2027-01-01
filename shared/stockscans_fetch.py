"""Fetch SOIC written material through a local Codex app-server connected to the StockScans MCP (macOS or Linux).
Saves each response under raw/, registers it and records every whole, partial and quarter-level gap.
Collection reuses cached files; the preflight never does."""
import argparse, hashlib, json, math, os, queue, re, shutil, subprocess, threading, time
from datetime import date, datetime, timedelta
from pathlib import Path
from study_records import active, load, save, COMPANY_REPORTS
from route_material import register, route, locked, safe, read_rows, write_rows, columns, windows, IST, REPORT_KEYS

STOP=re.compile(r'^\W*(error|failed|failure)\b|\b(rate.?limit(ed)?|unauthori[sz]ed|forbidden|expired token|invalid token|too many requests|'
                r'quota (exceeded|exhausted)|request timed out|service unavailable|internal server error|temporarily unavailable)\b',re.I)
EMPTY=re.compile(r'\b0 hits\b|^\W*no\b.{0,60}\b(found|available|coverage)\b|not (yet )?(available|covered)',re.I)
TRUNCATED=re.compile(r'^\[Truncated at [^\]]*\]',re.M)
SECTIONS=re.compile(r'Sections \(pass section=N[^\n]*\n(?:[ \t]*\n)?((?:[ \t]*\d+\.[^\n]*(?:\n|$))+)')
SECTION=re.compile(r'^[ \t]*(\d+)\.[ \t]*(?:\d+\.[ \t]*)?(.+?)\s*$')
QUARTER=r'Q\s*[1-4]\s*FY\s*\d{2,4}'
CALL=re.compile(r'^## Concall Summary\b[^\n]*?('+QUARTER+r')[^\n]*$',re.M)
REFERENCE=re.compile(r'^\[\d+\][^\n]*?concall,\s*('+QUARTER+r')\s*[—–-]+\s*(\S+)\s*$',re.M)
NEXT=re.compile(r'\boffset\D{0,20}(\d+)',re.I)
PAGES=re.compile(r'\bpages?\s+\d+(?:\s*[-–]\s*\d+)?\s+of\s+(\d{1,4})\b|\b(?:of|has|total(?: of)?)\s+(\d{1,4})\s+pages?\b'
                 r'|\((\d{1,4})\s+pages?\)|\b(\d{1,4})\s+pages?\s+(?:in )?total\b',re.I)
PAST_END=re.compile(r'\b(from)?pages?\b.{0,60}\b(beyond|exceed\w*|out of range|invalid|greater than)\b|\b(beyond|exceed\w*)\b.{0,40}\b(last page|page count|\d+ pages?)\b',re.I)
OUTAGE=re.compile(r'rate.?limit|quota|too many|timed out|unauthori[sz]ed|forbidden|token|unavailable|server error',re.I)
ENTRY=re.compile(r'^- (\d{4}-\d{2}-\d{2}) · [^\n]*· ([^\n]*)\n(?:[ \t]*>[^\n]*\n)*[ \t]*(https?://\S+)',re.M)
MAX_PAGES=100
PROVIDER_NOTE='Provider extract, not a filing; check figures a conclusion depends on against the filing'

def quarter(label):
    n,y=re.fullmatch(r'Q\s*([1-4])\s*FY\s*(\d{2,4})',label.strip(),re.I).groups()
    return f'Q{n} FY{y[-2:]}'

def fiscal(day):
    """Quarter reported on a call held that day, for a March fiscal year: calls follow the quarter they discuss."""
    n,fy={1:(3,0),2:(3,0),3:(3,0),4:(4,0),5:(4,0),6:(4,0),7:(1,1),8:(1,1),9:(1,1)}.get(day.month,(2,1))
    return f'Q{n} FY{(day.year+fy)%100:02d}'

def order(label):
    n,y=re.fullmatch(r'Q([1-4]) FY(\d{2})',label).groups()
    return int(y)*4+int(n)

def pages_of(text):
    """Page count from the reply's header lines only, so page text quoting another document's length is ignored."""
    m=PAGES.search('\n'.join(text.strip().splitlines()[:3]))
    return int(next(g for g in m.groups() if g)) if m else None

def past_end(error):
    return bool(PAST_END.search(error)) and not OUTAGE.search(error)

def tag(args):
    return hashlib.sha256(json.dumps(args,sort_keys=True).encode()).hexdigest()[:8]

class Stop(Exception):
    """Provider refused or failed. Alert the user before retrying."""

class Codex:
    def __init__(self,binary,server='stockscans',timeout=300):
        self.server,self.timeout,self.n=server,timeout,10
        self.p=subprocess.Popen([binary,'app-server'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL,text=True,bufsize=1)
        self.lines=queue.Queue()
        threading.Thread(target=self.pump,daemon=True).start()
        self.request('initialize',{'clientInfo':{'name':'equity-research','title':'equity-research','version':'1'},
                                   'capabilities':{'experimentalApi':True}})
        self.send({'method':'initialized','params':{}})
        self.thread=self.request('thread/start',{'ephemeral':True,'cwd':os.getcwd()})['thread']['id']
    def pump(self):
        for x in self.p.stdout: self.lines.put(x)
        self.lines.put(None)
    def send(self,d):
        print(json.dumps(dict(d,jsonrpc='2.0')),file=self.p.stdin,flush=True)
    def request(self,method,params):
        self.n+=1
        self.send({'method':method,'params':params,'id':self.n})
        deadline=time.monotonic()+self.timeout
        while True:
            left=deadline-time.monotonic()
            if left<=0: raise Stop(method+' timed out')
            try: line=self.lines.get(timeout=left)
            except queue.Empty: raise Stop(method+' timed out')
            if line is None: raise Stop('Codex app-server exited during '+method)
            try: v=json.loads(line)
            except ValueError: continue
            if v.get('id')==self.n and 'method' not in v:
                if 'error' in v: raise Stop(str(v['error'])[:400])
                return v['result']
    def tools(self):
        return next(s for s in self.request('mcpServerStatus/list',{})['data'] if s['name']==self.server)['tools']
    def call(self,tool,**args):
        v=self.request('mcpServer/tool/call',{'threadId':self.thread,'server':self.server,'tool':tool,'arguments':args})
        text='\n'.join(x.get('text','') for x in v.get('content',[]))
        if v.get('isError') or refused(text): raise Stop(f'{tool}: {text[:400]}')
        return text
    def close(self):
        self.p.terminate()

def connect(ns):
    binary=ns.codex or os.environ.get('STOCKSCANS_CODEX') or shutil.which('codex')
    if not binary: raise SystemExit('Set --codex or STOCKSCANS_CODEX to a Codex CLI connected to the StockScans MCP')
    return Codex(binary,ns.server)

def refused(text):
    """Judged by what the first line says, whatever the reply's length. Report headings and table rows are content."""
    head=next((x.strip() for x in text.splitlines() if x.strip()),'')
    return len(head)<=300 and not head.startswith(('#','|','>','[','- ')) and bool(STOP.search(head))

def response_head(text):
    lines=iter(line.strip() for line in text.splitlines() if line.strip())
    first=next(lines,'')
    return next(lines,'') if first.startswith('Companies:') else first

def empty(text):
    first=response_head(text)
    return (not first or len(text.strip())<80 or bool(re.match(r'^0 hits\b',first,re.I))
            or (len(text)<600 and bool(EMPTY.search(first))))

def stale_segment(text,since):
    """StockScans explicitly dates discontinued March-FY segment series."""
    match=re.search(r'^_?Latest segment data is (?:Q([1-4]) )?FY(\d{2}|\d{4})\b',text,re.M|re.I)
    if not match: return False
    year=int(match[2])+(2000 if len(match[2])==2 else 0)
    q=int(match[1] or 4)
    return date(year-int(q<4),(6,9,12,3)[q-1],(30,30,31,31)[q-1])<since

def ident(prefix,args):
    return safe(prefix)[:70]+'_'+tag(args)

def keep_or_drop(study,rel,created,row):
    """Identical content already registered under another path keeps the first copy."""
    if row['path']!=rel and created: (Path(study)/rel).unlink()
    return row

class Collector:
    def __init__(self,study,codex,pause,retry=False):
        self.study,self.codex,self.pause,self.retry=Path(study),codex,pause,retry
        self.base=self.study/'processed'
        self.spec=json.loads((self.base/'research_spec.json').read_text())
        cycle_file=self.base/'cycle.json'
        self.company=active(load(cycle_file)) if cycle_file.exists() else False
        self.win=windows(self.spec)
        self.cutoff=date.fromisoformat(self.spec['cutoff'])
        self.calls=self.hits=0
        self.found,self.partial,self.quarters,self.done={},{},{},set()
        self.last=None
        ledger=self.base/'requests.json'
        self.requests=json.loads(ledger.read_text()) if ledger.exists() else {}
    def gap(self,issuer,report,reason,partial=False):
        target=self.partial if partial else self.found
        target.setdefault(issuer,{}).setdefault(report,[]).append(reason if partial else 'gap: '+reason)
    def live(self,tool,args):
        if self.calls: time.sleep(self.pause)
        self.calls+=1
        return self.codex.call(tool,**args)
    def save_source(self,rel,text,row,key=None,report=None):
        """Returns the registered ID, or None when identical content belongs to another issuer or report."""
        file=self.study/rel
        created=not file.exists()
        if created:
            file.parent.mkdir(parents=True,exist_ok=True)
            file.write_text(text,encoding='utf-8')
        got=register(self.study,dict(dict(publisher='StockScans',publication_date='unknown',period='NA',basis='NA',audit_status='NA',
                                          supersession='NA',read_status='retrieved',limitations='NA'),**row,path=rel))
        got=keep_or_drop(self.study,rel,created,got)
        if got['path']!=rel and (got['issuer']!=row['issuer'] or (report and report not in got['title'])): return None
        if key: self.requests[key]=got['path']
        return got['id']
    def cached(self,rel,key):
        """A request is cached when its file exists or the request ledger maps it to identical registered content."""
        prior=self.requests.get(key,rel)
        if prior.startswith('empty:'): return None
        path=self.study/prior
        if not path.exists(): path=self.study/rel
        if path.exists():
            self.hits+=1
            return path.read_text(encoding='utf-8')
    def remembered(self,key):
        """An empty reply recorded in the ledger is not requested again unless retry is set."""
        prior=self.requests.get(key,'')
        if prior.startswith('empty:') and not self.retry:
            self.hits+=1
            return prior[6:]
    def forget(self,key,text):
        first=(response_head(text) or 'empty reply')[:200]
        self.requests[key]='empty:'+first
        return first
    def ask(self,tool,args,rel):
        """Returns (text, key, reason); text is None when the provider returned nothing, now or on an earlier run."""
        key=f'{tool} '+json.dumps(args,sort_keys=True)
        why=self.remembered(key)
        if why is not None: return None,key,why
        text=self.cached(rel,key)
        if text is None: text=self.live(tool,args)
        if empty(text): return None,key,self.forget(key,text)
        return text,key,None
    def fetch(self,name,tool,args,issuer,report,title=None,source_type='stockscans_report',limits='NA',track=True):
        sid=safe(name)
        rel=f'raw/stockscans/{sid}.txt'
        text,key,why=self.ask(tool,args,rel)
        self.done.add((issuer,report))
        if text is None:
            reason='provider returned: '+why
            if report=='segments': reason=args['period']+' '+reason
            if track: self.gap(issuer,report,reason)
            if not track or report in ('statements','segments'): self.gap(issuer,report,reason,True)
            return None
        if report=='segments' and stale_segment(text,date.fromisoformat(self.win['from'])):
            reason=args['period']+' segment series ends before the study window'
            self.gap(issuer,report,reason)
            self.gap(issuer,report,reason,True)
            self.save_source(rel,text,dict(id=sid,title=title,source_type='structured extract',issuer=issuer,
                             url='mcp:stockscans/'+key,limitations=reason),key,report)
            return None
        if TRUNCATED.search(text):
            limits='Truncated by provider' if limits=='NA' else limits+'; truncated by provider'
            self.gap(issuer,report,f'{sid} truncated by provider',True)
        self.last=self.save_source(rel,text,dict(id=sid,title=title or f'{issuer} {report}',source_type=source_type,issuer=issuer,
                                       url=f'mcp:stockscans/{tool} '+json.dumps(args,sort_keys=True),limitations=limits),key,report)
        if self.last is None:
            if track: self.gap(issuer,report,f'{sid} reply identical to another issuer or report')
            return None
        if track: self.found.setdefault(issuer,{}).setdefault(report,[]).append(self.last)
        return text
    def issuer(self,k,only=None):
        want=lambda r:not only or r in only
        w=self.win
        if want('statements'):
            for period,n in (('annual',w['annual_years']),('quarterly',math.ceil((w['quarters']+w['baseline_quarters'])/4))):
                self.fetch(f'{k}_statements_{period}_{n}y','getFinancialStatements',dict(companyKey=k,period=period,years=n),k,
                           'statements',title=f'{k} financial statements {period}',source_type='structured extract',limits=PROVIDER_NOTE)
        for report in COMPANY_REPORTS:
            if want(report): self.fetch(f'{k}_{report}','getCompanyReport',dict(companyKeys=[k],reportType=report),k,report)
        if not self.company and want('deepDive'): self.deep_dive(k)
        if want('concallSummary'): self.concalls(k)
        if want('managementInterviews'): self.interviews(k)
        if want('segments'):
            for period in ('annual','quarterly'):
                self.fetch(f'{k}_segments_{period}','getSegments',dict(companyKey=k,period=period),k,'segments',title=f'{k} segments {period}')
    def deep_dive(self,k):
        if self.company: raise ValueError('Deep Dive is excluded for company studies')
        first=self.fetch(f'{k}_deepDive_01','getCompanyReport',dict(companyKeys=[k],reportType='deepDive'),k,'deepDive',title=f'{k} deepDive 1')
        if first is None: return
        first_id=self.last
        if first_id!=safe(f'{k}_deepDive_01'): return
        contents=SECTIONS.search(first)
        rows=[m for m in map(SECTION.match,contents[1].splitlines()) if m] if contents else []
        if not rows:
            self.retitle(first_id,f'{k} deepDive contents','Contents not parsed; later sections not fetched')
            self.gap(k,'deepDive','contents not parsed; later sections not fetched',True)
            return
        for m in rows:
            n,label=int(m[1]),m[2]
            if n==1:
                self.retitle(first_id,f'{k} deepDive 1 {label}')
            elif self.fetch(f'{k}_deepDive_{n:02d}','getCompanyReport',dict(companyKeys=[k],reportType='deepDive',section=n),
                            k,'deepDive',title=f'{k} deepDive {n} {label}',track=False) is None:
                self.gap(k,'deepDive',f'section {n} {label} returned no content',True)
            else:
                self.found[k]['deepDive'].append(self.last)
    def concalls(self,k):
        """Verify every expected quarter. Split complete summaries; recover the rest from their original transcripts."""
        q,pages=self.win['quarters'],self.win['transcript_pages']
        args=dict(companyKeys=[k],numQuarters=q)
        name=safe(f'{k}_concall_response_{q}q')
        rel=f'raw/stockscans/{name}.txt'
        text,key,_=self.ask('getConcallSummary',args,rel)
        self.done.add((k,'concallSummary'))
        # No summaries does not mean no original calls. Still run the filing fallback.
        text=text or ''
        cut=TRUNCATED.search(text)
        if cut: self.gap(k,'concallSummary','response truncated by provider',True)
        url='mcp:stockscans/getConcallSummary '+json.dumps(args,sort_keys=True)
        if text: self.save_source(rel,text,dict(id=name,title=f'{k} concall summaries full response',
                                       source_type='structured extract',issuer=k,url=url,limitations='Truncated by provider' if cut else 'NA'),key)
        refs=[(quarter(a),b) for a,b in REFERENCE.findall(text)]
        first_ref=re.search(r'^\[\d+\]',text,re.M)
        body_end=min(x.start() for x in (cut,first_ref) if x) if (cut or first_ref) else len(text)
        heads=[h for h in CALL.finditer(text) if h.start()<body_end]
        complete,seen={},[]
        for i,h in enumerate(heads):
            label=quarter(h[1])
            seen.append(label)
            if cut and i+1==len(heads): continue
            end=heads[i+1].start() if i+1<len(heads) else body_end
            complete[label]=text[h.start():end].rstrip()+'\n'
        listed=refs or [(label,'NA') for label in seen]
        searched=pages and (len(listed)<q or any(link=='NA' for label,link in listed[:q] if label not in complete))
        if searched:
            found=self.transcripts(k)
            links=dict(found)
            listed=[(label,links.get(label,'NA') if link=='NA' else link) for label,link in listed]
            oldest=min((order(label) for label,_ in listed),default=None)
            known={label for label,_ in listed}
            listed+=[(label,link) for label,link in found if label not in known and (oldest is None or order(label)<oldest)][:max(0,q-len(listed))]
        quarters={}
        if 'quarter_labels' in self.win:
            links=dict(listed)
            labels=self.win['quarter_labels']
            if pages and any(x not in complete and x not in links for x in labels) and not searched:
                found=self.transcripts(k)
                searched=True
            if searched:
                for label,link in found: links.setdefault(label,link)
            listed=[(label,links.get(label,'NA')) for label in labels]
        for label,link in listed[:q]:
            if label in complete:
                sid=safe(f'{k}_concallSummary_{label.replace(" ","_")}')
                sid=self.save_source(f'raw/stockscans/{sid}.txt',complete[label],dict(id=sid,title=f'{k} concallSummary {label}',
                         source_type='stockscans_report',issuer=k,url=url,limitations='Verbatim quarter section of the full response'),
                    report='concallSummary')
                if sid is None:
                    quarters[label]=f'gap: {label} summary identical to another source'
                    continue
                self.found.setdefault(k,{}).setdefault('concallSummary',[]).append(sid)
                quarters[label]=sid
                continue
            self.gap(k,'concallSummary',f'{label} summary missing or truncated',True)
            if pages and link!='NA': quarters[label]=self.recover(k,label,link,pages)
            else: quarters[label]=f'gap: {label} summary missing or truncated by provider; '+(
                ('no transcript URL listed or found by search' if searched else 'no transcript URL listed') if link=='NA' else 'transcript '+link)
        why='reference list truncated by provider' if cut and not refs else f'provider listed only {len(listed)} of {q} calls'
        if searched: why+='; transcript search found no further calls'
        for i in range(len(listed),q):
            quarters[f'unlisted {i+1}']='gap: '+why
        if not complete: self.gap(k,'concallSummary','no complete quarter summary returned')
        self.quarters[k]=quarters
    def transcripts(self,k):
        """Earnings-call transcripts in the quarter window, newest first, as (quarter, link); an issuer's own transcript is
        preferred to an automated one. Used only when the summary reply lists no link for a quarter."""
        q=self.win['quarters']
        args=dict(query='earnings call transcript',companyKeys=[k],docType='Earnings Call',sort='newest',limit=30,
                  dateFrom=str(self.cutoff-timedelta(days=92*q+120)),dateTo=str(self.cutoff))
        key='searchDocuments '+json.dumps(args,sort_keys=True)
        path=self.base/'transcript_links.json'
        store=json.loads(path.read_text()) if path.exists() else {}
        if key in store and (store[key] or not self.retry):
            self.hits+=1
        else:
            text=self.live('searchDocuments',args)
            store[key]=[[day,title.strip(),link.split('#')[0]] for day,title,link in ENTRY.findall(text) if 'transcript' in title.lower()]
            with locked(self.base): path.write_text(json.dumps(store,indent=1,ensure_ascii=False)+'\n')
        best={}
        for day,title,link in store[key]:
            label=fiscal(date.fromisoformat(day))
            if label not in best or ('automated' in best[label][1].lower() and 'automated' not in title.lower()):
                best[label]=(link,title)
        return [(label,link) for label,(link,_) in best.items()]
    def recover(self,k,label,link,pages):
        """Read a quarter's original transcript: the whole filing when pages is 'all', else its first pages."""
        whole=pages=='all'
        sid=safe(f'{k}_concall_transcript_{label.replace(" ","_")}_'+('full' if whole else f'p1-{pages}'))
        rel=f'raw/originals/{sid}.txt'
        key='readDocument '+json.dumps(dict(ssUrls=[link],pages=pages),sort_keys=True)
        if self.remembered(key) is not None: return f'gap: {label} transcript unreadable; {link}'
        text=self.cached(rel,key)
        if text is None:
            text,read,total,short=self.read_transcript(link,None if whole else pages)
            if text is None:
                self.forget(key,'transcript unreadable')
                return f'gap: {label} transcript unreadable; {link}'
            if not whole: scope=f'Pages 1-{read} only'
            elif total: scope=f'Full transcript, {read} of {total} pages'
            else: scope='Whole transcript read until the provider returned no further pages; page count not reported'
            if short: self.gap(k,'concallSummary',f'{label} transcript: '+'; '.join(short),True)
            limits='; '.join([scope,*short,'recovers a truncated concall summary'])
        else:
            limits='recovers a truncated concall summary'
            if TRUNCATED.search(text): self.gap(k,'concallSummary',f'{label} transcript: a page was truncated by provider',True)
        got=self.save_source(rel,text,dict(id=sid,title=f'{k} concall transcript {label}',publisher=k,source_type='transcript',
                             issuer=k,period=label,url=link,limitations=limits),key)
        return got if got==sid else f'gap: {label} transcript identical to another source; not recovered'
    def read_transcript(self,link,limit=None):
        """Ten pages per call until the reported page count, the limit or a reply past the end. A truncated reply is read
        again in smaller page ranges. Returns (text, pages read, page count or None, shortfalls)."""
        parts,start,size,total,short=[],1,10,None,[]
        end=limit or MAX_PAGES
        while start<=end:
            n=min(size,end-start+1)
            try: text=self.live('readDocument',dict(ssUrls=[link],fromPage=start,maxPages=n))
            except Stop as e:
                if parts and total is None and past_end(str(e)): break
                raise
            if TRUNCATED.search(text) and n>1:
                size=max(1,n//2)
                continue
            if empty(text) or (total is None and parts and text==parts[-1][1]):
                break
            if TRUNCATED.search(text): short.append(f'page {start} truncated by provider')
            span=re.search(r'\bpages?\s+(\d+)(?:[-–](\d+))? of (\d+)',text.splitlines()[0],re.I)
            if span:
                first,last,count=int(span[1]),int(span[2] or span[1]),int(span[3])
                if first!=start or not first<=last<=min(count,start+n-1) or total not in (None,count):
                    short.append(f'unexpected page range at {start}')
                    break
                n=last-first+1
            parts.append((start,text))
            total=total or pages_of(text)
            if total: end=min(end,total)
            start+=n
        if not parts: return None,0,total,short
        read=min(start-1,end)
        if total and read<end:short.append(f'incomplete: read {read} of {total} pages')
        if limit is None and read>=MAX_PAGES and (total is None or total>MAX_PAGES): short.append(f'stopped at page {MAX_PAGES}')
        return '\n\n'.join(f'<!-- readDocument fromPage={s} -->\n{t.strip()}' for s,t in parts)+'\n',read,total,short
    def interviews(self,k,max_pages=10):
        offset,page=0,1
        while True:
            args=dict(companyKeys=[k],dateFrom=self.win['from'],dateTo=str(self.cutoff))
            if offset: args['offset']=offset
            text=self.fetch(f'{k}_managementInterviews_{self.win["from"]}_{self.cutoff}_p{page}','getManagementInterviews',args,k,
                            'managementInterviews',title=f'{k} managementInterviews page {page}',track=page==1)
            if text is None: break
            if page>1: self.found[k]['managementInterviews'].append(self.last)
            footer='\n'.join(text.strip().splitlines()[-2:])
            more=[int(x) for x in NEXT.findall(footer) if offset<int(x)<=offset+50]
            if not more: break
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
                    keep=list(dict.fromkeys(x for x in ids if not x.startswith('gap:')))
                    gaps=[x for x in ids if x.startswith('gap:')]
                    reports.setdefault(k,{})[report]=keep[0] if len(keep)==1 else keep or gaps[0]
                    if keep and gaps: self.partial.setdefault(k,{}).setdefault(report,[]).extend(x[4:].strip() for x in gaps)
            for k,v in self.quarters.items(): m.setdefault('concalls',{})[k]=v
            part=m.setdefault('partial',{})
            for k,report in self.done:
                reasons=self.partial.get(k,{}).get(report)
                if reasons: part.setdefault(k,{})[report]=list(dict.fromkeys(reasons))
                elif report in part.get(k,{}): del part[k][report]
            m['partial']={k:v for k,v in part.items() if v}
            path.write_text(json.dumps(spec,indent=1,ensure_ascii=False)+'\n')
            (self.base/'requests.json').write_text(json.dumps(self.requests,indent=1,sort_keys=True)+'\n')
            bump(self.base,self.calls,self.hits)

def bump(base,calls,hits,check=None):
    c=base/'cycle.json'
    cycle=json.loads(c.read_text()) if c.exists() else {}
    for key,n in (('provider_calls',calls),('source_cache_hits',hits)):
        cycle[key]=(cycle.get(key) or 0)+n
    if check:
        cycle['provider_check']=check
        if active(cycle) and check['status']!='live':
            cycle['status']='blocked'
    c.write_text(json.dumps(cycle,indent=1,ensure_ascii=False)+'\n')

def preflight(study,codex,issuer=None):
    """Always a live statement request, never satisfied from cache. Records provider_check in cycle.json only:
    a health check is not research evidence, so it never changes the source register or the inputs hash."""
    base=Path(study)/'processed'
    spec=json.loads((base/'research_spec.json').read_text())
    k=issuer or spec['soic_material']['issuers'][0]
    cycle=json.loads((base/'cycle.json').read_text()) if (base/'cycle.json').exists() else {}
    if active(cycle):
        from company57 import universe
        if k!=universe(spec,cycle):
            raise Stop('Company preflight requires the focal issuer')
    now=datetime.now(IST).isoformat(timespec='seconds')
    check=dict(provider='StockScans MCP',timestamp=now,issuer=k)
    try: text=codex.call('getFinancialStatements',companyKey=k,period='annual',years=1)
    except Stop as e:
        with locked(base): bump(base,1,0,dict(check,status='failed',error=str(e)))
        raise
    if empty(text):
        with locked(base): bump(base,1,0,dict(check,status='unverified',error='No statement returned; check another confirmed peer'))
        if active(cycle): raise Stop('Missing focal company statement; stop and alert the user')
        raise Stop(f'No statement returned for {k}; try another confirmed peer')
    basis=next((b for b in ('consolidated','standalone') if b in text.lower()),'unknown')
    if active(cycle) and (basis=='unknown' or not re.search(r'(?i)profit|revenue|sales|income',text)
                          or not re.search(r'\d',text)):
        with locked(base): bump(base,1,0,dict(check,status='unverified'))
        raise Stop('Focal statement missing basis, financial rows or values')
    with locked(base):
        bump(base,1,0,dict(check,status='live',period='annual',basis=basis,live_call=True,bytes=len(text.encode()),
                           response_sha256=hashlib.sha256(text.encode()).hexdigest()))
    return text

def fresh(base,hours):
    c=json.loads((base/'cycle.json').read_text()) if (base/'cycle.json').exists() else {}
    p=c.get('provider_check') or {}
    if p.get('status')!='live' or not p.get('live_call'): return False
    return datetime.now(IST)-datetime.fromisoformat(p['timestamp'])<=timedelta(hours=hours)

def collect(ns):
    base=Path(ns.study)/'processed'
    if not fresh(base,ns.max_age_hours):
        raise SystemExit(f'Run stockscans_fetch.py preflight first: collection needs a live statement check from the last {ns.max_age_hours:g} hours')
    run=Collector(ns.study,None,ns.sleep,ns.retry_empty)
    approved=run.spec['soic_material']['issuers']
    issuers=ns.issuers.split(',') if ns.issuers else approved
    if not set(issuers)<=set(approved): raise SystemExit('Not in soic_material.issuers: '+', '.join(sorted(set(issuers)-set(approved))))
    only=set(ns.only.split(',')) if ns.only else None
    cycle=load(base/'cycle.json')
    company=active(cycle)
    if company:
        from company57 import universe
        if only and 'deepDive' in only: raise SystemExit('Deep Dive is excluded for company studies')
        if cycle["provider_check"]["issuer"]!=universe(run.spec,cycle) or cycle["status"]!="collecting":
            raise SystemExit('Confirm scope, collecting status and focal preflight')
    elif cycle.get('scope')!='industry' or cycle.get('workflow_version') not in ('5.4.0','5.5.0'):
        raise SystemExit('Unsupported workflow for collection')
    else:
        from collection_review import report
    if cycle['status'] not in ('collecting','awaiting-coverage-review'):
        raise SystemExit('Collection closed; use targeted reads during research')
    if not all(run.win.get(k) for k in ('annual_labels','quarter_labels')):
        raise SystemExit('Confirm annual_labels and quarter_labels before collection')
    if not company: cycle.update(status='collecting',collection_review={})
    save(base/'cycle.json',cycle)
    run.codex=connect(ns)
    try:
        for k in issuers: run.issuer(k,only)
        if not only or 'valuation' in only:
            run.fetch('valuation_'+tag(sorted(approved)),'getValuation',dict(companyKeys=sorted(approved)),'peer set','valuation',
                      title='Peer valuation snapshot',source_type='structured extract',limits=PROVIDER_NOTE,track=False)
    except Stop as e:
        if company:
            cycle.update(status='blocked',provider_check=dict(cycle['provider_check'],status='failed'))
            save(base/'cycle.json',cycle)
        print(json.dumps(dict(stopped=str(e),calls=run.calls,cache_hits=run.hits)))
        raise SystemExit(2)
    finally:
        run.save();run.codex.close()
    gaps={k:[r for r,ids in v.items() if all(x.startswith('gap:') for x in ids)] for k,v in run.found.items()}
    print(json.dumps(dict(calls=run.calls,cache_hits=run.hits,gaps={k:v for k,v in gaps.items() if v},partial=run.partial,
                          quarter_gaps={k:[q for q,v in m.items() if v.startswith('gap:')] for k,m in run.quarters.items()},
                          coverage=None if company else report(base,load(base/'research_spec.json'),load(base/'cycle.json'))),ensure_ascii=False))

def educate(ns):
    """Optional: one targeted SOIC lesson search per confirmed question the written reports leave unexplained."""
    study=Path(ns.study);base=study/'processed'
    spec=json.loads((base/'research_spec.json').read_text())
    if ns.question not in spec['questions'] or len(ns.reason.split())<6:
        raise SystemExit('Use the exact confirmed question text and explain which reports were checked and what they leave unexplained')
    prior=[e for e in spec['soic_material'].get('education',[]) if e['question']==ns.question]
    if prior and ns.query!=prior[0]['query']:
        raise SystemExit(f'One lesson search per question; {prior[0]["source"]} already covers it')
    args={k:v for k,v in dict(query=ns.query,sessionId=ns.session,limit=ns.limit).items() if v}
    sid=ident('education_'+ns.query,args)
    rel=f'raw/stockscans/education/{sid}.txt'
    created=not (study/rel).exists()
    if created:
        codex=connect(ns)
        try: text=codex.call('searchSoic',**args)
        finally: codex.close()
        with locked(base): bump(base,1,0)
        if empty(text): raise SystemExit('No lesson found; record the gap instead')
        (study/rel).parent.mkdir(parents=True,exist_ok=True)
        (study/rel).write_text(text,encoding='utf-8')
    row=keep_or_drop(study,rel,created,register(study,dict(id=sid,title=f'SOIC education: {ns.query}',publisher='SOIC',source_type='soic_session',
        publication_date='unknown',period='NA',url='mcp:stockscans/searchSoic '+json.dumps(args,sort_keys=True),path=rel,issuer='NA',
        basis='NA',audit_status='NA',supersession='NA',read_status='retrieved',limitations='Analyst teaching view, not company evidence')))
    with locked(base):
        spec=json.loads((base/'research_spec.json').read_text())
        entries=spec['soic_material'].setdefault('education',[])
        if not any(e['source']==row['id'] and e['question']==ns.question for e in entries):
            entries.append(dict(question=ns.question,reason=ns.reason,query=ns.query,source=row['id']))
        (base/'research_spec.json').write_text(json.dumps(spec,indent=1,ensure_ascii=False)+'\n')
    print(json.dumps(dict(source=row['id'],path=row['path'],bytes=(study/row['path']).stat().st_size,routing=route(study))))

def search(ns):
    codex=connect(ns)
    args=dict(query=ns.query,sort=ns.sort,limit=ns.limit)
    for key,v in (('companyKeys',ns.issuers and ns.issuers.split(',')),('docType',ns.doc_type),('dateFrom',ns.date_from),('dateTo',ns.date_to)):
        if v: args[key]=v
    try: print(codex.call('searchDocuments',**args))
    finally: codex.close()
    base=Path(ns.study)/'processed'
    with locked(base): bump(base,1,0)

def read(ns):
    """Page-level reads of original filings. Register what was read, never the whole document."""
    last=ns.from_page+ns.pages-1
    sid=safe(ns.id) if ns.id else ident(f'{ns.issuer}_{ns.source_type}_{ns.date}_p{ns.from_page}-{last}',[ns.url,ns.from_page,ns.pages])
    rel=f'raw/originals/{sid}.txt'
    study=Path(ns.study);file=study/rel
    created=not file.exists()
    if created:
        codex=connect(ns)
        try: text=codex.call('readDocument',ssUrls=[ns.url],fromPage=ns.from_page,maxPages=ns.pages)
        finally: codex.close()
        with locked(study/'processed'): bump(study/'processed',1,0)
        file.parent.mkdir(parents=True,exist_ok=True)
        file.write_text(text,encoding='utf-8')
    row=keep_or_drop(study,rel,created,register(study,dict(id=sid,title=ns.title,publisher=ns.issuer,source_type=ns.source_type,
        publication_date=ns.date,period=ns.period,url=ns.url,path=rel,issuer=ns.issuer,basis='NA',audit_status='NA',supersession='NA',
        read_status='reviewed',limitations=f'Pages {ns.from_page}-{last} only')))
    print(json.dumps(dict(id=row['id'],path=row['path'],bytes=(study/row['path']).stat().st_size)))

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
    c.add_argument('--retry-empty',action='store_true',help='Ask again for replies that came back empty on an earlier run')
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
        try: text=preflight(ns.study,codex,ns.issuer)
        except Stop as e: raise SystemExit(f'Provider check failed, stop and alert the user: {e}')
        finally: codex.close()
        print('\n'.join(text.splitlines()[:25]))
        print(json.dumps(dict(provider_check='live')))
    else: {'collect':collect,'educate':educate,'search':search,'read':read}[ns.command](ns)

if __name__=='__main__':
    main()
