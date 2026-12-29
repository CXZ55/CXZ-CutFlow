"""Validate and deploy a CXZ-CutFlow release on Windows."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from zipfile import ZipFile

PANEL = 'cn.cxz.cutflow.panel'
ROOT = Path(os.environ['LOCALAPPDATA']) / 'CXZ-CutFlow'
EXTENSIONS = Path(os.environ['APPDATA']) / 'Adobe/CEP/extensions'
TARGET = EXTENSIONS / PANEL


def replace_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode='w', encoding='utf8') as stream:
        temp = Path(stream.name)
        json.dump(obj, stream, ensure_ascii=False, indent=2)
    os.replace(temp, path)


def read_json(path, default=None):
    if default is not None and not path.exists():
        return default
    return json.loads(path.read_text('utf-8-sig'))


def unpack(archive, stage):
    with ZipFile(archive) as z:
        listing = z.infolist()
        if sum(item.file_size for item in listing) > 32_000_000:
            raise ValueError('发布包体积异常')
        names = [item.filename for item in listing]
        if len(names) != len(set(n.casefold() for n in names)):
            raise ValueError('发布包内有重复文件')
        meta = json.loads(z.read('release.json'))
        files = meta['files']
        if meta['product'] != 'CXZ-CutFlow' or not re.fullmatch(r'\d+\.\d+\.\d+', meta['version']):
            raise ValueError('发布清单无效')
        if set(names) != set(files) | {'release.json'}:
            raise ValueError('发布清单与文件列表不一致')
        for name, expected in files.items():
            path = PurePosixPath(name)
            if path.parts[0] not in (PANEL, 'cxz-cutflow') or any(not re.fullmatch(r'[\w .-]+', s) or s in ('.','..') or s.endswith(('.', ' ')) for s in name.split('/')):
                raise ValueError(f'无效归档路径 {name}')
            data = z.read(name)
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f'发布文件校验失败 {name}')
            dest = stage.joinpath(*path.parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
    manifest = ET.parse(stage/PANEL/'CSXS/manifest.xml').getroot()
    if manifest.get('ExtensionBundleVersion') != meta['version'] or manifest.find('./ExtensionList/Extension').get('Id') != PANEL:
        raise ValueError('CEP 清单与发布版本不一致')
    return meta


def busy():
    output = subprocess.check_output(['tasklist.exe', '/FI', 'IMAGENAME eq Adobe Premiere Pro.exe', '/FO', 'CSV', '/NH'])
    if b'"adobe premiere pro.exe"' in output.lower():
        raise ValueError('请保存并关闭 Premiere Pro，再重新执行此操作')


def guard_target(path, marker):
    if path.exists() and (path.resolve() != path or not (path/marker).is_file()):
        raise ValueError(f'目标目录已有其他文件或为链接，请检查 {path}')


def install(archive, python, settings, skill_dir, update):
    if not python.is_file() or python.name.casefold() != 'python.exe':
        raise ValueError('请提供 Python 3.12 x64 环境中 python.exe 的路径')
    pythonw = python.with_name('pythonw.exe')
    if not pythonw.is_file():
        raise ValueError('该环境缺少 pythonw.exe')
    subprocess.run([str(python), '-I', '-B', '-c',
                    'import sys,struct,sqlite3;assert sys.version_info[:2]==(3,12) and struct.calcsize("P")==8;'
                    'sqlite3.connect(":memory:").execute("select json_valid(\'{}\')").fetchone()'],
                   check=True, timeout=20)
    busy()
    guard_target(TARGET, 'cxz-installed.json')
    config_path = ROOT/'config.json'
    config = read_json(config_path, {})
    config.update(settings)
    if not config.get('release_repository') and update:
        raise ValueError('请先配置 GitHub 发布仓库')
    EXTENSIONS.mkdir(parents=True, exist_ok=True)
    backup = EXTENSIONS.parent / 'CXZ-CutFlow-backups' / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    with tempfile.TemporaryDirectory(dir=EXTENSIONS.parent) as tmp:
        stage = Path(tmp)
        meta = unpack(archive, stage)
        current = read_json(TARGET/'cxz-installed.json', {})
        if update and current:
            number = lambda value: tuple(map(int, value.split('.')))
            if number(meta['version']) <= number(current['version']):
                print('已是同版或较新版本 · '+current['version'])
                return
        panel = stage/PANEL
        shutil.copytree(stage/'cxz-cutflow/scripts', panel/'service/cutflow_scripts')
        replace_json(panel/'bootstrap.json', {'pythonw': pythonw.as_posix()})
        replace_json(panel/'cxz-installed.json', {'version':meta['version']})
        keep = backup/'panel'
        saved_config = config_path.read_bytes() if config_path.exists() else None
        staged_skill = None
        if skill_dir is not None:
            guard_target(skill_dir,'SKILL.md')
            if skill_dir.name != 'cxz-cutflow':
                raise ValueError('Skill 目标目录必须为 cxz-cutflow')
            skill_dir.parent.mkdir(parents=True, exist_ok=True)
            staged_skill = Path(tempfile.mkdtemp(prefix='cxz-new-', dir=skill_dir.parent))
            shutil.copytree(stage/'cxz-cutflow', staged_skill, dirs_exist_ok=True)
        try:
            if TARGET.exists():
                backup.mkdir(parents=True, exist_ok=True)
                TARGET.rename(keep)
            panel.rename(TARGET)
            replace_json(config_path, config)
            if staged_skill is not None:
                keep_skill = staged_skill.with_name(staged_skill.name+'-previous')
                if skill_dir.exists():
                    skill_dir.rename(keep_skill)
                try:
                    staged_skill.rename(skill_dir)
                except OSError:
                    if keep_skill.exists():
                        keep_skill.rename(skill_dir)
                    raise
        except Exception:
            if TARGET.exists() and not panel.exists():
                TARGET.rename(panel)
            if keep.exists():
                keep.rename(TARGET)
            if saved_config is not None:
                config_path.write_bytes(saved_config)
            elif config_path.is_file():
                config_path.unlink()
            raise
    print('已部署 CXZ-CutFlow '+meta['version']+' · '+str(TARGET))
    print('CEP 加载与依赖自检请见安装说明。')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['verify', 'install', 'update', 'uninstall'])
    parser.add_argument('--asset', type=Path)
    parser.add_argument('--python', type=Path)
    parser.add_argument('--skill-dir', type=Path)
    parser.add_argument('--settings', type=Path)
    args = parser.parse_args()
    if args.action == 'uninstall':
        guard_target(TARGET, 'cxz-installed.json')
        if not TARGET.exists():
            print('CXZ-CutFlow CEP 未安装')
            return
        busy()
        backup = EXTENSIONS.parent/'CXZ-CutFlow-backups'/datetime.now().strftime('removed-%Y%m%d-%H%M%S-%f')
        backup.parent.mkdir(parents=True, exist_ok=True)
        TARGET.rename(backup)
        print(f'已卸载 CEP，备份位于 {backup}')
        return
    if not args.asset:
        parser.error('请指定 --asset 发布 ZIP')
    if args.action == 'verify':
        with tempfile.TemporaryDirectory() as tmp:
            meta = unpack(args.asset, Path(tmp))
            print('发布包核验通过 · '+meta['version'])
        return
    if not args.python:
        parser.error('请指定 --python')
    install(args.asset, args.python.resolve(), read_json(args.settings) if args.settings else {},
            args.skill_dir.absolute() if args.skill_dir else None, args.action == 'update')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc))
