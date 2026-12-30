from engine import *
# Chinese live selling, hard exclusions precede scoring.
PRICE=re.compile(r'免费|运费|包邮|费用|定金|尾款|抵扣|便宜|划得来|打几折|秒掉|价|钱|元|块|折|券|补贴|优惠|便宜|划算|福利|活动|漏|贵|预算|秒杀|拍下|立减|省下|性价|赠|送你|买一|买二|到手|合适了|成本|标错|砍|力度|拿下|白送|[百千万亿]|[￥¥$]|千克|[0-9]{3,}|[零一二三四五六七八九两幺]{3,}|[0-9一二三四五六七八九]十[一二三四五六七八九]|给到|开到|开个|抄底|清仓|值了|保值|升值|减掉|太香|真香|卖到|打包|入手|上车|赚|红包|抵扣|几米|多少米|划得来')
CHAT=re.compile(r'链接|库存|公屏|扣个|宝贝们|宝宝们|主播|有货|没货|下单|拍了|拍完|上架|下架|走单|抢|点关注|购物车|后台|我找|等一下|稍等|我看一下|直播间|什么号|几号|号的|运费|客服|开播|发货|搜一下|查一下|截图|安排一下|改圈|退货|今天给|赶紧|去冲|不多了|最后一|最后两|还有没有|刚刚|还有吗|有吗|给你们上|看一下啊|宝宝你|上一个|刚才|翻一翻|你说呃|应该是有|你说的是|你要看|看哪|等我|换一个|拍个|拍它|只有一|只剩|孤品|关播|喜欢的|等会|没有了|上过没|(?:在哪|在哪儿|还有|上过|上没|有没).?[?？]$')
PRODUCT=re.compile('红宝石|红宝|红保|红葫芦|红玛瑙|海蓝宝|坦桑石|粉色蓝宝石|粉蓝宝|蓝宝石|蓝宝|皇家蓝|绿松石|松石|祖母绿|祖母录|祖母律|橄榄石|珍珠|澳白|白玉|和田玉|玛瑙|碧玺|钻石|耳环|耳钉|耳坠|耳饰|耳圈|戒指|戒子|项链|吊坠|吊坠儿|手链|手串|手镯|胸针|翡翠|彩宝|珠宝|宝石|金镶|银镶|足金|水晶|琥珀|紫晶|珊瑚|碧玉|玉髓|蜜蜡|猫眼石|欧泊|海水珠|淡水珠|莫桑|石榴石|金珠|孔雀石')
INFO=re.compile('奥白|超大点位|大点位|15米|维纳斯|无烧|母被|母贝|喜庆|上面还|背面|镂空|铜钱|小绵羊|温柔|喜羊羊|满箱|配中式|跨年|纪念日|订婚|求婚|开扇|配一个链|带出去|跟闺蜜|随便配|吸引|颜值|摇曳|好漂亮|尾戒|花枝|对比|区别|大一点|品质都|婚记|通体|透|颜色|净度|切割|爪镶|镶|款式|设计|天然|材质|光泽|工艺|克拉|毫米|配色|光感|花瓣|形状|水滴|经典|大小|显白|闪|饱满|圆润|质感|造型|吊坠|金色|银色|白金|玫瑰金|黄[金色]|流苏|满钻|鸽血|满镶|证书|光泽|通体|产地|正面|背面|侧面|弧度|透亮|质地|立体|精致|优雅|质感|亮度|通透|双面|细节|配镶|马眼|打孔|花朵|包边|手工|小羊|层次|925|18[Kk]|玻璃体|法式|中式|更大|无烧')
WEAR=re.compile('上手|上耳|上身|佩戴|戴上|戴着|试戴|搭配|搭衣服|远的距离|灵动|摇曳|显瘦|显白|衬肤|修饰|戴出来|戴出去|戴起来|很温柔|气质|尾戒|无名指|食指|指尖|好搭|好看|耳垂')
def clean(t):
    t=t.replace('铜钱纹','铜纹').replace('铜钱图案','铜纹')
    t=re.sub(r'925(?=银)|(?<=通体都是)925|(?<!\d)\d\.\d{1,2}(?=克拉)','材质',t)
    return re.sub(r'[\s，。！、,.!?？：:；]','',t)
def reject(t):
    return bool(PRICE.search(clean(t)) or CHAT.search(t) or (len(clean(t))<3 and t not in ('婚记。','这颗。')))
def spans(frames):
    scores=[]
    for f in frames:
        r,g,b=f[37:120,8:100].astype('i2').transpose(2,0,1)
        skin=((r-g>20)&(r-b>25)&(g>b-18)).mean()
        scores.append(float(skin-.25*(g>180).mean()))
    # derive threshold from recording to allow for exposure and background
    lo,hi=np.percentile(scores,[28,90])
    threshold=max(.42,min(.76,.43*lo+.57*hi))
    close=np.array(scores)>threshold
    ids=np.where(close)[0]
    return [(int(a[0])*2,int(a[-1])*2+2) for a in np.split(ids,np.where(np.diff(ids)>3)[0]+1) if len(a)>=6]
