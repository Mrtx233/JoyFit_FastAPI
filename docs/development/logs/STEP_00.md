# 步骤 00：建立独立仓库和中文开发日志规范

开始时间：2026-11-27 11:49:52，Asia/Shanghai。
工程基线验收时间：2026-11-27 12:00:02，Asia/Shanghai。
项目路径：`D:\C_code\JoyFit_FastAPI`。
当前分支：`codex/fastapi-rebuild`。
父提交：首次提交（无父提交）。

## 目标与前置状态

用户在提供总控及分步提示词后发出“开始执行”，本轮据此执行首个步骤 00；不跨入步骤 01。

开始时目标目录已存在，`Get-ChildItem -Force` 未发现任何文件或隐藏内容，`.git` 不存在；`git rev-parse --show-toplevel` 返回不在仓库中，证明没有误用父仓库。目标目录不是重解析点。未发现需要保留的已有工程文件、提交或他人未提交改动。上级路径与项目内均未发现已有 `AGENTS.md`。

Git 版本为 `2.54.0.windows.1`。`git var GIT_AUTHOR_IDENT`、`git var GIT_COMMITTER_IDENT` 均返回已有有效配置，本步沿用，不猜测身份、不修改全局配置。旧项目未写入；本步没有复核其当前提交、业务源码或运行结果。

## 实际改动

先执行 `git init -b codex/fastapi-rebuild`，输出已初始化目标目录的空仓库；之后核验 `.git/HEAD` 为 `refs/heads/codex/fastapi-rebuild`，并用仅当前命令生效的信任参数取得精确根目录 `D:/C_code/JoyFit_FastAPI`。所有工程文件均在上述初始化与核验后创建。

| 文件 | 实际内容及原因 |
| --- | --- |
| `AGENTS.md` | 路径、技术栈、角色编号、安全/接口/SQLite/时间约定、逐步闭环、本地中文提交及中断恢复规则 |
| `README.md` | 真实阶段、第一版边界、当前文件与下一步；明确尚无可运行业务工程 |
| `.gitignore` | 排除环境秘密、运行目录、数据库 sidecar、上传、备份、凭据、敏感报告、缓存和构建/测试产物；保留示例、锁文件、迁移和脱敏夹具 |
| `.editorconfig` | UTF-8、LF、文件末换行、通用两空格及 Python/PowerShell 四空格 |
| `.gitattributes` | 文本使用 `text=auto eol=lf`，保证 Windows 检出与编辑/核验规范一致；不修改全局 autocrlf |
| `docs/功能迁移矩阵.md` | 根据附件建立未实现能力索引；源码/接口正式映射留至步骤 01，不宣称复核完成 |
| `docs/development/开发总日志.md` | 当前实际成果、验证入口与后续逐步日志规则 |
| `docs/development/日志模板.md` | 后续每步需替换为真实内容的完整结构，明确模板不构成完成证明 |
| `docs/development/logs/STEP_00.md` | 本步前置、初始化时序、实际验证、问题、遗留与回滚 |
| `scripts/Test-Step00.ps1` | PowerShell 7 只读可复现核验，检查仓库、UTF-8/LF 和忽略边界；探针不落盘 |

本步没有安装项目依赖、创建业务代码、数据库、运行目录或演示账号；未生成步骤 01 的 API/权限契约。

## 接口、数据与兼容性

本步无业务接口/数据库结构变化，无旧数据导入或账户变更。新项目采用独立 Git 历史，旧项目只读。迁移矩阵中的路径仅为需求索引，正式规范在步骤 01 按当前源码核对后冻结。

## 验证

验证命令及结果在最终暂存审阅前记录于下表。本节只覆盖工程治理，不代表应用、数据库或浏览器验收。

