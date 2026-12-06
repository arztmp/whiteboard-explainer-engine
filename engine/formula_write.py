"""Structured, pen-written mathematics; independent of normal WRITE layout."""
from .font_pen import FontPen, pen_writing, _shift, _edge
from .stroke_plan import polyline, schedule, pen_window
import re

FORMULA_ARITY={'sup':2,'sub':2,'fraction':2,'limits':3,'root':1,'color':2,'vector':1,'nthroot':2,'matrix':1}

def validate_expression(expr):
    if isinstance(expr,str):
        return
    if not isinstance(expr,(list,tuple)) or not expr or not isinstance(expr[0],str):
        raise ValueError('Formula content requires text or a named expression')
    kind,*parts=expr
    if kind!='row' and (kind not in FORMULA_ARITY or len(parts)!=FORMULA_ARITY[kind]):
        raise ValueError(f'Unknown formula node or wrong argument count: {kind}')
    if kind=='matrix':
        rows=parts[0]
        if not isinstance(rows,(list,tuple)) or not rows or not all(isinstance(row,(list,tuple)) and row and len(row)==len(rows[0]) for row in rows):
            raise ValueError('Invalid matrix')
        parts=[cell for row in rows for cell in row]
    elif kind=='color':
        color,*parts=parts
        if not isinstance(color,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',color):
            raise ValueError('Invalid formula color')
    for child in parts:
        validate_expression(child)

class FormulaPen(FontPen):
    def _layout(self, expr, size):
        if isinstance(expr,str): return super()._layout(expr,size)
        kind,*p=expr
        if kind=='color':
            color,body=p
            if not re.fullmatch(r'#[0-9a-fA-F]{6}',color): raise ValueError('Invalid formula color')
            return self.factory(color)._layout(body,size)
        if kind=='vector':
            items,w=self._layout(p[0],size); y=_edge(items,min)-.12*size
            w=max(w,.4*size); a=.13*size
            return items+[('vector arrow',None,None,[polyline([(0,y),(w,y),(w-a,y-a),(w,y),(w-a,y+a)],size*.045,color=self.color)])],w
        if kind=='nthroot':
            items,w=self._layout(['root',p[1]],size); index,iw=self._layout(p[0],size*.38)
            return _shift(index,0,-.55*size)+_shift(items,iw*.65,0),w+iw*.65
        if kind=='matrix':
            rows=p[0]
            if not rows or not rows[0] or any(len(r)!=len(rows[0]) for r in rows): raise ValueError('Invalid matrix')
            cells=[[self._layout(c,size*.72) for c in r] for r in rows]
            widths=[max(r[j][1] for r in cells) for j in range(len(rows[0]))]
            items=[]; y=0
            for row in cells:
                top=min(_edge(c[0],min) for c in row); bottom=max(_edge(c[0],max) for c in row)
                x=.3*size
                for (ink,w),cw in zip(row,widths):
                    items+=_shift(ink,x+(cw-w)/2,y-top); x+=cw+.25*size
                y+=bottom-top+.24*size
            h=y-.24*size; w=sum(widths)+.25*size*(len(widths)-1)+.6*size
            items=_shift(items,0,-h/2-.3*size); t=-h/2-.4*size; b=h/2-.2*size
            for x,d in ((0,1),(w,-1)):
                items.append(('matrix bracket',None,None,[polyline([(x+d*.16*size,t),(x,t),(x,b),(x+d*.16*size,b)],size*.045,color=self.color)]))
            return items,w
        return super()._layout(expr,size)

def compile_formula(timeline, output, font_dir):
    cache={}
    from .marker_styles import MarkerStyle
    def face(color,weight=500,spacing=.85):
        key=color,weight,spacing
        if key not in cache: cache[key]=MarkerStyle('compact',color=color,weight=weight,math=True,spacing=spacing,fallback_dir=font_dir)
        return cache[key]
    for scene in timeline['scenes']:
        spec=scene.get('formulas')
        if not spec: continue
        if scene.get('writing') or scene.get('penTravel'): raise ValueError('Formula requires exclusive pen scheduling')
        tasks=[]
        for i,r in enumerate(spec['rows']):
            a=scene['start']+r['offset']; speed=r.get('speed',1); b=a+r['duration']/speed
            f=face(r.get('color','#2c3e50'),r.get('weight',500),r.get('letterSpacingFactor',.85))
            ink,_=pen_writing(f,[(r['content'],r['x'],r['baseline'],r['size'])],asset_dir=output.parent/'formula-glyphs',asset_prefix='formula-glyphs',id_prefix=f"{scene['id']}-formula-{i}",start=a,end=b)
            tasks.append((a,b,ink))
        seen=set()
        for i,m in enumerate(spec.get('marks',[])):
            if not {'target','color'} <= m.keys():
                raise ValueError('Formula mark requires target and color')
            if m['target'] in seen or m['kind'] not in ('highlight','underline'): raise ValueError('Invalid formula mark')
            seen.add(m['target']); a=scene['start']+m['offset']; b=a+m['duration']
            tasks.append((a,b,schedule([polyline(m['points'],m['width'],color=m['color'])],a,b,f"{scene['id']}-formula-mark-{i}",smooth=True)))
        tasks.sort(key=lambda t:t[0])
        if not tasks or tasks[0][0]-.65<scene['start'] or tasks[-1][1]+.65>scene['end'] or any(a[1]+.075>b[0] for a,b in zip(tasks,tasks[1:])): raise ValueError('Formula timing overlap')
        for _,_,ink in tasks: scene.setdefault('elements',[]).extend(ink)
        if any(e.get('hand') for e in scene['elements']):
            scene['penTravel']=pen_window(tasks[0][0]-.65,tasks[-1][1]+.65,timeline['width'],timeline['height'],scale=spec.get('handScale',.42))
        del scene['formulas']
    return timeline
