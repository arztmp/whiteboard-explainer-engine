"""Compile scene-plan camera moves to existing renderer keyframes (absolute seconds)."""
from math import isfinite

def number(v):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not isfinite(v): raise ValueError('Invalid camera number')
    return float(v)

def compile_camera(timeline):
    home=dict(x=timeline['width']/2,y=timeline['height']/2,scale=1.)
    for scene in timeline['scenes']:
        commands=scene.pop('cameraMoves',None)
        keys=list(scene.get('camera',[])); start=scene['start']; end=scene['end']
        previous=start-1
        for k in keys:
            t=number(k['at']); number(k['x']); number(k['y']); scale=number(k.get('scale',1))
            if not start<=t<=end or t<=previous or scale<=0: raise ValueError('Invalid camera key: '+scene['id'])
            previous=t
        if commands is None: continue
        state={k:keys[-1].get(k,home[k]) for k in home} if keys else dict(home)
        cursor=keys[-1]['at'] if keys else start
        if not keys: keys=[dict(at=start,**state)]
        history=[]
        for cmd in commands:
            a=number(cmd['at']); d=number(cmd['duration']); kind=cmd['kind']
            if a<cursor or d<=0 or a+d>end+1e-8: raise ValueError('Camera move overlaps or exceeds scene: '+scene['id'])
            target=dict(state)
            if kind=='pan':
                target.update(x=number(cmd['x']),y=number(cmd['y']))
            elif kind=='zoom':
                target['scale']=number(cmd['scale'])
                for k in ('x','y'):
                    if k in cmd: target[k]=number(cmd[k])
            elif kind=='overview': target=dict(home)
            elif kind=='return':
                if not history: raise ValueError('No previous camera position')
                target=history.pop()
            else: raise ValueError('Unknown camera move: '+str(kind))
            if target['scale']<=0: raise ValueError('Camera scale must be positive')
            if kind!='return': history.append(dict(state))
            if a>cursor: keys.append(dict(at=a,**state))
            keys.append(dict(at=a+d,**target)); state=target; cursor=a+d
        scene['camera']=keys
    return timeline
