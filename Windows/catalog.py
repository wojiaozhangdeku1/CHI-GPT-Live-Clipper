"""Offline stills, shot windows and persistent selection IDs."""
from engine import APP, Path, cache, save, read, log, probe, np, sp
from PySide6.QtGui import QImage
import base64, html, re, subprocess, time, os
from collections import Counter
from functools import lru_cache

PRESET=APP/'preset'
def stamp(t):
    s=int(t)
    return f'{s//3600:02}:{s//60%60:02}:{s%60:02}'

def thumbnails(v):
    # Keep only keyframes. A common 3 s clock also handles variable frame rate.
    cmd=['ffmpeg','-nostdin','-loglevel','error','-skip_frame','nokey','-i',str(v),
         '-an','-vf','fps=1/3,scale=360:640','-q:v','4','-c:v','mjpeg','-f','image2pipe','-']
    with sp.Popen(cmd,stdout=sp.PIPE,creationflags=sp.CREATE_NO_WINDOW) as proc:
        buf=b''
        try:
            while True:
                block=proc.stdout.read(131072)
                if not block:break
                buf+=block
                while b'\xff\xd9' in buf:
                    jpg,buf=buf.split(b'\xff\xd9',1)
                    jpg+=b'\xff\xd9'
                    im=QImage.fromData(jpg).scaled(144,256).convertToFormat(QImage.Format_RGB888)
                    if im.isNull():raise ValueError('读取缩略图失败')
                    yield jpg,np.frombuffer(im.constBits(),np.uint8).reshape(256,144,3).copy()
            if proc.wait():raise RuntimeError('无法读取视频关键帧')
        finally:
            if proc.poll() is None:proc.kill()

def features(im):
    roi=im[59:190,10:135].astype('i2')
    r,g,b=roi[::3,::3].transpose(2,0,1)
    skin=((r>100)&(r-g>19)&(r-b>24)&(g>b-19)).mean()
    green=((g>r-4)&(g>b+14)&(g>48)).mean()
    center=roi[27:109,22:106]
    edge=np.abs(np.diff(center,axis=0)).mean()+np.abs(np.diff(center,axis=1)).mean()
    return skin>.46 and green<.035, float(edge), center[::5,::5,::2].copy()

def detect(frames,p):
    shots=[]
    group=[]
    def emit():
        if len(group)<3:return
        # Avoid selecting two near-identical frames or a shot change at an edge.
        middle=group[1:-1] if len(group)>5 else group
        a=max(middle,key=lambda x:x[1])
        options=[x for x in middle if abs(x[0]-a[0])>=max(3,(middle[-1][0]-middle[0][0])*.23)]
        b=max(options,key=lambda x:x[1]+min(6,np.abs(x[2]-a[2]).mean()/4))
        pair=sorted([a,b],key=lambda x:x[0])
        for t,_,_,jpg in pair:(p/f'{t}.jpg').write_bytes(jpg)
        shots.append(dict(span=[group[0][0],group[-1][0]+3],times=[x[0] for x in pair]))
    n=0
    for n,(jpg,im) in enumerate(frames,1):
        t=(n-1)*3
        if n%600==0:log('已扫描至',stamp(t),'特写',len(shots))
        hit,edge,small=features(im)
        if not hit:continue
        if group and (t-group[-1][0]>9 or t-group[0][0]>=180):
            emit();group=[]
        group.append((t,edge,small,jpg))
    emit()
    if n==0:raise ValueError('未读到画面')
    return shots

def asr_threads():
    # Leave room for the UI and decoding on small machines.
    return min(4, max(1, (os.cpu_count() or 2) - 1))

@lru_cache(None)
def recognizer():
    import sherpa_onnx as so
    return so.OfflineRecognizer.from_sense_voice(str(APP/'model/model.int8.onnx'),
        str(APP/'model/tokens.txt'),num_threads=asr_threads(),language='zh',use_itn=True)

def decode(samples):
    rec=recognizer()
    stream=rec.create_stream()
    stream.accept_waveform(16000,np.pad(samples.astype('f')/32768,(1600,3200)))
    rec.decode_stream(stream)
    return re.sub('<[|].*?[|]>','',stream.result.text).strip()

def sound(v,a,b):
    from engine import call
    return np.frombuffer(call(['ffmpeg','-v','error','-nostdin','-ss',str(max(0,a)),'-t',str(b-a),
        '-i',str(v),'-vn','-af','aresample=16000:async=1:first_pts=0','-ac','1','-f','s16le','-']),'<i2')

