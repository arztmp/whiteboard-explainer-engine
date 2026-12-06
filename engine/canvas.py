"""Compile explicit canvas declarations into the existing layout renderer.
One timeline scene is one board; global boards contain ordered sub-scenes.
Legacy scenes without canvas_mode remain unchanged.
"""
from copy import deepcopy
from math import isfinite

TRANSITIONS={'none','fade','push-left','push-up','zoom-from','pan'}

def compile_canvas(timeline):
    scenes=deepcopy(timeline['scenes']); seen=set()
    for i,scene in enumerate(scenes):
        mode=scene.pop('canvas_mode',None)
        if mode is None: continue
        if mode not in ('single','global'): raise ValueError('Invalid canvas_mode: '+str(mode))
        cid=scene.pop('canvas_id',scene['id'])
        if not isinstance(cid,str) or not cid or cid in seen: raise ValueError('Duplicate or invalid canvas_id: '+str(cid))
        seen.add(cid)
        transition=scene.pop('transition',None)
        if transition is not None:
            if isinstance(transition,str): transition={'type':transition,'duration':.75}
            if not isinstance(transition,dict) or transition.get('type') not in TRANSITIONS: raise ValueError('Invalid canvas transition')
            d=float(transition.get('duration',.75))
            if not isfinite(d) or d<0 or d>scene['end']-scene['start']: raise ValueError('Invalid canvas transition duration')
            if i: scene['transitionIn']={**transition,'duration':d}
        regions=scene.pop('subscenes',None)
        overview=scene.pop('overviewAt',None)
        if mode=='single':
            if regions is not None or scene.get('layout'): raise ValueError('Single canvas cannot contain subscenes')
            continue
        if not isinstance(regions,list) or len(regions)<2: raise ValueError('Global canvas requires at least two subscenes')
        if scene.get('layout') or scene.get('camera'): raise ValueError('Global canvas conflicts with explicit layout/camera')
        compiled=[]
        for r in regions:
            r=dict(r); position=r.pop('position',None)
            if not isinstance(position,(list,tuple)) or len(position)!=4: raise ValueError('position must be [x,y,width,height]')
            r['bounds']=list(position); compiled.append(r)
        scene['layout']={'regions':compiled,'strict':scene.pop('strictLayout',True)}
        if overview is not None: scene['layout']['overviewAt']=overview
    timeline['scenes']=scenes
    return timeline
