"""Plan first, copy only an explicitly approved immutable inventory. Windows."""
import argparse, collections, os, shutil, subprocess, sys, time
from pathlib import Path
from core import (root,work,child,check,read,save,filehash,fileinfo,digest,stamp,lock,display,run,redir)
from episodes import select

def inventory(local,server,opts):
    check(local!=server and local not in server.parents and server not in local.parents,
          "本地与源目录重叠")
    result=select(local,server,opts)
    records=[]
    for group in result['groups']:
        folder=group['folder']
        parent=child(server,result['source_media'],folder)
        def walk(base,rel):
            if rel:records.append(['dir',rel,None])
            for p in sorted(base.iterdir(),key=lambda x:x.name):
                check(not redir(p),"跳过重解析点前请核实 "+str(p))
                if p.is_dir():walk(p,rel+[p.name])
                else:records.append(['media',rel+[p.name],fileinfo(p)])
        pos=len(records)
        walk(parent,[folder])
        group['files']=sum(k=='media' for k,r,f in records[pos:])
        group['bytes']=sum(f[0] for k,r,f in records[pos:] if f)
        if not group['files']:result['issues'].append("空素材目录 "+folder)
        if group['xml']:
            xp=child(server,result['source_xml'],group['xml'])
            records.append(['xml',[group['xml']],fileinfo(xp)+[filehash(xp)]])
    result.update(local=str(local),server=str(server),options=opts,files=records,schema=1,
                  bytes=sum(f[0] for k,r,f in records if f))
    return result

def source(plan,k,parts):
    return child(Path(plan['server']),plan['source_xml' if k=='xml' else 'source_media'],*parts)

def target(plan,k,parts):
    return child(Path(plan['local']),'素材','合板xml文件' if k=='xml' else '合板素材',*parts)

def identical(a,b,info):
    if not b.is_file() or b.stat().st_size!=info[0]:return False
    if len(info)>2:return filehash(b)==info[2]
    return b.stat().st_mtime_ns==info[1] or filehash(a)==filehash(b)

def space(plan):
    existing=0;remaining=0;conflicts=[]
    for k,r,f in plan['files']:
        b=target(plan,k,r)
        if k=='dir':
            if b.exists() and not b.is_dir(): conflicts.append(str(b))
        elif not b.exists():remaining+=f[0]
        elif identical(source(plan,k,r),b,f):existing+=1
        else:conflicts.append(str(b))
    free=shutil.disk_usage(plan['local']).free
    return dict(free_bytes=free,remaining_bytes=remaining,existing_files=existing,
                conflicts=conflicts,enough_space=remaining<=free)

def check_ready(plan,capacity):
    check(not plan['issues'] and not capacity['conflicts'] and capacity['enough_space'],
          "有未配对 XML、空目录、目标冲突或空间不足。未覆盖任何原文件，请更新清单。")

def pstate(w):return child(w,'copy.json')
def current(w):return read(child(w,'current.json'))
def plan_path(w,token):
    check(len(token)==16 and all(c in '0123456789abcdef' for c in token),'清单编号格式错误')
    return child(w,'plans',token+'.json')

def approved(local,token):
    w=work(local)
    check(current(w)['id']==token,"清单已更新，旧确认无效")
    plan=read(plan_path(w,token))
    check(plan['local']==str(local) and digest(plan)[:16]==token,"清单内容或项目已改变，停止")
    return plan

def summary(plan,token,capacity):
    return dict(id=token,**{k:v for k,v in plan.items() if k not in ('files','schema','options')},
                **capacity,target_media=str(target(plan,'media',[])),target_xml=str(target(plan,'xml',[])))

def plan_cmd(args):
    local,server=root(args.local),root(args.server)
    opts={k:getattr(args,k) for k in ('episodes','media','xml','include','exclude')}
    opts['map']={}
    for x in args.pair or []:
        a,sep,b=x.partition('=')
        check(sep and a not in opts['map'],'请使用 --pair "文件夹=文件.xml"')
        opts['map'][a]=b
    plan=inventory(local,server,opts)
    w=work(local)
    cap=space(plan)
    token=digest(plan)[:16]
    report=summary(plan,token,cap)
    report['status']='blocked' if plan['issues'] or cap['conflicts'] or not cap['enough_space'] else 'awaiting_user'
    with lock(child(w,'transfer.lock')):
        save(plan_path(w,token),plan)
        save(child(w,'current.json'),report)
    display(report)