| 命令或操作 | 数据/环境 | 实际结果 | 证据位置 |
| --- | --- | --- | --- |
| `Get-ChildItem -Force`；上级/项目 `AGENTS.md` 探测；`git rev-parse --show-toplevel` | 初始化前目标目录 | 空目录；无已有工程约定；不属于父仓库 | 本轮终端输出 |
| `git init -b codex/fastapi-rebuild` | 目标新目录 | 已建立独立空仓库，先于工程文件创建 | `.git/HEAD`；本轮终端输出 |
| `git -c safe.directory=D:/C_code/JoyFit_FastAPI rev-parse --show-toplevel` | 初始化后独立仓库 | 精确输出 `D:/C_code/JoyFit_FastAPI` | 本轮终端输出 |
| `git var GIT_AUTHOR_IDENT`；`git var GIT_COMMITTER_IDENT` | 已有配置 | 作者/提交者身份可用；未修改身份配置 | 本轮终端输出，不将邮件等身份明细重复写入项目文档 |
| `& 'D:\C_code\JoyFit_FastAPI\scripts\Test-Step00.ps1'` | PowerShell 7.6.9；Git 2.54.0.windows.1；初验从 `D:\C_code`（非项目目录）启动，最终复核从项目根目录启动 | PASS；初验 9 文件、加入换行属性后最终 10 文件的 UTF-8/LF 均正确；根目录、分支及 42 个应忽略/18 个应保留探针通过，共 60 个 | `scripts/Test-Step00.ps1`；本轮终端 JSON 输出 |
| `Get-Item .git -Force` 与工程文件 `CreationTimeUtc` 比较 | 初始化后的真实文件元数据；过滤 `.git` 内部文件 | PASS；最终 10 个工程文件全部晚于 Git：仓库 11:50:24.510，最早工程文件 11:54:55.030，核验脚本 11:57:18.893，均为 Asia/Shanghai | 本轮终端逐文件 JSON 与最终 10 文件汇总 |
| `git check-attr text eol -- .editorconfig .gitattributes .gitignore AGENTS.md README.md scripts/Test-Step00.ps1` | 工作树中仓库级属性；未改全局配置 | PASS；所有抽查路径为 `text: auto`、`eol: lf` | `.gitattributes`；本轮终端输出 |
| `git diff --check` | 初始未提交工程文件 | 退出 0；最终新增文件的空白审查以暂存后的 `git diff --cached --check` 为准 | 本轮终端输出 |
| 明确 10 文件 `git add --`；`git diff --cached --name-only`、`--stat`、完整差异及 `--check`；`git diff --exit-code` | 本步明确文件清单，包含补充的 `.gitattributes` | PASS；清单精确匹配 10 个新增文件，空白检查退出 0，无未暂存修改；差异审阅未发现密钥、真实凭据、运行数据或构建产物 | 本轮终端暂存差异及检查 JSON；本次提交可复核内容 |

探针是传给 `git check-ignore --no-index --` 的路径字符串，没有在磁盘创建真实 `.env`、数据库、凭据、上传或敏感报告。保留项覆盖前后端 `.env.example`、`uv.lock`/等价后端锁、`package-lock.json`、Alembic、SQL/CSV/JSON/图片夹具、源码与脱敏报告；完整路径清单已入核验脚本，可重复运行。

本步还进行了独立只读审阅：实际文档和忽略规则未发现阻塞修正项；所有计划业务均标记未实现。未运行 pytest、前端类型/组件测试、构建、数据库迁移或浏览器测试，因为本步尚无对应工程，未将这些项目记为通过。

## 问题与处理

1. Git 初始化成功后，隔离账户与目录所有者不同，普通 `git rev-parse` 被所有权检查拒绝。没有重新初始化或修改全局 `safe.directory`；后续仅用当前命令的 `-c safe.directory=D:/C_code/JoyFit_FastAPI`，核验成功。
2. 随后默认沙箱子进程两次启动失败，错误为 `setup refresh had errors`；均未执行预期命令。通过工具为目标目录申请受控执行，先只读核对已初始化状态，再继续本步；不改用其他项目目录、不更改旧项目。
3. 初次忽略规则验收使用 PowerShell 管道把路径送入 `git check-ignore --stdin`，Git 将 CRLF 的回车作为路径的一部分，导致比较失败。用直接参数的 `check-ignore -v --` 核对可见规则命中正确；将可复现核验脚本改为参数数组传递探针，避免 stdin 换行差异。没有为使测试通过而放宽秘密/运行目录的忽略规则。
4. 首次暂存审阅发现 Git 警告后续检出将把 LF 转为 CRLF，与 `.editorconfig` 和基线核验冲突。因此增加仓库级 `.gitattributes` 固定文本 LF，不修改全局配置；此为本步工程规范补强，不涉及业务变更。

## 遗留事项与影响

- 前后端工程及所有业务能力尚未实现，属于步骤 01—22 的计划工作，不是本步验收通过的业务。
- 旧项目当前源提交、数据冲突、图片资源和外部地图均未在本步复核，步骤 01 及相关后续步骤必须重新核验；不阻塞步骤 00。
- 作者配置已可用。隔离账户执行 Git 可能仍需当前命令信任参数；当前执行环境可能仍需工具授权才能启动子进程，后续应先检查实际环境。

## 回滚方式

本步只涉及独立仓库及新增工程约定文档，不涉及数据库或旧数据。若需撤销首次提交内容，可审阅其文件清单后新建 `git revert <本步实际提交哈希>`，保留审计历史；提交哈希从本轮最终回复或 `git log` 获取。不要删除整个目录、清空 `.git`、回退旧项目或无条件 `reset --hard`。

## 下一步

步骤 01：只读复核旧项目当前提交与源码，补齐正式迁移基线、逐接口 API 契约、24 项权限矩阵和架构决策，并单独验收与中文提交。本轮完成步骤 00 提交后停止。
