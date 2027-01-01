"""Industry-only synthesis, continuity and independent challenge gates."""
import json
from study_records import inventory, slots, DOCS, protect_merge, utilisation
from quality import need, words

VERSION='5.5.0'
TOPICS=('structure','competition','profit_migration','constraints','outlook','capacity')
def plan(base,b,findings,claims,cycle,review=None):
    pages=b['pages']
    main=next((i for i,p in enumerate(pages) if p['title'].upper().startswith('APPENDIX')),len(pages))
    def page(n):
        need(type(n)==int and 1<=n<=main,'Industry synthesis belongs in the main narrative')
        return pages[n-1]
    for key in TOPICS:
        item=b['industry'][key]
        words(item,'comparison implication countercase monitor')
        need(page(item['page'])['findings'],'Link industry comparison to evidence')
    capacity=b['industry']['capacity']
    words(capacity,'visual constraint status limitations')
    need(capacity['visual'] in ('timeline','diagram','chart','not applicable'),'Choose a capacity visual')
    if capacity['visual']=='not applicable':words(capacity,'alternative')
    drivers=set()
    for n,p in enumerate(pages[:main],1):
        if not p['findings']:continue
        words(p,'relationship visual_choice alternative_reason')
        if p['claims']:
            keys=set(p['drivers'])
            need(keys and keys<=set(p['claims']),f'Identify critical claims on page {n}')
            drivers.update(keys)
    need(b['metrics'],'Define comparable metrics')
    for x in b['metrics'].values():
        words(x,'definition basis universe window denominator aggregation exceptions')
    if cycle.get('comparison_map') or cycle.get('prior_archive_path'):
        prior=b['continuity']
        need(prior['insights'] and prior['metrics'],'Compare economic insights and metric definitions')
        if cycle.get('comparison_map'):
            old=cycle['comparison_map'].replace('slide_map','storyboard')
            need(old!=cycle['comparison_map'] and '..' not in old and old.startswith('processed/'),'Use paired baseline filenames')
            path=(base.parent/old).resolve()
            need(path.is_relative_to(base.resolve()),'Invalid baseline path')
            baseline=json.loads(path.read_text())
            need(set(baseline.get('metrics',{}))<=set(prior['metrics']),'Prior metric missing')
            need({f for p in baseline['pages'] for f in p['findings']}<=set(prior['insights']),'Prior insight missing')
        for x in prior['metrics'].values():
            words(x,'before after reason comparable_series')
        for x in prior['insights'].values():
            words(x,'conclusion reason')
            need(x['action'] in ('retain','replace','retire'),'Prior insight disposition')
            if x['action']!='retire':need(x['page'] in range(1,len(pages)+1),'Missing successor page')
    if review is None:return
    for key in drivers:
        x=review['research']['drivers'][key]
        words(x,'method evidence result')
        need(x['status'] in ('confirmed','qualified','unresolved'),'Material number verification')
        if x['status']!='confirmed':words(x,'limitation')
    for key,f in findings.items():
        if not f['material']:continue
        x=review['research']['causality'][key]
        words(x,'evidence competing_explanation wording')
        need(x['status'] in ('established','supported','plausible','unresolved','descriptive'),'Causal strength')
    words(review['completeness']['inspection'],'capacity competition continuity visual_alternatives')
