"""Folder projects, local rough selection, compact review and export."""
import sys,re,time,hashlib,difflib,base64,html
from pathlib import Path
from engine import APP, cache, read, save, call, log
from speech25 import transcribe,inspect_source
from captions25 import normalize,SELLING
from direct import unsafe,render,correct,options,timelines
from select_clips import PRODUCT,INFO,WEAR

EXT={'.mov','.mp4','.flv','.ts','.mkv','.avi','.m4v','.mts'}
CONTROL=re.compile('321|三二一|重新来|再来一|录完|等一下|停一下|重录|换一条|重新说|可以剪掉|入镜|镜头外|倒数|开始录|先暂停|你再走|^开始$|^好$|^走$|^暂停$|^下一组$')
NOISE=re.compile(r'(.{3,12})\1|^呃|嗯嗯|然后呢然后|啊啊|^那个那个')
END=re.compile('这个|就是|然后|那个|所以|因为|其实|比如|这样的一个|但是|也是|它是|有一个|采用的是|直接将|包括|已经|的话呢|将会|一个$')
def video_list(folder):
    return sorted([p for p in folder.rglob('*') if p.is_file() and p.suffix.lower() in EXT
                   and not {'本地切片','精剪成片','分条备份','.venv','cache','剪映草稿'}.intersection(p.parts)],
                  key=lambda v:v.relative_to(folder).as_posix().casefold())

def project_for(folder):
    key=hashlib.sha256(str(folder.resolve()).casefold().encode()).hexdigest()[:16]
    p=APP/'cache'/'projects'/key
    p.mkdir(parents=True,exist_ok=True)
    return p

def fix(t):
    return correct(t)

def disagreement(raw,other):
    # Map character discrepancies only to the affected phrases, not every
    # phrase in a 14-second ASR segment.
    src=normalize(raw)
    different=set()
    if not other:return set(range(len(src)))
    matcher=difflib.SequenceMatcher(None,src,normalize(other),autojunk=False)
    for tag,a,b,_,_ in matcher.get_opcodes():
        if tag!='equal':
            different.update(range(a,b) if a!=b else [max(0,a-1)])
    return different

