# 发布版本说明

> 适用对象：维护 lyncui 的协作者与自动化代理。
> 按根契约 [AGENTS.md](../AGENTS.md) 的任务路由「发布版本」按需阅读；本文给出完整操作口径。
> 常驻契约只保留一行路由，发布细则不进入每次会话的固定上下文。
> 机制以 `pyproject.toml` 与 [.github/workflows/release.yml](../.github/workflows/release.yml) 为准。

## 1. 触发指令

用户明确说出 **「发布版本 X.Y.Z」**（例如「发布版本 0.23.0」）时，执行本文全流程。
`X.Y.Z` 为纯数字的 `MAJOR.MINOR.PATCH`；发布 tag 一律加 `v` 前缀，即 `vX.Y.Z`。

- **这是直接发布授权**：匹配指令后按顺序更新版本文件、跑门禁、commit、创建 tag、push，
  并触发远端 Release；不要只改版本号，也不要每一步再询问「是否提交 / 推送」。
- 仅在明确给出目标版本时触发。讨论发布流程、修改本文、只给分支名或未给版本号，都不算发布指令。
- 发布同时覆盖 GitHub Release 与 PyPI：工作流构建 wheel / sdist 后，先通过
  PyPI Trusted Publishing 上传到 `lyncui` 项目，再创建 GitHub Release；不要额外执行
  手工上传 PyPI 或手工 `gh release create`。
- 下文 `X.Y.Z` 均指目标版本，`PREV` 指发布前 `pyproject.toml` 中的当前版本（例如 `0.22.2`）。
- **变更记录与迁移说明不放在 README**：README 只负责项目介绍、安装、快速上手与主要能力，
  不声明当前版本、不维护逐版变更记录、破坏性版本名单、升级提示或迁移清单。
  `CHANGELOG.md` 是包含破坏性变动的完整变更记录；破坏点与迁移方法放在独立的
  `docs/MIGRATION_<版本>.md`（发布后由变更日志链接），GitHub Release 则展示该标签的
  自动生成说明。历史版本只回看这些位置，不在 README 加兼容性或升级提醒。

## 2. 发布前检查

先观察现状，再动文件：

```bash
git fetch origin --tags
git status --short
git branch --show-current
git describe --tags --abbrev=0
git tag --list "vX.Y.Z"
git ls-remote --tags origin "refs/tags/vX.Y.Z"
git merge-base --is-ancestor origin/main HEAD
```

若 `git fetch` / `ls-remote` 因网络或认证失败，远端状态未知：不要把失败当作 tag 不存在或分支已同步，
先停下报告，此时尚未修改文件、未触发 Release。

1. **版本合法且前进**：`X.Y.Z` 必须是三段纯数字，并按数字逐段比较严格大于 `pyproject.toml` 中的当前版本。
   非法、回退或与当前版本相同：不修改任何文件，直接报告原因。
2. **tag 未被占用**：本地与远端任一存在 `vX.Y.Z` 就停止并报告。不删除、不移动、不覆盖已有 tag；
   需要重发时由用户决定改发下一个版本。同时核对 PyPI 上该版本尚未存在：
   `curl -s -o /dev/null -w "%{http_code}" https://pypi.org/pypi/lyncui/X.Y.Z/json` 应为 `404`；
   返回 `200` 说明版本已被占用，停下报告（查询失败按远端状态未知处理）。
3. **待发布内容已就绪**：功能 / 修复应已在发布提交之前提交；`CHANGELOG.md` 汇总
   `PREV` 对应 tag 到 `HEAD` 的全部改动。若还有属于本版的源码或文档改动未提交，先停下说明，
   不要把它们悄悄塞进 `chore(release)` 提交，也不要带着未提交内容打 tag。
4. **保护工作区**：已有但与本次发布无关的修改或暂存内容保留原样，不混入发布提交、不丢弃、不还原。
   只显式暂存本次发布涉及的文件；不要使用 `git add -A` / `git add .`。若暂存区藏着无关内容，
   先停下报告，确保发布提交只包含预期文件。
