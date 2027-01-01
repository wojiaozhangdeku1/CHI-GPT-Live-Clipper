"""Pick by ID, transcribe only selected windows and export on this PC."""
from catalog import *
import timelines
from jianying import options, export_draft
from engine import call
from select_clips import CHAT, INFO, PRICE, PRODUCT, WEAR, clean
import shutil, sys, math, json, difflib, tempfile
from datetime import datetime
from fractions import Fraction

def transcribe_window(v,a,b):
    memo=cache(v)/f'voice-{a}-{b}.json'
    if memo.exists():return read(memo)
    x=sound(v,a,b)
    if len(x)<320:return []
    en=np.abs(x[:len(x)//320*320].reshape(-1,320).astype('f')).mean(axis=1)
    ix=np.flatnonzero(en>np.clip(np.percentile(en,77)*.105,65,400))
    rows=[]
    for run in np.split(ix,np.where(np.diff(ix)>10)[0]+1):
        if len(run)<6:continue
        l,r=int(run[0]),int(run[-1])+1
        while l<r:
            m=r if r-l<435 else l+225+int(np.argmin(en[l+225:l+410]))
            txt=decode(x[max(0,l-5)*320:(m+5)*320])
            rows.append([round(a+l/50,2),round(a+m/50,2),txt])
            l=m
    save(memo,rows)
    return rows

def windows(data,item):
    a,b=item['span']
    around=[(a,b)]
    for t in item['times']:
        if a-4<=t<=b+8:continue
        alt=next((r['span'] for r in data['items'] if r['span'][0]<=t<r['span'][1]),[t-9,t+10])
        around.append(alt)
    return sorted(set((max(0,int(lo)-12),min(int(data['duration']),int(hi)+36)) for lo,hi in around))

def prepare(v,data,items):
    for item in items:
        log('识别选中商品',item['id'],item['name'])
        for a,b in windows(data,item):transcribe_window(v,a,b)


# Only descriptive speech can enter a finished clip. Never pad with rejected audio.
SELL=re.compile(r'满减|立省|返利|降了|免单|秒杀|半折|打折|特惠|抵用|补差|库存|满送|加购|省钱|优惠|便宜|打包|补贴|划算|打骨折|尾款|预售|福利|实付|一折|限时|秒掉|包邮|包运|抢购|促销|直降|到手|领券|随单|不贵|白菜|标错|清仓|便宜|亏本|买|卖|拍|到手|库存|工费|补货|售罄|不贵|米粒价|单子|这一单|几单|一单|多少|报名|购物|抢|礼品|满赠|加赠|赠品|出单|安排|回购|便[宜意]|实惠|折扣|打骨|返场|标的|小[百千]|中[百千]|大[百千]|[折卷券]|三位数|四位数|五位数|下方|刷新|姐妹|宝宝|宝贝|解说|点单|直播|弹一下|后台|等等|等会|过掉|最后一|点关注|好不好|是不是|我找|这一个啊|这个呢|送给|刷屏|扣一|小黄车|福利|性价比|没了|开了个|只要|才要|才给|清货|返现|低至|套餐|[¥￥$]|刀乐')
def unsafe(t):
    # Exempt a classifier only when a stone or a worn item is explicit.
    t=re.sub(r'每一块(?=(?:的)?(?:宝石|玉料|玉石|玛瑙))|(?<=胸口的)这一块(?=呢|就是|是)', '这件', t)
    # Remove only unambiguous material and size expressions before testing numeric offers.
    x=re.sub(r'(?i)(?<!\d)(?:s?925(?=银|純银|纯银)|18k|24k|(?:\d+(?:\.\d+)?)(?:克拉|毫米|厘米|圈口|颗|珠|圈))','材质',t)
    x=re.sub(r'\s+','',x)
    return bool(PRICE.search(clean(x)) or SELL.search(x) or re.search(
        r'\d{2}|[一二三四五六七八九两零幺]{3,}|[九八七六五四三二一]十[一二三四五六七八九]|[才仅][一二三四五六七八九十\d]|[一二三四五六七八九十\d]米(?!粒)|[一二三四五六七八九十\d]个?[Ww万]|[零一二三四五六七八九十\d]点[零一二三四五六七八九\d]折',x))

KINDS=('耳钉|耳坠|耳环|耳饰|上耳','排戒|戒指|戒圈|圈口','吊坠|项链|颈链|毛衣链','手链|手镯|手串|手绳|手围')
def kinds(txt):return {i for i,x in enumerate(KINDS) if re.search(x,txt)}
def pieces(txt):
    txt=re.sub(r'^[嗯呃啊哦哎唉，。、\s]+|[呢呀嘛吧啊哦嗯呃，。？！、\s]+$','',txt)
    result=[]
    for t in re.split(r'[，。？！、；\s]+',txt):
        if not t:continue
        if result and len(t)+len(result[-1])<=10:result[-1]+=' '+t
        else:result.append(t)
    if len(result)>1 and len(result[-1])<=2 and len(result[-2])<10:result[-2:]=[' '.join(result[-2:])]
    parts=[]
    for t in result:
        while len(t)>12:
            mid=min(11,round(len(t)/math.ceil(len(t)/11)))
            points=[m.start() for m in re.finditer(r'贴合|都是|上耳|带有|然后|而且|非常|特别|我们|就是|还有|这个|更加|也是|上面|所以|天然|因为|做了|它的|比较|这种|可以|给大家|你看|用的',t) if 4<=m.start()<=min(len(t)-4,12)]
            n=min(points,key=lambda i:abs(i-mid)) if points else mid
            for match in re.finditer('设计款|飞燕|小燕子|燕子|耳钉|吊坠|手链|水晶|光泽|红玛瑙|海蓝宝|蓝宝石|红宝石|祖母绿|珠光|镶嵌|珍珠|宝石|通勤|戒指|天然|纯银|精致|特别|漂亮|佩戴|绿松石|小羊|石榴石|颜色|圆润|镂空|水滴|好看|馒头戒|切割|镀金|这种|葡萄叶|上手|银镶|耳垂|立体|灵动',t):
                if match.start()<n<match.end():n=match.end() if match.end()<=12 else match.start()
            while n<12 and re.search('[a-zA-Z0-9.]',t[n-1]) and re.search('[a-zA-Z0-9.]',t[n]):n+=1
            parts.append(t[:n].strip());t=t[n:].strip()
        if t:parts.append(t)
    # Avoid flashing isolated filler syllables or very short lines.
    merged=[]
    for part in parts:
        if merged and len(merged[-1])+len(part)<=11:merged[-1]+=part
        else:merged.append(part)
    return merged

def plan(v,data,item):
    lo,hi=item['span'];anchors=item['times']
    selected=[];rejected=[];spoken=[];flags=[]
    subject=kinds(item['name'])
    for a,b in windows(data,item):
        rows=transcribe_window(v,a,b)
        for j,(s,e,raw) in enumerate(rows):
            t=correct(raw)
            spoken.append((s,e,raw))
            if unsafe(raw) or unsafe(t):
                rejected.append((s,e));continue
            if CHAT.search(t) or re.search(r'[?？]|[a-zA-Z]{4,}|(天接|简妹|寓意的搭配也好|非常漂亮的一颗。|颜色的这种浓郁|颜色更浓|黄塔金|日招|上面的风层|喜欢吗|日招|黄塔金|外绒|利落减|纯面的|飞宴|麻茫|红花坊|明星|其他的款式|别的款式|这一款啊|其他的|想看|给大家来看|伊莎|上班自行|无合|上面的风层|去盖|其他直播|给大家上|去选它|什么|几号|多少钱|如何|直播间|收到|宝子|链接|等一下|你要|有没有|讲过|再看看|帮我|专场|评论|我看|看下|上一个|下一个|前面那|不要|是不是|现在|这件|切换|工厂|推荐|谢谢|通知|好吧|我给你找|私信|点开|给大家看一下|好不|喜不喜欢)',t):continue
            if subject and kinds(t) and not subject.intersection(kinds(t)):continue
            desc=INFO.search(t) or WEAR.search(t) or re.search('小冰糖|水果硬糖|上班|利落|简洁|好搭|知性|光泽|花纹|花朵|干净|丝滑|清透|纯净|温暖|温柔|实物|圆度|厚度|明亮|可爱|喜庆|日常|通勤|正反|细节|蝴蝶|卷卷|造型|精致|俏皮|非常好|简洁|漂亮|珠光|质感|小燕子|大方|气质|淡水|银的|瓷度|很美|净体|软糯|很帅|显大|贴合|圆圆|优雅|高级|显手|显瘦|上班|叠戴|清爽|精巧|延长链',t)
            if not (desc or PRODUCT.search(t) or re.search('925|金灿灿|天然|精细|项圈|糖果|可爱|小卷羊|手工|小金币|温润',t)):continue
            if re.fullmatch('这个款式|而且这对耳钉|颜色也很|这种玛瑙玉石|这款小贝燕的耳钉|一个手串叠在呀|玉雕工艺你看|好看|这种颜色|款式这应接是|财宝镶嵌',clean(t)):continue
            if e-s<.72 or len(clean(t))<3 or len(clean(t))>8.5*(e-s):continue
            if re.search(r'(一个|就是|这个|那个|一种|都是|然后|因为|而且|特别|但是|整个|比较|非常|给大家|也是|还有|这种|我们|可以|做了|的话|如果|只有|还是|做到|用到|去看|一些的)[。啊，\s]*$',t):continue
            dist=min(abs((s+e)/2-h) for h in anchors)
            inside=lo-3<=s<=hi or dist<10
            if not inside and not (WEAR.search(t) or re.search('上班|干练|利落|贴合|知性|通勤|俏皮|减龄',t) or (dist<24 and desc)):continue
            if s>hi+7 and not inside and not WEAR.search(t) and not re.search('上班|干练|利落|贴合|知性|通勤|俏皮|减龄',t) and not subject.intersection(kinds(t)):continue
            prev=rows[j-1][1] if j else a
            nxt=rows[j+1][0] if j+1<len(rows) else b
            if (s-prev<.18 and j and unsafe(rows[j-1][2])) or (nxt-e<.18 and j+1<len(rows) and unsafe(rows[j+1][2])):continue
            begin=s-min(.09,max(0,(s-prev)*.4));end=e+min(.13,max(0,(nxt-e)*.4))
            score=3*bool(desc)+2*bool(PRODUCT.search(t))+3*bool(WEAR.search(t))+2*inside-min(dist,70)/40+min(e-s,4)/3
            selected.append((score,round(begin,3),round(end,3),t))
    cuts=[];total=0
    for score,s,e,t in sorted(selected,reverse=True):
        if total+e-s>40 or any(s<y and e>x for x,y,_ in cuts):continue
        if any(difflib.SequenceMatcher(None,clean(t),clean(u)).ratio()>.66 or clean(t) in clean(u) for _,_,u in cuts):continue
        if any(s<y+.025 and e>x-.025 for x,y in rejected):continue
        cuts.append((s,e,t));total+=e-s
    cuts.sort()
    # End on an unused, verified close-up from this card, never on a different product.
    if 15.4<total<18.6:
        for t in sorted({u+delta for u in anchors for delta in (0,-1.5,1.5,3,-3)},reverse=True):
            left=max(lo,t-1.44);right=left+3
            if lo<=t<=hi and right<=hi and not any(left<y and right>x for x,y,_ in cuts):
                cuts.append((left,right,''));total+=3;break
    if item['name']=='商品特写':
        if title(''.join(t for _,_,t in cuts))=='商品特写':flags.append('请核对品名')
    if not any(lo-1<s<hi and t for s,_,t in cuts):flags.append('缺少特写口播')
    if any(re.search('S9251|满箱|防水晶|马背|彩金镶嵌|银响|金香|母辈|米香|停体|飞宴|银销|背燕|黑燕|锅血|原矿送|恒宝|小飞叶|小贝鸭|小黑仙',t) for _,_,t in cuts):flags.append('术语待校对')
    if not 18.1<total<59.7:flags.append('时长不合规或有效口播不足')
    return dict(id=item['id'],name=item['name'],cuts=cuts,seconds=round(total,2),flags=flags,blocked=len(rejected),context=spoken)


def subtitles(lines,srt,ass):
    template=(PRESET/'style.ass').read_text(encoding='utf-8-sig')
    header=template.split('Dialogue:')[0]
    if not (PRESET/'fonts/Heavy.otf').is_file():
        header=header.replace('Source Han Sans CN Heavy','Microsoft YaHei').replace('&H500D0909,0,','&H500D0909,-1,')
    styles=[line.split(',,0,0,0,,')[1].split('}')[0]+'}' for line in template.splitlines() if line.startswith('Dialogue:')][:2]
    body=[];plain=[];clock=0;captions=[]
    for start,duration,t in lines:
        bits=pieces(re.sub(r'[{}\\\r\n]','',t))
        size=sum(map(len,bits))
        if bits and duration/len(bits)<.55:raise ValueError('字幕过密，请复核')
        pos=clock
        for bit in bits:
            end=pos+.48+(duration-.48*len(bits))*len(bit)/size
            for z,fmt in enumerate(styles):
                body.append(f'Dialogue: {z},0:00:{pos:05.2f},0:00:{end:05.2f},Main,,0,0,0,,{fmt}{bit}\n')
            plain.append(f'{len(plain)+1}\n00:00:{pos:06.3f} --> 00:00:{end:06.3f}\n{bit}\n\n'.replace('.',',',2))
            captions.append((pos,end,bit))
            pos=end
        clock+=duration
    if not plain or len(styles)!=2:raise ValueError('缺少字幕或字体样式')
    ass.write_text(header+''.join(body),encoding='utf8')
    srt.write_text(''.join(plain),encoding='utf-8-sig')

    return captions

def loudness(args,pcm=None):
    r=sp.run(['ffmpeg','-nostdin','-hide_banner',*args,'-vn','-af','ebur128=peak=true','-f','null','-'],input=pcm,stderr=sp.PIPE,creationflags=sp.CREATE_NO_WINDOW)
    logtext=r.stderr.decode(errors='ignore')
    if r.returncode:raise RuntimeError(logtext[-400:])
    return tuple(float(re.findall(p,logtext)[-1]) for p in (r'I:\s+(-?[\d.]+) LUFS',r'Peak:\s+(-?[\d.]+) dBFS'))

def render(v,plan,out,rate,opts=None):
    opts=opts or options([])[0]
    name=f"{plan['id']:03d}-"+re.sub(r'[\\/:*?"<>|]','_',plan['name'])[:45]
    cmd=['ffmpeg','-nostdin','-y','-v','error']
    graph=[];lines=[];voice=[]
    for k,(a,b,t) in enumerate(plan['cuts']):
        if t and (unsafe(t) or unsafe(correct(t))):raise ValueError('价格复核未通过')
        first=round(a*rate);frames=round(b*rate)-first
        start=first/rate;dur=frames/rate
        if frames<1:raise ValueError('无效切点')
        if t and opts.format!="draft":voice.append(sound(v,start,start+dur))
        lines.append((start,dur,t))
        cmd+=['-threads','2','-ss',str(start),'-t',str(dur+.15),'-i',str(v)]
        graph.extend([f'[{k}:v]fps={rate}:start_time=0,scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,tpad=stop_mode=clone:stop_duration=0.25,trim=end_frame={frames},setpts=N/{rate}/TB[v{k}]',
            f'[{k}:a]aresample=48000:async=1:first_pts=0,aformat=channel_layouts=mono,apad,atrim=duration={dur},asetpts=PTS-STARTPTS,volume={int(bool(t))},afade=t=in:d=0.012,afade=t=out:st={dur-.025}:d=0.024[a{k}]'])
    total=sum(d for _,d,_ in lines)
    if not 18<total<59.95:raise ValueError('时长不合规')
    style=getattr(opts,'style',None)
    if style:
        from captions25 import make_caps,highlights,styled_files
        from speech25 import selected_marks
        marks=opts.marks if hasattr(opts,'marks') else selected_marks(v,lines)
        caps,matched=make_caps(lines,marks,style)
        if not caps:raise ValueError('缺少字幕')
        plan.update(captions=caps,aligned=matched)
        points=highlights(caps) if opts.points else []
        plan['points']=points
    if opts.format!='mp4':
        with tempfile.TemporaryDirectory(dir=out) as scratch:
            captions=caps if style else subtitles(lines,Path(scratch)/'temp.srt',Path(scratch)/'temp.ass')
        plan['draft']=export_draft(v,out,name,lines,rate,captions,opts,PRESET/'music.mp3')
        plan['seconds']=round(total,2)
        if opts.format=='draft':return
    db,_=loudness(['-f','s16le','-ar','16000','-ac','1','-i','-'],np.concatenate(voice).tobytes())
    gain=-18.24-db
    if not -22<gain<32:raise ValueError('口播音量异常')
    n=len(lines)
    music=PRESET/'music.mp3'
    if music.is_file():
        cmd+=['-stream_loop','-1','-i',str(music)]
    else:
        cmd+=['-f','lavfi','-i',f'anullsrc=r=48000:cl=stereo:d={total+.1}']
    graph.extend([''.join(f'[v{k}][a{k}]' for k in range(n))+f'concat=n={n}:v=1:a=1[v][a]',
        '[v]ass=subtitle.ass:fontsdir=fonts[vid]',
        f'[a]pan=stereo|c0=c0|c1=c0,volume={gain}dB[voice]',
        f'[{n}:a]atrim=start=0.025:end={total+.05},asetpts=PTS-STARTPTS,aresample=48000,volume=-15.88dB,afade=t=out:st={total-1.1}:d=1.07[bg]',
        '[voice][bg]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.74:attack=5:release=80:level=false:latency=true[mix]'])
    with tempfile.TemporaryDirectory(dir=out) as td:
        td=Path(td)
        ass=td/'subtitle.ass';srt=td/'subtitle.srt';tmp=td/'result.mp4'
        if style:styled_files(caps,style,points,srt,ass)
        else:subtitles(lines,srt,ass)
        # Relative filter paths avoid quoting a Windows drive letter in libass.

        (td/'fonts').mkdir()
        font=PRESET/'fonts/Heavy.otf'
        if font.is_file():shutil.copy2(font,td/'fonts')

        cmd+=['-filter_complex_threads','4','-filter_complex',';'.join(graph),'-map','[vid]','-map','[mix]']
        for enc in (['h264_nvenc','-preset','p5','-b:v','12M'],['libx264','-preset','veryfast','-crf','18']):
            r=sp.run(cmd+['-c:v',*enc,'-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+faststart',str(tmp)],cwd=td,stderr=sp.PIPE,creationflags=sp.CREATE_NO_WINDOW)
            if not r.returncode:break
        if r.returncode:raise RuntimeError(r.stderr.decode(errors='replace')[-400:])
        streams=probe(tmp)['streams']
        if len(streams)!=2 or any(abs(float(x['duration'])-total)>.12 for x in streams) or streams[1].get('channels')!=2:raise ValueError('音画校验异常')
        lu,pk=loudness(['-i',str(tmp)])
        # Correct channel-layout differences without re-encoding the video.
        if not music.is_file() and 1.0<abs(lu+15.6)<6 and pk-15.6-lu<-0.8:
            adjusted=td/'adjusted.mp4'
            call(['ffmpeg','-nostdin','-v','error','-i',str(tmp),'-c:v','copy',
                  '-af',f'volume={-15.6-lu}dB','-c:a','aac','-b:a','192k','-movflags','+faststart',str(adjusted)])
            tmp=adjusted
            lu,pk=loudness(['-i',str(tmp)])
        if abs(lu+15.6)>1.7 or pk>-.5:raise ValueError(f'音量异常 {lu} LUFS / {pk} dB')
        plan.update(lufs=lu,peak=pk,seconds=round(total,2))
        for sub in ('精剪成片','精剪字幕'):(out/sub).mkdir(exist_ok=True)
        srt.replace(out/'精剪字幕'/(name+'.srt'))
        tmp.replace(out/'精剪成片'/(name+'.mp4'))

def reviewed(v,data,item,path):
    # A review consists only of explicit source ranges, text and the original ID.
    row=read(path)
    if row.get('recording')!=data['recording'] or row['id']!=item['id']:
        raise ValueError('复核文件与本场编号不匹配')
    c=row['cuts']
    if not 1<=len(c)<=30:raise ValueError('复核选句数量异常')
    for a,b,t in c:
        if not 0<=a<b<=data['duration'] or b-a>59.9:raise ValueError('切点超出原片')
        if not isinstance(t,str) or (not t and b-a>4.01):raise ValueError('单个静音展示请控制在4秒以内')
        if not any(x-12<=a and b<=y+12 for x,y in windows(data,item)):raise ValueError('切点不在对应商品窗口内')
        if unsafe(t):raise ValueError('价格复核未通过')
    return dict(id=item['id'],name=row.get('name') or item['name'],cuts=c,flags=[],reviewed=True)

def batch(v,out,ids,review=None,opts=None):
    idx=cache(v)/'catalog.json'
    if not idx.exists():raise ValueError('请先生成本场截图选品页')
    data=read(idx)
    if data['recording']!=cache(v).name:raise ValueError('选品资料不匹配')
    items=selection(data,ids)
    info=probe(v)
    if not any(x['codec_type']=='audio' for x in info['streams']):raise ValueError('原片无音轨')
    video=next(x for x in info['streams'] if x['codec_type']=='video' and not x['disposition']['attached_pic'])
    rate=round(float(Fraction(video['r_frame_rate']))) if video['r_frame_rate']!='0/0' else 30
    if not 20<=rate<=60:rate=30
    out.mkdir(parents=True,exist_ok=False)
    timelines.prepare(opts,out,len(items))
    report=[];ok=0
    for item in items:
        log('正在精剪',item['id'],item['name'])
        result=dict(id=item['id'],name=item['name'],flags=[])
        try:
            result=reviewed(v,data,item,review) if review else plan(v,data,item)
            if not result['flags']:
                render(v,result,out,rate,opts);ok+=1
        except Exception as ex:result['flags'].append(str(ex))
        if result['flags']:
            sub=out/'待复核';sub.mkdir(exist_ok=True)
            result.update(recording=data['recording'],span=item['span'],times=item['times'])
            save(sub/f"{item['id']:03}.json",result)
        result.pop('context',None)
        report.append(result)
        save(out/'选句及检查.json',dict(recording=data['recording'],source=str(v),items=report))
        (out/'处理清单.txt').write_text('\n'.join(f"{x['id']:03}  {x['name']}   "+('待复核  '+' / '.join(x['flags']) if x['flags'] else f"已完成  {x['seconds']} 秒")+ (f"  {x['lufs']} LUFS" if 'lufs' in x else '')+('  草稿 '+x['draft'] if 'draft' in x else '') for x in report),encoding='utf-8-sig')
    timelines.finish(opts,out,v,[r['draft'] for r in report if r.get('draft')])
    log(f'完成 {ok} 条，待复核 {len(items)-ok} 条。详见处理清单。')

if __name__=='__main__':
    mode,v,out=sys.argv[1:4];v=Path(v).resolve();out=Path(out).resolve()
    opts,args=options(sys.argv[4:])
    if mode=='page':page(v,out)
    elif mode=='finish':batch(v,out,' '.join(args),opts=opts)
    elif mode=='review':
        path=Path(args[0])
        batch(v,out,str(read(path)['id']),path,opts)
    else:raise ValueError('未知操作')
