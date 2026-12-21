"""Offline reference authoring and replay. No compiler or scenario file runs in the browser."""
from pathlib import Path
import json,re,copy
entries=[]

def decode(wave):
    out={}
    for row in wave['signal']:
        data=iter(row.get('data',[])); cells=[]
        for symbol in row['wave']:
            if symbol=='.': value=cells[-1]
            elif symbol=='x':value='_'
            elif symbol in '23456789=':value=next(data)
            else:value=symbol
            cells.append(value)
        assert next(data,None) is None
        out[row['name']]=cells
    return out

def lesson(id, source, title, description, keywords, model, ref, lanes, stages, prediction, exercise, simulate, mutation, *, unit='position', timing, scale=3, additional_refs=()):
    assert re.fullmatch(r'[a-z][a-z0-9-]*/[a-z0-9]+(?:-[a-z0-9]+)*',id) and not any(e['id']==id for e in entries),id
    assert unit in ('position','cycle','step','half-cycle') and 1<=scale<=4 and timing and model
    assert 3<=len(lanes)<=16
    for label, url in (ref, *additional_refs):
        assert label and url.startswith('https://'), id
    glossary=[];signals=[];raw={};width=None
    for name,values,meaning in lanes:
        assert name not in raw and name.strip()==name and meaning and ',' not in name,(id,name)
        glossary.append(dict(name=name,meaning=meaning));force=values.startswith('=');tokens=values[1:].split() if force else values.split();width=width or len(tokens)
        assert len(tokens)==width and tokens[0]!='.' and width>=3,(id,name,width,len(tokens))
        scalar=not force and set(tokens)<=set('01.PN_');symbols='';data=[];cells=[]
        for token in tokens:
            cells.append(cells[-1] if token=='.' else token)
            if token=='_':symbols+='x'
            elif token=='.' or scalar:symbols+=token
            else:
                symbols+=('6825'[len(data)%4]);data.append(token)
        row=dict(name=name,wave=symbols)
        if data:row['data']=data
        signals.append(row);raw[name]=cells
    wave=dict(head=dict(text=title,tick=0),config=dict(hscale=scale),signal=signals,foot=dict(text=timing))
    assert decode(wave)==raw
    steps=[];start=0
    for end,label,detail,names in stages:
        watch=[s.strip() for s in names.split(',')]
        assert start<end<=width and set(watch)<=raw.keys() and len(set(watch))==len(watch) and detail and label,(id,end,names,width)
        steps.append(dict(start=start,end=end,title=label,description=detail,signals=watch));start=end
    assert start==width and len(steps)>=3,(id,start,width)
    question,choices,correct=prediction;answers,feedback=map(list,zip(*choices));assert correct in (0,1,2) and len(choices)==len(set(answers))==len(set(feedback))==3 and question!=exercise[0]
    notes=dict(summary=description,modelNote=model,reference=dict(label=ref[0],url=ref[1]),stages=steps,signals=glossary,timeUnit=unit,timingNote=timing,exercise=dict(question=exercise[0],answer=exercise[1]))
    if additional_refs:
        notes['additionalReferences'] = [dict(label=label, url=url) for label, url in additional_refs]
    meta=dict(id=id,source=source if isinstance(source,list) else [source],title=title,keywords=keywords,notes=notes,prediction=dict(prompt=question,answers=answers,feedback=feedback,correct=correct))
    entries.append(dict(id=id,wave=wave,meta=meta,simulate=simulate,mutation=mutation))

def replay(item,wave):
    assert __debug__,'Run without -O'
    rows=decode(wave);id=item['id'];simulate=item['simulate'];simulate(copy.deepcopy(rows))
    lane,idx,replacement=item['mutation'];assert 0<=idx<len(rows[lane]) and rows[lane][idx]!=replacement,(id,lane,idx,replacement)
    rows[lane][idx]=replacement
    try:simulate(rows)
    except AssertionError:pass
    else:raise AssertionError((id,'negative control passed unexpectedly',lane,idx))
    print('PASS',id,len(rows),'lanes',len(rows[lane]),'positions; model',simulate.__name__,'rejected altered',lane,idx)
