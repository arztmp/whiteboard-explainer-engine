"""Named object effects; absolute seconds, scene coordinates. No pen/raster reveal."""
from math import isfinite

def compile_effects(timeline):
    for scene in timeline['scenes']:
        for el in scene['elements']:
            commands=el.pop('effects',None)
            if commands is None: continue
            for c in commands:
                k=c['kind']; a=c['at']; d=c.get('duration',1)
                if not all(isinstance(v,(int,float)) and isfinite(v) for v in (a,d)) or d<=0 or a<scene['start'] or a+d>scene['end']+1e-8: raise ValueError('Effect timing: '+el['id'])
                if k in ('slide_in','slide_out') and (
                    not isinstance(c.get('offset'),dict)
                    or any(type(c['offset'].get(axis)) not in (int,float) or not isfinite(c['offset'][axis]) for axis in ('x','y'))
                ):
                    raise ValueError(f"{el['id']}: {k} requires a finite offset {{x,y}}")
                if k in ('fade_in','slide_in','grow','instant'):
                    el.update(enter={'fade_in':'fade','slide_in':'slide','grow':'grow','instant':'none'}[k],enterAt=a,enterDuration=d)
                    if k=='slide_in': el['enterOffset']=c['offset']
                elif k in ('fade_out','slide_out','shrink'):
                    el.update(exit={'fade_out':'fade','slide_out':'slide','shrink':'shrink'}[k],exitAt=a,exitDuration=d)
                    if k=='slide_out': el['exitOffset']=c['offset']
                elif k in ('move','rotate','scale','transform'):
                    el.setdefault('moves',[]).append(dict(at=a,duration=d,**{v:c[v] for v in ('x','y','rotate','scale','opacity','via') if v in c}))
                elif k=='zoom':
                    el['zoom']=dict(at=a,**{'in':d},hold=c.get('hold',0),out=c.get('out',d),scale=c['scale'])
                    if a+d+el['zoom']['hold']+el['zoom']['out']>scene['end']: raise ValueError('Zoom exceeds scene')
                elif k in ('scatter','reassemble','scatter_cycle'):
                    if any(type(c.get(key,12)) is not int or not 1<=c.get(key,12)<=30 for key in ('rows','columns')):
                        raise ValueError(f"{el['id']}: scatter rows and columns must be integers in 1..30")
                    if el['type']!='image': raise ValueError('Scatter requires image')
                    mode={'scatter':'out','reassemble':'in','scatter_cycle':'cycle'}[k]
                    el['scatter']=dict(mode=mode,at=a,out=d,back=c.get('back',d),hold=c.get('hold',0),columns=c.get('columns',12),rows=c.get('rows',12),direction=c.get('direction',dict(x=0,y=-120)),rotation=c.get('rotation',0),fade=c.get('fade',0))
                    if mode=='in': el.update(enter='none',enterAt=a)
                    if mode=='cycle' and a+d+el['scatter']['hold']+el['scatter']['back']>scene['end']: raise ValueError('Scatter exceeds scene')
                elif k=='carry':
                    target=c['target']; el['carry']=dict(mode='drag',start=a,contact=a+d*.18,pickup=a+d*.28,land=a+d*.72,release=a+d*.82,end=a+d,grip=c.get('grip',dict(x=0,y=0)),target=target,**{'from':c.get('from',dict(x=2100,y=1000)),'to':c.get('to',dict(x=2100,y=1000))})
                else: raise ValueError('Unknown effect: '+k)
            if el['type']=='morph': timeline['allowMorph']=True
    return timeline
