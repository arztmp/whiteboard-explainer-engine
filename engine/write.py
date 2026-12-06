"""Scene-plan driven writing; preserves the approved pen scheduler and glyph renderer."""
import math
import re
from pathlib import Path
from unicodedata import normalize
from .font_pen import FontPen, pen_writing, _coordinates
from .marker_styles import MarkerStyle
from .stroke_plan import polyline, schedule, pen_window


def transform_item(item, pivot, target, angle):
    char, svg, box, strokes = item
    c,s=math.cos(angle),math.sin(angle)
    def point(x,y):
        x,y=x-pivot[0],y-pivot[1]
        return target[0]+c*x-s*y,target[1]+s*x+c*y
    paths=[polyline([point(x,y) for x,y in _coordinates(p)],p.width,color=p.color) for p in strokes]
    if box and svg:
        x,y,w,h=box
        corners=[point(x+u,y+v) for u,v in ((0,0),(w,0),(0,h),(w,h))]
        l,t=min(p[0] for p in corners),min(p[1] for p in corners)
        W,H=max(p[0] for p in corners)-l,max(p[1] for p in corners)-t
        X,Y=point(x,y)
        vw,vh=map(float,re.search(r'viewBox="0 0 ([^ ]+) ([^"]+)"',svg).groups())
        inner=svg[svg.index('>')+1:svg.rindex('</svg>')]
        svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><g transform="matrix({c} {s} {-s} {c} {X-l} {Y-t})"><g transform="scale({w/vw} {h/vh})">{inner}</g></g></svg>'
        box=(l,t,W,H)
    return char,svg,box,paths

class Layout:
    def __init__(self, row, fonts):
        self.row,self.fonts=row,fonts
    def line(self, expr, x, y, size):
        r=self.row
        if not isinstance(expr,str): raise ValueError('WRITE content must be text; use FORMULA for expressions')
        expr=normalize('NFC',expr)
        weight=r.get('weight',{'title':700,'subtitle':600}.get(r.get('role'),500))
        colors=[r.get('color','#2c3e50')]*len(expr)
        for index,match in enumerate(re.finditer(r'\S+',expr)):
            color=r.get('wordColors',{}).get(str(index))
            if color: colors[match.start():match.end()]=[color]*len(match.group())
        for index,color in r.get('charColors',{}).items(): colors[int(index)]=color
        # Use the complete approved HAND_07 line layout, not isolated glyph layout.
        face=self.fonts(weight,r.get('color','#2c3e50'),r.get("letterSpacingFactor",.85))
        glyphs,advance=face._layout(expr,size)
        items=[]
        for item,color in zip(glyphs,(c for ch,c in zip(expr,colors) if ch!=' '),strict=True):
            ch,svg,box,paths=item
            if color!=face.color:
                if svg: svg=svg.replace('fill="'+face.color+'"','fill="'+color+'"')
                paths=[polyline(_coordinates(p),p.width,color=color) for p in paths]
            items.append(((ch,svg,box,paths),0))
        mode=r.get('layout','straight'); angle=math.radians(r.get('angle',0))
        align=r.get('align','center')
        if align not in ('left','center','right'): raise ValueError('Invalid alignment')
        shift={'left':0,'center':advance/2,'right':advance}[align]
        radius=float(r.get('radius',300)); direction=r.get('direction',1)
        if mode not in ('straight','angled','arc','circle') or direction not in (-1,1) or radius<=0: raise ValueError('Invalid writing geometry')
        if mode in ('arc','circle') and advance>2*math.pi*radius: raise ValueError('Text exceeds circle circumference')
        if mode=='straight' and abs(angle)<1e-12:
            from .font_pen import _shift
            return _shift([item for item,_ in items],x-shift,y)
        result=[]
        for item,offset in items:
            # Rigid glyph rotation around its own baseline; ink and route share transform.
            box=item[2]; pivot=(box[0]+box[2]/2,0) if box else (0,0)
            u=offset+pivot[0]-shift
            if mode in ('straight','angled'):
                target=(x+u*math.cos(angle),y+u*math.sin(angle)); a=angle
            elif mode=='arc':
                theta=u/radius; a=direction*theta+angle
                X=radius*math.sin(theta); Y=direction*radius*(1-math.cos(theta))
                target=(x+X*math.cos(angle)-Y*math.sin(angle),y+X*math.sin(angle)+Y*math.cos(angle))
            else:
                theta=math.radians(r.get('startAngle',-90))+direction*u/radius
                target=(x+radius*math.cos(theta),y+radius*math.sin(theta)); a=theta+direction*math.pi/2
            if abs(a)<1e-12:
                from .font_pen import _shift
                result.extend(_shift([item],target[0]-pivot[0],target[1]-pivot[1]))
            else:
                result.append(transform_item(item,pivot,target,a))
        return result


def compile_write(timeline, output, font_dir):
    cache={}
    def fonts(weight,color,spacing=.85):
        if not re.fullmatch(r'#[0-9a-fA-F]{6}',color): raise ValueError('WRITE color must be #RRGGBB')
        if weight not in (400,500,600,700): raise ValueError('Unsupported Caveat weight')
        key=weight,color,spacing
        if key not in cache: cache[key]=MarkerStyle("compact",weight=weight,color=color,spacing=spacing)
        return cache[key]
    for scene in timeline['scenes']:
        spec=scene.pop('writing',None)
        if not spec: continue
        elements=scene.setdefault('elements',[])
        tasks=[]
        for i,r in enumerate(spec['rows']):
            a=scene['start']+r.get('offset',spec.get('offset',1)); duration=r.get('duration',spec.get('duration',8)); speed=r.get('speed',spec.get('speed',1.5))
            if speed<=0: raise ValueError('Invalid writing speed')
            b=a+duration/speed
            layout=Layout(r,fonts)
            ink,_=pen_writing(layout,[(r['content'],r['x'],r['baseline'],r['size'])],asset_dir=output.parent/'writing-glyphs',asset_prefix='writing-glyphs',id_prefix=f"{scene['id']}-write-{i}",start=a,end=b)
            tasks.append((a,b,ink))
        seen_marks={}
        for i,r in enumerate(spec.get('marks',[])):
            target=r.get('target')
            kind=r.get('kind','underline')
            if kind not in ('underline','highlight'): raise ValueError('Invalid mark kind')
            if target is not None:
                if target in seen_marks: raise ValueError('Only one highlight or underline per text')
                seen_marks[target]=kind
            a=scene['start']+r['offset']; b=a+r['duration']; points=[tuple(p) for p in r['points']]
            if len(points)<2 or r['width']<=0: raise ValueError('Invalid mark')
            # All marks follow the pen, including broad marker/brush strokes.
            tasks.append((a,b,schedule([polyline(points,r['width'],color=r.get('color','#f1c40f'))],a,b,f"{scene['id']}-mark-{i}",smooth=True)))
        tasks.sort(key=lambda task:task[0])
        if not tasks: raise ValueError('Empty writing block')
        if tasks[0][0]-.65<scene['start'] or tasks[-1][1]+.65>scene['end'] or any(a[1]+.075>b[0] for a,b in zip(tasks,tasks[1:])): raise ValueError('WRITE tasks overlap or exceed scene')
        if scene.get('penTravel') or any(e.get('hand') for e in elements): raise ValueError('WRITE requires exclusive pen scheduling in this scene')
        for _,_,ink in tasks: elements.extend(ink)
        scene['penTravel']=pen_window(tasks[0][0]-.65,tasks[-1][1]+.65,timeline['width'],timeline['height'],scale=spec.get('handScale',.42))
    return timeline