def correct(txt):
    from captions25 import lexicon
    for k,v in vocab().items():txt=txt.replace(k,v)
    for k,v in lexicon().items():txt=txt.replace(k,v)
    return re.sub('彩金镶嵌(?=的?(?:宝石|水晶|锆石|小花))','彩晶镶嵌',txt) if '彩晶' in txt else txt

@lru_cache(None)
def vocab():return read(PRESET/'珠宝词库.json')

def title(t):
    def top(pattern):
        matches=Counter(re.findall(pattern,t))
        return matches.most_common(1)[0][0] if matches else ''
    gem=top('红宝石|蓝宝石|海蓝宝|绿松石|蓝松|母贝|黄水晶|紫水晶|水晶|红玛瑙|南红|珍珠|祖母绿(?!型|形|切割)|澳白|和田玉|琥珀|碧玺|翡翠|石榴石|橄榄石|蓝晶石|托帕石|欧泊|钻石|小羊|飞燕')
    kind=top('耳钉|耳环|耳饰|耳坠|戒指|排戒|项链|吊坠|手链|手串|手绳|手镯|胸针')
    return gem+kind or '商品特写'

def make_index(v):
    folder=cache(v);p=folder/'stills';p.mkdir(exist_ok=True)
    index=folder/'catalog.json'
    if index.exists():return read(index)
    info=probe(v);duration=float(info['format']['duration'])
    state=folder/'shots-v2.json'
    if not state.exists():
        log('本地提取商品特写',stamp(duration))
        shots=detect(thumbnails(v),p)
        save(state,shots)
    shots=read(state)
    if not shots:raise ValueError('未找到足够长的商品特写，请检查录像或使用原声粗剪模式')
    has_audio=any(x['codec_type']=='audio' for x in info['streams'])
    for i,item in enumerate(shots,1):
        if 'name' in item:continue
        a,b=item['span']
        label=''
        if has_audio:
            start=max(0,a-3)
            label=title(correct(decode(sound(v,start,min(start+16,duration)))))
        item.update(id=i,name=label or '商品特写')
        if i%10==0:
            save(state,shots);log('本地识别品类',i,'/',len(shots))
    data=dict(recording=folder.name,duration=duration,items=shots,source=str(v))
    save(index,data)
    return data


def page(v,out):
    data=make_index(v)
    if data['recording']!=cache(v).name:raise ValueError('录像与选品资料不一致')
    cards=[]
    for row in data['items']:
        name=html.escape(row['name'])
        num=f"{row['id']:03d}"
        hours=','.join(str(t//3600) for t in row['times'])
        cards.append(f'<article data-name="{name}" data-hour="{hours}"><section>')
        for t in row['times']:
            img=cache(v)/'stills'/f'{t}.jpg'
            raw=img.read_bytes()
            if not raw.startswith(b'\xff\xd8'):raise ValueError('截图读取失败 '+num)
            url=base64.b64encode(raw).decode()
            cards.append(f'<figure><img loading="lazy" alt="{name}" src="data:image/jpeg;base64,{url}"><time>{stamp(t)}</time></figure>')
        cards.append(f'</section><label><b>{num}</b>{name}<input type=checkbox value="{num}"></label></article>')
    template=(PRESET/'selector.html').read_text(encoding='utf8')
    hours=''.join(f'<option value="{h}">{h:02} 时段</option>' for h in range(1+int(data['duration']//3600)))
    body=template.replace('__HOURS__',hours).replace('__COUNT__',str(len(data['items']))).replace('__KEY__',data['recording']).replace('__CARDS__',''.join(cards)).replace('__SOURCE__',html.escape(v.stem)+' · '+stamp(data['duration']))
    out.mkdir(parents=True,exist_ok=True)
    tmp=out/'截图选品.tmp'
    tmp.write_text(body,encoding='utf8')
    tmp.replace(out/'截图选品.html')
    log('选品页就绪',len(data['items']),'组，等待选号')

def selection(data,text):
    prefix=re.match(r'^CHI-([0-9a-f]{16})\s+',text.strip())
    if prefix and prefix[1]!=data['recording']:raise ValueError('选品编号来自另一条录像')
    rest=text.strip()[prefix.end() if prefix else 0:]
    rest=re.sub(r'^(?:精剪|剪辑)\s*','',rest)
    if not re.fullmatch(r'\d+(?:[、,，\s]+\d+)*',rest):raise ValueError('请粘贴选品页复制的编号，或输入 002、003')
    keys=list(dict.fromkeys(map(int,re.findall(r'\d+',rest))))
    by_id={x['id']:x for x in data['items']}
    if any(k not in by_id for k in keys):raise ValueError('有编号不在本场选品页中')
    return [by_id[k] for k in keys]
