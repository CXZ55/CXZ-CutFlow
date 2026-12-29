"""Generate import-only, versioned XMEML copies from a verified local inventory."""
import argparse, collections, os, re, tempfile, sys
from pathlib import Path
from urllib.parse import quote,unquote
from lxml import etree
from core import root,work,child,check,read,save,stamp,lock,display,run,filehash,digest,fileinfo
from intake import approved,current,pstate,target

def parts(uri):
    s=uri.strip().replace('\\','/')
    check(not re.match(r'(?i)^[a-z]{2,}:',s) or s.lower().startswith('file:'),'不能处理非本地媒体 URI')
    s=unquote(re.sub(r'(?i)^file:(?://localhost)?','',s),errors='strict').replace('\\','/')
    return [x.casefold() for x in s.split('/') if x and x!='.']

def file_url(p):
    path=p.as_posix()
    check(re.match(r'^[a-zA-Z]:/',path),'导入副本仅支持本地盘符')
    return 'file://localhost/'+quote(path,safe='/')

def match(uri,index,group):
    bits=parts(uri)
    check(bits and '..' not in bits,'无法规范化媒体路径')
    options=index.get(bits[-1],[])
    check(options,'本批素材找不到此文件')
    scores=[]
    for names,p in options:
        score=0
        for orig,local in zip(reversed(bits),reversed(names)):
            if orig!=local:break
            score+=1
        scores.append((score,p,names))
    high=max(x[0] for x in scores)
    best=[x for x in scores if x[0]==high]
    check(len(best)==1,'同名文件歧义，无法确定唯一机位和目录')
    score,p,names=best[0]
    # For repeated names require a matching parent (and never prefer the current
    # bin over an equally plausible shared file). Reject conflicting camera hints.
    if len(options)>1:
        check(score>=2,'同名素材缺乏足够目录信息')
    hints={r[0][0] for r in options}
    known=set(index.get(None,[]))|hints
    refs=set(bits[:-1])&known
    check(not refs or refs=={names[0]},'原引用的合板目录与本地候选冲突')
    roots={'合板素材','合板视频','合板文件','合板','合版素材',index.get('media_root','')}
    for i,folder in enumerate(bits[:-1]):
        if folder in roots and folder!=names[0]:
            check(bits[i+1]==names[0],'原合板目录不在本批或与候选冲突')
        if re.fullmatch(r'\d{1,3}-\d{1,3}[a-z]?(?:到\d{1,3}(?:-\d{1,3}[a-z]?)?)?',folder):
            check(folder in names[:-1],'原引用包含不同的集场号')
    if names[0]!=group.casefold():
        check(names[0] in bits[:-1],'疑似跨目录共用，原路径未指明候选目录')
    def camera(seq):
        for v in reversed(seq[:-1]):
            m=re.fullmatch(r'(?:(?:cam(?:era)?|机位|机)[ _-]*)?([abcd]|0?[1-4])(?:[ _-]*机(?:位)?)?',v)
            if m and (m[1].isalpha() or v!=m[1]):return m[1].lstrip('0')
    a,b=camera(bits),camera(names)
    check(not a or a==b,'机位不符，拒绝按文件名强配')
    return p

def parse(data):
    parser=etree.XMLParser(resolve_entities=False,no_network=True,load_dtd=False,
                           remove_blank_text=False,remove_comments=False,strip_cdata=False)
    tree=etree.fromstring(data,parser).getroottree()
    info=tree.docinfo
    check(not info.system_url and not info.public_id and not tree.xpath('//processing-instruction()')
          and not any(True for _ in tree.iter(etree.Entity)), 'XML 含外部引用、实体或处理指令，暂停')
    check(etree.QName(tree.getroot()).localname=='xmeml','仅支持 Premiere 可导入的 xmeml，请单独核查格式')
    return tree

