"""Offline Mandarin captions. Cache analysis separately from the reviewed SRT."""
import argparse, re, bisect, math, os, sys
from pathlib import Path
from portable import model_path
from core import load_media,read,save,check,display,root,child,work,run,digest,fileinfo,lock,safe_component
from journal import record

def scan_video(src,av,np):
    with av.open(str(src)) as c:
        st=c.streams.video[0]
        fps=float(st.average_rate or st.guessed_rate or 25)
        prev=None;origin=None;cuts=[];n=0
        for frame in c.decode(st):
            if origin is None:origin=float(frame.time or 0)
            t=float(frame.time)-origin if frame.time is not None else n/fps
            rgb=frame.reformat(width=96,height=54,format='rgb24').to_ndarray().astype('float32')
            hist=np.concatenate([np.bincount((a.astype('uint8')//16).ravel(),minlength=16)
                                 for a in rgb.transpose(2,0,1)]) / rgb.size
            if prev is not None:
                delta=float(np.abs(prev-rgb).mean())
                shift=float(np.abs(last-hist).sum())/2
                if delta>=24 and (shift>=.13 or delta>=43):
                    cuts.append(round(t,6))
            prev,last=rgb,hist
            n+=1
        check(n,'视频无可解码画面')
        return dict(fps=fps,origin=origin,duration=round(t+1/fps,6),cuts=cuts,frames=n)

def samples(src,origin,duration,av,np):
    with av.open(str(src)) as c:
        check(len(c.streams.audio),'没有音轨')
        sr=16000
        res=av.AudioResampler(format='fltp',layout='mono',rate=sr)
        audio=np.zeros(math.ceil(duration*sr),dtype='float32')
        end=0
        def put(out,end):
            start=round((float(out.time)-origin)*sr) if out.time is not None else end
            data=out.to_ndarray().ravel()
            a,b=max(0,start),min(len(audio),start+len(data))
            if b>a:audio[a:b]=data[a-start:b-start]
            return start+len(data)
        for frame in c.decode(c.streams.audio[0]):
            for out in res.resample(frame):end=put(out,end)
        for out in res.resample(None):end=put(out,end)
        check(np.max(np.abs(audio))>0.00001,'音轨为空或无有效信号')
        return audio

def analyze(src,prompt):
    av=load_media()
    import numpy as np
    os.environ['HF_HUB_OFFLINE']='1'
    from faster_whisper import WhisperModel
    report=scan_video(src,av,np)
    audio=samples(src,report['origin'],report['duration'],av,np)
    model=WhisperModel(str(model_path()),device='cpu',compute_type='int8',
                       cpu_threads=min(6,os.cpu_count() or 2),local_files_only=True)
    segments,_=model.transcribe(audio,language='zh',beam_size=5,word_timestamps=True,
        condition_on_previous_text=False,vad_filter=False,initial_prompt='普通话短剧对白，简体中文。'+prompt[:300])
    report['words']=[dict(text=w.word,start=round(w.start,4),end=round(w.end,4),
        confidence=round(w.probability,3)) for s in segments for w in s.words or []]
    return report

COMMON='来自 见过 这家 见了 上升 事业 底层 我家 太多 混混 我要 受过 看错 人心 面包和爱情 面包 爱情 教育 君哥 干爹 乡下 正在 绝不是 我们 你们 他们 她们 大家 自己 今天 昨天 明天 医院 现在 亲人 知道 别人 医生 老板 为什么 怎么办 怎么 不是 不能 因为 所以 时候 什么 这里 那里 这样 那样 已经 最后 一面 来不及了 时间 没有 事情 看见 还是 如果 这个 那个 刚才 真的 原来 不要 不会 一起 一定 到底 可以 赶快 把手 手术室 听好了 对不起 没关系 赶紧 给我 妹妹 妈妈 哥哥 先生 小姐 里面 外面 回来 好的 今天 晚上 先撤 起来 这么 那么 知不知道'.split()

# Keep independent timestamped characters until the entire utterance is tokenized.
from functools import lru_cache
import gzip
EXTRA_TERMS="""你们 我们 他们 她们 它们 咱们 大伙儿 干爹 君哥 一起 送死 绝不 请问 怎么 怎样 为什么 怎么样 那么 因此 收拾 摇尾乞怜 欺软怕硬 服服帖帖 一言为定 不可救药 碎尸万段 名师 身不由己 没关系 对不起 滚出去 少爷 小姐 老板 你自己 大明星""".split()
@lru_cache(1)
def frequencies():
    with gzip.open(Path(__file__).with_name('zh_words.tsv.gz'),'rt',encoding='utf8') as f:
        return {v[0]:math.log(int(v[1])/60101967) for v in (line.split() for line in f) if int(v[1])}

def characters(data):
    chars=[];last=0
    for w in data['words']:
        a=round(w['start']*1000);b=round(w['end']*1000)
        check(0<=a<=b and a>=last,'词时间戳无序，请复核识别草稿')
        last=a
        text=re.sub(r'[^\w\u3400-\u9fff]','',w['text'])
        if chars and re.match(r'\s*[，。！：？,!?；;]',w['text']):chars[-1][3]=True
        if not text:continue
        for i,ch in enumerate(text):
            chars.append([ch,a+round(i*(b-a)/len(text)),a+round((i+1)*(b-a)/len(text)),False,i==len(text)-1])
        if re.search(r'[，。！？：,!?；;]\s*$',w['text']):chars[-1][3]=True
    check(chars,'没有可用对白，须检查音轨或视频')
    return chars

def compound_terms(text,terms):
    priority={}
    for weight,group in [(2,COMMON),(3,EXTRA_TERMS),(9,terms)]:
        for t in group:
            if 2<=len(t)<=11 and t in text:priority[t]=weight
    for expr in [r'[a-zA-Z0-9]+',r'[零〇一二三四五六七八九十百千万亿两\d]+(?:个小时|分钟|小时|秒钟|公里|万元|厘米|公斤|块钱|年|月|日|天|岁|次|点|分|秒|元|万|亿|个人|个|米)',r'([\u4e00-\u9fff])\1([\u4e00-\u9fff])\2']:
        for m in re.finditer(expr,text):
            if 2<=len(m[0])<=11:priority.setdefault(m[0],5)
    return priority

def tokens(data,terms):
    chars=data.get('_reflow') or characters(data)
    text=''.join(c[0] for c in chars)
    freq=frequencies();n=len(chars)
    must=compound_terms(text,terms)
    # Lock longer proper nouns before allowing dictionary paths to cross them.
    spans=[];lock={};blocked=set()
    for i in range(n):
        for j in range(i+2,min(i+11,n)+1):
            key=text[i:j]
            if key in must:spans.append((-must[key],i-j,i,j))
    for _,_,i,j in sorted(spans):
        if any(k in blocked for k in range(i,j)):continue
        if any(chars[k][1]-chars[k-1][2]>1400 for k in range(i+1,j)):continue
        lock[i]=j;blocked.update(range(i,j))
    # Best full-sentence segmentation; cut points and breaths are applied afterwards.
    best=[0]*(n+1);step=[0]*n
    for i in range(n-1,-1,-1):
        if i in lock:
            step[i]=lock[i];best[i]=best[lock[i]];continue
        score=-float('inf')
        for j in range(i+1,min(n,i+11)+1):
            if j>i+1 and (j-1 in blocked or chars[j-2][3] or chars[j-1][1]-chars[j-2][2]>=640):break
            w=text[i:j]
            if j>i+1 and w not in freq:continue
            v=best[j]+freq.get(w,-17.92)+(.25 if chars[j-1][4] else 0)
            if v>score:score=v;step[i]=j
        best[i]=score
    i=0
    while i<n:
        j=step[i]
        yield (text[i:j],chars[i][1],chars[j-1][2],chars[j-1][3])
        i=j

def silences(audio,np):
    """Locate quiet intervals bracketed by speech, using the local level in 10 ms bins."""
    n=len(audio)//160
    if n<18:return []
    x=audio[:160*n].reshape(n,160)
    db=10*np.log10(np.maximum(1.e-11,np.mean(x*x,axis=1)))
    # Smooth brief zero crossings, and estimate the noise floor in overlapping windows.
    a=np.pad(db,1,mode='edge')
    env=np.median(np.stack((a[:-2],a[1:-1],a[2:])),axis=0)
    centers=np.arange(0,n+100,100)
    limits=[]
    for i in centers:
        floor,loud=np.percentile(env[max(0,i-220):min(n,i+220)],(9,87))
        limits.append(min(loud-13,max(loud-23,floor+6)))
    gate=np.interp(np.arange(n),centers,limits)
    quiet=env<=gate
    starts=np.flatnonzero(quiet & ~np.r_[False,quiet[:-1]])
    ends=np.flatnonzero(quiet & ~np.r_[quiet[1:],False])+1
    result=[]
    for i,j in zip(starts,ends):
        if j-i<10 or i<3 or n-j<3:continue
        if max(env[max(0,i-30):i])<gate[i]+6 or max(env[j:j+30])<gate[j-1]+6:continue
        result.append((int(i)*10,int(j)*10))
    return result

def pause_points(group,limit,gaps,frame):
    # Timestamp gaps are reliable when present. Whisper also often timestamps a
    # word from the end of the previous word, absorbing the entire breath.
    stop={};bounds=[t[1] for t in group]
    for i in range(1,len(group)):
        if group[i][1]-group[i-1][2]>=limit:stop[i]=group[i][1]
    for a,b in gaps:
        if b-a<limit or b<=group[0][1] or a>=group[-1][2]:continue
        eligible=[]
        for i in range(max(1,bisect.bisect_left(bounds,a-210)),min(len(group),bisect.bisect_right(bounds,b+170))):
            prev,left,right=group[i-1][2],group[i][1],group[i][2]
            if a<prev-180 or b<left-170 or b>right+40 or a<group[i-1][1]+40:continue
            # Prefer the word with speech following the gap, never a character inside a name.
            if right<=b+25 and len(group[i][0])>1:continue
            cost=abs(prev-a)+abs(min(left,b)-a)*.18+max(0,left-b)*2
            eligible.append((cost,i))
        if not eligible:continue
        _,i=min(eligible)
        point=round(b/frame)*frame
        if point>=group[i][2]:point=b
        if point<group[i][2] and point>group[i-1][1]:
            stop[i]=int(round(point))
    return stop

def chunks(group,pause=360):
    n=len(group)
    loss=[0]*(n+1);cut=[n]*n
    for i in range(n-1,-1,-1):
        best=1e10;size=0
        for j in range(i,n):
            size+=len(group[j][0])
            if size>11:break
            end=j==n-1
            natural=group[j][3] or end or group[j+1][1]-group[j][2]>=min(180,pause)
            score=loss[j+1]+12+(size-8)**2*.24+(0 if natural else 7)
            if size==1:score+=14
            if not end and not natural:
                if group[j][0] in ('把','被','和','与','的','地','得','在','去','给','让','对','从','向','跟','将','对着','因为','如果','一个','不','没','就','才','很','还','想','会','真','要'):score+=13
                if group[j+1][0] in ('吗','们','呀','啊','呢','得','了','的','吧','着','过','嘛','啦','地'):score+=16
                if group[j+1][0] in ('可是','但是','然后','因为','所以','如果','把','让','你','我','他','她','我要','不过','要是','就是'):score-=4
            if score<best:best=score;cut[i]=j+1
            if not end and (group[j+1][1]-group[j][2]>=pause or group[j][3] and size>=4):break
        loss[i]=best
    i=0
    while i<n:
        j=cut[i];yield group[i:j];i=j

def verify_cues(cues,unit_list,bounds):
    text=''.join(t[0] for t in unit_list)
    check(''.join(c[2] for c in cues)==text,'断句后文字发生变化，已停止导出')
    ends=set();index=0
    for u in unit_list:
        index+=len(u[0]);ends.add(index)
    cursor=previous=0
    for a,b,s,k in cues:
        cursor+=len(s)
        check(cursor in ends,'校对中发现拆词，已停止导出')
        check(0<len(s)<=11 and previous<=a<b and bounds[k]<=a<b<=bounds[k+1],
              f'时间过密或切镜冲突，需校正草稿 {a} {s}')
        previous=b

def build(data,terms,pause_ms=None,gaps=()):
    total=round(data['duration']*1000)
    cuts=sorted(set(round(x*1000) for x in data['cuts'] if 0<round(x*1000)<total))
    bounds=[0,*cuts,total]
    groups={}
    unit_list=list(tokens(data,terms))
    for tok in unit_list:
        # A word intersected by a cut goes wholly into the later shot.
        k=bisect.bisect_right(cuts,max(tok[1],tok[2]-1))
        groups.setdefault(k,[]).append(tok)
    cues=[]
    frame=1000/(data.get('fps') or 50)
    gap_index=sorted(gaps)
    for shot,group in groups.items():
        lo,hi=bounds[shot:shot+2]
        stops={}
        if pause_ms is not None:
            x=bisect.bisect_left(gap_index,(lo,))
            y=bisect.bisect_left(gap_index,(hi,))
            stops=pause_points(group,pause_ms,gap_index[x:y],frame)
        points=[0,*sorted(stops),len(group)]
        blocks=((block,stops.get(i) if j==0 else None) for i,k in zip(points,points[1:])
                for j,block in enumerate(chunks(group[i:k],pause_ms or 360)))
        for block,boundary in blocks:
            start=max(lo,boundary if boundary is not None else block[0][1]);end=min(hi,max(start+100,block[-1][2]))
            text=''.join(t[0] for t in block)
            if cues:
                prev=cues[-1]
                if shot==prev[3] and boundary is not None:prev[1]=start
                if shot==prev[3]+1 and block[0][1]-prev[1]<=420:
                    prev[1]=start=lo
                prev[1]=min(prev[1],start)
                if start<=prev[0] and shot==prev[3] and len(prev[2]+text)<=11:
                    prev[2]+=text;prev[1]=end
                    continue
            cues.append([start,end,text,shot])
    verify_cues(cues,unit_list,bounds)
    return cues

def fmt(t):
    s,ms=divmod(t,1000);m,s=divmod(s,60);h,m=divmod(m,60)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'
def srt(cues):
    return '\n\n'.join(f'{i}\n{fmt(a)} --> {fmt(b)}\n{s}' for i,(a,b,s,k) in enumerate(cues,1))+'\n'

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('local');p.add_argument('episode',type=int);p.add_argument('video')
    p.add_argument('--terms',help='UTF-8 每行一个完整词或人名')
    p.add_argument('--prompt',default='');p.add_argument('--out')
    p.add_argument('--analyze-only',action='store_true');p.add_argument('--corrections')
    p.add_argument('--pause-ms',type=int,help='按气口分句，100 至 1500 毫秒')
    a=p.parse_args()
    check(a.episode>0,'集数错误')
    local=root(a.local);w=work(local);src=Path(a.video).resolve(strict=True)
    terms=Path(a.terms).read_text(encoding='utf-8-sig').splitlines() if a.terms else []
    terms=[s.strip() for s in terms if s.strip()]
    version=[str(src),*fileinfo(src),a.prompt,terms]
    tag=f'{a.episode}-'+digest(version)[:16]
    cache=child(w,'subtitles',tag+'.json')
    with lock(child(w,'subtitles',tag+'.lock')):
        if not cache.exists():
            data=analyze(src,a.prompt+' '+'、'.join(terms))
            check(fileinfo(src)==version[1:3],'识别期间视频发生改变')
            data['source']=version
            save(cache,data)
        data=read(Path(a.corrections) if a.corrections else cache)
        check(data['source']==version,"校对稿与精剪版本不匹配")
        info={'cache':str(cache),'fps':data['fps'],'duration':data['duration'],'cuts':len(data['cuts']),
              'words':len(data['words']),'low_confidence':sum(w.get('confidence',1)<.50 for w in data['words'])}
        if a.analyze_only:
            display(info);return
        gaps=[]
        if a.pause_ms is not None:
            check(100<=a.pause_ms<=1500,'气口范围为 100 至 1500 毫秒')
            import numpy as np
            gaps=silences(samples(src,data['origin'],data['duration'],load_media(),np),np)
        cues=build(data,terms,a.pause_ms,gaps)
        body=srt(cues)
        out=root(a.out) if a.out else child(local,'素材','AI参考','字幕')
        out.mkdir(parents=True,exist_ok=True)
        base=f'{local.name}_{a.episode:02}'
        dest=child(out,base+'.srt')
        if dest.exists() and dest.read_text(encoding='utf-8-sig')!=body:
            dest=child(out,base+'_'+digest(body)[:8]+'.srt')
        if not dest.exists():
            with dest.open('x',encoding='utf-8-sig',newline='\r\n') as f:f.write(body)
        check(dest.read_text(encoding='utf-8-sig')==body,'同名文件冲突，未覆盖')
        record(local,a.episode,'fine',[src])
        record(local,a.episode,'srt',[dest])
        display({**info,'output':str(dest),'count':len(cues),'max':max(len(x[2]) for x in cues),
                 'short_review_ms':[a for a,b,t,k in cues if b-a<250][:20]})
if __name__=='__main__':run(main)
