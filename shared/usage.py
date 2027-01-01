"""Run-scoped aggregate usage. Only read explicitly mapped local counters."""
from datetime import datetime
from pathlib import Path
import argparse, csv, json

KEYS=('input_tokens','cached_input_tokens','output_tokens')
def instant(value):
    t=datetime.fromisoformat(value.replace('Z','+00:00'))
    if t.utcoffset() is None:
        raise ValueError('Use timezone-aware timestamps')
    return t

def counts(d):
    if not d:
        return None
    i,c,o=(d.get(k) for k in KEYS)
    if any(type(x)!=int or x<0 for x in (i,c,o)) or c>i:
        return None
    return dict(input_tokens=i,cached_input_tokens=c,uncached_input_tokens=i-c,
                output_tokens=o,total_tokens=i+o,uncached_plus_output=i-c+o,
                cache_percent=round(100*c/i,2) if i else None)

def counters(path,start,end):
    # Ignore prompts, tool payloads and inherited counters before this invocation.
    previous=None
    sums=dict.fromkeys(KEYS,0)
    seen=False
    with path.open(encoding='utf-8') as f:
        for line in f:
            if '"token_count"' not in line:
                continue
            e=json.loads(line)
            x=e.get('payload',{})
            if e.get('type')!='event_msg' or x.get('type')!='token_count':
                continue
            at=instant(e['timestamp'])
            if at>end:
                continue
            info=x.get('info') or {}
            current=counts(info.get('total_token_usage'))
            if at>=start:
                if current and previous==current:
                    continue
                last=counts(info.get('last_token_usage'))
                if not last or not current:
                    return None
                if previous and any(current[k]-previous[k]!=last[k] for k in KEYS):
                    return None
                for k in KEYS:
                    sums[k]+=last[k]
                seen=True
            previous=current
    return counts(sums) if seen else None

def report(cycle, sources, slides, logs, through):
    start=instant(cycle['start_timestamp'])
    end=instant(through)
    if end<start:
        raise ValueError('End before start')
    agents=[]
    ranges={}
    for w in cycle['workers']:
        if not isinstance(w,dict) or 'role' not in w:
            raise ValueError('cycle.json workers need objects with role, start, end and optional usage')
        role=w['role']
        a=instant(w['start']) if w.get('start') else (start if role=='lead' else None)
        b=instant(w['end']) if w.get('end') else (end if role=='lead' else None)
        if (a and a<start) or (b and b>end) or (a and b and b<a):
            raise ValueError('Check timestamps for '+role)
        result=counts(w.get('usage'))
        if role in logs and a and b:
            path=logs[role].resolve()
            if any(a<=y and b>=x for x,y in ranges.setdefault(path,[])):
                raise ValueError('Overlapping intervals on a single log')
            ranges[path].append((a,b))
            try:
                result=counters(path,a,b)
            except (OSError,ValueError,KeyError,TypeError):
                result=None
        agents.append(dict(role=role,seconds=(b-a).total_seconds() if a and b else None,tokens=result))
    if len({x['role'] for x in agents})!=len(agents):
        raise ValueError('Use unique role IDs per invocation')
    measured=[x['tokens'] for x in agents if x['tokens'] is not None]
    subtotal=counts({k:sum(x[k] for x in measured) for k in KEYS}) if measured else None
    cited={sid for slide in slides for sid in slide.get('sources',[])}
    groups={}
    for s in sources:
        group=groups.setdefault(s['source_type'],dict(registered=0,reviewed=0,cited=0))
        group['registered']+=1
        group['reviewed']+=int(s['read_status']=='reviewed')
        group['cited']+=int(s['id'] in cited)
    return dict(run_type=cycle.get('run_type','unknown'),through=through,
                elapsed_seconds=(end-start).total_seconds(),roles=agents,
                complete=bool(agents) and len(measured)==len(agents) and any(x['role']=='lead' for x in agents),
                measured_subtotal=subtotal,source_counts=groups,slides=len(slides),
                provider_calls=cycle.get('provider_calls'),source_cache_hits=cycle.get('source_cache_hits'))

