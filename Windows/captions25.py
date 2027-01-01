"""Phrase-aware captions aligned against local recognition timestamps."""
import csv
import difflib
import re
from functools import lru_cache
from speech25 import LEX

# color, size, bold, outline width, safe position, max characters
STYLES={
 '品牌白':('FFFFFF',7.0,True,32,-.62,12),
 '电商亮黄':('FFE391',7.6,True,48,-.59,10),
 '新中式':('FFE9C6',7.0,False,35,-.62,11),
 '轻盈粉白':('FFF0F1',6.8,False,28,-.57,12),
 '极简':('FFFFFF',6.3,False,24,-.65,13),
}
SELLING=re.compile('足金红绳手镯|双马头|记忆钢丝|高密针织|手工拉丝|无边镶嵌|红玛瑙|平安无事牌|玉雕工艺|柿子红|硬金工艺|天然珍珠|叠戴|单手佩戴|单戴|上耳|回弹性|足金|新中式|马到成功')
PROTECTED=re.compile(r'[a-zA-Z0-9.]+(?:银|金|克拉|毫米|厘米)?|天然宝玉石|鸿运当头|中国传统|无黑点|无水线|宝石红|酒红色|珠宝设计|流光溢彩|高密针织|灵蛇献瑞|双马头|双马镯|马上来财|马年限定|红绳手镯|转运珠|一口爆浆|满天星|小燕子|新中式|耳环|戒指|鸿运|单戴|单手|手镯|上身|回弹|非常|特别|手工|红丝|隔珠|满满的细节|不是|感觉|珠宝人|谐音梗|没有事情|单手|原片|包裹|佩戴|设计|中国传统|那种|工艺|自己|这么|瞬间|钢丝|转运|珠珠|项链|手链|红绳|珠串|款式|秋冬|高密|针织|珠宝|非常的合适')

@lru_cache(None)
def lexicon():
    with LEX.open(encoding='utf-8-sig',newline='') as f:
        data=list(csv.DictReader(f))
    return {r['原词'].strip():r['规范词'].strip() for r in data if r.get('原词') and r.get('规范词') and r['原词'].strip()}

def normalize(text):
    return re.sub(r'[^\w.]|(?<!\d)\.|\.(?!\d)','',text)

def split_at(text,limit,pauses=(),forced=()):
    forbidden=set()
    for pat in (PROTECTED,SELLING):
        for m in pat.finditer(text):
            forbidden.update(range(m.start()+1,m.end()))
    for term in set(lexicon().values()):
        for m in re.finditer(re.escape(term),text):
            forbidden.update(range(m.start()+1,m.end()))
    n=len(text)
    costs={0:(0,[])}
    for b in range(1,n+1):
        if b in forbidden:continue
        for a in range(b-1,-1,-1):
            if a not in costs:continue
            if b-a>limit and any(k in costs for k in range(a+1,b)):break
            score,prev=costs[a]
            score+=10+(.24*(b-a-limit+2)**2)+max(0,b-a-limit)*20
            if b-a<=3:score+=20
            if b<n:
                if b in pauses:score-=16
                if b in forced:score-=100
                if re.match('然后|所以|而且|因为|但是|其实|包括|我们|也是|就能|非常|这个|它是|可以|它有|我觉得|还有|就是|特别|直接|是有|祝福|全部|来做|采用|希望|让你|来自',text[b:]):score-=9
                if text[b] in '的了呢吗地得着和与':score+=14
                if text[b-1] in '和与在将把用是及有也很这那':score+=10
            if b not in costs or score<costs[b][0]:costs[b]=(score,prev+[b])
    return costs[n][1]

def make_caps(lines,marks,style):
    cursor=0;caps=[];stats=[0,0]
    for start,duration,text in lines:
        clean=normalize(text)
        if not clean:
            cursor+=duration
            continue
        tokens=[(t,c) for t,w in marks if start-.04<=t<start+duration for c in normalize(w)]
        match=difflib.SequenceMatcher(None,clean,''.join(c for t,c in tokens),autojunk=False)
        times={a+i:tokens[b+i][0]-start for a,b,n in match.get_matching_blocks() for i in range(n)}
        stats[0]+=len(times);stats[1]+=len(clean)
        pauses={len(normalize(text[:m.start()])) for m in re.finditer(r'[，。！？；,!?|]',text)}
        forced={len(normalize(text[:m.start()])) for m in re.finditer(r'[|]',text)}
        cuts=split_at(clean,STYLES[style][-1],pauses,forced)
        a=0;prev=0.
        for b in cuts:
            if b==len(clean):end=duration
            else:
                end=times.get(b)
                if end is None:
                    left=max((j for j in times if j<b),default=0)
                    right=min((j for j in times if j>b),default=len(clean))
                    end=times.get(left,0)+(b-left)*(times.get(right,duration)-times.get(left,0))/(right-left)
                if end-prev<.60 or duration-end<.60:continue
            caps.append((cursor+prev,cursor+end,clean[a:b]))
            a=b;prev=end
        cursor+=duration
    return caps,stats

def highlights(caps):
    seen=set();rows=[]
    for a,b,t in caps:
        for m in SELLING.finditer(t):
            word=m.group()
            if word in seen or (rows and a<rows[-1][1]+2.5):continue
            seen.add(word)
            rows.append((a,min(a+2.4,caps[-1][1]),word))
            break
        if len(rows)==3:break
    return rows

def styled_files(caps,style,points,srt,ass):
    from catalog import PRESET
    color,size,bold,width,y,_=STYLES[style]
    header=(PRESET/'style.ass').read_text(encoding='utf-8-sig').split('Dialogue:')[0]
    header=header.replace('Source Han Sans CN Heavy','Microsoft YaHei')
    def stamp(t,base):
        sec,part=divmod(round(t*base),base)
        return f'00:{sec//60:02d}:{sec%60:02d}'+(f',{part:03d}' if base==1000 else f'.{part:02d}')
    def row(a,b,t,top):
        rgb='FFDF94' if top else color
        bgr=rgb[4:]+rgb[2:4]+rgb[:2]
        pos=340 if top else round((1-y)*960)
        fmt=rf'{{\pos(540,{pos})\fs{round(10*size)}\b{int(bold or top)}\bord{width/12:.1f}\shad1\3c&H141414&\1c&H{bgr}&}}'
        return f'Dialogue: 0,{stamp(a,100)},{stamp(b,100)},Main,,0,0,0,,{fmt}{t}\n'
    ass.write_text(header+''.join(row(a,b,t,False) for a,b,t in caps)+''.join(row(a,b,t,True) for a,b,t in points),encoding='utf8')
    srt.write_text(''.join(f'{i}\n{stamp(a,1000)} --> {stamp(b,1000)}\n{t}\n\n' for i,(a,b,t) in enumerate(caps,1)),encoding='utf-8-sig')
