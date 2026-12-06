"""Four explicit background entrances; native scene transition handles exit."""
from pathlib import Path
from math import isfinite

MODES=('BG_READY','BG_HAND_LEFT','BG_HAND_DOWN','BG_FADE_IN')

def background_timing(s,spec):
    mode=spec['effect']; a=float(spec.get('at',s['start'])); d=float(spec.get('duration',0 if mode=='BG_READY' else 3))
    if mode not in MODES or not all(isfinite(v) for v in (a,d)) or a<s['start'] or a+d>s['end'] or (mode=='BG_READY' and (a!=s['start'] or d!=0)) or (mode!='BG_READY' and d<=0): raise ValueError('Invalid background timing/effect: '+s['id'])
    if mode in ('BG_HAND_LEFT','BG_HAND_DOWN') and d<1.5:
        raise ValueError('Background hand needs at least 1.5 seconds: '+s['id'])
    return mode,a,d

def compile_backgrounds(timeline, public, project):
    root=Path(public).resolve()
    for i,s in enumerate(timeline['scenes']):
        spec=s.pop('backgroundSpec',None)
        if spec is None: continue
        mode,a,d=background_timing(s,spec)
        src=spec['src']
        if not src.startswith('/'): src='/'+project+'/'+src
        path=(root/src.lstrip('/')).resolve()
        if not path.is_relative_to(root) or not path.is_file(): raise ValueError('Missing background: '+src)
        if any(e.get('role')=='background' for e in s['elements']): raise ValueError('Duplicate background: '+s['id'])
        e=dict(id=s['id']+'-bg',type='image',role='background',screenFixed=True,src=src,x=960,y=540,w=1920,h=1080,fitImage='cover',z=-1000,enter='none',enterAt=a)
        if mode=='BG_FADE_IN': e.update(enter='fade',enterDuration=d)
        if mode in ('BG_HAND_LEFT','BG_HAND_DOWN'):
            if mode=='BG_HAND_LEFT':
                e['x']=2880; grip=dict(x=-760,y=280); origin=dict(x=2500,y=820)
            else:
                e['y']=-540; grip=dict(x=0,y=440); origin=dict(x=960,y=-1500)
            e['carry']=dict(mode='drag',handScale=.76,grip=grip,target=dict(x=960,y=540),**{'from':origin,'to':dict(x=960+grip['x'],y=1400)},start=a,contact=a+d*.12,pickup=a+d*.20,land=a+d*.72,release=a+d*.78,end=a+d)
        s['elements'].insert(0,e)
    return timeline