5. 仅在当前分支为发布分支（本仓库为 `main`）、且 `origin/main` 已是本地 `HEAD` 的祖先时继续
   （`git merge-base --is-ancestor origin/main HEAD` 退出码为 0）。本地可领先于远端，但尚未推送的
   提交会随本次 `git push origin main` 一起发布，`CHANGELOG` 必须覆盖它们；若命令非 0，说明本地
   落后或已分叉，先停下报告，不擅自 rebase、合并或强推。

## 3. 更新现行版本文件

lyncui 的现行版本只落在下列位置，发布时逐项同步；不要对全仓库做旧版本号的全局替换。

| 文件 | 更新内容 | 注意 |
|:---|:---|:---|
| [pyproject.toml](../pyproject.toml) | `[project]` 的 `version = "X.Y.Z"` | **唯一规范版本源**。`setup.py` 不再重复声明版本，源码也没有独立的 `__version__` 副本 |
| [uv.lock](../uv.lock) | `[[package]]` 中 `name = "lyncui"` 的 `version = "X.Y.Z"` | 只同步可编辑本地包的版本字段；不要顺手重排或重写其他依赖。发布后 `uv.lock` 的差异应只有这一行版本变化 |
| [CHANGELOG.md](../CHANGELOG.md) | 在 `# Changelog` 下、旧版本小节之前新增 `## X.Y.Z - YYYY-MM-DD` | 记录自上一发布 tag 以来的全部用户可见变化，见 §4；只追加新小节，不改写旧记录 |
| `docs/MIGRATION_<版本>.md`（如 [MIGRATION_0.23.md](../docs/MIGRATION_0.23.md)） | 仅当本版有破坏性 API 变更时新增 | 说明破坏点、旧 → 新对照、替代写法与验收方式，见 §4；由 CHANGELOG 链接，不写进 README，不为非破坏性版本预建 |

下列内容**不是**每次发布都要改的版本副本：

- `docs/MIGRATION_*.md`、`docs/AUDIT_*`、`docs/adr/*`、旧版指南里的「最后校验」以及测试 / 夹具中的
  历史版本号：它们是历史记录，保持原值。
- 当前现行版本声明已收口到上表三处（README、`docs/GUIDE_*` 与手动验证清单均不声明现行版本号）。
  发布后可用 `git grep -n "PREV" -- pyproject.toml uv.lock CHANGELOG.md docs` 复核：
  `pyproject.toml` 与 `uv.lock` 不应再有 `PREV`，其余命中只能是历史条目或变更说明。
- 若本版包含破坏性 API 变更：在 `CHANGELOG.md` 醒目标注破坏点与迁移入口，并新增对应的
  `docs/MIGRATION_<版本>.md`（如 `MIGRATION_0.23.md`，不是 `MIGRATION_0.23.0.md`）；
  历史迁移指南只保留为对应版本的历史记录，不重写；需要查历史变更时从 CHANGELOG 进入。

## 4. 编写 CHANGELOG

在 `CHANGELOG.md` 的 `# Changelog` 之后插入新小节，保持既有格式：

```markdown
## X.Y.Z - YYYY-MM-DD

> 一句话概括本版主题与最重要的用户可见变化。PREV → X.Y.Z 是否有破坏性 API 变化（如有写清迁移入口）。

### 新增：<主题>

- 具体能力、公开入口与必要边界。

### 修复 / 对齐：<主题>

- 修复了什么、对齐了什么、用户可观察到什么变化。

### 变更：<主题>

- 行为 / 外观 / 文档 / 演示变化；破坏性变更另行醒目标注。
```

内容来源是 `git log --oneline --no-merges vPREV..HEAD`、相关 diff 与已确认的待发布说明；
按主题归纳用户可见变化（新增能力、修复、行为 / 外观变更、破坏性变更与迁移），不要只粘贴提交标题或遗漏
内部修复。版本比较写明 `PREV → X.Y.Z`，无破坏性变化时也要像历史条目那样显式说明。

**破坏性变更与迁移的分工：**

- `CHANGELOG.md`：在本版导语明确写 `PREV → X.Y.Z` 有破坏性 API 变化并链接迁移指南；
  用独立的 `### 破坏性：<主题>` 小节写清删了 / 变了什么、影响谁，并指向迁移指南对应章节。
  行为、默认外观、文档与演示变化按实际主题写入对应小节，不混入 README。
