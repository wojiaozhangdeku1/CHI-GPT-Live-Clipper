"""Local speech analysis, cached separately from editorial choices."""
from functools import lru_cache
import hashlib
import re
import math
import numpy as np
from catalog import sound,recognizer
from engine import APP, cache, save, read, log, probe

PARA=APP/'model'/'paraformer'
LEX=APP/'preset'/'口播词库.csv'

@lru_cache(None)
def secondary():
    import sherpa_onnx as so
    return so.OfflineRecognizer.from_paraformer(str(PARA/'model.int8.onnx'),
            str(PARA/'tokens.txt'),num_threads=4)

def fingerprint(paths):
    return hashlib.sha256(str([(p.name,p.stat().st_size,p.stat().st_mtime_ns) for p in paths]).encode()).hexdigest()[:14]

def infer(rec, pcm):
    stream=rec.create_stream()
    stream.accept_waveform(16000,pcm)
    rec.decode_stream(stream)
    result=stream.result
    return re.sub(r'<\|.*?\|>','',result.text).strip(),list(result.tokens),list(result.timestamps)

def segments(x):
    # 20 ms RMS, cut on pauses. Long utterances split at local energy minima.
    frames=x[:len(x)//320*320].reshape(-1,320).astype('f')
    if not len(frames):return
    env=np.sqrt(np.mean(frames**2,axis=1))
    hits=np.flatnonzero(env>np.clip(np.percentile(env,80)*.095,65,480))
    for group in np.split(hits,np.where(np.diff(hits)>14)[0]+1):
        if len(group)<5:continue
        a,b=int(group[0]),int(group[-1])+1
        while a<b:
            end=b if b-a<720 else a+400+int(np.argmin(env[a+400:a+660]))
            yield a*320,end*320
            a=end

def inspect_source(v):
    p=cache(v)/'media25.json'
    if p.exists():return read(p)
    info=probe(v)
    video=next(s for s in info['streams'] if s['codec_type']=='video' and not s.get('disposition',{}).get('attached_pic'))
    if not any(s['codec_type']=='audio' for s in info['streams']):raise ValueError('没有声音轨道')
    from fractions import Fraction
    rate=round(float(Fraction(video.get('avg_frame_rate') or '30'))) if video.get('avg_frame_rate')!='0/0' else 30
    result=dict(duration=float(info['format']['duration']),rate=rate if 20<=rate<=60 else 30)
    save(p,result)
    return result

def transcribe(v, dual=False):
    meta=inspect_source(v)
    key='asr25b-'+fingerprint([APP/'model'/n for n in ('model.int8.onnx','tokens.txt')])
    if dual:
        if not (PARA/'model.int8.onnx').exists():raise ValueError('未安装复核模型，请运行 prepare_para.py 或选择单模型')
        other=key+'-'+fingerprint([PARA/n for n in ('model.int8.onnx','tokens.txt')])
    folder=cache(v)
    results=[];hits=0;count=0
    for start in range(0,math.ceil(meta['duration']),120):
        p=folder/f'{key}-{start}.json'
        q=folder/f'{other}-{start}.json' if dual else None
        count+=1
        if p.exists() and (not dual or q.exists()):
            hits+=1
            rows=read(p)
        else:
            x=sound(v,start,min(start+120,meta['duration']))
            if p.exists():rows=read(p)
            else:
                rows=[]
                for a,b in segments(x):
                    pad=3200
                    pcm=np.pad(x[a:b].astype('f')/32768,(pad,pad))
                    text,tokens,timestamps=infer(recognizer(),pcm)
                    if not re.search(r'[\w]',text):continue
                    marks=[]
                    for token,ts in zip(tokens,timestamps):
                        if token.startswith('<|'):continue
                        marks.append([round(start+max(a,min(b,a-pad+ts*16000))/16000,3),token.replace('▁','')])
                    rows.append(dict(a=start+a/16000,b=start+b/16000,raw=text,marks=marks))
                save(p,rows)
            if dual:
                checks=[]
                for row in rows:
                    a,b=[round((row[k]-start)*16000) for k in ('a','b')]
                    checks.append(infer(secondary(),x[a:b].astype('f')/32768)[0])
                save(q,checks)
        if dual:
            for row,t in zip(rows,read(q),strict=True):row['second']=t
        results.extend(rows)
        log(v.name,'识别至',round(min(start+120,meta['duration'])),'秒')
    return results,hits,count



def selected_marks(video,lines):
    """Single-source workflow: align only the final selected slices, cache raw times."""
    folder=cache(video)
    key=fingerprint([APP/'model'/n for n in ('model.int8.onnx','tokens.txt')])
    marks=[]
    for start,duration,text in lines:
        if not text:continue
        path=folder/f'align25-{key}-{start:.5f}-{duration:.5f}.json'
        if not path.exists():
            x=sound(video,start,start+duration)
            local=[]
            for offset in range(0,len(x),16000*12):
                block=x[offset:offset+16000*12]
                if len(block)<1600:continue
                _,tokens,times=infer(recognizer(),np.pad(block.astype('f')/32768,(3200,3200)))
                for word,ts in zip(tokens,times):
                    if not word.startswith('<|'):
                        local.append([round(start+offset/16000+max(0,ts-.2),3),word.replace('▁','')])
            save(path,local)
        marks.extend(read(path))
    return marks
