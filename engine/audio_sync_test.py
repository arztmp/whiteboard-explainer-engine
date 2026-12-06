from .audio_sync import resolve_audio,word_index
from copy import deepcopy

def self_test():
    words=[dict(word='star' if i%2==0 else 'planet',start=i*.5,end=i*.5+.2) for i in range(7200)]
    assert word_index(words,'star',2)==2
    for i in (0,2,100,7198):
        a=dict(word=i,expected='star',edge='end',offset=.1)
        t=dict(scenes=[dict(id='s',start=0,end=3600,elements=[dict(audioAnchor=deepcopy(a),effects=[dict(audioAnchor=deepcopy(a))])],penTasks=[dict(kind='formula',audioAnchor=deepcopy(a))],cameraMoves=[dict(audioAnchor=deepcopy(a))])])
        resolve_audio(t,words); s=t['scenes'][0]; expected=words[i]['end']+.1
        assert s['penTasks'][0]['syncAt']==s['elements'][0]['enterAt']==s['elements'][0]['effects'][0]['at']==s['cameraMoves'][0]['at']==expected
    for a in (dict(word=0,expected='wrong'),dict(word=7200),dict(word=0,offset=-1)):
        try: resolve_audio(dict(scenes=[dict(id='s',start=0,end=3600,elements=[],penTasks=[dict(audioAnchor=a)])]),words)
        except ValueError: pass
        else: raise AssertionError('Invalid anchor accepted')
    print('PASS — 60-minute absolute anchors, repeated words, formula/effect/camera anchors, invalid anchors')