- `docs/MIGRATION_<版本>.md`：给出可直接照做的迁移步骤、旧写法与新写法对照，区分兼容保留与
  真正移除的 API。仅对实际破坏性变化写迁移内容，不复制整份 CHANGELOG；不修改已有旧指南。
- `README.md`：不声明当前版本与最后校验日期，不追加本版破坏性说明、不保留早期版本升级清单、
  不链接当前版本的迁移提示；发布流程不修改 README。常见用法变化可在对应的教程 / 指南中更新。
- GitHub Release：由标签触发的 `--generate-notes` 呈现该标签的发布说明；不把 README 当作
  Release Notes，也不要把历史迁移提示补回 README。

## 5. 门禁、提交与打 tag

1. 更新并复核上表文件（含本版确有破坏性变更时新增的迁移指南）后，按根契约运行三条门禁并记录真实结果：

   ```bash
   .venv/Scripts/python.exe -m ruff check src tests examples
   .venv/Scripts/python.exe -m mypy src
   .venv/Scripts/python.exe -m pytest
   ```

   三条门禁须在「完整权限」下运行；pytest 在受限令牌下会直接拒绝启动，按
   [MANUAL_VERIFICATION_WINDOWS.md §5](MANUAL_VERIFICATION_WINDOWS.md#5-全仓-pytest-基线必须使用完整权限) 切权限后重跑，
   不放宽断言、不伪造结果。任一真实门禁失败：不 commit、不打 tag、不推送，报告失败项。

2. 只暂存本次发布文件，并在提交前确认暂存内容（有破坏性变更时在命令中显式加上迁移指南）：

   ```bash
   git add pyproject.toml uv.lock CHANGELOG.md
   git diff --cached --name-only
   git diff --cached --stat
   ```

   如包含本版迁移文档，仅额外显式暂存该文件；无关的既有修改 / 暂存内容留在原地。

3. 提交。标题沿用历史格式 `chore(release): X.Y.Z`；正文建议列出：

   ```text
   chore(release): X.Y.Z

   - version: pyproject / uv.lock PREV -> X.Y.Z
   - CHANGELOG: 新增 X.Y.Z - YYYY-MM-DD 小节，汇总 vPREV 之后的改动（<主题摘要>）
   - 如有迁移指南 / 破坏性说明，在此列出

   门禁：ruff 0 / mypy 0；pytest <passed / skipped / deselected 等真实结果>
   ```

   可使用 `git commit -m "chore(release): X.Y.Z"` 再以 `-m` 附上正文。不要顺手提交无关文件，
   也不要改写已有历史提交。

4. 在刚生成的发布提交上创建**附注 tag**（本仓库历史 tag 均为 annotated tag，发布工作流校验
   tag 名 `vX.Y.Z` 与构建产物版本一致）：

   ```bash
   git tag -a vX.Y.Z -m "lyncui X.Y.Z：<本版主题>"
   git rev-parse HEAD
   git rev-parse "vX.Y.Z^{commit}"
   ```

   两条输出必须相同。tag 名不带多余后缀，消息为主题一行（与 `v0.22.0` 等历史 tag 同风格）。
   若创建失败，查明原因；绝不移动 / 重建已存在或已推送的 tag。

## 6. 推送并触发 Release

本仓库 `origin` 指向 GitHub（`ye-xue/LyncUI`），[release.yml](../.github/workflows/release.yml) 的触发条件是
`push.tags: ["v*"]`。**本地 tag 不会触发任何流程，必须把 tag 推到远端。**

```bash
git push origin main
git push origin vX.Y.Z
```

顺序与判断：

1. 先把包含发布提交的 `main` 推到 `origin`；被拒绝时停下报告，此时尚未触发 Release，不要改用强推。
2. 再推送 `vX.Y.Z`；这一步才触发 Release 工作流。只有看到远端接受 tag 才能对用户说「已触发」。
3. 用 `git ls-remote --tags origin "refs/tags/vX.Y.Z"` 核对远端 tag 已存在，并记录发布提交的完整 SHA。

触发后工作流会在 `ubuntu-latest` 上：安装 uv → `uv build` 构建 wheel 与 sdist → 核对
`dist/lyncui-X.Y.Z-py3-none-any.whl` 与 `dist/lyncui-X.Y.Z.tar.gz` 存在且与 tag 匹配 →
`pypa/gh-action-pypi-publish` 通过 Trusted Publishing（`id-token: write` + GitHub 环境 `pypi`）
上传到 PyPI 的 `lyncui` 项目（`skip-existing: true`，重跑不会因同名文件失败）→
`gh release create vX.Y.Z dist/* --generate-notes` 创建 GitHub Release。

PyPI 侧一次性配置（仓库外，仅首次需要）：在 PyPI 账号的 Publishing 页面添加
pending publisher，字段为 Project name `lyncui`、Owner `ye-xue`、Repository `LyncUI`、
Workflow name `release.yml`、Environment name `pypi`；首次发布成功后自动转为该项目的
trusted publisher。GitHub 仓库的 `pypi` environment 无需预先创建（工作流首次引用会自动创建），
如需发布审批可在仓库 Settings → Environments 中配置保护规则。

核对状态时区分「已触发 / 运行中 / 成功 / 失败」：

- 若环境有 GitHub CLI 且已登录，可用 `gh run list --workflow release.yml --limit 1`、
  `gh run watch <run-id> --exit-status` 或 `gh release view vX.Y.Z` 查看。
- 否则打开 Actions 工作流页面
  `https://github.com/ye-xue/LyncUI/actions/workflows/release.yml` 与发布页
  `https://github.com/ye-xue/LyncUI/releases/tag/vX.Y.Z` 核对。
- PyPI 产物在 `https://pypi.org/project/lyncui/X.Y.Z/` 核对；PyPI 发布步骤位于创建 GitHub Release
  之前，因此该步骤失败时 GitHub Release 不会创建。
- 工具 / 网络无法访问 Actions 时，只能报告「tag 已推送，Release 已触发，运行状态待确认」，
  不可把「tag 推送成功」写成「GitHub Release / PyPI 已发布」。工作流失败时报告失败步骤与链接，
  不要移动 / 删除 / 重打已推送 tag；修复后按新版本重新走流程，或仅在确认是瞬时故障后由用户在
  Actions 页面重跑。

最终汇报至少包含：目标版本、发布提交 SHA、tag `vX.Y.Z`、推送的分支 / 远端、三条门禁真实结果、
Release 工作流状态与 PyPI 发布状态（含运行链接；无法访问时注明待确认）。若中途因阻断条件停下，
报告停在哪一步、已产生的本地 commit / tag、尚未执行的推送或触发动作，以及建议的下一步。

## 7. 阻断条件速查

| 情况 | 处理 |
|:---|:---|
| 版本不是三段数字，或按数字比较小于等于当前版本 | 不改文件、不提交、不推送；报告合法目标版本要求 |
| 本地或远端已有 `vX.Y.Z` | 不覆盖、不移动、不强推；报告已有 tag，改发新版本需用户给出新版本号 |
| 远端查询 / 拉取因网络或认证失败 | 远端 tag 与同步状态未知；不猜测、不继续发布，报告失败原因 |
| 门禁失败 | 不 commit、不打 tag、不推送；修复并重跑后再发布 |
| 有未提交的待发布源码 / 文档 | 不混入发布提交、不带着缺失内容打 tag；提示先提交或确认处理 |
| 无关的未提交 / 已暂存改动 | 不混入、不丢弃、不擅自还原；只处理发布相关文件 |
| `git push origin main` 被拒绝 | 报告远端正处于领先 / 分叉或权限问题；不强推，tag 推送（Release 触发）暂缓 |
| tag 推送被拒绝或远端不可达 | 说明 Release **未触发**；保留本地发布提交与 tag 供排查，不删除重打、不强推 |
| PyPI 发布步骤失败 | GitHub Release 未创建；核对 PyPI trusted publisher 字段（项目名 / Owner / Repository / Workflow / Environment）与 `id-token: write`、`environment: pypi` 是否一致，或查看失败日志中的元数据拒绝原因；修复后按新版本重新走流程，或仅在确认是瞬时故障后由用户重跑 |
| 工作流运行中 / 失败 / 无权限查看 | 如实报告触发与观察到的状态；不把触发当成功，不擅自动 tag |
