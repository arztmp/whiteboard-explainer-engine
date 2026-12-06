"""Scene-coordinate drawing compiler; shares the approved pen scheduler."""
from math import cos,sin,pi,atan2,hypot,isfinite
from pathlib import Path
from .stroke_plan import polyline,schedule,pen_window

def routes(spec):
    kind=spec['kind']; p=spec.get('points',[])
    if kind in ('line','arrow'):
        if len(p)<2: raise ValueError('line/arrow needs two points')
        p=[tuple(q) for q in p]
        if spec.get('control') is not None:
            if len(p)!=2: raise ValueError('quadratic curve needs two endpoints')
            a,b=p;c=spec['control'];p=[tuple((1-t)**2*a[j]+2*t*(1-t)*c[j]+t*t*b[j] for j in range(2)) for t in (i/48 for i in range(49))]
        result=[p]
        if kind=='arrow':
            def head(a,b):
                angle=atan2(b[1]-a[1],b[0]-a[0]);l=spec.get('head',26)
                return [(b[0]-l*cos(angle+d),b[1]-l*sin(angle+d)) for d in (-.48,.48)]
            for a,b in [(p[-2],p[-1])]+([(p[1],p[0])] if spec.get('double') else []):
                u,v=head(a,b);result.append([u,b,v])
        return result
    x,y=spec['center'];w,h=spec['size']
    if w<=0 or h<=0: raise ValueError('shape dimensions must be positive')
    if kind in ('circle','ellipse'):
        if kind=='circle' and w!=h: raise ValueError('circle requires equal dimensions')
        return [[(x+w/2*cos(i*2*pi/96),y+h/2*sin(i*2*pi/96)) for i in range(97)]]
    if kind=='rectangle': return [[(x-w/2,y-h/2),(x+w/2,y-h/2),(x+w/2,y+h/2),(x-w/2,y+h/2),(x-w/2,y-h/2)]]
    if kind=='triangle': return [[(x,y-h/2),(x+w/2,y+h/2),(x-w/2,y+h/2),(x,y-h/2)]]
    raise ValueError('Unknown drawing kind: '+kind)

def geometry_strokes(spec):
    width=float(spec.get('strokeWidth',6))
    if not isfinite(width) or width<=0:
        raise ValueError('Invalid stroke width')
    strokes=[]
    for points in routes(spec):
        if any(not isfinite(v) for p in points for v in p):
            raise ValueError('Nonfinite coordinate')
        stroke=polyline(points,width,color=spec.get('color','#2c3e50'))
        if stroke.length<=0:
            raise ValueError('Zero length drawing')
        strokes.append(stroke)
    return strokes

def compile_draw(scene, public, chrome):
    cfg=scene['drawing']; elements=[];clock=scene['start']+.9; reports=[]
    for i,spec in enumerate(cfg['items']):
        prefix=f"{scene['id']}-draw-{i}"
        if spec['kind'] in ('draw','full'):
            from .pen_paint import compile_paint
            src=spec['src']; root=Path(public).resolve(); source=(root/src.lstrip('/')).resolve()
            if not source.is_relative_to(root) or not source.is_file(): raise ValueError('Invalid drawing asset: '+src)
            ink,clock,report=compile_paint(source,src,spec['kind'],spec['center'],spec['width'],clock,chrome,prefix=prefix,speed=float(spec.get("speed",cfg.get("speed",1.5))),duration=float(spec["duration"]) if "duration" in spec else None)
            elements.extend(ink);reports.append(report)
        else:
            seconds=float(spec['duration'])
            if not isfinite(seconds) or seconds<=0: raise ValueError('Invalid drawing duration')
            strokes=geometry_strokes(spec)
            elements.extend(schedule(strokes,clock,clock+seconds,prefix,smooth=True));clock+=seconds
        clock+=.35
    end=clock+.9
    if end>scene['end']+1e-6: raise ValueError(f"{scene['id']} needs {end-scene['start']:.2f} seconds")
    scene['elements'].extend(elements)
    scene['penTravel']=pen_window(scene['start']+.05,end,scale=cfg.get('handScale',.42))
    return reports