STEPS='retrieved retrieval_gaps extracted selected_for_testing verified synthesised cited_main cited_appendix duplicate excluded'.split()
def funnel(base,data,synth,slides,stops,out):
    """Retrieved → extracted → selected for testing → verified in synthesis → synthesised → presented, per report type."""
    from route_material import load_routes
    main=set(out.get('main_cited',[])) if stops else {k for p in slides for k in p['sources']}
    appendix=set(out.get('appendix_cited',[]))
    rows={}
    def row(report): return rows.setdefault(report,dict.fromkeys(STEPS,0))
    for sid,route in load_routes(base).items():
        x=data.get(sid,{});r=row(route['report'])
        results=[y.get('tests',{}).get(sid,{}).get('result') for y in synth.values()]
        r['retrieved']+=1
        r['extracted']+=int(sid in data)
        r['selected_for_testing']+=int(x.get('decision')=='test')
        r['verified']+=int(any(v in ('supports','conflicts','qualifies') for v in results))
        r['synthesised']+=int(any(sid in y.get('intelligence',[]) for y in synth.values()))
        r['duplicate']+=int(x.get('decision')=='duplicate')
        r['excluded']+=int(x.get('decision')=='exclude')
        r['cited_main']+=int(sid in main)
        r['cited_appendix']+=int(sid in appendix)
    spec=base/'research_spec.json'
    m=json.loads(spec.read_text()).get('soic_material',{}) if spec.is_file() else {}
    for types in m.get('reports',{}).values():
        for report,v in types.items():
            row(report)['retrieval_gaps']+=int(isinstance(v,str) and v.startswith('gap:'))
    for types in m.get('partial',{}).values():
        for report,reasons in types.items(): row(report)['retrieval_gaps']+=len(reasons)
    return rows

def calibration(base,roles):
    """Routed bytes against measured input tokens per researcher, to tune the routing budget."""
    from route_material import load_routes
    size={}
    for r in load_routes(base).values(): size[r['owner']]=size.get(r['owner'],0)+int(r['bytes'])
    tokens={x['role']:x['tokens'] for x in roles if x['tokens']}
    return {o:dict(routed_bytes=b,input_tokens=tokens[o]['input_tokens'] if o in tokens else None,
                   bytes_per_input_token=round(b/tokens[o]['input_tokens'],3) if o in tokens and tokens[o]['input_tokens'] else None)
            for o,b in size.items()}

