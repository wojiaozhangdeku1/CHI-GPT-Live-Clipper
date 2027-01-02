import os,sys,subprocess as sp, json,time,hashlib,wave,re,shutil
from pathlib import Path
import numpy as np
APP=Path(__file__).resolve().parents[1]
TOOLS=APP/'tools'/'bin'
if (TOOLS/'ffmpeg.exe').is_file(): os.environ['PATH']=str(TOOLS)+os.pathsep+os.environ['PATH']
def call(cmd):
    r=sp.run(cmd,stdout=sp.PIPE,stderr=sp.PIPE,creationflags=sp.CREATE_NO_WINDOW)
    if r.returncode: raise RuntimeError(r.stderr.decode('utf8','replace')[-900:])
    return r.stdout
def probe(v):
    return json.loads(call(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(v)]))
def save(p,data):
    from uuid import uuid4
    tmp=p.with_name(p.name+'.'+uuid4().hex+'.tmp')
    try:
        tmp.write_text(json.dumps(data,ensure_ascii=False,indent=1),encoding='utf8')
        tmp.replace(p)
    finally:
        tmp.unlink(missing_ok=True)
def read(p): return json.loads(p.read_text(encoding='utf8'))
def cache(v):
    k=hashlib.sha256(f'{v.resolve()}-{v.stat().st_size}-{v.stat().st_mtime_ns}'.encode()).hexdigest()[:16]
    p=APP/'cache'/k
    p.mkdir(parents=True,exist_ok=True)
    return p
def log(*args): print(*args,flush=True)
def audio(v,p):
    if (p/'audio.wav').exists():return
    call(['ffmpeg','-v','error','-y','-i',str(v),'-vn','-ac','1','-ar','16000',str(p/'tmp.wav')])
    (p/'tmp.wav').replace(p/'audio.wav')
def transcribe(v):
    start=time.time()
    p=cache(v)
    path=p/'words.json'
    if path.exists():return read(path)
    audio(v,p)
    log('音频就绪',round(time.time()-start,1))
    import sherpa_onnx as so
    rec=so.OfflineRecognizer.from_sense_voice(str(APP/'model/model.int8.onnx'),str(APP/'model/tokens.txt'),num_threads=4,language='zh',use_itn=True)
    with wave.open(str(p/'audio.wav'),'rb') as f:
        samples=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2')
    # Silence runs, 20 ms blocks. Merge syllables and cut long turns at low energy.
    energy=np.abs(samples[:len(samples)//320*320].reshape(-1,320).astype('f')).mean(axis=1)
    th=np.clip(np.percentile(energy,77)*.11,90,440)
    idx=np.nonzero(energy>th)[0]
    chunks=[]
    for run in np.split(idx,np.where(np.diff(idx)>10)[0]+1):
        if len(run)<5:continue
        a,b=int(run[0]),int(run[-1])+1
        while b-a>540:
            mid=int(np.argmin(energy[a+290:a+520]))+a+290
            chunks.append((a,mid));a=mid
        chunks.append((a,b))
    resume=p/'partial.json'
    rows=read(resume) if resume.exists() else []
    for i in range(len(rows),len(chunks)):
        a,b=chunks[i]
        s=rec.create_stream()
        x=samples[max(0,a-6)*320:(b+7)*320].astype('f')/32768
        s.accept_waveform(16000,np.pad(x,(1600,3200)))
        rec.decode_stream(s)
        txt=re.sub('<[|].*?[|]>','',s.result.text).strip()
        rows.append([max(0,a-5)/50,(b+5)/50,txt])
        if i%80==0:
            save(resume,rows)
            log('语音识别',i+1,'/',len(chunks),round(time.time()-start,1))
    save(path,rows)
    del samples
    (p/'audio.wav').unlink(missing_ok=True)
    resume.unlink(missing_ok=True)
    log('识别完成',round(time.time()-start,1))
    return rows
def sample(v):
    st=time.time();p=cache(v)
    out=p/'frames.bin'
    if not out.exists():
        tmp=p/'tmp.bin'
        call(['ffmpeg','-v','error','-y','-skip_frame','nokey','-i',str(v),'-an','-vf','fps=1/2,scale=108:160','-pix_fmt','rgb24','-f','rawvideo',str(tmp)])
        tmp.replace(out)
    log('画面采样完成',round(time.time()-st,1))
    return np.memmap(out,'uint8','r').reshape(-1,160,108,3)

