from select_clips import *
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from okut import draft as d
def analyze(v):
    t=time.time()
    p=cache(v)
    info=probe(v)
    if not any(s['codec_type']=='audio' for s in info['streams']):raise ValueError('录像没有音轨，无法核对商品口播。')
    with ThreadPoolExecutor(1) as pool:
        frames=pool.submit(sample,v)
        rows=transcribe(v)
        clips=choose(rows,frames.result())
    save(p/'candidates.json',clips)
    log('候选',len(clips),'耗时',round(time.time()-t,1),'秒')
    return clips
def export(v,out,clips):
    t=time.time()
    info=probe(v)
    stream=next(x for x in info['streams'] if x['codec_type']=='video' and not x['disposition']['attached_pic'])
    rate=Fraction(stream['avg_frame_rate'] if stream['avg_frame_rate']!='0/0' else stream['r_frame_rate'])
    step=round(d.SCALE/rate)
    meta=dict(mediaKind='video',hasAudio=True,duration=round(float(info['format']['duration'])*d.SCALE),
              canvas=dict(width=stream['width'],height=stream['height'],frameTicks=step))
    nv=True
    for item in clips:
        cuts=item['cuts']
        if not cuts:continue
        name=re.sub(r'[\\/:*?"<>|\x00-\x1f]','_',item['name'])[:60].strip('. ')
        name=f"{item['id']:02d}-"+name
        log('正在导出',name)
        dest=out/'单条'/(name+'.mp4')
        draft=out/'工程'/(name+'.json')
        dest.parent.mkdir(parents=True,exist_ok=True)
        draft.parent.mkdir(exist_ok=True)
        if dest.exists() or draft.exists():raise ValueError('目标已存在，请换一个输出目录。')
        project=d.new_draft()
        project['name']=name
        m=d.add_media(project,v,meta)
        cmd=['ffmpeg','-nostdin','-v','error','-y']; graph=[];pairs=''
        for i,(a,b,txt) in enumerate(cuts):
            if PRICE.search(clean(txt)):raise ValueError('发现价格关键词，已拦截 '+txt)
            start=round(a*rate);n=round(b*rate)-start
            if n<1:raise ValueError('无效切点')
            silent=txt=='【静音展示】'
            d.append_clip(project,m['id'],include_audio=not silent,source_start=start*step,length=n*step)
            dur=float(n/rate)
            cmd+=['-ss',str(float(start/rate)),'-t',str(dur),'-i',str(v)]
            graph+=[f'[{i}:V:0]setpts=PTS-STARTPTS,fps={rate},setsar=1[v{i}]',f'[{i}:a:0]asetpts=PTS-STARTPTS,aresample=48000,volume={0 if silent else 1},apad,atrim=duration={dur},afade=t=in:d=0.018,afade=t=out:st={max(0,dur-.025)}:d=0.024[a{i}]']
            pairs+=f'[v{i}][a{i}]'
        if not 18*d.SCALE<d.duration(project)<=60*d.SCALE:raise ValueError(name+' 时长越界')
        graph.append(pairs+f'concat=n={len(cuts)}:v=1:a=1[vo][ao]')
        cmd+=['-filter_complex_threads','3','-filter_complex',';'.join(graph),'-map','[vo]','-map','[ao]']
        tmp=out/(name+'.part.mp4')
        tail=['-pix_fmt','yuv420p','-c:a','aac','-b:a','128k','-movflags','+faststart','-t','59.96',str(tmp)]
        try:
            if nv:
                try:call(cmd+['-c:v','h264_nvenc','-preset','p4','-b:v','8M']+tail)
                except RuntimeError:
                    log('硬件编码不可用，切换 CPU');nv=False
            if not nv:call(cmd+['-c:v','libx264','-preset','veryfast','-crf','18']+tail)
            check=probe(tmp)
            sec=float(check['format']['duration'])
            if not 18<sec<=60 or abs(sec-d.duration(project)/d.SCALE)>.3 or not any(s['codec_type']=='audio' for s in check['streams']):raise RuntimeError('导出校验失败 '+name)
            d.save_draft(project,draft)
            d.load_draft(draft)
            tmp.replace(dest)
            log('已校验',name,round(sec,2),'秒')
        finally:tmp.unlink(missing_ok=True)
    log('导出完成',round(time.time()-t,1),'秒')
if __name__=='__main__':
    v=Path(sys.argv[2]).resolve()
    if sys.argv[1]=='scan':analyze(v)
    else:export(v,Path(sys.argv[3]),read(Path(sys.argv[4])))
