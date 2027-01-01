"""Compare native PowerPoint chart caches and table grids with approved data."""
import posixpath, zipfile, re
from xml.etree import ElementTree as ET
from decimal import Decimal, ROUND_HALF_UP

RID='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'

def verify_export(deck, slides, datasets, claims, *, check_titles=False):
    def need(ok,reason):
        if not ok:
            raise ValueError(reason)
    def display(key):
        item=claims[key]
        return format(Decimal(str(item['value'])).quantize(Decimal(1).scaleb(-int(item['decimals'])),ROUND_HALF_UP),'f')
    def cell_matches(actual,template):
        # Only allow correctly grouped versions of approved numeric tokens.
        pattern=[]
        offset=0
        for token in re.finditer(r'\{([\w.-]+)\}',template):
            pattern.append(re.escape(template[offset:token.start()]))
            raw=display(token[1])
            whole,dot,frac=raw.lstrip('-').partition('.')
            sign='-' if raw.startswith('-') else ''
            prefix=whole[:-3]
            indian=','.join(([prefix[:1]] if len(prefix)%2 else [])+
                            [prefix[i:i+2] for i in range(len(prefix)%2,len(prefix),2)]+[whole[-3:]])
            forms={raw,format(Decimal(raw),',f'),sign+indian+dot+frac}
            pattern.append('(?:'+'|'.join(re.escape(x) for x in forms)+')')
            offset=token.end()
        pattern.append(re.escape(template[offset:]))
        return re.fullmatch(''.join(pattern),actual) is not None
    with zipfile.ZipFile(deck) as z:
        def xml(path):
            return ET.fromstring(z.read(path))
        def links(path):
            base,name=posixpath.split(path)
            return {x.get('Id'):posixpath.normpath(posixpath.join(base,x.get('Target'))).lstrip('/')
                    for x in xml(posixpath.join(base,'_rels',name+'.rels')) if x.get('TargetMode')!='External'}
        main='ppt/presentation.xml'
        rel=links(main)
        pages=[rel[x.attrib[RID]] for x in xml(main).findall('./{*}sldIdLst/{*}sldId')]
        need(pages and len(pages)==len(slides),'slide coverage')
        for n,(path,spec) in enumerate(zip(pages,slides),1):
            slide=xml(path)
            if check_titles:
                def normal(text):
                    return ''.join(text.split()).casefold()
                titles = []
                for shape in slide.findall('.//{*}sp'):
                    props=shape.find('./{*}nvSpPr/{*}cNvPr')
                    placeholder=shape.find('./{*}nvSpPr/{*}nvPr/{*}ph')
                    if ((props is not None and props.get('name','').lower().startswith(('heading','title')))
                            or (placeholder is not None and placeholder.get('type') in ('title','ctrTitle'))):
                        titles.append(normal(''.join(t.text or '' for t in shape.findall('.//{*}t'))))
                need(normal(spec['topic']) in titles, f'S{n} exported title differs from approved title')
            for tag,kind in [('tbl','tables'),('chart','charts')]:
                objects=slide.findall('.//{*}'+tag)
                ids=spec.get(kind,[])
                msg=f'S{n} {kind}'
                need(len(objects)==len(ids),msg+' count')
                for obj,key in zip(objects,ids):
                    expected=datasets[key]
                    if tag=='tbl':
                        grid=[[''.join(t.text or '' for t in cell.findall('.//{*}t')).strip() for cell in row.findall('{*}tc')] for row in obj.findall('{*}tr')]
                        need(len(grid)==len(expected) and all(
                            len(row)==len(want) and all(cell_matches(v,t) for v,t in zip(row,want))
                            for row,want in zip(grid,expected)),msg+' '+key)
                        continue
                    chart=xml(links(path)[obj.attrib[RID]])
                    series=chart.findall('.//{*}ser')
                    need(series and len(series)==len(expected),msg+' series')
                    for ser,data in zip(series,expected):
                        axes={a.tag.split('}')[-1] for a in ser} & {'val','xVal','yVal','bubbleSize','cat'}
                        need(axes==set(data) and axes,msg+' dimensions')
                        for axis,items in data.items():
                            nodes=ser.findall('./{*}'+axis+'//{*}pt')
                            points={int(t.get('idx')):(t.findtext('{*}v') or '').strip() for t in nodes}
                            count=ser.find('./{*}'+axis+'//{*}ptCount')
                            need(items and len(nodes)==len(points) and set(points)<=set(range(len(items))),msg+' points')
                            if count is not None:
                                need(int(count.get('val'))==len(items),msg+' length')
                            for i,item in enumerate(items):
                                value=points.get(i,'')
                                if item is None:
                                    need(value in ('','#N/A'),msg+' unexpected value')
                                elif axis=='cat':
                                    need(item==value,msg+' category')
                                else:
                                    need(value not in ('','#N/A'),msg+' '+item)
                                    actual=Decimal(value)
                                    target=Decimal(display(item))
                                    need(actual.is_finite() and actual.quantize(target,ROUND_HALF_UP)==target,msg+' '+item)
