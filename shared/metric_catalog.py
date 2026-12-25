"""Index public functions without importing or running the indexed code."""
import argparse, ast, re
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if HERE.name=='scripts' else HERE
INDEX=ROOT/'metric_list.md'

def catalog():
    files=[HERE/(f+'.py') for f in ('financial_metrics','peer_comparisons','data_validation')]
    folder=HERE/'industry_metrics' if ROOT!=HERE else HERE
    if folder.is_symlink():
        raise ValueError('linked metrics directory')
    files.extend(sorted(folder.glob('*_metric_set.py')))
    result={}
    for p in files:
        if p.is_symlink() or (p not in files[:3] and not re.fullmatch('[a-z][a-z0-9]*(_[a-z0-9]+)*_metric_set.py',p.name)):
            raise ValueError(p)
        funcs=[f for f in ast.parse(p.read_text()).body if isinstance(f,ast.FunctionDef) and not f.name.startswith('_')]
        if not funcs:
            raise ValueError('no functions in '+str(p))
        for f in funcs:
            doc=ast.get_docstring(f)
            if not doc or f.name in result:
                raise ValueError('missing definition or duplicate '+f.name)
            result[f.name]=(p,doc.splitlines()[0])
    return result

def render():
    rows=['# Metric list','','Generated from public Python docstrings. Search by name, abbreviation or definition. Open only the matching function.','','Function | One-line definition | Source file','--- | --- | ---']
    for name,(p,desc) in sorted(catalog().items()):
        rows.append('{} | {} | [{}]({})'.format(name,desc.replace('|','&#124;'),p.name,p.relative_to(ROOT).as_posix()))
    return '\n'.join(rows)+'\n'

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--write',action='store_true')
    args=cli.parse_args()
    expected=render()
    if INDEX.is_symlink():
        raise SystemExit('linked catalogue')
    if args.write:
        INDEX.write_text(expected)
    if not INDEX.exists() or INDEX.read_text()!=expected:
        raise SystemExit('stale metric_list.md, regenerate with --write')
    print(len(catalog()),'indexed functions')
