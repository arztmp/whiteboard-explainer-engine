"""Free-position persistent canvas; layout never rewrites approved ink paths."""
from math import isfinite, nextafter
from itertools import combinations

def validate_regions(regions, width=1920, height=1080):
    seen=set(); warnings=[]
    for r in regions:
        name=r['id']; x,y,w,h=map(float,r['bounds'])
        if name in seen or not all(map(isfinite,(x,y,w,h))) or min(w,h)<=0:
            raise ValueError('Invalid layout region: '+name)
        seen.add(name)
        if not r.get('allowOutside') and (x<0 or y<0 or x+w>width or y+h>height):
            warnings.append('Outside canvas: '+name)
    for a,b in combinations(regions,2):
        x,y,w,h=a['bounds']; X,Y,W,H=b['bounds']
        if min(x+w,X+W)>max(x,X) and min(y+h,Y+H)>max(y,Y) and not (b['id'] in a.get('allowOverlapWith',[]) or a['id'] in b.get('allowOverlapWith',[])):
            warnings.append('Region overlap: '+a['id']+' / '+b['id'])
    return warnings

def compile_layout(timeline):
    for scene in timeline['scenes']:
        spec=scene.pop('layout',None)
        if spec is None: continue
        regions=spec['regions']; warnings=validate_regions(regions,timeline['width'],timeline['height'])
        for warning in warnings: print('LAYOUT WARNING:',warning)
        if warnings and spec.get('strict'): raise ValueError('; '.join(warnings))
        keys=[]; previous=scene['start']
        for r in regions:
            a,b=map(float,r['focus']); x,y,w,h=r['bounds']; cam=r.get('camera',{})
            scale=float(cam.get('scale',1.45)); cx=float(cam.get('x',x+w/2)); cy=float(cam.get('y',y+h/2))
            if not all(map(isfinite,(a,b,scale,cx,cy))) or scale<=0 or not previous<=a<b<=scene['end']:
                raise ValueError('Invalid layout focus: '+r['id'])
            if keys and a == previous:
                # Preserve the preceding hold until the shared boundary.
                before = nextafter(a, -float('inf'))
                if before > keys[-2]['at']:
                    keys[-1]['at'] = before
                else:
                    keys.pop()
            keys.extend([dict(at=a,x=cx,y=cy,scale=scale),dict(at=b,x=cx,y=cy,scale=scale)]); previous=b
        if spec.get('overviewAt') is not None:
            t=float(spec['overviewAt'])
            if not previous<t<=scene['end']: raise ValueError('Invalid overview time')
            keys.append(dict(at=t,x=timeline['width']/2,y=timeline['height']/2,scale=1))
        if scene.get('camera'): raise ValueError('Layout and explicit camera conflict')
        scene['camera']=keys
    return timeline
