# CXZ-CutFlow 安装与歌单

目标系统为 Windows x64、中文版 Premiere Pro 2023、CEP 11。要求用户已安装并登录 Codex。终端安装前读取本目录上一级的 dependencies.json。它列出模型、组件和本机基线版本。由接收方的 Codex 查找可信的项目或厂商页面，核实版本与平台，然后下载缺失项。没有独立版本号的文件按功能及兼容性核实。已有组件通过检查时直接复用。

## drama install 和 drama update

1. 从用户给出的 GitHub 仓库的 Releases 取得兼容的 CXZ-CutFlow CEP ZIP。首次运行未给仓库链接时，使用本地已有的已明确选中的 ZIP。安装脚本不执行 ZIP 内的文件，只检查并部署。下载后用 Python 运行本 Skill 的 scripts/deploy.py verify --asset 发布包绝对路径。按发布方提供的 SHA256 核对整个 ZIP。
2. 找到 Python 3.12 x64。可在 %LOCALAPPDATA%/CXZ-CutFlow/runtime 建专用 venv，验证 python.exe 和 pythonw.exe 都在。按清单安装用于本插件的 Python 库，检查 import、PyAV 的 MP3 和 arnndn、SQLite JSON。缺少可用发行版本时报告差异，用已核实的兼容发行版本做自检后才采用。不要全局替换用户的 Python。使用已有机器的官方 Codex 和 Adobe 安装。
3. 找到 CTranslate2 版 Whisper large-v3-turbo，验证 model.bin、config.json、tokenizer.json 与简短中文听写、词时间戳。Whisper 可单独稍后安装。降噪使用经确认可用的 arnndn 格式模型，检查滤镜能加载，再试跑短语音。模型只在本机保存。
4. 将机型专用配置保存为 UTF-8 JSON。支持键 release_repository（GitHub 所有者/仓库名）、whisper_model（模型目录）、denoise_model（模型文件）、playlist_index（索引文件）、library（包含音效包文件夹的素材库）、sound_save_helper（本机 Sound 插件兼容的资源保存脚本）。文件路径使用绝对路径。模型和个人资源无需复制进发布包。配置默认位于 %LOCALAPPDATA%/CXZ-CutFlow/config.json。安装时用 --settings 传新增或变化的项目。Adobe 参考预设在本机 Media Encoder 23.0 的个人 Presets 目录配置名为“导出给AI识别.epr”的低码率预设。声道隔离沿用 PR 附带的 48 kHz 音频预设。
5. 让用户保存并关闭 PR。运行本 Skill 的 scripts/deploy.py install --asset ZIP --python 专用Python.exe --settings 配置JSON。可用 --skill-dir 指定已经定位的 cxz-cutflow 用户 Skill 安装目录，使 CEP 和 Skill 同步。升级时改为 update，先查询 release_repository 最新兼容发布并下载。安装脚本保留旧版和本机资源。
6. 从 PR 的“窗口 → 扩展”打开 CXZ-CutFlow，检查连接和最短的副本验收。此 ZIP 是开发测试包，未做 Adobe 签名。若目标 PR 无法加载未签名扩展，正式分发前需要提供 Adobe 签名版本。保持现行系统和应用签名设置。按通过、缺失和暂不可用逐项报告。

网易云推荐和索引导入可独立使用。客户端跳转需要已验收的 CloudSong.exe 和同目录 NativeUI.dll，可用本机配置 netease_helper 指向该程序。发布包保留定位助手源码。现有二进制和依赖来源需核实后再分发。

## drama uninstall

用本 Skill 的 scripts/deploy.py uninstall 卸载 CEP。它只处理由该安装脚本管理的扩展，移入备份目录。保留本机依赖、模型、索引、黑名单和编辑工程。基础 Skill 可继续管理歌单和重新安装。

## drama musiclist create 和 drama musiclist update

歌单索引可在 CEP 安装前生成。优先读取用户提供的合规导出、歌单链接，或通过当前可用的客户端界面收集用户可见的创建与收藏歌单。应用操作指令随当前计算机使用工具。只保存编号、歌单名、曲数、创建者和来源。登录和权限验证由用户本人完成。无法遍历时报告实际覆盖，允许通过补充导出或分享链接继续。无需读取账号凭据、完整播放历史或歌曲文件。

用 scripts/musiclist.py create 输入文件 --out 新索引.html 生成。输入可为一行一条 HTTPS 网易云歌单链接的 TXT、包含 id/url、name、creator、count、source 的 CSV 或 JSON，也可为支持的 HTML 索引。生成时保留歌单真实 ID，按 ID 合并。使用 update 新清单 --out 现有索引.html 增量更新，保留旧数据中本次未出现的条目，避免部分清单误删。交换时传生成的 HTML。用 CEP“配乐 → 偏好设置 → 导入歌单索引”合并到本机库。首次使用前核对自己的歌单来源和实际条数。
