"""Search the existing local playlists or sound library. No playback or download."""
from core import LIBRARY,check,display,run,root,child,redir
from lxml import html
import argparse,re,os,json

BLOCK=re.compile(r'衣|布料|布帛|布匹|棉布|裤|裙|外套|夹克|衬衫|丝绸|毛巾|纺织|织物|服装|衣物|皮革摩擦|fabric|cloth|shirt|pants|jacket|silk|denim|garment|rustl|textile|sleeve|dress',re.I)
def playlist(folder):
    from portable import index_path
    f=index_path() if folder==LIBRARY else child(folder,'网易云音乐歌单索引.html')
    doc=html.fromstring(f.read_bytes(),parser=html.HTMLParser(encoding='utf-8',no_network=True))
    entries=doc.xpath('//script[@id="pr-drama-blocks"]/text()')
    side=f.with_suffix('.黑名单.json')
    record=json.loads(entries[0]) if entries else (json.loads(side.read_text(encoding='utf-8-sig')) if side.is_file() else {})
    excluded=record.get('playlist',{})
    for sec in (doc.xpath('//section[@data-account]') or [doc]):
        account=''.join(sec.xpath('h2/text()')).strip()
        for tr in sec.xpath('.//tr[@data-row]'):
            cells=[td.text_content().strip() for td in tr.xpath('./td')]
            if len(cells)<6:continue
            hrefs=tr.xpath('.//a/@href')
            url=next((url for url in hrefs if re.match(r'^https?://music\.163\.com/(?:#/)?playlist\?id=\d+$',url)),'')
            if url and url.split('=')[-1] in excluded:continue
            if not url and cells[1] in excluded.values():continue
            yield dict(account=account,name=cells[1],count=cells[2],category=cells[3],creator=cells[4],url=url,
                        locator='歌单' if url else '仅主页，待核实独立链接')
def sounds(folder):
    base=child(folder,'音效包')
    check(base.is_dir(),'个人音效包不可访问')
    for d,sub,files in os.walk(base):
        from pathlib import Path
        path=Path(d)
        sub[:]=sorted(x for x in sub if not redir(path/x) and not BLOCK.search(x))
        for s in sorted(files):
            if BLOCK.search(s) or redir(path/s):continue
            if (path/s).suffix.lower() in {'.mp3','.wav','.flac','.aac','.m4a','.aif','.aiff','.ogg'}:
                yield dict(name=s,path=str(path/s))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('kind',choices=['playlist','foley'])
    p.add_argument('keywords',nargs='+')
    p.add_argument('--limit',type=int,default=12)
    p.add_argument('--library',default=LIBRARY)
    a=p.parse_args();check(1<=a.limit<=60,'数量应在 1 至 60 之间')
    source=(playlist if a.kind=='playlist' else sounds)(root(a.library))
    seen=set();matches=[]
    for n,row in enumerate(source):
        full=' '.join(row.values()).casefold()
        score=sum((5 if k.casefold() in row['name'].casefold() else 1 if k.casefold() in full else 0)
                  for k in a.keywords if k)
        if not score:continue
        identity=row.get('url') or str(row)
        if identity in seen:continue
        seen.add(identity)
        matches.append((-score,n,row))
    display({'matches':len(matches),'items':[t[2] for t in sorted(matches)[:a.limit]],
             'note':'未试听，仅本地文件名筛选，必须确认拟真且无布料声' if a.kind=='foley' else '仅为歌单，不证明任何曲目收录或已试听'})
if __name__=='__main__':run(main)
