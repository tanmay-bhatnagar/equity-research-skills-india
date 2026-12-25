"""Read the saved slide order and relationships. Does not replace rendered and numeric review."""
import argparse, collections, math, posixpath, re, zipfile
from xml.etree import ElementTree as ET

R='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
def audit(path, appendix=None):
    errors=[]; review=[]; figures=[]; charts=0
    with zipfile.ZipFile(path) as z:
        def xml(k):return ET.fromstring(z.read(k))
        def links(k):
            base,name=posixpath.split(k)
            rel=posixpath.join(base,'_rels',name+'.rels')
            if rel not in z.namelist():return {}
            return {x.get('Id'):posixpath.normpath(posixpath.join(base,x.get('Target'))).lstrip('/')
                    for x in xml(rel) if x.get('TargetMode')!='External'}
        main='ppt/presentation.xml'
        rel=links(main)
        pages=[rel[x.attrib[R]] for x in xml(main).findall('./{*}sldIdLst/{*}sldId')]
        if not pages:errors.append('no slides')
        jumps=collections.defaultdict(set)
        labels=[]; sections=[]
        for n,k in enumerate(pages,1):
            slide=xml(k); rel=links(k)
            def err(msg):errors.append(f'S{n} {msg}')
            def warn(msg):review.append(f'S{n} {msg}')
            lines=[''.join(y.text or '' for y in x.findall('.//{*}t')).strip() for x in slide.findall('.//{*}p')]
            if not any(re.match(r'Sources?:\s*.{10}',x,re.I) for x in lines):err('missing precise source')
            heading=[]; nums=[]
            for shape in slide.findall('.//{*}sp'):
                meta=shape.find('.//{*}cNvPr')
                name=meta.get('name','') if meta is not None else ''
                ph=shape.find('.//{*}ph')
                body=' '.join(''.join(t.text or '' for t in par.findall('.//{*}t')).strip() for par in shape.findall('.//{*}p')).strip()
                if name.lower().startswith(('heading','title','appendix')) or (ph is not None and ph.get('type') in ('title','ctrTitle')):
                    heading.append(body)
                if re.match(r'^(caption|figure)\b',name,re.I):
                    match=re.match(r'^Figure (\d+)\.\s+\S',body,re.I)
                    if match:nums.append(int(match[1]))
                    else:err('malformed caption '+name)
            labels.append(any(re.match(r'^APPENDIX\b',x,re.I) for x in heading))
            sections.append(any(re.match(r'^APPENDIX\s*[:|/·—–-]\s*\w',x,re.I) for x in heading))
            for dest in rel.values():
                if dest.startswith('ppt/notesSlides/') and dest.endswith('.xml'):
                    for para in xml(dest).findall('.//{*}p'):
                        txt=''.join(t.text or '' for t in para.findall('.//{*}t')).strip()
                        if re.search(r'(?:^|\s)(?:file:|/[A-Za-z]+/|[A-Za-z]:[\\/]|(?:\S+/)?(?:raw|processed)/|https?://\S+$)',txt,re.I) or txt.count('://')>1:
                            warn('inspect speaker notes for raw paths or URL dumps')
            for node in slide.findall('.//{*}hlinkClick'):
                dest=rel.get(node.get(R))
                if dest in pages:jumps[n].add(pages.index(dest)+1)
                elif 'hlinksldjump' in node.get('action','') or (dest and dest.endswith('.xml')):err('broken navigation')
            refs=slide.findall('.//{*}chart')
            figures.extend(nums)
            if len(nums)<len(refs):err('missing figure captions')
            if slide.findall('.//{*}pic'):warn('inspect images, attribution, resolution and figure captions')
            for ref in refs:
                charts+=1
                c=xml(rel[ref.attrib[R]])
                if c.find('.//{*}legend') is None:err('missing legend')
                axes={a.find('{*}axId').get('val'):a for a in c.findall('.//{*}valAx')}
                if len(axes)>1:warn('check secondary scale and axis assignments')
                for plot in c.find('.//{*}plotArea'):
                    series=plot.findall('{*}ser')
                    if not series:continue
                    group=plot.find('{*}grouping')
                    stacked=group is not None and group.get('val') in ('stacked','percentStacked')
                    isbar=plot.tag.split('}')[-1] in ('barChart','bar3DChart')
                    if plot.find('.//{*}dLbls') is None:warn('review value labels and readability')
                    axisids=[x.get('val') for x in plot.findall('{*}axId') if x.get('val') in axes]
                    if not axisids and axes:err('no matching value axis')
                    for ix,aid in enumerate(axisids):
                        axis=axes[aid]
                        title=axis.find('{*}title')
                        if title is None or not any((t.text or '').strip() for t in title.iter() if t.tag.split('}')[-1] in ('t','v')):warn('check adjacent unit and axis title '+aid)
                        vals=[];sums=collections.defaultdict(float)
                        for ser in series:
                            key=('xVal' if ix==0 else 'yVal') if len(axisids)>1 else 'val'
                            for pt in ser.findall('./{*}'+key+'//{*}pt'):
                                raw=(pt.findtext('{*}v') or '').strip()
                                if raw in ('','#N/A'):
                                    warn('sparse chart point, verify gap and workbook')
                                    continue
                                try:v=float(raw)
                                except ValueError:
                                    err('invalid chart point')
                                    continue
                                if not math.isfinite(v):err('nonfinite chart data')
                                vals.append(v)
                                sums[pt.get('idx'),v<0]+=v
                        if not vals:warn('verify chart data manually');continue
                        if stacked:
                            vals=list(sums.values())
                            if group.get('val')=='percentStacked':
                                vals=[1 if v>0 else -1 if v<0 else 0 for v in vals]
                        if isbar:vals.append(0)
                        for side,limit in [('min',min(vals)),('max',max(vals))]:
                            b=axis.find('./{*}scaling/{*}'+side)
                            if b is None:warn('auto '+side+' axis '+aid+' inspect render')
                            elif (float(b.get('val'))-limit)*(1 if side=='min' else -1)>1e-8:err('clipped '+side+' axis '+aid)
        if figures!=list(range(1,len(figures)+1)):errors.append('nonsequential figures '+str(figures))
        if appendix is None:review.append('appendix expectation unspecified; confirm whether references require a divider')
        elif appendix==0:
            if any(labels):errors.append('unexpected appendix')
        elif not 1<appendix<len(pages):errors.append('invalid appendix divider position')
        else:
            if any(labels[:appendix-1]):errors.append('premature appendix heading')
            if not all(sections[appendix:]):errors.append('missing appendix subsection heading')
            if not all(labels[appendix-1:]):errors.append('missing APPENDIX label')
            if appendix+1 not in jumps[appendix]:errors.append('missing first appendix link')
            if appendix not in jumps[appendix-1]:errors.append('no synthesis link to appendix')
            if not any(appendix in jumps[i] for i in range(1,appendix-1)):errors.append('no overview link to appendix')
            for n in range(appendix+1,len(pages)+1):
                if not any(t<=appendix for t in jumps[n]):errors.append(f'S{n} no return link')
        print(len(pages),'slides,',charts,'charts,',len(errors),'errors')
        for finding in dict.fromkeys(review):print('REVIEW',finding)
        print('Manual evidence, calculations, visuals and navigation review still required.')
    return errors
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('deck')
    g=p.add_mutually_exclusive_group()
    g.add_argument('--appendix',type=int)
    g.add_argument('--no-appendix',dest='appendix',action='store_const',const=0)
    args=p.parse_args()
    issues=audit(args.deck,args.appendix)
    if issues:raise SystemExit('\n'.join(issues))