def title(rows):
    t=''.join(r[2] for r in rows)
    t=t.replace('奥白','澳白')
    if '小飞燕' in t:return '小飞燕珍珠耳坠'
    if '喜羊羊' in t:return '小羊项链'
    if '红葫芦' in t:return '红葫芦耳饰'
    if '澳白' in t and '吊坠' in t:return '澳白吊坠'
    gem=next((x for x in ['粉色蓝宝石','皇家蓝','帕帕拉恰','海蓝宝','橄榄石','白玉','祖母绿','绿松石','松石','红玛瑙','红葫芦','红宝石','红宝','蓝宝石','澳白','珍珠','和田玉','玛瑙','翡翠','碧玺','宝石','钻石'] if x in t),'')
    kind=re.findall('耳环|耳坠|耳钉|耳圈|耳饰|戒指|项链|吊坠|手链|手镯|手串|胸针',t)
    return gem+(max(kind,key=kind.count) if kind else '') or '珠宝展示'
def choose(rows,frames):
    result=[]
    for start,end in spans(frames):
        window=[r for r in rows if r[0]>=start-4 and r[1]<=end+1]
        good=[]
        for r in window:
            a,b,t=r
            if reject(t) or re.search('而且你看上面两颗|通体都是925。$|一个感。$|克拉以上|基本上。$|这个这个|每一颗.*它的品质|大一点点.*分|它的品质。$|这种宝石.*我就|都[是]祖母绿的重要产区|像小漩涡|宝宝今天|戒指圈口|一个设计款，反正|那区别就是|为什么|就是属于|它设计也是|切换|你买|刚才|给大家上|上耳试戴一下|我给大家来看|这宝宝|金香科学|基本上也|光上面|大牌的设计|会问我|你的这个|送给|货架|几号|给大家也上耳',t):continue
            if any(clean(t) in clean(z[2]) for _,z in good[-4:]):continue
            if good and t.startswith(('都是','天然','也是')) and any(clean(t)[2:] in clean(z[2]) for _,z in good[-2:]) and len(clean(t))>5:continue
            score=3*bool(PRODUCT.search(t))+2*bool(INFO.search(t))+2*bool(WEAR.search(t))
            if re.search('身体|这种款式。|它的品质。|以上。|金镶金钻。|小水滴。$|天然红宝石。$|金香天然红宝。',t) and len(clean(t))<8:continue
            if re.search('^婚记。|^订婚|是一个小水滴|^这颗。',t):score=2
            if score:good.append((score,r))
        if not good:continue
        # Split on clear category changes. Do not merge unrelated answers into a close-up.
        categories=set()
        for _,r in good:
            categories.update(re.findall('戒指|耳钉|吊坠|项链|手串|耳环|尾戒|耳坠',r[2]))
        if '尾戒' in categories and '耳钉' in categories:
            good=[(s,r) for s,r in good if r[0]<next(x[0] for _,x in good if '耳钉' in x[2])]
        if '吊坠' in categories and '戒指' in categories and not any('奥白' in r[2] or '澳白' in r[2] for _,r in good):
            good=[(s,r) for s,r in good if '戒指' not in r[2]]
        if not good:continue
        best=[];val=-1
        for _,anchor in good:
            group=[r for score,r in good if anchor[0]<=r[0]<anchor[0]+50]
            if sum(r[1]-r[0] for r in group)>53:
                while sum(r[1]-r[0] for r in group)>53: group.pop()
            points=sum(r[1]-r[0]+1 for r in group)-.14*(group[-1][1]-group[0][0])
            if points>val:best=group;val=points
        # Stop at an extended explanation that starts with a filtered question.
        for a,b,t in window:
            if a>best[0][0] and re.search('为什么|举个例子',t) and a-best[0][0]>18:
                best=[r for r in best if r[0]<a]
                break
        if sum(1 for gem in ('祖母绿','红宝石','蓝宝石') if any(gem in t for _,_,t in best))>=3:continue
        if not PRODUCT.search(''.join(r[2] for r in best)):continue
        # Offer an adjacent wearing shot only with matching descriptive speech.
        extra=[r for r in rows if end<r[0]<end+18 and not reject(r[2]) and WEAR.search(r[2]) and not PRODUCT.search(r[2]) and not re.search('试戴一下|看看|给大家',r[2])]
        if extra and extra[0][0]>best[-1][1]:
            best.append(extra[0])
            follow=next((r for r in rows if extra[0][1]<=r[0]<extra[0][1]+1.6 and not reject(r[2]) and re.search('发光|很闪|温柔',r[2])),None)
            if follow:best.append(follow)
            if extra[0][0]-end>7 and any('耳' in t or '试戴' in t for _,_,t in best):
                prev=[r for r in rows if end<=r[0]<extra[0][0] and not reject(r[2]) and '设计' in r[2]]
                if prev:
                    x=prev[-1]
                    best.insert(-1,x)
        if not extra and any(re.search('上耳|耳环|耳坠|葫芦|耳钉',r[2]) for r in window):
            quiet=[(x[1],y[0]) for x,y in zip(rows,rows[1:]) if end-2<x[1]<end+12 and y[0]-x[1]>5 and y[0]<end+17]
            if quiet and quiet[0][1]-2.55>best[-1][1]:
                stop=quiet[0][1]-.18
                best.append([round(stop-2.3,2),round(stop,2),'【静音展示】'])
        if len(best)>1 and best[-1][2]=='【静音展示】':extra=[best[-1]]
        length=sum(b-a for a,b,_ in best)
        if 18.08<length<59.84:
            result.append(dict(name=title(best),cuts=best,span=[start,end],wear=bool(extra)))
    return result
