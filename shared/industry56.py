"""Additional industry gates. Reviewers judge meaning; these checks enforce coverage."""
import csv
import hashlib
import json
from pathlib import Path

from quality import ids, need, words

VERSION = '5.6.0'


def allow_provider(study):
    base = Path(study) / 'processed'
    cycle = base / 'cycle.json'
    if (base / 'frozen.json').exists() or (
            cycle.exists() and json.loads(cycle.read_text()).get('run_type') == 'offline'):
        raise SystemExit('Frozen evidence: no live provider calls, including preflight')


def frozen(root, cycle):
    root = Path(root).resolve()
    marker = root / 'processed/frozen.json'
    if not marker.exists():
        return
    need(cycle.get('workflow_version') == VERSION and cycle.get('run_type') == 'offline'
         and cycle.get('restart') == 'extraction' and cycle.get('fetches') == []
         and cycle.get('provider_calls') == 0, 'Frozen rebuild requires offline extraction')
    data = json.loads(marker.read_text())
    for key in ('collection_review', 'provider_check'):
        need(cycle[key] == data[key], 'Preserve original collection provenance: '+key)
    files = data['sha256']
    need({'processed/source_register.csv', 'processed/research_spec.json',
          'processed/frozen_financials.csv'} <= files.keys(), 'Missing frozen inputs')
    need({p.relative_to(root).as_posix() for p in (root/'raw').rglob('*') if p.is_file()}
         == {k for k in files if k.startswith('raw/')}, 'Frozen evidence inventory changed')
    for name, expected in files.items():
        path = (root/name).resolve()
        need(path.is_relative_to(root) and path.is_file()
             and hashlib.sha256(path.read_bytes()).hexdigest() == expected,
             'Frozen input changed: '+name)
    # Newly derived comparisons may extend the working table, never replace baseline rows.
    def rows(name):
        with (root/'processed'/name).open(encoding='utf-8-sig') as stream:
            return {row['id']: row for row in csv.DictReader(stream)}
    current = rows('financials.csv')
    for key, row in rows('frozen_financials.csv').items():
        need(current.get(key) == row, 'Frozen claim changed: '+key)


def evidence(spec, sources, analysis, offline=False):
    brokers = {k for k, s in sources.items() if s['source_type'] == 'broker'
               and s['path'] != 'NA'}
    ledger = analysis['broker_reviews']
    need(set(ledger) == brokers, 'Review every registered brokerage report')
    if not offline:
        discovery = analysis['broker_discovery']
        words(discovery, 'search')
        found = set()
        for entry in discovery['reports']:
            words(entry, 'locator')
            if entry['status'] == 'received':
                need(entry['source'] in brokers, 'Register each retrieved brokerage report')
                found.add(entry['source'])
            else:
                need(entry['status'] in ('duplicate', 'inaccessible', 'outside_scope'),
                     'No selective brokerage sampling')
                words(entry, 'reason')
        need(found == brokers, 'Reconcile brokerage discovery with the register')
    for key, entry in ledger.items():
        need(sources[key]['read_status'] == 'reviewed', 'Unread brokerage report: '+key)
        words(entry, 'owner sections exhibits insights disposition limitations')
    questions = analysis['question_checks']
    need(set(questions) == set(spec['questions']), 'Reconcile every approved question')
    for key, entry in questions.items():
        words(entry, 'search answer limitations')
        status = entry['status']
        need(status in ('direct', 'partial', 'proxy', 'historical', 'attributed', 'unavailable'),
             'Invalid evidence status: '+key)
        ids(entry['sources'], sources, key, status == 'unavailable')
        if status != 'direct':
            words(entry, 'alternatives')
        for sid in entry['sources']:
            need(sources[sid]['read_status'] == 'reviewed', 'Unread question source: '+sid)


def plan(board, review=None, delivery=False):
    pages = board['pages']
    main = next((i for i, p in enumerate(pages)
                 if p['title'].upper().startswith('APPENDIX')), len(pages))
    teaching = board['teaching']
    words(teaching, 'opening conclusion glossary qualifications')
    for p in pages[:main]:
        if p['findings']:
            words(p, 'visual_test')
    links = teaching['synthesis']
    need(isinstance(links, list) and links, 'Missing integrated exhibit')
    for link in links:
        n = link['page']
        need(type(n) is int and 1 <= n <= main, 'Integrated exhibit must be in main narrative')
        words(link, 'relationship encoding')
        ids(link['findings'], pages[n-1]['findings'], 'Integrated exhibit findings')
        need(len(link['findings']) >= 2, 'Connect distinct findings')
    if review is not None:
        words(review['completeness']['inspection'], 'missed_evidence integration accessibility')
    if delivery:
        words(review['presentation']['inspection'], 'visual_effectiveness redundancy editorial')
