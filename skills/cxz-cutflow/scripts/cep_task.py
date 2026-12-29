"""Prepare isolated Premiere 23 test copies and read CEP receipts. Never launches Premiere."""
import argparse, secrets, shutil, re
from pathlib import Path
from urllib.parse import unquote
from core import root, child, work, read, save, check, display, run, fileinfo, filehash, lock, digest, stamp, redir
from intake import current,approved,target,pstate
from localize import parse

def template(local, name):
    folder=child(local,'PR工程文件')
    files=[p for p in folder.iterdir() if p.suffix.lower()=='.prproj' and p.is_file()
           and not redir(p) and not re.search(r'Auto.Save|自动保存|_CEP测试|备份|backup',p.stem,re.I)]
    if name:files=[p for p in files if p.name==name]
    check(len(files)==1,'必须确定唯一模板。可用 --template 指定工程原文件名 '+str([p.name for p in files]))
    check(files[0].stat().st_size>0,'空工程文件')
    return files[0]

def inventory(local):
    w=work(local)
    meta=current(w)
    check(meta.get('status')!='blocked','本批清单仍有冲突')
    token=meta['id']
    plan=approved(local,token)
    state=read(pstate(w))
    report=read(child(w,'xml-status.json'))
    check(state.get('id')==report.get('id')==token and state.get('status')=='verified'
          and report.get('status')=='localized','请先完成本批复制及 XML 本地化')
    receipt=[];media=set();original={}
    for k,r,f in plan['files']:
        if k=='dir':continue
        p=target(plan,k,r)
        receipt.append(fileinfo(p))
        if k=='media':media.add(p)
        else:
            check(filehash(p)==f[2],'原始 XML 已变更')
            original[r[0]]=p
    check(digest(receipt)==state['local_inventory']==report['receipt'],'本地素材已变更，请重新校验')
    groups=plan['groups']
    check(len(groups)==len(report['items'])==report['ready']>0,'组数与本地化结果不符')
    result=[]
    for g,row in zip(groups,report['items']):
        p=child(local,'素材','本地导入XML',token,g['xml'])
        check(row['group']==g['folder'] and Path(row['source'])==original[g['xml']] and
              Path(row['import_file'])==p and filehash(p)==row['sha256'],'导入副本变更或错配 '+p.name)
        tree=parse(p.read_bytes())
        seq=tree.xpath('//*[local-name()="sequence"]')
        check(len(seq)==1 and seq[0].xpath('string(./*[local-name()="name"])').strip()=='Synced Sequence',
              '仅支持单个 Synced Sequence，请先核对 '+p.name)
        refs=set()
        for el in tree.xpath('//*[local-name()="pathurl"]'):
            uri=(el.text or '').strip()
            check(uri.startswith('file://localhost/'),'包含未转换的路径')
            path=Path(unquote(uri[len('file://localhost/'):],errors='strict'))
            check(path in media,'发现本批清单外的素材 '+str(path))
            refs.add(str(path))
        check(refs,'空 XML '+p.name)
        result.append(dict(folder=g['folder'],xml=str(p),sha256=row['sha256'],media=sorted(refs)))
    return token,result

def prepare(local,filename,only):
    w=work(local)
    with lock(child(w,'transfer.lock')):
        original=template(local,filename)
        token,groups=inventory(local) if not only else ('',[])
        runid=secrets.token_hex(8)
        folder=child(w,'cep-tests',runid)
        copy=child(folder,original.stem+'_CEP测试.prproj')
        check(len(str(copy))<240,'测试副本路径过长')
        before=filehash(original)
        folder.mkdir(parents=True,exist_ok=False)
        with original.open('rb') as src,copy.open('xb') as dst:
            shutil.copyfileobj(src,dst,4*1024*1024)
        check(filehash(copy)==before==filehash(original),'建立副本期间源工程变化，停止')
        task=dict(schema=2,mode='trial',run=runid,title=local.name,project=str(copy),originalSha=before,
                  created=stamp(),batch=token,groups=groups)
        taskfile=child(folder,'cep-task.json')
        save(taskfile,task)
        display(dict(run=runid,project=str(copy),task=str(taskfile),groups=len(groups),source_unchanged=True))

def report(local,runid):
    check(re.fullmatch('[0-9a-f]{16}',runid),'任务编号格式不符')
    folder=child(work(local),'cep-tests',runid)
    task=read(child(folder,'cep-task.json'))
    check(task['run']==runid and task['mode']=='trial','任务不符')
    logs=[]
    for p in sorted(folder.glob('receipt-*.json')):
        if not re.fullmatch(r'receipt-\d{13}-[0-9]+\.json',p.name):continue
        obj=read(p)
        check(obj['run']==runid and obj['project']==task['project'],'回执与测试工程不符')
        logs.append(dict(op=obj['op'],ok=obj['ok'],message=obj['message'],file=p.name))
    display(dict(run=runid,project=task['project'],batch=task['batch'],groups=len(task['groups']),
                 receipts=logs,latest=logs[-1] if logs else None))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    subs=p.add_subparsers(dest='op',required=True)
    a=subs.add_parser('prepare');a.add_argument('local');a.add_argument('--template')
    a.add_argument('--timeline-only',action='store_true',help='已初整工程，仅生成当前序列测试任务，无导入或批量改帧权限')
    b=subs.add_parser('status');b.add_argument('local');b.add_argument('run')
    a=p.parse_args();local=root(a.local)
    if a.op=='prepare':prepare(local,a.template,a.timeline_only)
    else:report(local,a.run)
if __name__=='__main__':run(main)
