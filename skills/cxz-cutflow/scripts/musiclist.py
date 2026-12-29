"""Build a portable NetEase playlist index from explicit metadata inputs."""
import argparse
import csv
import html
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


def playlist_id(value):
    value = str(value).strip()
    if re.fullmatch(r'[1-9][0-9]{0,18}', value):
        return value
    url = urlsplit(value)
    if url.scheme == 'https' and url.netloc in ('music.163.com', 'www.music.163.com'):
        target = urlsplit(url.fragment) if url.fragment else url
        if target.path.rstrip('/') == '/playlist':
            found = parse_qs(target.query).get('id', [])
            if len(found) == 1 and re.fullmatch(r'[1-9][0-9]{0,18}', found[0]):
                return found[0]
    raise ValueError(f'无效歌单 ID 或链接：{value[:70]}')


class IndexReader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.active = False
        self.cell = None
        self.cells = []
        self.link = None
        self.rows = []

    def handle_starttag(self, tag, attrs):
        items = dict(attrs)
        if tag == 'tr':
            self.active = 'data-row' in items
            self.cells, self.link, self.cell = [], None, None
        if self.active and tag == 'td':
            self.cell = []
        if self.active and tag == 'a':
            try:
                self.link = playlist_id(items.get('href', ''))
            except ValueError:
                pass

    def handle_data(self, data):
        if self.active and self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if self.active and tag == 'td' and self.cell is not None:
            self.cells.append(''.join(self.cell).strip())
            self.cell = None
        if tag == 'tr' and self.active:
            if self.link and len(self.cells) >= 5:
                _, name, count, source, creator = self.cells[:5]
                self.rows.append(dict(id=self.link, name=name, creator=creator, count=count, source=source))
            self.active = False


def read_rows(path):
    if path.stat().st_size > 12_000_000:
        raise ValueError('索引文件大于 12 MB')
    data = path.read_text('utf-8-sig')
    suffix = path.suffix.lower()
    if suffix == '.json':
        rows = json.loads(data)
        if isinstance(rows, dict):
            rows = rows['playlists']
    elif suffix == '.csv':
        rows = list(csv.DictReader(data.splitlines()))
    elif suffix in ('.html', '.htm'):
        reader = IndexReader()
        reader.feed(data)
        rows = reader.rows
    else:
        rows = [{'url': line} for line in data.splitlines() if line.strip() and not line.lstrip().startswith('#')]
    if not isinstance(rows, list) or not rows:
        raise ValueError('没有读到带明确歌单 ID 的记录。仅指向创作者主页的旧记录需要先补歌单链接。')
    result = {}
    for item in rows:
        pid = playlist_id(item.get('id') or item.get('url') or '')
        name = str(item.get('name') or '').strip()[:240] or f'歌单 {pid}'
        creator = str(item.get('creator') or '').strip()[:120]
        source = str(item.get('source') or '').strip()[:120]
        count = str(item.get('count') or '')[:10]
        result[pid] = dict(id=pid, name=name, creator=creator, count=count if count.isdecimal() else '', source=source)
    return result


def write_rows(path, rows):
    escape = html.escape
    document = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>CXZ-CutFlow 歌单索引</title>',
                '<h1>CXZ-CutFlow 歌单索引</h1><table><thead><tr><th>编号</th><th>歌单</th><th>曲数</th><th>来源</th><th>创建者</th><th>链接</th></tr></thead><tbody>']
    for pid, item in rows.items():
        columns = ''.join(f'<td>{escape(text)}</td>' for text in (pid,item['name'],item['count'],item['source'],item['creator']))
        document.append(f'<tr data-row>{columns}<td><a href="https://music.163.com/#/playlist?id={pid}">查看</a></td></tr>')
    document.append('</tbody></table></html>')
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    with tmp.open('x', encoding='utf-8') as handle:
        handle.write('\n'.join(document))
    tmp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['create', 'update', 'inspect'])
    parser.add_argument('inputs', nargs='+', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    rows = {}
    for source in args.inputs:
        rows.update(read_rows(source))
    if args.action == 'inspect':
        print(json.dumps(list(rows.values()), ensure_ascii=False))
        return
    out = args.out
    if not out or out.suffix.lower() != '.html':
        parser.error('请指定 --out 输出 HTML')
    if any(out.resolve() == p.resolve() for p in args.inputs):
        parser.error('请输入不同的输出路径')
    if args.action == 'create' and out.exists():
        parser.error('索引已存在，请选择新路径或使用 update')
    if args.action == 'update':
        old = read_rows(out)
        for pid, item in rows.items():
            if pid in old:
                for field in ('creator', 'source', 'count'):
                    if not item[field]:
                        item[field] = old[pid][field]
                if item['name'] == f'歌单 {pid}':
                    item['name'] = old[pid]['name']
        # Do not remove entries omitted by a partial export.
        old.update(rows)
        rows = old
        backup = out.with_suffix('.html.bak')
        if not backup.exists():
            with backup.open('xb') as handle:
                handle.write(out.read_bytes())
    write_rows(out, rows)
    print(f'已写入 {len(rows)} 份歌单 · {out}')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(str(exc))