def convert(data,index,group):
    tree=parse(data)
    urls=tree.xpath('//*[local-name()="pathurl"]')
    check(urls,'没有 pathurl 媒体引用')
    sequences=tree.xpath('//*[local-name()="sequence"]')
    check(sequences,'XML 没有 sequence')
    issues=[];paths=[];definitions={}
    for node in urls:
        value=(node.text or '').strip()
        try:
            parent=node.getparent()
            fid=parent.get('id') if etree.QName(parent).localname=='file' else None
            if fid:
                ref=parts(value)
                check(definitions.setdefault(fid,ref)==ref,'同一 file id 多个不同来源 '+fid)
            path=match(value,index,group)
            node.text=file_url(path)
            paths.append(str(path))
        except (ValueError,OSError) as ex:
            issues.append({'reference':value,'reason':str(ex)})
    # A file node with only an id is a reference. Check it has a definition.
    defs={el.get('id') for el in tree.xpath('//*[local-name()="file"][./*[local-name()="pathurl"]]')}
    for el in tree.xpath('//*[local-name()="file"][not(./*[local-name()="pathurl"])]'):
        if not el.get('id') or el.get('id') not in defs:
            issues.append({'reference':el.get('id','(无 ID)'),'reason':'未解析的 file 引用'})
    if issues:return None,issues,len(urls),len(sequences)
    output=etree.tostring(tree,encoding='UTF-8',xml_declaration=True,pretty_print=False)
    checked=parse(output)
    check([parts(el.text) for el in checked.xpath('//*[local-name()="pathurl"]')]==[parts(file_url(Path(p))) for p in paths],
          'XML 回读校验失败')
    return output,[],len(urls),len(sequences)

def localize(local):
    w=work(local)
    with lock(child(w,'transfer.lock')):
        manifest=current(w)
        check(manifest['status']!='blocked','本次清单存在未解决的冲突')
        token=manifest['id']
        plan=approved(local,token)
        state=read(pstate(w),{})
        check(state.get('id')==token and state.get('status')=='verified','本批复制尚未通过校验')
        path=child(w,'xml-status.json')
        save(path,dict(id=token,status='checking',at=stamp()))
        idx=collections.defaultdict(list)
        idx['media_root']=plan['source_media'].casefold()
        idx[None]=[x['folder'].casefold() for x in plan['groups']]
        hashes={};receipt=[]
        for k,r,f in plan['files']:
            if k=='dir':continue
            p=target(plan,k,r)
            check(p.is_file() and p.stat().st_size==f[0],"本地文件缺少或大小已变化 "+str(p))
            receipt.append(fileinfo(p))
            if k=='xml':hashes[r[0]]=f[2]
            else:idx[r[-1].casefold()].append(([x.casefold() for x in r],p))
        check(digest(receipt)==state.get('local_inventory'),'本地文件自上次校验后有变化，需重新校验')
        outdir=child(local,'素材','本地导入XML',token)
        report={'id':token,'receipt':state['local_inventory'],'at':stamp(),'items':[],'status':'review','directory':str(outdir)}
        for g in plan['groups']:
            src=target(plan,'xml',[g['xml']])
            item={'group':g['folder'],'source':str(src)}
            try:
                check(filehash(src)==hashes[g['xml']],'本地 XML 与原始清单不同')
                data,issues,n,seqs=convert(src.read_bytes(),idx,g['folder'])
                item.update(references=n,sequences=seqs)
                if issues:item['issues']=issues
                else:
                    dst=child(outdir,g['xml'])
                    dst.parent.mkdir(parents=True,exist_ok=True)
                    if dst.exists():check(dst.read_bytes()==data,'导入副本已存在且内容不同，不覆盖')
                    else:
                        with tempfile.NamedTemporaryFile(dir=dst.parent,delete=False) as f:
                            f.write(data)
                        Path(f.name).rename(dst)
                    item['import_file']=str(dst)
                    item['sha256']=filehash(dst)
            except (ValueError,etree.XMLSyntaxError,OSError) as e:
                item['issues']=[{'reason':str(e)}]
            report['items'].append(item)
        bad=[i for i in report['items'] if 'issues' in i]
        report['ready']=len(report['items'])-len(bad)
        if not bad:report['status']='localized'
        save(path,report)
        display(dict(report=str(path),status=report['status'],ready=report['ready'],
                     problems=[dict(group=i['group'],count=len(i['issues']),example=i['issues'][:3]) for i in bad]))
        if bad:sys.exit(3)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('local')
    local=root(parser.parse_args().local)
    w=work(local)
    with lock(child(w,'xml.lock')):
        localize(local)

if __name__=='__main__':run(main)
