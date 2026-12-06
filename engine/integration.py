"""Ordered mixed pen tasks, shared physical speed, pre-render validation."""
import json, math
from pathlib import Path
from .stroke_plan import schedule, pen_window
from .font_pen import pen_writing
from .marker_styles import MarkerStyle
from .write import Layout
from .draw import geometry_strokes
from .pen_paint import compile_paint

PEN_SPEED=240.0

def ink_seconds(strokes,speed):
    if not strokes or not math.isfinite(speed) or speed<=0: raise ValueError('Invalid ink speed or empty paths')
    return .075*len(strokes)+sum(.075+math.dist(a.end,b.start)/950 for a,b in zip(strokes,strokes[1:]))+sum(max(3,s.length) for s in strokes)/speed

def validate_plan(timeline,schema_path):
    from jsonschema import Draft202012Validator
    schema=json.loads(Path(schema_path).read_text()); Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(timeline)
    seen=set(); previous=0
    for s in timeline['scenes']:
        if s['id'] in seen or not previous<=s['start']<s['end']<=timeline['duration']+1e-6: raise ValueError('Invalid scene interval/id: '+s['id'])
        seen.add(s['id']); previous=s['end']
    return timeline

def compile_mixed(timeline,output,public,chrome,font_dir):
    for scene in timeline['scenes']:
        tasks=scene.pop('penTasks',None)
        if tasks is None: continue
        if scene.get('penTravel') or any(e.get('hand') for e in scene['elements']) or any(k in scene for k in ('writing','formulas','drawing')): raise ValueError('penTasks cannot mix with legacy pen blocks')
        cursor=scene['start']+1; first=cursor; last_end=None
        for i,task in enumerate(tasks):
            r=dict(task); kind=r.pop('kind'); sync=r.pop('syncAt',None)
            if sync is not None:
                if sync < cursor-1e-6: raise ValueError(f"{scene['id']}: audio anchor {sync:.3f}s conflicts with earliest pen start {cursor:.3f}s")
                cursor=sync
                if i==0: first=cursor
            speed=float(r.get('pen_speed',scene.get('pen_speed',timeline.get('pen_speed',PEN_SPEED))))
            if not math.isfinite(speed) or speed<=0: raise ValueError('Invalid pen_speed')
            prefix=f"{scene['id']}-mixed-{i}"
            if kind in ('write','formula'):
                def fonts(weight,color,spacing=.85): return MarkerStyle('compact',weight=weight,color=color,spacing=spacing)
                face=Layout(r,fonts) if kind=='write' else MarkerStyle('compact',weight=r.get('weight',500),color=r.get('color','#2c3e50'),math=True,spacing=r.get('letterSpacingFactor',.85),fallback_dir=font_dir)
                line=(r['content'],r['x'],r['baseline'],r['size']); strokes=[p for _,_,_,ps in face.line(*line) for p in ps]
            elif kind in ('draw','full'):
                root=Path(public).resolve(); src=r['src']; source=(root/src.lstrip('/')).resolve()
                if not source.is_relative_to(root) or not source.is_file(): raise ValueError('Invalid drawing asset: '+src)
                ink,end,_=compile_paint(source,src,kind,r['center'],r['width'],cursor,chrome,prefix=prefix,speed=1.5,pen_speed=speed)
                scene['elements'].extend(ink); cursor=end+.4; last_end=end; continue
            else:
                r['kind']=kind; strokes=geometry_strokes(r)
            seconds=ink_seconds(strokes,speed); end=cursor+seconds
            if kind in ('write','formula'):
                ink,_=pen_writing(face,[line],asset_dir=output.parent/'mixed-glyphs',asset_prefix='mixed-glyphs',id_prefix=prefix,start=cursor,end=end)
            else: ink=schedule(strokes,cursor,end,prefix,smooth=True)
            scene['elements'].extend(ink); print(f'INK | {prefix} | {speed:g} px/s | {seconds:.2f}s'); last_end=end; cursor=end+.4
        if last_end is None or last_end+.65>scene['end']: raise ValueError(f"{scene['id']} needs at least {cursor+.65-scene['start']:.2f}s")
        if any(e.get('hand') for e in scene['elements']):
            scene['penTravel']=pen_window(first-.65,last_end+.65,scale=.42)
        scene.pop('pen_speed',None)
    timeline.pop('pen_speed',None)
    return timeline
