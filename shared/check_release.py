"""Validate the Git index, then run the offline checks in a clean temporary tree."""
from pathlib import Path
import re, subprocess, sys, tempfile
root=Path(__file__).resolve().parents[1]
def git(*args):
    return subprocess.check_output(['git',*args],cwd=root)
entries={}
for line in git('ls-files','--stage','-z').decode().split('\0'):
    if not line: continue
    meta,path=line.split('\t',1)
    mode,oid,stage=meta.split()
    if stage!='0' or mode not in ('100644','100755'):sys.exit('Unsafe entry '+path)
    entries[path]=git('cat-file','blob',oid).decode('utf8')
allowed={s[2:] for s in entries['.gitignore'].splitlines() if s.startswith('!/') and not s.endswith('/')}
if set(entries)!=allowed:sys.exit('Review release file list '+str(set(entries)^allowed))
private=r'(?i)(?:/U[s]ers/[^/\s]+/|/h[o]me/[^/\s]+/|-----BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[a-z0-9]{25,}|github_pat_[a-z0-9_]{30,}|Bearer\s+[a-z0-9._-]{20,}|(?:api_key|password|token)\s*[:=]\s*["\x27][^"\x27]{8,}|[\w.+-]+@[\w.-]+\.[a-z]{2,})'
for path,data in entries.items():
    if re.search(private,data) or '\0' in data:sys.exit('Review sensitive content in '+path)
    if not (path.endswith(('.py','.md')) or path in ('.gitignore','.github/workflows/check.yml','.githooks/pre-commit','requirements.txt','VERSION','LICENSE')):
        sys.exit('Unexpected file '+path)
with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp).resolve()
    for name,data in entries.items():
        f=base/name
        f.parent.mkdir(exist_ok=True,parents=True)
        f.write_text(data)
        if name.endswith('.py'):compile(data,name,'exec')
    for f in base.rglob('*.md'):
        for url in re.findall(r'\]\(([^)]+)\)',f.read_text()):
            if '://' in url or url.startswith('#'):continue
            dest=(f.parent/url.split('#')[0]).resolve()
            if not dest.is_relative_to(base) or not dest.exists():sys.exit('Broken link '+url)
    for script in ('metric_catalog','test_metrics','test_quality'):
        subprocess.run([sys.executable,'-B','shared/'+script+'.py'],cwd=base,check=True)
print('Checked',len(entries),'staged files')
