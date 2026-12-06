"""Read-only preflight; report errors and warnings without rewriting plans."""
import math, json
from pathlib import Path
from copy import deepcopy
from jsonschema import Draft202012Validator

def validate(timeline, schema, *, words=None, public=None, project=None, compiled=False, audio_duration=None):
    issues=[]
    def add(level,where,msg): issues.append(dict(level=level,where=where,message=msg))
    def error(where,msg): add('ERROR',where,msg)
    def warn(where,msg): add('WARNING',where,msg)
    def num(x): return type(x) in (int,float) and math.isfinite(x)
    def scan(x,p):
        if isinstance(x,float) and not math.isfinite(x): error(p,'Nonfinite number')
        elif isinstance(x,dict):
            for k,v in x.items(): scan(v,p+'.'+k)
        elif isinstance(x,list):
            for i,v in enumerate(x): scan(v,f'{p}[{i}]')
    scan(timeline,'timeline')
    for e in Draft202012Validator(json.loads(Path(schema).read_text())).iter_errors(timeline): error('.'.join(map(str,e.absolute_path)) or 'timeline',e.message)
    if issues: return issues
    duration=timeline['duration']; prev=0; ids=set(); sceneids=set()
    if (timeline['width'],timeline['height'],timeline['fps'])!=(1920,1080,30): error('timeline','Expected 1920x1080 at 30 FPS')
    if audio_duration is not None and duration>audio_duration+1/30: error('timeline','Narration shorter than timeline')
    def asset(src,p):
        if public is None or not isinstance(src,str): return
        root=Path(public).resolve(); base=Path(project).resolve() if project else root
        target=(root/src.lstrip('/') if src.startswith('/') else base/src).resolve()
        if not target.is_relative_to(root) or not target.is_file(): error(p,'Missing or unsafe asset: '+src)
    for k in ('hand','carryHand'):
        if isinstance(timeline.get(k),dict): asset(timeline[k].get('src'),k)
    for s in timeline['scenes']:
        p='scene:'+s['id']; a,b=s['start'],s['end']
        if s['id'] in sceneids: error(p,'Duplicate scene ID')
        sceneids.add(s['id'])
        if not prev<=a<b<=duration+1e-6: error(p,'Invalid or overlapping scene interval')
        if a>prev+1/30: warn(p,'Gap before scene')
        prev=b
        if 'penTasks' in s and any(k in s for k in ('writing','formulas','drawing','penTravel')): error(p,'Mixed and legacy pen tasks conflict')
        for i,t in enumerate(s.get('penTasks',[])):
            q=f'{p}.penTasks[{i}]'; speed=t.get('pen_speed',s.get('pen_speed',timeline.get('pen_speed',240)))
            if not num(speed) or speed<=0: error(q,'Invalid pen speed')
            if t.get('src'): asset(t['src'],q)
        from .backgrounds import background_timing
        from .draw import geometry_strokes
        from .formula_write import validate_expression
        carries=[]; strokes=[]
        background=s.get('backgroundSpec')
        if background:
            try:
                mode,start,length=background_timing(s,background)
                if mode in ('BG_HAND_LEFT','BG_HAND_DOWN'):
                    carries.append((start,start+length,p+'.backgroundSpec'))
            except (ValueError,TypeError) as exc:
                error(p+'.backgroundSpec',str(exc))
        for i,row in enumerate(s.get('formulas',{}).get('rows',[])):
            try: validate_expression(row['content'])
            except ValueError as exc: error(f'{p}.formulas.rows[{i}]',str(exc))
        for i,mark in enumerate(s.get('formulas',{}).get('marks',[])):
            if not {'target','color'} <= mark.keys():
                error(f'{p}.formulas.marks[{i}]','Formula mark requires target and color')
        for collection,tasks in (('penTasks',s.get('penTasks',[])),('drawing',s.get('drawing',{}).get('items',[]))):
            for i,task in enumerate(tasks):
                try:
                    if task['kind']=='formula': validate_expression(task['content'])
                    elif task['kind'] not in ('write','draw','full'): geometry_strokes(task)
                except (ValueError,TypeError,KeyError) as exc:
                    error(f'{p}.{collection}[{i}]',str(exc))
        for e in s['elements']:
            q=p+'.'+e['id']
            if e['id'] in ids: error(q,'Duplicate element ID')
            ids.add(e['id'])
            if e.get('src'): asset(e['src'],q)
            for k in ('enter','exit'):
                t=e.get(k+'At'); d=e.get(k+'Duration',0)
                if t is not None and (not num(t) or not num(d) or d<0 or t<a-1e-6 or t+d>b+1e-6): error(q,k+' interval outside scene')
            if e.get('hand') and e.get('type')=='path' and e.get('rough',timeline.get('rough',False)):
                error(q,'Pen travel requires ordinary paths. Disable rough for this path.')
            if e.get('hand') and num(e.get('enterAt')) and num(e.get('enterDuration')): strokes.append((e['enterAt'],e['enterAt']+e['enterDuration'],q))
            if e.get('type')=='image' and (not isinstance(e.get('src'),str) or not e['src'] or not num(e.get('w')) or e['w']<=0):
                error(q,'Image requires src and positive w')
            if 'carry' in e:
                c=e['carry']
                times=[c.get(k) for k in ('start','contact','pickup','land','release','end')] if isinstance(c,dict) else []
                points=[c.get(k) for k in ('grip','from','to','target')] if isinstance(c,dict) else []
                if not times or not all(map(num,times)) or not all(isinstance(v,dict) and num(v.get('x')) and num(v.get('y')) for v in points):
                    error(q,'Carry requires start, contact, pickup, land, release, end and finite grip/from/to/target')
                elif not a<=times[0]<times[-1]<=b:
                    error(q,'Carry interval must fit inside the scene')
                else:
                    carries.append((times[0],times[-1],q))
                    if compiled and not timeline.get('carryHand'): error(q,'Carry requires timeline.carryHand')

            groups={}
            for c in e.get('effects',[]):
                k=c['kind']; group=next((g for g,ks in [('entrance',('fade_in','slide_in','grow','instant')),('exit',('fade_out','slide_out','shrink')),('scatter',('scatter','reassemble','scatter_cycle'))] if k in ks),k)
                if group in ('entrance','exit','scatter','carry','zoom') and group in groups: error(q,'Repeated effect overwrites earlier '+group)
                groups[group]=1
                if k=='carry' and num(c.get('at')): carries.append((c['at'],c['at']+c.get('duration',1),q))
            if e.get('type') in ('image','rect','circle') and e.get('enter') not in ('slide','slide-up','slide-left','slide-right') and not e.get('carry') and not e.get('moves') and not e.get('effects') and not e.get('allowOutside'):
                x,y=e.get('x'),e.get('y')
                if num(x) and num(y) and not (0<=x<=1920 and 0<=y<=1080): warn(q,'Object anchor outside canvas; verify intentional placement')
        travel=s.get('penTravel')
        if isinstance(travel,dict) and num(travel.get('start')) and num(travel.get('end')):
            for start,end,q in carries:
                if start<travel['end'] and travel['start']<end:
                    error(q,'Carry and pen travel intervals overlap')
        for intervals,label in ((carries,'carry'),(strokes,'pen')):
            intervals.sort()
            for left,right in zip(intervals,intervals[1:]):
                if right[0]<left[1]-1e-6: error(right[2],label+' overlap with '+left[2])
    if prev<duration-1/30: warn('timeline','Gap after last scene')
    if not compiled:
        try:
            from .audio_sync import resolve_audio
            from .canvas import compile_canvas
            from .layout import compile_layout
            from .camera import compile_camera
            from .effects import compile_effects
            copy=deepcopy(timeline)
            if words is not None:
                resolve_audio(copy,words)
                for scene in copy['scenes']:
                    previous=None
                    for task in scene.get('penTasks',[]):
                        at=task.get('syncAt')
                        if at is not None:
                            if previous is not None and at<=previous:
                                error('scene:'+scene['id'],'Sequential pen audio anchors must have increasing times')
                            previous=at
            compile_canvas(copy); compile_layout(copy); compile_camera(copy); compile_effects(copy)
        except (ValueError,TypeError,KeyError,IndexError) as exc: error('compiler',str(exc))
    return issues

