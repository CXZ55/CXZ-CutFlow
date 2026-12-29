"""Shared local project state. No automatic directory discovery or network requests."""
import hashlib, json, os, stat, sys, tempfile, time, re
from contextlib import contextmanager
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
from portable import location
LIBRARY = location("library", "resources")

def check(ok, msg):
    if not ok:
        raise ValueError(msg)

def display(data):
    print(json.dumps(data, ensure_ascii=False, indent=2),flush=True)

def run(fn):
    try:
        fn()
    except Exception as e:
        display({"error":str(e), "type":type(e).__name__})
        sys.exit(2)

def stamp():
    return time.strftime("%Y-%m-%d %H:%M:%S")

def digest(data):
    return hashlib.sha256(json.dumps(data,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def filehash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def safe_component(s):
    check(s and s.strip()==s and not re.search(r'[\\/:*?"<>|\x00-\x1f]',s)
          and not s.endswith('.') and not re.fullmatch(r'(?i)(con|aux|nul|prn|com\d|lpt\d)(\..*)?',s),
          "异常名称，停止处理 "+repr(s))
    return s

def redir(p):
    try:
        return bool(p.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT) if os.name=='nt' else p.is_symlink()
    except FileNotFoundError:
        return False

def root(path):
    p=Path(path).expanduser()
    check(p.is_absolute() and p.is_dir() and not redir(p),"请使用具体项目的绝对目录，不能为重定向目录 "+str(p))
    p=p.resolve(strict=True)
    check(p!=p.parent,"禁止使用盘符或共享根目录")
    return p

def child(base,*parts):
    p=Path(base)
    for part in parts:
        p=p/safe_component(str(part))
        check(not redir(p),"不跟随链接或重解析点 "+str(p))
    return p

def work(p):
    return child(root(p),".pr-workflow")

def read(path, default=None):
    if default is not None and not path.exists():
        return default
    check(not redir(path),"文件为链接 "+str(path))
    return json.loads(path.read_text(encoding="utf-8-sig"))

def save(path, obj):
    check(not redir(path),"状态路径异常")
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,mode="w",encoding="utf-8",delete=False) as fp:
        json.dump(obj,fp,ensure_ascii=False,indent=2)
        fp.flush()
        os.fsync(fp.fileno())
    # A concurrent Windows reader may briefly hold a non-delete-sharing handle.
    for i in range(9):
        try:
            os.replace(fp.name,path)
            return
        except PermissionError:
            if i==8:raise
            time.sleep(min(.02*(2**i),.4))

@contextmanager
def lock(path):
    import msvcrt
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a+b") as f:
        f.seek(0)
        try: msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as ex: raise ValueError("同一项目已有任务在运行 "+str(path)) from ex
        try: yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)

def fileinfo(f):
    st=f.stat()
    check(stat.S_ISREG(st.st_mode) and not redir(f),"文件不正常 "+str(f))
    return [st.st_size,st.st_mtime_ns]

def load_media():
    import av
    check(hasattr(av,"open"),"无法访问已有 PyAV 包，请核对本地运行权限和 PR_DRAMA_WHISPER")
    return av
