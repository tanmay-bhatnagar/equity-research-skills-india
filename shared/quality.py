"""Shared study gates. Written collection and merged review are independent choices."""
import hashlib, json
from pathlib import Path

VERSION='5.3.0'
INDUSTRY_VERSION='5.4.0'
INDUSTRY_VERSIONS=(INDUSTRY_VERSION,'5.5.0')
PHASES='collection synthesis research_review storyboard completeness production delivery'.split()
LEAN_PHASES='collection extraction synthesis review production delivery'.split()
def need(ok,msg):
    if not ok: raise ValueError(msg)

def lean(c):
    """v5.4.0: SOIC written material, merged pre-production review. Industry studies only."""
    if c.get('workflow_version') not in INDUSTRY_VERSIONS: return False
    need(c.get('scope','industry')=='industry','v5.4.0 applies to industry studies only')
    return True

def managed(c):
    from study_records import active
    return lean(c) or active(c) or c.get('workflow_version')==VERSION

def written(c):
    from study_records import active
    return lean(c) or active(c)

def sha(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

PLACEHOLDERS=('','na','n/a','tbd','pending','-')
def words(row,keys):
    for k in keys.split():
        v=row.get(k)
        need(isinstance(v,str) and v.strip().lower() not in PLACEHOLDERS, 'Explain '+k)

def ids(values,allowed,what,empty=False):
    need(isinstance(values,list) and (empty or values) and len(set(values))==len(values)
         and set(values)<=set(allowed),'Missing, duplicate or unknown '+what)
    return set(values)

def select(exposures, candidates):
    """Filter proposed measures using this study's prerequisites and disqualifiers."""
    active=set(exposures)
    need(active and candidates,'Missing economic assumptions')
    chosen=set()
    for name,row in candidates.items():
        need(row['requires'] or row['avoid'],'Explain applicability '+name)
        if set(row['requires'])<=active and not active.intersection(row['avoid']):
            chosen.add(name)
    return chosen

def framework(spec):
    f=spec['framework']
    words(f,'economics segments comparability jurisdictions')
    need(set(f['branches'])==set(spec['questions']) and f['branches'],'Cover confirmed questions')
    for q,b in f['branches'].items():
        words(b,'driver test')
        need(b['metrics'],'No relevant measures for '+q)
        for metric,why in b['metrics'].items():
            words({'metric':metric,'reason':why},'metric reason')
            need(metric not in f['excluded'],'Excluded measure used '+metric)
    for name,segment in f['segments_map'].items():
        relevant=select(segment['exposures'],segment['candidates'])
        qs=ids(segment['questions'],f['branches'],'segment questions')
        used={m for q in qs for m in f['branches'][q]['metrics']}
        need(used<=relevant and set(segment['candidates'])-used==set(segment['omissions']),'Segment mismatch '+name)
        for k,v in segment['omissions'].items():need(isinstance(v,str) and v.strip().lower() not in PLACEHOLDERS,'Explain omitted measure '+k)
    need({q for s in f['segments_map'].values() for q in s['questions']}==set(f['branches']),'Missing segment analysis')
    for key,v in f['excluded'].items(): words({'reason':v},'reason')
    need(set(f['excluded'])<={m for s in f['segments_map'].values() for m in s['omissions']},'Unexamined exclusion')
    return f['branches']

def plan(c):
    phases=LEAN_PHASES if lean(c) else PHASES
    for k in ('restart','run_type','fetches'): need(k in c,'cycle.json missing '+k)
    start=c['restart']
    need(start in phases,'Unknown restart')
    need(c['run_type'] in ('full','refresh','revision','offline'),'Run type')
    if c['run_type'] in ('revision','offline'):
        need(start!='collection' and not c['fetches'],'No new collection for a revision')
    for x in c['fetches']:
        words(x,'gap owner')
    need(len({x['gap'] for x in c['fetches']})==len(c['fetches']),'Duplicate gap assignment')
    return phases[phases.index(start):]

def education(spec,sources):
    """v5.4.0: SOIC sessions only as optional targeted lookups tied to a question the written reports leave unexplained."""
    entries=spec.get('soic_material',{}).get('education',[])
    allowed=set()
    for e in entries:
        words(e,'reason query source')
        need(e.get('question') in spec['questions'] and len(e['reason'].split())>=6,'Explain why the reports were insufficient for '+e['source'])
        allowed.add(e['source'])
    sessions={k for k,v in sources.items() if v['source_type']=='soic_session'}
    need(sessions<=allowed,'v5.4.0 uses SOIC sessions only as documented educational lookups: '+', '.join(sorted(sessions-allowed)))
    return allowed

def intelligence(spec,c,sources,items,root=None,partial=False):
    plan(c)
    branches=framework(spec)
    kinds=('stockscans_report','soic_session','broker')
    if written(c): education(spec,sources)
    from study_records import active
    if active(c):
        excluded = {k for k,v in sources.items() if v['source_type']=='stockscans_report' and 'deepDive' in v.get('title','')}
        need(not excluded.intersection(items), 'Deep Dive excluded from company research')
    else:
        excluded = set()
    required={k for k,v in sources.items() if k not in excluded and v['source_type'] in kinds and v['read_status']=='reviewed'}
    if not partial:
        need(required<=items.keys(),'Missing individual extraction '+str(sorted(required-items.keys())))
    seen=set()
    for k,x in items.items():
        need(k in sources and sources[k]['read_status']=='reviewed','Unknown extraction '+k)
        words(x,'locator passage finding implication limitation decision reason')
        need(x['question'] in branches and x['decision'] in ('test','duplicate','exclude'),'Invalid disposition '+k)
        if x['decision']=='duplicate':
            target=x['original']
            need(target!=k and target in items and items[target]['decision']=='test','Unresolved duplicate '+k)
        if x['decision']=='test': words(x,'check owner')
        signature=' '.join(x['finding'].lower().split())
        need(signature not in seen or x['decision']=='duplicate','Repeated generic extraction '+k)
        seen.add(signature)
        if root and (sources[k]['source_type'] in ('stockscans_report','soic_session') or sources[k]['path'].endswith(('.txt','.md'))):
            path=(root/sources[k]['path']).resolve()
            need(path.is_relative_to((root/'raw').resolve()),'Outside evidence directory')
            data=path.read_bytes()
            need(hashlib.sha256(data).hexdigest()==sources[k]['sha256'],'Stale passage '+k)
            need(' '.join(x['passage'].split()) in ' '.join(data.decode('utf8').split()),'Passage absent '+k)
    return branches

def synthesis(spec,c,sources,items,a,claims):
    branches=intelligence(spec,c,sources,items)
    findings=a['synthesis']
    originals={k for k,v in sources.items() if v['read_status']=='reviewed' and
               v['source_type'] not in ('stockscans_report','soic_session','broker')}
    provider={k for k in originals if written(c) and sources[k].get('url','').startswith('mcp:')}
    tested=set()
    need(findings and {x['question'] for x in findings.values()}==set(branches),'Unanswered branch')
    for key,x in findings.items():
        words(x,'conclusion mechanism comparison magnitude change countercase implications monitor reconciliation')
        links=ids(x['intelligence'],items,'intelligence',True)
        need(all(items[k]['decision']=='test' for k in links),'Excluded source credited')
        for k in links:
            words(x['tests'][k],'result explanation')
            need(x['tests'][k]['result'] in ('supports','conflicts','qualifies','unverified'),'Invalid reconciliation')
        tested.update(links)
        cited=set(x['originals'])&provider
        need(not cited,key+' cites provider extracts as original evidence: '+', '.join(sorted(cited))+'; cite the filing')
        ids(x['originals'],originals,'originals',True)
        if not x['originals']: need(x['status']=='unresolved','Missing original evidence')
        need(x['status'] in ('supported','qualified','unresolved','contradicted'),'Finding status')
        ids(x['claims'],claims,'claims',True)
        need(type(x['material']) is bool,'Materiality')
        if not x['material']: words(x,'omission')
    need({x['question'] for x in findings.values() if x['material']}==set(branches),'Lost material question')
    need(tested=={k for k,x in items.items() if x['decision']=='test'},'Untested intelligence')
    return findings

def challenge(review,author,checks):
    words(review,'reviewer')
    need(review['reviewer'] not in author and review['verdict']=='pass','Review conflict or rejection')
    for k in checks: words(review['inspection'],k)
    need(isinstance(review['challenges'],list),'Record challenge results')
    for x in review['challenges']:
        words(x,'issue resolution retest')
        need(x['closed'] is True,'Unresolved challenge')

def regression(old,decisions,pages):
    need(set(old)==set(decisions),'Unexamined prior exhibit or question')
    for key,x in decisions.items():
        words(x,'reason')
        need(x['action'] in ('retain','replace','retire'),'Missing prior decision')
        if x['action']!='retire':need(x['page'] in pages,'Missing replacement page')

def storyboard(f,items,b,anchor,sources,claims,prior):
    """anchor: the research review (v5.3) or [inputs_sha256] when review follows the storyboard (v5.4)."""
    if isinstance(anchor,dict): anchor=[anchor['research']['inputs_sha256'],anchor['research']]
    pages=b['pages']
    need(pages and set(b['exhibits'])==set(f),'Evaluate every finding visually')
    included=set()
    for i,p in enumerate(pages,1):
        words(p,'title transition')
        refs=ids(p['findings'],f,'findings',True)
        included.update(refs)
        support=ids(p['sources'],sources,'page sources')
        need(all(sources[k]['read_status']=='reviewed' for k in support),'Unread page source')
        ids(p['claims'],claims,'page claims',True)
        need(set(p['uses'])==support,'Explain every citation')
        for sid in support:words(p['uses'][sid],'locator contribution')
        need(len({p['uses'][sid]['contribution'].strip().casefold() for sid in support})==len(support),'Generic bulk citation')
        for k in support:
            if k in items:
                need(any(k in f[j]['intelligence'] for j in refs),'Unrelated citation '+k)
        if not refs: words(p,'navigation')
        else:
            need(set(p['claims'])<={k for j in refs for k in f[j]['claims']},'Unmapped numerical claim')
        for source in support-set(items):
            if refs:
                need(any(source in f[j]['originals'] for j in refs) or
                     any(source in claims[k]['sources'].split('|') for k in p['claims']),'Unmapped source '+source)
        for kind in ('charts','tables'): ids(p[kind],p[kind],kind,True)
    for key,x in f.items():
        e=b['exhibits'][key]
        words(e,'choice reason')
        if x['claims']: words(e,'chart_alternative')
        if key not in included:
            need(not x['material'] and e['choice']=='omit','Lost finding '+key)
            continue
        need(e['choice'] in ('chart','table','diagram','text'),'Bad exhibit '+key)
        loc=[p for p in pages if key in p['findings']]
        if e['choice'] in ('chart','table'):
            need(any(e['id'] in p[e['choice']+'s'] for p in loc),'Missing planned exhibit '+key)
        for k in ('claims','originals','intelligence'):
            mapped=set().union(*(set(p['claims' if k=='claims' else 'sources']) for p in loc))
            for v in set(x[k])-mapped: words(e['unused'],v)
        for sid in x['intelligence']:
            if any(sid in p['sources'] for p in loc) and x['originals']:
                need(any(sid in p['sources'] and set(x['originals'])&set(p['sources']) for p in loc),'Unpaired interpretation')
        if x['originals']:need(any(set(x['originals'])&set(p['sources']) for p in loc),'Unsupported conclusion')
    questions={x['question'] for x in f.values()}|{q for p in pages for q in p['raises']}
    need(set(b['closure'])==questions,'Open question missing from closure')
    for q,row in b['closure'].items():
        words(row,'answer')
        page=row['page']
        need(1<=page<=len(pages) and all(i<=page for i,p in enumerate(pages,1) if q in p['raises']),'Question closed too early')
        if q in {x['question'] for x in f.values()}:
            need(any(f[k]['question']==q for k in pages[page-1]['findings']),'No linked answer')
    regression(prior,b.get('regression',{}),range(1,len(pages)+1))
    return sha([*anchor,prior,b])

def match(pages,slides):
    need(len(pages)==len(slides),'Slide count changed')
    for i,(p,s) in enumerate(zip(pages,slides),1):
        need(p['title']==s['topic'],'Title changed '+str(i))
        for k in ('charts','tables','sources','claims'):
            need(sorted(p[k])==sorted(s.get(k,[])),'Storyboard drift '+k+' '+str(i))

def prior_inventory(root,c):
    path=c.get('prior_archive_path')
    if c.get('comparison_map'):
        m=(root/c['comparison_map']).resolve()
        need(m.is_relative_to((root/'processed').resolve()) and m.name!='slide_map.json','Unsafe revision baseline')
        base=m.parent
    elif not path:
        words(c,'baseline_reason')
        return {}
    else:
        base=(root/path/'processed').resolve()
        need(base.is_relative_to((root/'archive').resolve()),'Unsafe baseline')
    file=m if c.get('comparison_map') else base/'slide_map.json'
    if c.get('comparison_map'):need(file.is_file(),'Missing comparison map')
    if file.exists(): data=json.loads(file.read_text())
    elif (base/'review.json').exists(): data=json.loads((base/'review.json').read_text()).get('presentation',{})
    else: data={}
    rows=data if isinstance(data,list) else data.get('slides',[])
    if not rows: words(c,'baseline_reason')
    out={}
    for i,p in enumerate(rows,1):
        for k in ['topic']+p.get('charts',[])+p.get('tables',[]):out[str(i)+'/'+k]=p.get('topic','')
    return out

def roles(c):
    a=c['authors']
    words(a,'lead synthesis storyboard producer')
    need(len({a[k] for k in ('lead','synthesis','producer')})==3,'Separate synthesis and production')
    if lean(c): need(a['storyboard']==a['synthesis'],'v5.4.0 synthesis owns the storyboard')
    from study_records import active
    if active(c):
        words(a, 'business finance management')
        people=[a[k] for k in ('lead','synthesis','producer','business','finance','management')]
        need(len(set(people))==6 and a['storyboard']==a['synthesis'], 'Separate company authors and researchers')
    return set(a.values())

def approve(c,review,stamp,delivery=False):
    people=roles(c)
    merged=lean(c)
    stages=[('research','originals calculations reconciliation'),
            ('completeness','sources omissions economics visuals closure regression newcomer')]
    if delivery: stages.append(('presentation','visuals numbers citations navigation parity'))
    for role,checks in stages:
        x=review[role]
        challenge(x,people,checks.split())
        if not (merged and role=='research'): people.add(x['reviewer'])
        if role!='research' or merged:need(x['story_sha256']==stamp,'Stale storyboard review')
    if merged: need(review['research']['reviewer']==review['completeness']['reviewer'],'v5.4.0 uses one pre-production reviewer')
    need(review['completeness']['challenges'],'Document adversarial tests')
    if delivery:
        match_review=review['presentation']
        need(match_review['approval_sha256']==sha(review['completeness']),'Stale approval')
        telemetry(c)

def telemetry(c):
    required=plan(c)
    for phase in required:
        x=c.get('stages',{}).get(phase)
        need(isinstance(x,dict),'cycle.json stages.'+phase+' missing')
        for k in ('seconds','tokens','retrievals','reused','rejected','rework'):
            need(k in x,f'cycle.json stages.{phase}.{k} missing')
            v=x[k]
            need((v is None and x.get('missing_reason')) or (type(v) in (int,float) and v>=0),f'Invalid stage telemetry {phase}.{k}')
    if c['run_type'] in ('revision','offline'):
        for phase,entry in c['stages'].items():
            need(entry['retrievals']==0,'Revision started collection in '+phase)
    return c['stages']

def benchmark(prior,current):
    if not prior or current is None: return 'unmeasured'
    return 'review losses' if set(prior)-set(current) else 'compare like scopes only'