def candidates(rows):
    result=[]
    for r in rows:
        marks=r['marks']
        if not marks:marks=[[r['a'],r['raw']]]
        chunks=[];chunk=[]
        for ts,token in marks:
            if re.fullmatch('[，。！？,!?；;]+',token):
                if chunk:chunks.append(chunk);chunk=[]
            elif token:chunk.append([ts,token])
        if chunk:chunks.append(chunk)
        diffs=disagreement(''.join(w for group in chunks for _,w in group),r.get('second')) if 'second' in r else set()
        second=r.get('second','')
        # Match the second transcript to this phrase. A price in a neighbouring
        # sentence should never remove the entire 14-second ASR window.
        refs={}
        if second:
            primary=''.join(normalize(w) for group in chunks for _,w in group)
            for op,left,right,lo,hi in difflib.SequenceMatcher(None,primary,second,autojunk=False).get_opcodes():
                for pos in range(left,right):
                    refs[pos]=lo+(pos-left)*(hi-lo)//(right-left)
            refs[len(primary)]=len(second)
        offset=0
        for j,group in enumerate(chunks):
            a=r['a'] if j==0 else max(r['a'],group[0][0]-.04)
            b=chunks[j+1][0][0]-.04 if j+1<len(chunks) else r['b']
            raw=''.join(w for ts,w in group)
            t=fix(raw)
            end=offset+len(normalize(raw))
            diff=any(jj in diffs for jj in range(offset,end))
            check_text=second[refs.get(offset,0):refs.get(end,len(second))]
            offset=end
            if not normalize(t) or b<=a:continue
            why=''
            # A speaker may restart mid-sentence without pausing for punctuation.
            restart=re.search(r'^(.{3,9}).{0,4}?\1(.{5,})$',t)
            if restart and len(raw)==len(t) and len(group)==len(t):
                at=t.rfind(restart[1])
                if 0<at<len(t)-4:
                    a=max(a,round(group[at][0]-.04,3))
                    t=t[at:]
            if CONTROL.search(t) or re.fullmatch('[一二三123]+',t):why='现场指令'
            elif unsafe(raw) or unsafe(t) or unsafe(check_text):why='价格或营销待核'
            elif NOISE.search(t) or re.search(r'呃|嗯|^(.{2}).{1,3}\1|(.{3,6}).{1,2}\2|玉蠢|蜜香|要要求|它上面因为|一个有回|轻体亮',t):why='口误或重复'
            elif b-a<.62 or len(t)<4 or re.search('(?:'+END.pattern+r'|象征着|就会被|的这种珠宝的)$',t) or re.search('(?:这一个|的一个|采用的是|直接将|这种|所以我们就|它叫做|包括其实|非常的|的那种)$',t):why='短句或未说完'
            score=sum(int(bool(p.search(t))) for p in [PRODUCT,INFO,WEAR,SELLING])
            result.append(dict(a=round(a,3),b=round(b,3),text=t,raw=raw,why=why,score=score,
                              check=diff,other=r.get('second','') if diff else '',on=False))
    for i,row in enumerate(result):
        if row['why']:continue
        text=normalize(row['text'])
        for r in result[i+1:i+13]:
            if r['why'] or r['a']-row['b']>35:continue
            nxt=normalize(r['text'])
            if difflib.SequenceMatcher(None,text,nxt).ratio()>.75 or (len(text)>=5 and text in nxt) or (len(nxt)>=8 and nxt in text):
                if len(nxt)>=8 and nxt in text:
                    row['why']='重复，保留后一句';break
                if len(nxt)+1>=len(text):
                    row['why']='重复，保留后一句';break
                r['why']='重复，保留前一句'
    for i,r in enumerate(result[:-1]):
        if r['why']:continue
        nxt=result[i+1]
        a,b=r['text'],nxt['text']
        if len(a)>=6 and a[:5]==b[:5] and r['b']+1>nxt['a'] and not nxt['why']:
            r['why']='重复开头'
    # Drop a false start even if the repeated words follow a filler phrase.
    for i,row in enumerate(result):
        if row['why']:continue
        for nxt in result[i+1:i+5]:
            if nxt['a']-row['b']>4:break
            if nxt['why']:continue
            a,b=row['text'],nxt['text']
            if any(a.endswith(b[:n]) for n in range(3,min(len(a),len(b)-2)+1)):
                row['why']='重说，保留完整表达'
            break
    # Prefer cohesive stretches near product descriptions, not isolated keywords.
    good=[i for i,r in enumerate(result) if not r['why']]
    blocks=[]
    for i in good:
        if not blocks or i!=blocks[-1][-1]+1 or result[i]['a']-result[i-1]['b']>.85:
            blocks.append([])
        blocks[-1].append(i)
    def grade(block):
        return sum(result[i]['score'] for i in block)/len(block)**.5+min(4,len(block))*.35
    seconds=0
    for block in sorted(blocks,key=grade,reverse=True):
        if seconds>=30:break
        for i in block:
            row=result[i];d=row['b']-row['a']
            if seconds+d>43:break
            seconds+=d;row['on']=True
    return result

def marks_for(rows):
    return [m for row in rows for m in row['marks']]

def project_item(v,i,dual,progress=None):
    started=time.monotonic()
    data=inspect_source(v)
    stats={}
    raw,hits,count=transcribe(v,dual,stats,progress)
    rows=candidates(raw)
    if not rows:raise ValueError('没有识别到口播')
    keywords=[m.group() for row in rows for m in SELLING.finditer(row['text'])]
    label=next((k for k in keywords if len(k)>=3),v.stem)
    return dict(id=i,source=str(v),recording=cache(v).name,name=label,rows=rows,marks=marks_for(raw),
        hits=hits,blocks=count,usage=stats,seconds=round(time.monotonic()-started,2),dual=dual,**data)