def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('study',type=Path)
    cli.add_argument('--through',required=True)
    cli.add_argument('--log',action='append',default=[],metavar='ROLE=PATH')
    ns=cli.parse_args(argv)
    logs={x.split('=',1)[0]:Path(x.split('=',1)[1]) for x in ns.log}
    base=ns.study/'processed'
    cycle=json.loads((base/'cycle.json').read_text())
    reg=base/'source_register.csv'
    sources=[]
    if reg.is_file():
        with reg.open(encoding='utf-8-sig',newline='') as f:
            sources=list(csv.DictReader(f))
    review=base/'review.json'
    slides=json.loads(review.read_text()).get('presentation',{}).get('slides',[]) if review.is_file() else []
    out=report(cycle,sources,slides,logs,ns.through)
    spec=base/'research_spec.json'
    if spec.exists():
        loaded=json.loads(spec.read_text())
        discovery=loaded.get('soic_discovery',{})
        if 'soic_material' in loaded:
            m=loaded['soic_material']
            out['report_gaps']={k:[t for t,v in types.items() if isinstance(v,str) and v.startswith('gap:')]
                                for k,types in m.get('reports',{}).items()}
            out['partial_gaps']=m.get('partial',{})
            out['quarter_gaps']={k:[q for q,v in calls.items() if str(v).startswith('gap:')] for k,calls in m.get('concalls',{}).items()}
        elif isinstance(discovery,dict):
            sessions=discovery.get('sessions',[])
            out['soic_sessions_retained']=len({x['session'] for x in sessions if isinstance(x,dict) and 'session' in x})
            soic={s['id'] for s in sources if s['source_type']=='soic_session'}
            out['slides_citing_soic']=[n for n,s in enumerate(slides,1) if soic.intersection(s.get('sources',[]))]
            out['report_gaps']={k:[t for t,v in types.items() if v.startswith('gap:')] for k,types in discovery.get('reports',{}).items()}
    if cycle.get('workflow_version') in ('5.3.0','5.4.0','5.5.0','5.7.0','5.7.1'):
        from quality import benchmark
        out['stages']=cycle.get('stages',{})
        out['coverage_comparison']=benchmark(cycle.get('prior_coverage'),cycle.get('current_coverage'))
        file=base/'intelligence.json'
        if file.is_file():
            data=json.loads(file.read_text())
            a=base/'analysis.json'
            synth=json.loads(a.read_text()).get('synthesis',{}) if a.is_file() else {}
            out['intelligence']={}
            for k,x in data.items():
                tests={j:y['tests'][k]['result'] for j,y in synth.items() if k in y.get('tests',{})}
                pages=[i for i,p in enumerate(slides,1) if k in p['sources']]
                out['intelligence'][k]=dict(decision=x['decision'],tests=tests,cited_pages=pages)
            stops=[i for i,p in enumerate(slides,1) if p['topic'].strip().upper().startswith('APPENDIX')]
            if stops:
                out['main_end']=stops[0]-1
                out['main_cited']=sorted({k for p in slides[:stops[0]-1] for k in p['sources'] if k in data})
                out['appendix_cited']=sorted({k for p in slides[stops[0]-1:] for k in p['sources'] if k in data})
            if (base/'routing.csv').is_file():
                out['material_funnel']=funnel(base,data,synth,slides,stops,out)
                out['routing_calibration']=calibration(base,out['roles'])
            if cycle.get('workflow_version') in ('5.5.0','5.7.0','5.7.1'):
                from study_records import utilisation
                docs=base/'documents.json'
                out.update(utilisation(sources,slides,data,synth,json.loads(docs.read_text()) if docs.exists() else {}))
                out['stage_usage']=stage_usage(cycle,out['roles'])
                out['missing_counters']=[x['role'] for x in out['roles'] if x['tokens'] is None]
                out['benchmark_ready']=bool(out['complete'] and out['stage_usage'] and
                                            all(x['complete'] for x in out['stage_usage'].values()))
                out['stage_benchmark']=benchmark_stages(cycle,out)
                out['scope_signature']=cycle.get('scope_signature')
                if cycle.get('deck') and (ns.study/cycle['deck']).is_file():
                    out['visual_profile']=visual_profile(ns.study/cycle['deck'],out.get('main_end',len(slides)))
    path=base/'usage.json'
    if path.is_symlink():
        raise ValueError('Linked usage output')
    if path.exists():
        prior=json.loads(path.read_text())
        if prior.get('complete') and not out['complete']:
            print('Prior complete report retained. Missing new counters, through '+str(prior.get('through')))
            return
    path.write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps({k:out[k] for k in ('complete','elapsed_seconds','measured_subtotal')}))

def visual_profile(deck,main):
    """Diagnostic prompts for human review, not chart quotas or readability verdicts."""
    import zipfile,xml.etree.ElementTree as ET
    pages=[]
    with zipfile.ZipFile(deck) as z:
        for n in range(1,main+1):
            p=ET.fromstring(z.read(f'ppt/slides/slide{n}.xml'))
            pages.append(dict(page=n,words=sum(len((t.text or '').split()) for t in p.findall('.//{*}t')),
                              charts=len(p.findall('.//{*}chart')),tables=len(p.findall('.//{*}tbl'))))
    return dict(main=pages,inspect_density=[p['page'] for p in pages if p['words']>220])

def benchmark_stages(cycle,current):
    prior=cycle.get('prior_usage',{})
    if not (current['benchmark_ready'] and prior.get('benchmark_ready') and cycle.get('scope_signature')
            and prior.get('scope_signature')==cycle['scope_signature'] and prior.get('run_type')==current['run_type']):
        return 'unmeasured or unlike scope'
    old=prior['stage_usage']
    return {k:r['measured_subtotal']['uncached_plus_output']-old[k]['measured_subtotal']['uncached_plus_output']
            for k,r in current['stage_usage'].items() if k in old}

def stage_usage(cycle,roles):
    phases={w['role']:w.get('phase') or 'unassigned' for w in cycle['workers']}
    result={}
    for phase in set(phases.values())|set(cycle.get('stages',{})):
        group=[r for r in roles if phases[r['role']]==phase]
        measured=[r['tokens'] for r in group if r['tokens'] is not None]
        result[phase]=dict(complete=bool(group) and phase!='unassigned' and len(group)==len(measured),
                           measured_subtotal=counts({k:sum(t[k] for t in measured) for k in KEYS}) if measured else None,
                           missing=[r['role'] for r in group if r['tokens'] is None])
    return result

if __name__=='__main__':
    main()
