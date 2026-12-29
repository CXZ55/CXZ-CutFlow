"""Maintain editor-confirmed per-episode progress, music decisions and feedback."""
from core import root,work,child,save,read,lock,stamp,display,check,run,fileinfo,LIBRARY
from pathlib import Path
import argparse,re
STAGES=('rough','foley','music','fine','srt','notes')
def record(local,ep,stage,files):
    w=work(local)
    entries=[]
    for path in files:
        p=Path(path).resolve(strict=True)
        entries.append({"file":str(p),"identity":fileinfo(p)})
    if stage=='foley':check(len({r['file'] for r in entries})==2 and all(x['file'].lower().endswith('.mp3') for x in entries),'每集只收两条独立 MP3')
    if stage=='srt':check(len(entries)==1 and entries[0]['file'].lower().endswith('.srt'),'每集只收一份 SRT')
    if stage in ['rough','fine']:check(len(entries)==1,'请指定唯一视频版本')
    with lock(child(w,'journal.lock')):
        path=child(w,'progress.json')
        state=read(path,{'title':local.name,'episodes':{}})
        epstate=state['episodes'].setdefault(str(ep),{})
        if stage in ['rough','fine'] and epstate.get(stage,{}).get('files')!=entries:
            for dep in (['foley','music','fine','srt'] if stage=='rough' else ['srt']):
                if dep in epstate:epstate[dep]['review']=True
        epstate[stage]={'at':stamp(),'files':entries,'review':False}
        save(path,state)

def report(local):
    w=work(local)
    state=read(child(w,'progress.json'),{'title':local.name,'episodes':{}})
    rows=[]
    for ep,d in state['episodes'].items():
        flagged=set()
        for stage,v in d.items():
            if v['review']:flagged.add(stage)
            for entry in v['files']:
                try:
                    if fileinfo(Path(entry['file']))!=entry['identity']:flagged.add(stage)
                except (ValueError,OSError):flagged.add(stage)
        if 'rough' in flagged:flagged.update({'music','foley','fine','srt'}&set(d))
        if 'fine' in flagged and 'srt' in d:flagged.add('srt')
        rows.append(dict(episode=ep,stages=list(d),review=sorted(flagged)))
    return rows

def key(song):
    return re.sub(r'\s+','',song).casefold()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('record','music','feedback','review'):
        s=sub.add_parser(cmd)
        s.add_argument('local')
        if cmd!='review':s.add_argument('episode',type=int)
        if cmd=='record':
            s.add_argument('stage',choices=STAGES)
            s.add_argument('files',nargs='+')
        if cmd=='music':
            s.add_argument('decision',choices=['推荐','已用','否决','替换'])
            s.add_argument('song',help='歌名及歌手');s.add_argument('--id',type=int)
            s.add_argument('--note',default='')
        if cmd=='feedback':
            s.add_argument('scope',choices=['单集','案例','长期'])
            s.add_argument('note')
        if cmd=='review':s.add_argument('--song')
    a=p.parse_args()
    local=root(a.local);w=work(local)
    if a.cmd=='review':
        history=read(child(w,'music-history.json'),[])
        if a.song:history=[h for h in history if key(a.song) in key(h['song'])]
        display({'progress':report(local),'music':history,'feedback':read(child(w,'feedback.json'),[]),
                 'long_term':read(child(LIBRARY,'pr-drama-长期偏好.json'),[])})
        return
    check(a.episode>0,'集数必须为正')
    if a.cmd=='record':
        record(local,a.episode,a.stage,a.files)
        display(report(local));return
    item=dict(episode=a.episode,project=local.name,at=stamp(),note=a.note)
    parent=w
    if a.cmd=='music':
        item.update(song=a.song,id=a.id,decision=a.decision)
        name='music-history.json'
    else:
        item['scope']=a.scope
        name='feedback.json'
        if a.scope=='长期':
            parent=root(LIBRARY);name='pr-drama-长期偏好.json'
    path=child(parent,name)
    with lock(child(parent,'.pr-drama-journal.lock')):
        previous=read(path,[])
        if not previous or any(previous[-1].get(k)!=v for k,v in item.items() if k!='at'):
            previous.append(item)
            save(path,previous)
    display(item)
if __name__=='__main__':run(main)