def picture(v,duration):
    p=cache(v)/'contact25.jpg'
    if not p.exists():
        call(['ffmpeg','-v','error','-y','-ss',str(round(duration*.45,3)),'-i',str(v),
              '-frames:v','1','-vf','scale=270:-2',str(p)])
    return base64.b64encode(p.read_bytes()).decode()

def summary(project,out,photos=True):
    compact=[];cards=[]
    for item in project:
        v=Path(item['source'])
        lines=[f'{n:03} {r["b"]-r["a"]:.1f}s {r["text"]}' for n,r in enumerate(item['rows'],1) if not r['why'] or r['on']]
        compact.append(f"{item['id']:03} {item['name']} · {item['recording'][:8]}\n"+'\n'.join(lines))
        if photos:
            try:image=picture(v,item['duration'])
            except Exception:image=''
            desc=html.escape(f"{item['id']:03} · {item['name']} · {item['duration']:.1f} 秒")
            cards.append(f'<article><img src="data:image/jpeg;base64,{image}"><h2>{desc}</h2><small>{html.escape(v.name)}</small><p>{html.escape(" / ".join(lines[:6]))}</p></article>')
    (out/'精简选句.txt').write_text('\n\n'.join(compact),encoding='utf-8-sig')
    if photos:
        (out/'口播选片.html').write_text('<!doctype html><meta charset=utf-8><title>CHI · 口播选片</title><style>body{font:16px/1.65 Microsoft YaHei;background:#f3f6f5;color:#193a36;margin:4%}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:20px}article{background:white;padding:18px;border-radius:14px}img{height:230px;max-width:100%;object-fit:contain}h2{font-size:17px}</style><h1>口播选片</h1>按编号在 CHI 文件夹工作台勾选原片，查看全部口播及识别差异。<main>'+''.join(cards)+'</main>',encoding='utf8')

def review_text(project):
    """Keep line numbers and review flags, without source paths."""
    sections=[]
    for item in project:
        lines=[]
        for i,r in enumerate(item['rows'],1):
            if not r['on']:continue
            mark='?' if r['check'] or r['why'] else ''
            lines.append(f"{i:03}{mark} {r['text']}")
        if lines:sections.append(f"{item['id']:03} {item['name']}\n"+'\n'.join(lines))
    return '\n\n'.join(sections)

def usage_report(items,elapsed):
    lines=[]
    for item in items:
        s=item['usage']
        mode={True:'全量复核',False:'单模型','smart':'按需复核'}[item['dual']]
        lines.append(f"{item['id']:03}  {Path(item['source']).name}  {mode}  {item['seconds']:.1f} 秒  "
                     f"主模型命中 {s['primary_hits']}/{item['blocks']} 块  "
                     f"复核 {s['reviewed']}/{s['segments']} 段，复用 {s['review_hits']} 段")
    total=sum(i['blocks'] for i in items)
    hits=sum(i['hits'] for i in items)
    reviews=sum(i['usage']['reviewed']-i['usage']['review_hits'] for i in items)
    return '\n'.join([f'成功 {len(items)} 条 · 用时 {elapsed:.1f} 秒 · 完整复用 {hits}/{total} 块 · 新复核 {reviews} 段',
                      '软件本地分析，云端调用 0 次。手动在聊天中提交的内容另计。','',*lines])

class Paused(Exception):
    pass

