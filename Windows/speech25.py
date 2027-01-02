"""Local speech analysis, cached separately from editorial choices."""
from functools import lru_cache
import hashlib
import re
import math
import numpy as np
from catalog import sound,recognizer,asr_threads
from engine import APP, cache, save, read, log, probe

PARA=APP/'model'/'paraformer'
LEX=APP/'preset'/'口播词库.csv'

@lru_cache(None)
def secondary():
    import sherpa_onnx as so
    return so.OfflineRecognizer.from_paraformer(str(PARA/'model.int8.onnx'),
            str(PARA/'tokens.txt'),num_threads=asr_threads())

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

def primary_rows(x,start):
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
    return rows

def needs_review(row):
    """A heuristic, not a model confidence score."""
    from catalog import correct
    t=row['raw']
    length=max(.01,row['b']-row['a'])
    return (not row['marks'] or correct(t)!=t or len(t)/length>7.5
            or bool(re.search(r'\d|[¥￥%]|[零一二三四五六七八九十百千万两]{2,}|价格|到手|优惠|折扣|克拉|足金|纯银|镶嵌|玛瑙|玉石|珍珠|(.{2,6})\1',t)))

def cached_list(path,valid):
    if path.is_file():
        try:
            data=read(path)
            if isinstance(data,list) and valid(data):return data
        except (ValueError,OSError,TypeError,KeyError):
            pass
    return None

def block_folder(folder,start,pcm):
    # Bind the decoded PCM to its timeline offset. No video path or project data
    # is shared, and an exact path hit does not even need to invoke ffmpeg.
    link=folder/f'pcm26-{start}.json'
    digest=None
    if link.is_file():
        try:digest=read(link)
        except (OSError,ValueError):pass
    root=folder.parent/'audio26'
    if not isinstance(digest,str) or not re.fullmatch('[0-9a-f]{64}',digest) or not (root/digest).is_dir():
        digest=hashlib.sha256(pcm()).hexdigest()
        (root/digest).mkdir(exist_ok=True,parents=True)
        save(link,digest)
    return root/digest

def disposable_files(root):
    """Whitelist generated transcript files. Skip project records and links."""
    if not root.is_dir() or root.resolve()!=root.absolute():return
    def safe(p):
        return not p.is_symlink() and not getattr(p,'is_junction',lambda:False)() and p.resolve()==p.absolute()
    def scan(folder,pattern):
        for p in folder.iterdir():
            if p.is_file() and re.fullmatch(pattern,p.name) and safe(p):yield p
    names=r'asr25b-[0-9a-f]{14}(?:-[0-9a-f]{14})?-\d+(?:\.partial)?\.json'
    for directory in root.iterdir():
        if not directory.is_dir() or not safe(directory):continue
        if re.fullmatch('[0-9a-f]{16}',directory.name):
            yield from scan(directory,names+r'|pcm26-\d+\.json')
        elif directory.name=='audio26':
            for group in directory.iterdir():
                if group.is_dir() and re.fullmatch('[0-9a-f]{64}',group.name) and safe(group):
                    yield from scan(group,names)

def transcribe(v, dual=False, stats=None, progress=None):
    meta=inspect_source(v)
    key='asr25b-'+fingerprint([APP/'model'/n for n in ('model.int8.onnx','tokens.txt')])
    if dual:
        if not (PARA/'model.int8.onnx').exists():raise ValueError('未安装复核模型，请运行 prepare_para.py 或选择单模型')
        other=key+'-'+fingerprint([PARA/n for n in ('model.int8.onnx','tokens.txt')])
    folder=cache(v)
    if stats is None:stats={}
    stats.update(primary_hits=0,segments=0,reviewed=0,review_hits=0,decoded=0)
    results=[];hits=0
    starts=range(0,math.ceil(meta['duration']),120)
    for index,start in enumerate(starts,1):
        x=None
        def pcm():
            nonlocal x
            if x is None:
                x=sound(v,start,min(start+120,meta['duration']))
                stats['decoded']+=1
            return x

        name=f'{key}-{start}.json'
        def valid(data):
            return all(isinstance(r,dict) and isinstance(r['raw'],str) and
                       isinstance(r['marks'],list) and start<=r['a']<r['b']<=start+120.1 for r in data)
        # Old 2.5 blocks stay usable without migration or re-decoding.
        base=folder
        rows=cached_list(folder/name,valid)
        if rows is None:
            base=block_folder(folder,start,pcm)
            rows=cached_list(base/name,valid)
        reused=rows is not None
        if reused:
            stats['primary_hits']+=1
        else:
            rows=primary_rows(pcm(),start)
            save(base/name,rows)
        stats['segments']+=len(rows)
        if dual and rows:
            q=base/f'{other}-{start}.json'
            valid_checks=lambda data:len(data)==len(rows) and all(t is None or isinstance(t,str) for t in data)
            partial=q.with_suffix('.partial.json')
            checks=cached_list(q,valid_checks) if reused else None
            if checks is None and reused:checks=cached_list(partial,valid_checks)
            if checks is None:checks=[None]*len(rows)
            changed=False
            for i,row in enumerate(rows):
                if dual=='smart' and not needs_review(row):continue
                stats['reviewed']+=1
                if checks[i] is None:
                    a,b=[round((row[k]-start)*16000) for k in ('a','b')]
                    checks[i]=infer(secondary(),pcm()[a:b].astype('f')/32768)[0]
                    changed=True
                    save(partial,checks)
                else:stats['review_hits']+=1
                row['second']=checks[i]
            if changed and None not in checks:
                save(q,checks)
                partial.unlink(missing_ok=True)
            reused=reused and not changed
        hits+=int(reused)
        results.extend(rows)
        if progress:progress(index,len(starts),hits)
        else:log(v.name,'识别至',round(min(start+120,meta['duration'])),'秒')
    return results,hits,len(starts)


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