def notify(workspace,ok):
    try:
        exe=Path(sys.executable).parent.parent/'native/powershell/pwsh.exe'
        if not exe.is_file():
            exe=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
        subprocess.Popen([str(exe),'-NoProfile','-NonInteractive','-WindowStyle','Hidden','-File',
            str(Path(__file__).with_name('notify.ps1')),workspace.parent.name,
            "合板素材和 XML 校验完成，返回 Codex 输入“继续”。" if ok else "复制未完成，返回 Codex 查询进度和失败清单。"],
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW)
    except OSError: pass

def robocopy(src,dst,names,log):
    dst.mkdir(exist_ok=True,parents=True)
    exe=Path(os.environ['SystemRoot'])/'System32'/'robocopy.exe'
    cmd=[str(exe),str(src),str(dst),*names,'/Z','/R:2','/W:3','/MT:4','/COPY:DAT',
         '/XJ','/NP','/NJH','/NJS','/UNILOG+:'+str(log)]
    cp=subprocess.run(cmd,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    check(0<=cp.returncode<8,f'Robocopy 返回 {cp.returncode}，检查 {log}')

def transfer(plan,w,token,progress):
    log=child(w,'logs',token+'.log')
    log.parent.mkdir(exist_ok=True,parents=True)
    for kind in ['media','xml']:
        pending=collections.defaultdict(list)
        for k,r,f in plan['files']:
            if k=='dir' and kind=='media':
                target(plan,k,r).mkdir(parents=True,exist_ok=True)
            if k!=kind:continue
            src=source(plan,k,r);dst=target(plan,k,r)
            if dst.exists():
                check(identical(src,dst,f),"本地文件冲突 "+str(dst))
                progress['skipped']+=1
            else:pending[tuple(r[:-1])].append((r,f))
        for parent,entries in pending.items():
            folder=source(plan,kind,parent)
            temp=child(w,'staging',token,kind,*parent)
            for start in range(0,len(entries),48):
                batch=entries[start:start+48]
                progress.update(phase=kind,source=str(folder),updated=stamp())
                save(pstate(w),progress)
                for r,f in batch:
                    check(fileinfo(source(plan,kind,r))==f[:2],"源文件发生变化，需重新复核 "+str(r))
                    child(temp,r[-1])
                robocopy(folder,temp,[r[-1] for r,f in batch],log)
                for r,f in batch:
                    src=source(plan,kind,r);dst=target(plan,kind,r)
                    tmp=child(temp,r[-1])
                    check(fileinfo(src)==f[:2] and identical(src,tmp,f),
                          "源文件已变化或复制检验失败 "+str(src))
                    dst.parent.mkdir(parents=True,exist_ok=True)
                    check(not dst.exists(),"目标已存在，不覆盖 "+str(dst))
                    # Windows rename is atomic on the same volume and refuses replacement.
                    tmp.rename(dst)
                    progress['copied']+=1
                save(pstate(w),progress)
    check(inventory(Path(plan['local']),root(plan['server']),plan['options'])==plan,
          "复制期间名单或源目录有变化，保留已复制文件，需重新列单")
    cap=space(plan)
    check_ready(plan,cap)
    check(cap['existing_files']==progress['total'],"缺少目标文件")
    receipt=[fileinfo(target(plan,k,r)) for k,r,f in plan['files'] if k!='dir']
    progress['local_inventory']=digest(receipt)
    progress.update(status='verified',phase='verified',updated=stamp(),log=str(log),
                    verification="媒体文件数、路径、大小与修改时间，时间不同时比对内容。XML 比对 SHA-256。")
    save(pstate(w),progress)

def execute(local,token,silent):
    check(os.name=='nt','复制任务仅适用于 Windows')
    w=work(local)
    with lock(child(w,'transfer.lock')):
        plan=approved(local,token)
        ticket=read(child(w,'approval.json'))
        check(ticket['id']==token and ticket['path']==str(local),'未确认当前清单')
        progress=dict(id=token,status='running',pid=os.getpid(),phase='rechecking',updated=stamp(),
                      total=sum(k!='dir' for k,r,f in plan['files']),copied=0,skipped=0)
        save(pstate(w),progress)
        try:
            check(inventory(local,root(plan['server']),plan['options'])==plan,
                  "复核后文件或名单发生变化。请重新生成并确认清单")
            check_ready(plan,space(plan))
            transfer(plan,w,token,progress)
        except Exception as ex:
            progress.update(status='failed',error=str(ex),updated=stamp())
            save(pstate(w),progress)
            if not silent:notify(w,False)
            raise
        if not silent:notify(w,True)
        return progress

def start(args):
    local=root(args.local);w=work(local);token=args.approve or args.resume
    with lock(child(w,'transfer.lock')):
        plan=approved(local,token)
        check_ready(plan,current(w))
        path=child(w,'approval.json')
        if args.approve:save(path,dict(id=token,path=str(local),at=stamp()))
        else:check(read(path,{ }).get('id')==token,"没有该清单的有效确认")
    if args.foreground:
        display(execute(local,token,args.silent));return
    cmd=[sys.executable,'-B','-X','utf8',str(Path(__file__).resolve()),'_worker',str(local),token]
    if args.silent:cmd.append('--silent')
    logfile=child(w,'worker.log')
    with logfile.open("ab") as f:
        p=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=f,stderr=f,cwd=str(w),
                         creationflags=subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.CREATE_NO_WINDOW)
    for i in range(60):
        s=read(pstate(w),{})
        if s.get('pid')==p.pid:
            display(s);return
        if p.poll() is not None:
            s=read(pstate(w),{})
            check(s.get('pid')==p.pid,'后台启动失败，检查 '+str(logfile))
            display(s);return
        time.sleep(.15)
    raise RuntimeError('没有收到启动信号，请查状态，勿重复启动')

