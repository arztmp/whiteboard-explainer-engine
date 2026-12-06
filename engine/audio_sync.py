"""Resolve explicit zero-based narration word anchors to absolute seconds."""
import math, re

def normalized(s):
    return re.sub(r"[^\w]+", "", str(s).casefold())

def word_index(words, phrase, occurrence=1):
    tokens=[normalized(w) for w in phrase.split()]
    labels=[normalized(w.get("word",w.get("text",""))) for w in words]
    hits=[i for i in range(len(labels)-len(tokens)+1) if labels[i:i+len(tokens)]==tokens]
    if not tokens or type(occurrence) is not int or not 1<=occurrence<=len(hits): raise ValueError("Phrase occurrence not found: "+phrase)
    return hits[occurrence-1]

def resolve_audio(timeline, words):
    if not words: raise ValueError('Empty word timing list')
    def anchor(a):
        i=a['word']; edge=a.get('edge','start'); offset=float(a.get('offset',0))
        if type(i) is not int or not 0<=i<len(words) or edge not in ('start','end') or not math.isfinite(offset): raise ValueError('Invalid audio anchor')
        if 'expected' in a and normalized(a['expected']) != normalized(words[i].get('word',words[i].get('text',''))): raise ValueError('Audio word mismatch at index '+str(i))
        t=float(words[i][edge])+offset
        if not math.isfinite(t): raise ValueError('Invalid anchor time')
        return t
    for s in timeline['scenes']:
        for task in s.get('penTasks',[]):
            if 'audioAnchor' in task:
                task['syncAt']=anchor(task.pop('audioAnchor'))
                if not s['start']<=task['syncAt']<s['end']: raise ValueError('Audio anchor outside scene: '+s['id'])
        for e in s['elements']:
            for item,key in [(e,'enterAt')]+[(x,'at') for x in e.get('effects',[])]:
                if 'audioAnchor' in item:
                    item[key]=anchor(item.pop('audioAnchor'))
                    if not s['start']<=item[key]<s['end']: raise ValueError('Audio anchor outside scene: '+s['id'])
        for move in s.get('cameraMoves',[]):
            if 'audioAnchor' in move:
                move['at']=anchor(move.pop('audioAnchor'))
                if not s['start']<=move['at']<s['end']: raise ValueError('Camera anchor outside scene')
    return timeline
