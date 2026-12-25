"""Reusable native exhibits for both offline deck authors. All coordinates are inches."""
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from io import BytesIO
import re, zipfile
from pptx.util import Inches, Pt
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_LEGEND_POSITION
from pptx.dml.color import RGBColor

def bounds(rect):
    return tuple(Inches(v) for v in rect)

class Exhibits:
    def __init__(self, claims, sources):
        self.claims=claims
        self.sources=sources
        self.datasets={}
        self.slides=[]
        self.workbooks={}
        self.figures=0
        self.links=[]

    def begin(self, slide, topic, refs):
        if not refs or any(self.sources[k]['read_status']!='reviewed' for k in refs):
            raise ValueError('Supply reviewed slide sources')
        self.slide=slide
        self.page=dict(topic=topic,sources=list(dict.fromkeys(refs)),claims=[],charts=[],tables=[])
        self.slides.append(self.page)

    def value(self,key,grouped=False):
        row=self.claims[key]
        if key not in self.page['claims']:
            self.page['claims'].append(key)
        for sid in row['sources'].split('|'):
            sid=sid.strip()
            if self.sources[sid]['read_status']!='reviewed':
                raise ValueError('Unreviewed source '+sid)
            if sid not in self.page['sources']:
                self.page['sources'].append(sid)
        n=int(row['decimals'])
        value=Decimal(row['value']).quantize(Decimal(1).scaleb(-n),ROUND_HALF_UP)
        return format(value,',f' if grouped else 'f')

    def text(self,template):
        return re.sub(r'\{([\w.-]+)\}',lambda m:self.value(m[1],True),template)

    def label(self,rect,template,points=14,color='183549',bold=False,name=None,target=None):
        shape=self.slide.shapes.add_textbox(*bounds(rect))
        if name:
            shape.name=name
        tf=shape.text_frame
        tf.word_wrap=True
        tf.margin_left=tf.margin_right=tf.margin_top=tf.margin_bottom=0
        tf.text=self.text(template)
        for para in tf.paragraphs:
            para.font.size=Pt(points)
            para.font.color.rgb=RGBColor.from_string(color)
            para.font.bold=bold
        if target is not None:
            self.links.append((shape,target))
        return shape

    def caption(self,rect,words):
        self.figures+=1
        return self.label(rect,f'Figure {self.figures}. '+words,12,name=f'Caption {self.figures}')

    def source(self,rect,locator):
        return self.label(rect,'Sources: '+locator,10,name='Sources')

    def dataset(self,kind,key,values):
        if key in self.datasets:
            raise ValueError('Duplicate exhibit '+key)
        self.datasets[key]=values
        self.page[kind].append(key)

    def table(self,rect,key,grid,points=13):
        if not grid or not grid[0] or any(len(row)!=len(grid[0]) for row in grid):
            raise ValueError('Expected rectangular grid')
        self.dataset('tables',key,grid)
        table=self.slide.shapes.add_table(len(grid),len(grid[0]),*bounds(rect)).table
        for i,row in enumerate(grid):
            for j,template in enumerate(row):
                cell=table.cell(i,j)
                cell.text=self.text(template)
                for para in cell.text_frame.paragraphs:
                    para.font.size=Pt(points)
                    para.font.bold=(i==0)
        return table

    def chart(self,rect,key,kind,categories,series,unit,limits):
        # Series are (legend, ordered claim IDs). Use None for true gaps.
        low,high,step=limits
        if not low<high or step<=0 or not categories or not series or not unit:
            raise ValueError('Missing chart definition or scale')
        data=CategoryChartData()
        data.categories=categories
        rows=[]
        for legend,ids in series:
            if not legend or len(ids)!=len(categories):
                raise ValueError('Legend or category mismatch')
            values=[float(self.value(k)) if k is not None else None for k in ids]
            if any(v is not None and not low<=v<=high for v in values):
                raise ValueError('Axis clips data')
            data.add_series(legend,values)
            rows.append(dict(cat=list(categories),val=list(ids)))
        self.dataset('charts',key,rows)
        chart=self.slide.shapes.add_chart(kind,*bounds(rect),data).chart
        chart.has_legend=True
        chart.legend.position=XL_LEGEND_POSITION.BOTTOM
        axis=chart.value_axis
        axis.minimum_scale=low
        axis.maximum_scale=high
        axis.major_unit=step
        axis.has_title=True
        axis.axis_title.text_frame.text=unit
        book=chart.part.chart_workbook.xlsx_part
        self.workbooks[str(book.partname).lstrip('/')]=rows
        return chart

    def save(self,prs,path):
        import openpyxl
        from export_check import verify_export
        if len(self.slides)!=len(prs.slides):
            raise ValueError('Call begin once for every slide')
        for shape,target in self.links:
            if not 1<=target<=len(prs.slides):
                raise ValueError('Navigation destination out of range')
            shape.click_action.target_slide=prs.slides[target-1]
        buf=BytesIO()
        prs.save(buf)
        final=BytesIO()
        with zipfile.ZipFile(buf) as src, zipfile.ZipFile(final,'w',zipfile.ZIP_DEFLATED) as dst:
            if not self.workbooks.keys()<=set(src.namelist()):
                raise ValueError('Missing chart workbook')
            for name in src.namelist():
                content=src.read(name)
                if name in self.workbooks:
                    wb=openpyxl.load_workbook(BytesIO(content))
                    ws=wb.create_sheet('Evidence')
                    cols='id period status as_of scenario unit value sources locator formula inputs'.split()
                    ws.append(cols)
                    for series in self.workbooks[name]:
                        for key in series['val']:
                            if key is None:
                                continue
                            row=self.claims[key]
                            ws.append([float(row[k]) if k=='value' else str(row[k]) for k in cols])
                            for cell in ws[ws.max_row]:
                                if cell.data_type=='f':
                                    cell.data_type='s'
                    out=BytesIO()
                    wb.save(out)
                    content=out.getvalue()
                dst.writestr(name,content)
        verify_export(final,self.slides,self.datasets,self.claims)
        with Path(path).open('xb') as f:
            f.write(final.getvalue())