def status(local):
    w=work(local)
    latest=read(child(w,'current.json'),{})
    st=read(pstate(w),{})
    if st.get('status')=='running':
        try:
            with lock(child(w,'transfer.lock')):st['status']='interrupted'
        except ValueError: pass
    matches=bool(st) and st.get('id')==latest.get('id')
    xml=read(child(w,'xml-status.json'),{})
    if (not matches or latest.get('status')=='blocked' or xml.get('id')!=latest.get('id')
            or st.get('status')!='verified' or xml.get('receipt')!=st.get('local_inventory')):xml={}
    return dict(project=str(local),latest_plan=latest.get('id'),
                plan_state=st.get('status') if matches and latest.get('status')!='blocked' else latest.get('status'),
                last_transfer=st, matches_current=matches,
                xml={k:xml[k] for k in ('status','ready','directory') if k in xml},
                progress=read(child(w,'progress.json'),{}))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    for name in ('plan','copy','status','show','_worker'):
        a=sub.add_parser(name);a.add_argument('local')
        if name=='plan':
            a.add_argument('server')
            for k in ('episodes','media','xml'):a.add_argument('--'+k)
            for k in ('include','exclude','pair'):a.add_argument('--'+k,action='append')
        elif name=='copy':
            g=a.add_mutually_exclusive_group(required=True)
            g.add_argument('--approve');g.add_argument('--resume')
            a.add_argument('--foreground',action='store_true')
        elif name=='_worker':a.add_argument('token')
        if name in ('copy','_worker'):a.add_argument('--silent',action='store_true')
    args=p.parse_args()
    if args.command=='plan':plan_cmd(args)
    elif args.command=='copy':start(args)
    elif args.command=='status':display(status(root(args.local)))
    elif args.command=='show':display(current(work(args.local)))
    else:execute(root(args.local),args.token,args.silent)
if __name__=='__main__':run(main)