def analyze_batch(request,out):
    out.mkdir(exist_ok=True,parents=True)
    items=[];errors=[]
    sources=request['sources']
    started=time.monotonic()
    stop=out/'暂停分析.flag'
    paused=False
    # Keep the previous analysis available if the new job is paused early.
    for ix,(i,s) in enumerate(sources,1):
        def progress(n,total,hits):
            done=ix-1+n/total
            elapsed=time.monotonic()-started
            wait=round(elapsed*(len(sources)-done)/done)
            eta=f' · 预计还需 {wait} 秒' if done<len(sources) else ''
            log(f'进度 {int(99*done/len(sources))}% · 第 {ix}/{len(sources)} 条 · 缓存 {hits}/{n} 块{eta}')
            if n<total and stop.exists():raise Paused
        if stop.exists():
            paused=True;break
        log(f"{ix}/{len(sources)}",Path(s).name)
        try:
            item=project_item(Path(s),i,request['dual'],progress)
            items.append(item)
        except Paused:
            paused=True;break
        except Exception as e:
            errors.append(f'{s} {e}');log('跳过',errors[-1])
    (out/'分析错误.txt').write_text('\n'.join(errors),encoding='utf-8-sig')
    if items:
        save(out/'分析.json',items)
        summary(items,out)
    if not items and not paused:raise ValueError('未获得口播，详见分析错误.txt')
    if request.get('receipt'):
        save(out/'本次分析.json',dict(job=request['receipt'],sources=[i['source'] for i in items],paused=paused))
    report=usage_report(items,time.monotonic()-started)
    (out/'运行统计.txt').write_text(report,encoding='utf-8-sig')
    log('已暂停，点「继续未完成」复用进度' if paused else report.splitlines()[0])

def checked_cuts(item):
    cuts=[]
    for row in item['rows']:
        if not row['on']:continue
        a,b,t=row['a'],row['b'],row['text'].strip()
        if not 0<=a<b<=item['duration']+.02 or not normalize(t):raise ValueError('检查选句时间和文字')
        if unsafe(t) or unsafe(normalize(t)) or unsafe(row.get('raw',t)):raise ValueError('疑似价格或营销：'+t)
        if cuts and a<cuts[-1][1]-.001:raise ValueError('切点重叠，请调整')
        if cuts and abs(a-cuts[-1][1])<.002 and not row.get('separate'):
            cuts[-1][1]=b;cuts[-1][2]+='，'+t
        else:cuts.append([a,b,t])
    total=sum(b-a for a,b,t in cuts)
    if not 18<total<59.95:raise ValueError(f'已选 {total:.2f} 秒，需大于 18 秒且小于 59.95 秒')
    return cuts

def export_project(project,out,opts,title):
    out.mkdir(parents=True,exist_ok=False)
    timelines.prepare(opts,out,len(project))
    reports=[];drafts=[]
    for item in project:
        v=Path(item['source'])
        record=dict(id=item['id'],name=item['name'],source=str(v))
        try:
            if cache(v).name!=item['recording']:raise ValueError('原片发生变化，请重新分析')
            record['cuts']=checked_cuts(item)
            opts.marks=item['marks']
            log('正在导出',item['id'],item['name'])
            render(v,record,out,item['rate'],opts)
        except Exception as e:record['error']=str(e)
        if 'draft' in record:
            drafts.append(record['draft'])
            jpg=cache(v)/'contact25.jpg'
            if jpg.is_file():
                try:
                    dest=Path(record['draft'])
                    (dest/'draft_cover.jpg').write_bytes(jpg.read_bytes())
                    meta=read(dest/'draft_meta_info.json')
                    meta.update(draft_cover='draft_cover.jpg')
                    save(dest/'draft_meta_info.json',meta)
                except OSError as exc:log('封面写入失败',exc)
        reports.append(record)
        save(out/'剪辑清单.json',reports)
    timelines.finish(opts,out,out/title/'source.mov',drafts)
    lines=[f"{x['id']:03} {x['name']}  "+('待复核 '+x['error'] if 'error' in x else f"已完成 {x['seconds']} 秒") for x in reports]
    (out/'处理清单.txt').write_text('\n'.join(lines),encoding='utf-8-sig')
    for line in lines:log(line)
    if any('error' in x for x in reports):raise ValueError('部分条目未完成，请看处理清单。')
    return reports

if __name__=='__main__':
    request=read(Path(sys.argv[1]))
    out=Path(request['out'])
    if request['action']=='export':
        opts=options(request['args'])[0]
        export_project(request['items'],out,opts,request['title'])
    else:
        analyze_batch(request,out)
