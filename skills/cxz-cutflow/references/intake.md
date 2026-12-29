# 01–04 和 07 · 新剧开工

1. `& .\desktop.ps1 -Title '剧名'`。不知剧名可省略 Title。桌面快捷方式不全时只查用户给出的目录。检查项目一级目录、剪辑名单原文、剧本、目标 .prproj，排除自动保存和备份。若服务器不可用，报告目标，不改权限、不猜其他路径。
2. `& $py .\intake.py plan $L $S`。只在本剧 .pr-workflow 保存清单，不复制素材。名单歧义必须核实，以 `--episodes '16-20,25-28'` 指定。用 `--media '合板素材' --xml '合板xml文件'` 适配服务器一级目录。跨集范围有交集即整组纳入。13-1到17-1 命中 16、17，14-1 18-19手下素材共用命中 18、19。日期、未分集共用、场次歧义单列。核对名单内容与文件名，尤其多人分工。发现冲突需明确负责范围，不能直接按文件名复制。
3. 展示所有 groups 原名、命中、XML 和总大小、free_bytes、remaining_bytes、existing_files、review、issues、conflicts、清单 id。换算为 GiB。单列 uncovered 中未明确命中的负责集数，和待核对的共用目录一起复核。`--include '公共空镜'`、`--exclude '名字'`、`--pair '目录原名=实际文件.xml'` 可多次使用。补拷或有变动就重新出完整清单，重新确认。缺失、重名、空间不足不强行继续。确认前停在此处。
4. 仅明确批准后执行 `& $py .\intake.py copy $L --approve $id`，id 取用户刚复核的一版。若运行环境要求额外沙箱授权，按真实需要申请。后台启动成功即结束本轮，不持续轮询。若后台受限，说明情况并使用相同批准的 `--foreground` 方式。正常结束有 Windows 本地通知，系统禁用通知时以进度文件为准。源目录不删除，不镜像，媒体先于 XML。日志在 .pr-workflow/logs。默认按路径、大小、修改时间校验，时间不同时比较内容，XML 逐份比较哈希。
5. 用户说“继续”时，运行 `& $py .\intake.py status $L`。`show $L` 查看当前清单。last_transfer 必须 matches_current 且 verified。running 只报告状态，interrupted 或 failed 查明原因后仅对同一已批清单用 `copy $L --resume $id`。变更需重新复核。仅“继续”不能批准新任务。
6. 复制通过后 `& $py .\localize.py $L`。只处理本批校验过的 xmeml，按目录和机位尾部匹配，转换本地 file URL，导入副本写入 素材/本地导入XML/清单编号。原同事路径失效正常，无需访问。绝不连接 XML 内给出的地址。遇到歧义、无匹配、外部实体、不同结构时该份暂停，详见 .pr-workflow/xml-status.json。只使用本次报告的 import_file。阶段一到此停止。
7. `& $py .\journal.py review $L` 查看分集进度和版本变化。`& $py .\journal.py record $L 16 rough $video` 记录粗剪。fine、foley、music、srt、notes 同理，后接实际文件路径。版本变化复查下游产物。支持只做某集，禁止把推荐视为已使用。
