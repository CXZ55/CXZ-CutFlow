# CXZ-CutFlow

Premiere Pro 2023 短剧剪辑助手的 Windows 测试发布。包含 Codex Skill、CEP 面板及本地安装脚本。

## 第一次使用

在 Codex 中提供本仓库链接，请它安装整个 skills/cxz-cutflow 到个人 Skill 目录。打开新的 Codex 会话，输入：

    $cxz-cutflow drama install

Codex 读取依赖清单，检查本机组件并安装缺失项。已有模型和环境通过检查后可直接复用。歌单索引可在安装 Premiere 扩展之前生成。

本版 CEP ZIP 为未签名开发测试包。请在已支持该测试扩展的兼容 PR 环境中验收。让未配置的 PR 用户直接加载前，需要提供 Adobe 签名的扩展版本。PR 23.x 以外的版本需要重新验证。

## 指令

| 指令 | 功能 |
|---|---|
| `$cxz-cutflow drama install` | 检测环境并安装 CEP |
| `$cxz-cutflow drama update` | 从配置中的仓库获取新版并升级 |
| `$cxz-cutflow drama uninstall` | 卸载已登记的 CEP |
| `$cxz-cutflow drama musiclist create` | 从可见歌单或导出的列表生成 HTML 索引 |
| `$cxz-cutflow drama musiclist update` | 按歌单 ID 更新已有索引 |

## 发布内容

仓库的 skills/cxz-cutflow 是完整 Skill 目录。Releases 保存 CEP ZIP 和 SHA256 校验文件。模型、账户、素材和剧目记录由使用者在本机管理。Windows 与 PR 的许可和登录由使用者完成。

## 在 PR 中检查新版

在面板底部点「更新来源」，填入发布 ZIP 的公开 GitHub 仓库地址。首次连接 Codex 后自动检查。每版发布使用 v0.21.0 这样的版本标签，同时添加 CXZ-CutFlow-0.21.0-CEP.zip 和同名 .sha256 附件。已发布的预发布版本可参加检查。

跳过一次版本后，底部「检查更新」仍可打开该版本的提示。发现更高版本会重新提示。点下载后，面板会锁定。下载验证成功时，保存并退出 Premiere，后台完成安装后重新打开 PR。若从旧本机版迁移到独立扩展，打开「窗口 → 扩展 → CXZ-CutFlow」。

## 当前验收范围

安装脚本、歌单文件生成及导入可在独立目录测试。正式 Adobe 签名、干净 Windows 首装、不同账户的网易云列表覆盖以及新发布版所有 PR 操作仍需独立验收。
