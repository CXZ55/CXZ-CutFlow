"""Parse episode assignments and the editor's scene folder naming conventions."""
from core import check, redir, filehash, child
import re, unicodedata

def norm(text):
    return unicodedata.normalize('NFKC',text).translate(str.maketrans('—–～－~〜至','------到')).strip()

def span(a,b):
    a,b=int(a),int(b)
    check(0<a<=b<=999,"集数范围不明确 "+str((a,b)))
    return set(range(a,b+1))

def assignment(text):
    s=norm(text)
    s=re.sub(r'(剪辑名单|集数|分集|负责|第|集|[()\[\]【】:])','',s).strip()
    s=re.sub(r'\s*([-到])\s*',r'\1',s)
    check(bool(s),"没有有效集数")
    result=set()
    for token in re.split(r'[,、;+\s和及]+',s):
        m=re.fullmatch(r'(\d{1,3})(?:[-到](\d{1,3}))?',token)
        check(m,"无法确定集数，请在复核后指定范围 "+text)
        result.update(span(m[1],m[2] or m[1]))
    return sorted(result)

def read_roster(local,override=None):
    files=sorted((p for p in local.iterdir() if '剪辑名单' in p.name and p.suffix.lower()=='.txt'),key=str)
    matches=[];notes=[]
    for p in files:
        check(not redir(p) and p.stat().st_size<2_000_000,"名单文件异常 "+str(p))
        data=p.read_bytes()
        for enc in ('utf-16',) if data.startswith((b'\xff\xfe',b'\xfe\xff')) else ('utf-8-sig','gb18030'):
            try: s=data.decode(enc); break
            except UnicodeError: pass
        else: raise ValueError('剪辑名单编码无法读取')
        lines=[x.strip() for x in s.splitlines() if x.strip()]
        notes.append({"file":p.name,"review":s[:500],"truncated":len(s)>500,"sha256":filehash(p)})
        for item in [p.stem]+lines:
            try: matches.append(assignment(item))
            except ValueError: pass
    if override:
        return assignment(override),notes
    check(len(files)==1 and matches and all(x==matches[0] for x in matches),
          "名单缺失、无明确范围或存在冲突，需核实后用 --episodes 明确指定。"+str(notes)[:650])
    return matches[0],notes

def classify(name):
    """Return certain/candidate episode numbers and a warning. Dates are not episodes."""
    s=norm(name)
    s=re.sub(r'^(?:第|合板素材|合板|补拍|第)+[\s_-]*','',s)
    if re.match(r'^(?:\d{4,}|\d{1,2}[./月]\d{1,2})',s):
        return set(),"可能是日期或编号"
    s=re.sub(r'\s*([-到])\s*',r'\1',s)
    scene=r'第?(\d{1,3})(?:集)?(?:-\d{1,3}[a-zA-Z]?)?'
    try:
        m=re.fullmatch(scene+'到'+scene+r'([^\d]*)',s)
        if m:
            return span(m[1],m[2]),''
        if re.match(r'^\d+-\d+集[^\d]*$',s):
            a,b=re.findall(r'\d+',s)
            return span(a,b),''
        if re.search(r'共用|共享|通用',s) or re.search(r'\d(?:[a-zA-Z])?[,、+&\s]+\s*第?\d',s):
            # In "14-1 18-19手下素材共用", 1 is a scene. A larger second
            # number in a shared block is a possible episode, not a range.
            parts=re.findall(r'(\d+)(?:-(\d+)([a-zA-Z]?))?',s)
            nums=[int(a) for a,b,suf in parts]
            nums.extend(int(b) for a,b,suf in parts if b and not suf and int(b)>int(a))
            if not nums or not all(0<x<1000 for x in nums):
                return set(),'共用范围待核对'
            return set(nums),'共用素材，核对集数和场次' if '-' in s else ''
        m=re.fullmatch(r'(\d{1,3})(集)?(?:-(\d{1,3})([a-zA-Z]?))?([^\d]*)',s)
        if m:
            result=span(m[1],m[1])
            if m[3] and not m[4] and int(m[3])>int(m[1]) and not m[2]:
                return span(m[1],m[3]),'可能为场次或跨集范围，按最大范围列入候选'
            if not m[2] and not m[3] and m[5] and not re.search('补拍|上|下|空镜|补|打戏|特写|重拍',m[5]):
                return result,'数字含义待核对'
            return result,''
        if re.fullmatch(r'\d{1,3}(?:-\d{1,3}){2,}.*',s):
            return {int(x) for x in re.findall(r'\d+',s)},'多段编号，核对共用集数'
    except ValueError: pass
    return set(),'无法确定集数'

def pickdir(base,explicit,aliases):
    if explicit:
        p=child(base,explicit)
        check(p.is_dir(),"指定目录不存在 "+str(p))
        return p
    found=[p for p in base.iterdir() if p.name.casefold().replace(" ","") in aliases and p.is_dir() and not redir(p)]
    check(len(found)==1,"无法唯一确定目录，请按实际一级目录名指定 "+str(aliases))
    return found[0]

def select(local,server,opts):
    eps,notes=read_roster(local,opts.get('episodes'))
    media=pickdir(server,opts.get('media'),('合板素材','合板视频','合板文件','合板','合版素材'))
    xml=pickdir(server,opts.get('xml'),('合板xml文件','合板xml','xml文件','xml','合版xml'))
    check(media!=xml,'素材和 XML 目录不能相同')
    dirs={p.name:p for p in media.iterdir() if p.is_dir() and not redir(p)}
    extra=set(opts.get('include') or [])
    skip=set(opts.get('exclude') or [])
    check(not (extra&skip) and (extra|skip)<=dirs.keys(),'增减目录必须逐字匹配原名，且不能冲突')
    mapping=opts.get('map') or {}
    selected=[];doubts=[];problems=[]
    xmls=[p for p in xml.iterdir() if p.is_file() and p.suffix.casefold()=='.xml' and not redir(p)]
    def key(s):return re.sub(r'\s+','',norm(s).casefold())
    for name in sorted(dirs,key=lambda s:(int((re.search(r'\d+',s) or ['9999'])[0]),s)):
        ids,why=classify(name)
        if why:doubts.append({'folder':name,'reason':why})
        hit=sorted(set(eps)&ids)
        if name in skip or (not hit and name not in extra):continue
        candidates=[p.name for p in xmls if p.stem.casefold()==name.casefold()]
        if name in mapping:
            candidates=[p.name for p in xmls if p.name==mapping[name]]
        if len(candidates)!=1:
            problems.append({'folder':name,'issue':'需明确对应 XML','suggestions':[p.name for p in xmls if key(p.stem)==key(name)]})
        selected.append({'folder':name,'episodes':hit,'manual':name in extra,'xml':candidates[0] if len(candidates)==1 else None})
    pairs=[x['xml'] for x in selected if x['xml']]
    if len(pairs)!=len(set(pairs)):problems.append("多个目录指向同一份 XML")
    check(set(mapping)<={x['folder'] for x in selected},'存在指向清单外的 XML 映射')
    if not selected:problems.append("没有命中目录")
    uncovered=sorted(set(eps)-{e for item in selected for e in item['episodes']})
    return dict(episodes=eps,uncovered=uncovered,rosters=notes,source_media=media.name,source_xml=xml.name,
                groups=selected,review=doubts,excluded=sorted(skip),issues=problems)
