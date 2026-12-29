"""Machine-local settings and feature prerequisites for CXZ-CutFlow."""
import json
import os
from pathlib import Path

ROOT = Path(os.environ['LOCALAPPDATA'])/'CXZ-CutFlow'


def settings():
    path = ROOT/'config.json'
    if not path.exists():
        return {}
    return json.loads(path.read_text('utf-8-sig'))


def location(key, default=None):
    value = settings().get(key)
    if value:
        path = Path(value)
        if not path.is_absolute():
            raise ValueError('CXZ-CutFlow 配置路径必须为绝对路径')
        return path
    return ROOT/default if default else None


def model_path():
    directory = location('whisper_model', 'models/large-v3-turbo')
    required = ['model.bin', 'config.json', 'tokenizer.json']
    if not all((directory/name).is_file() for name in required):
        raise ValueError('Whisper 模型未安装，请在 Codex 中运行 $cxz-cutflow drama install')
    return directory


def denoise_path():
    file = location('denoise_model', 'models/sh.rnnn')
    if not file.is_file():
        raise ValueError('降噪模型未安装，请在 Codex 中运行 $cxz-cutflow drama install')
    return file


def index_path():
    return location('playlist_index', 'resources/网易云音乐歌单索引.html')


def check_prerequisites(feature):
    if feature in ('music', 'theme', 'refresh'):
        from musiclist import read_rows
        path = index_path()
        if not path.is_file():
            raise ValueError('未绑定歌单，请在配乐偏好中导入索引')
        read_rows(path)
    if feature in ('captions', 'music', 'scenes'):
        model_path()
        import faster_whisper
    if feature == 'voice':
        denoise_path()
        from faster_whisper import vad
    if feature in ('captions', 'music', 'scenes', 'voice', 'foley'):
        import av
        import numpy
    if feature == 'script':
        import pypdfium2


def import_index(source):
    from musiclist import read_rows, write_rows
    dest = index_path()
    source = Path(source)
    incoming = read_rows(source)
    if dest.exists():
        rows = read_rows(dest)
        backup = dest.with_suffix('.html.bak')
        if not backup.exists():
            with backup.open('xb') as handle:
                handle.write(dest.read_bytes())
        from blocks import load, side
        previous = load()
        exclusions = side()
        if previous != {'song': {}, 'playlist': {}}:
            from core import save
            save(exclusions, previous)
        rows.update(incoming)
    else:
        rows = incoming
    write_rows(dest, rows)
    return {'count':len(rows)}