def report(issues,path):
    status='ERROR' if any(i['level']=='ERROR' for i in issues) else 'WARNING' if issues else 'PASS'
    result=dict(status=status,issues=issues)
    Path(path).write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print('SCENE VALIDATOR:',status)
    for i in issues: print(i['level'],i['where'],i['message'])
    if status=='ERROR': raise ValueError('Scene validation failed: '+str(path))
    return result

def self_test(schema):
    from tempfile import TemporaryDirectory
    base=dict(style='B',width=1920,height=1080,fps=30,duration=10,scenes=[dict(id='s',start=0,end=10,elements=[])])
    words=[dict(word='star',start=2,end=2.5)]
    cases=[]
    def case(name,change,expected):
        t=deepcopy(base); change(t,t['scenes'][0]); before=deepcopy(t); result=validate(t,schema,words=words); assert t==before
        actual='ERROR' if any(i['level']=='ERROR' for i in result) else 'WARNING' if result else 'PASS'
        assert actual==expected,(name,actual,result); cases.append(name)
    case('valid',lambda t,s:None,'PASS')
    case('scene interval',lambda t,s:s.update(end=11),'ERROR')
    case('gap',lambda t,s:s.update(start=1),'WARNING')
    case('duplicate scene',lambda t,s:t['scenes'].append(deepcopy(s)),'ERROR')
    case('bad fps',lambda t,s:t.update(fps=25),'ERROR')
    case('camera overlap',lambda t,s:s.update(cameraMoves=[dict(kind='zoom',at=2,duration=3,scale=2),dict(kind='overview',at=3,duration=1)]),'ERROR')
    case('bad anchor',lambda t,s:s.update(cameraMoves=[dict(kind='overview',duration=1,audioAnchor=dict(word=0,expected='moon'))]),'ERROR')
    case('valid anchor',lambda t,s:s.update(cameraMoves=[dict(kind='overview',duration=1,audioAnchor=dict(word=0,expected='star'))]),'PASS')
    with TemporaryDirectory() as d:
        t=deepcopy(base); t['scenes'][0]['elements']=[dict(id='img',type='image',src='/missing.png',x=100,y=100,w=100)]
        assert any(i['level']=='ERROR' for i in validate(t,schema,public=d)); cases.append('missing asset')
    assert any(i['level']=='ERROR' for i in validate(base,schema,audio_duration=5)); cases.append('short audio')
    print('VALIDATOR SELF TEST: PASS',len(cases),cases)
    return cases
