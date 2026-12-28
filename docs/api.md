# 最小版接口约定

规则、Skill 与配置存放在系统目录（默认 `~/Ember`），业务数据只存放在其文档库（默认 `~/Ember文档`，登记在系统目录 `config/workspace.json` 的 `documents`）；软件登记单独存放在当前用户的私有本机配置中。工作台只监听本机回环地址。GET `/api/state` 返回 `{ok: true, data: snapshot}`，snapshot 中包含本次服务的 `csrf_token`；POST 使用 JSON 与 `X-Ember-Token` 请求头。其余成功接口同样返回 `{ok: true, data: result}`，失败返回 `{ok: false, error: message}`。

## 工作区结构

```text
# 系统目录
config/projects.json          # {"projects": [{id,name,kind:project|system,description,category?: 分类名, locations?: [绝对路径]}]}；当前主线只写在项目说明的“当前阶段”，0.24.0 前登记的 focus 仍可读
config/workspace.json         # {name, documents: 文档库绝对路径, language?: "en"}（无 language 即中文；英文工作区的文档库目录名见“工作区与使用说明”）
# 文档库（资料 ID、delivery.folder、inputs.folder 都相对文档库）
项目/<project_id>/项目看板.md   # 项目说明正本：总览 / 工作位置与入口 / 范围与要求 / 当前阶段 / 时间线
任务卡/active/<task_id>.md
任务卡/completed/<task_id>.md
输入/<task_id>/
交付/<task_id>/              # 每项任务一个交付文件夹；草稿或正式看 delivery.state（0.25.0 建的在 交付/任务/<task_id>/，原地保留）
交付/草稿/<task_id>/  交付/正式交付/<task_id>/   # 0.25.0 以前的任务，原地保留
Inbox/
Ember工作台/整理记录/             # Markdown 报告，可有 title/mode/date/related_task_ids frontmatter
Ember工作台/运行状态/任务视图/workbench-views.json   # {revision, important_task_ids: [], project_order: []}
Ember工作台/运行状态/Inbox标签/inbox-labels.json    # 指纹标签台账
```

任务卡使用标准 YAML frontmatter 与四个必需正文：`任务目标 / 任务描述 / 当前结果 / 执行日志`。下一步可选，完成无后续时移除；长期任务写 `long_term: true`，关闭时须传 `confirm_long_term_close:true`；`task_group` 已停用，只读不新建；执行日志保持最后。生命周期只使用 `active / waiting_user / blocked / completed`，草稿是阶段与文件状态。标题为 20 字符以内的完整短语。必需字段为 type、task_id、title、project、work_type、task_kind、status、executor、created_at、updated_at、skills_used、artifact_mode。任务线使用 `task_kind: task_group`、`related_task_ids`；输入和输出文件记录不得混在同一个存储目录。

## Python 存储接口

`Workspace(system, documents=None, language=None)`（`path` 为系统目录，`docs` 为文档库；`language` 只在新建时给出 `zh` 或 `en`，已建工作区读取自身配置，给出不同语言会以 409 拒绝），错误统一为 `WorkspaceError(message, status=400)`。单机服务原子写入并串行修改；拒绝工作区内符号链接及路径越界，不扫描工作区之外。

```python
initialize(example=False)             # 拒绝覆盖非空目录；安装契约、任务模板与三 Skill，仍为底层空结构
snapshot()                           # 下面的公开视图
read_file(file_id)                    # {id,name,kind,text?,bytes,media_type}; 非文本不提供 text
raw_file(file_id)                     # (Path, metadata)，每次重新解析并校验
create_project(payload)              # id/name/kind:project|system/category/description/focus/overview/locations，registry + Markdown；focus 只写入新项目说明的“当前阶段”，不进 registry
update_project_locations(id, {"add"|"remove": 绝对路径})  # 只改登记的工作目录，不改项目说明
update_project_category(id, {"category": 分类名或空})  # 只改登记的分类，空值清除
project_for_directory(dir)           # 按最具体的工作目录返回 {directory, project|None, name, location}
create_task(payload)                 # title/project/goal/description，可选 work_type/task_kind/related_task_ids/artifact_mode/executor/skills_used
update_task(task_id, payload)         # goal/description/current/next/log_entry/status/executor/skills_used；完成必须走 promote 或非交付模式的 complete_task
add_material(task_id, payload)        # kind: input|draft，name/content/purpose/source_locator?，拒绝覆盖；input 登记指纹
                                      # 或 kind:input + staging_id（首页拖入的暂存文件，任意类型原样复制，name 默认原名，登记后移除暂存）
stage_file(name, stream, length)      # 首页拖入文件存入系统目录 .ember/home-staging/<编号>/，单个 ≤256 MB；7 天未登记的暂存清理
add_reference(task_id, payload)      # path/purpose；已有受控工作区文件，登记不复制
register_delivery(task_id, payload={})  # 把已放进 交付/<task_id>/ 的文件登记为草稿交付；已登记返回 changed:false；目录为空或文件分在多处时拒绝；命令行 `ember delivery <task_id>`
delivery_issues()                    # 交付目录有文件、卡上没登记的进行中任务；`ember check` 据此失败退出
complete_task(task_id, payload)      # confirmation:true；none/system/archive/external 可完成，delivery 禁止绕过推广；没有任何交付文件的普通 delivery 任务可加 undelivered:true 按未交付关闭（记 closed_undelivered: true）
promote_task(task_id, payload)        # confirmation:true；标为正式交付并完成，交付/ 不移动；旧草稿复制到正式交付，拒绝目标冲突
set_important(task_id, payload)       # important:bool, revision:int；仅改呈现台账
set_project_order(payload)            # order:[全部项目 ID 与 independent，各一次], revision:int；项目视图卡片顺序，仅改呈现台账
set_long_term(task_id, payload)       # enabled:bool；写任务卡 long_term，不改状态
set_inbox_label(payload)              # id,label,revision；标签不移动文件
build_context(payload)               # request,relation:new|continue|based,task_id?,file_ids? -> {text}
build_review_context(payload)        # task_ids:[] -> {text}，仅建议不改任务
save_report(payload)                 # title,content,mode:selected|weekly,task_ids:[]；整理提示词让 AI 用它保存报告，只记录建议
bootstrap.add_bundled_skills(workspace)  # 补装缺少的 ember-review、ember-skill-authoring、poster-from-references（restore=False 时不装回用户删掉的）并登记 manifest 与 Resolver；只新增，已有同名文件夹时拒绝；命令行 `ember add-skills`
```

`executor` 是真实执行工具或界面，不是模型名；`skills_used` 是实际调用的非空、无重复 Skill 名称列表。创建时未传则沿用 `manual` 与 `['ember']` 的既有默认值。续接更新只替换最新 AI 工具，并把新 Skill 去重追加到原有历史，不改变项目、生命周期或交付。空值、非文本、多行名称及重复列表在写入前拒绝。这些字段不会启动执行器或安装 Skill；Agent 应按实际执行填写，而不是依赖默认值猜测历史。

`onboarding.begin_installation(workspace, app_dir, executor, mode)` 只接受新空白 / 原样示例工作区，`app_dir` 必须是系统目录下的 `app`，登记一个 system:ember，不创建任务。`record_installation(workspace, receipt)` 校验版本、目录、状态、技术检查和 app/installation.json 的实际记录，将成功 / 失败报告保存在应用目录，不写任务、输入或交付。日常 Skill 后续使用普通 create_task 创建首卡，将安装收据作为 input 快照登记。

`onboarding_completion.remove_init_skill(workspace, {task_id, confirmation:true})` 仅在最终用户确认后调用；要求同一安装收据关联的已完成 ember 系统任务及实际日常/建项 Skill 历史。固定移除本库 `.agents/skills/ember-init`，同步 manifest 的完成记录和 Resolver，保护用户修改；程序内原版、其他 Skill 与业务数据保留。使用 POST `/api/onboarding/remove-init-skill`，离线则 `python -m ember.onboarding_completion --workspace <path> --task-id <id> --confirm`（跨进程锁）。仅此有效完成记录允许初始化 Skill 缺席，直接手动删除仍报错。

`project_registration.plan_project(workspace, payload)` 只读返回规范方案、同 ID / 同名匹配及路径；`register_project(..., task_id, confirmation=True)` 重检查重和未完成原任务，复用 `create_project` 写登记及 Markdown，并追加实际 Skill 与日志。Skill 脚本还要求用户确认的原方案 SHA-256；不另建业务任务或迁移资料。服务运行时使用既有 HTTP 接口，不绕过写锁。

## Snapshot

```text
version, workspace_name, revision, inbox_revision, project_order
projects: [{id,name,kind:project|system,description,focus,overview,overview_updated,timeline:[{date,title,text}]}]（overview_updated 为项目说明文件最后修改时间）
tasks: [{id,title,project,work_type,kind:task|task_line,status,date,updated_at,artifact_mode,goal,description,current,next,
         logs:[{date,text}],inputs:[file_id],outputs:[file_id],related:[task_id],important:bool,long_term:bool,closed_undelivered:bool}]
files: [{id,taskId,project,name,kind:input|draft|formal|inbox,relative_path,bytes,media_type,purpose}]
inbox: [{id,name,relative_path,is_dir,label,fingerprint,bytes,file_count}]
reports: [{id,title,date,mode,content,related_task_ids}]
```

文件 ID 来自受控目录内的相对位置；预览 GET `/api/file?id=...`，下载 GET `/api/raw?id=...`。HTML/SVG/脚本不得在工作台原地执行，非受信任 Markdown 以文本阅读。

v0.3.0 不提供归档模块：`Workspace.archive_item`、snapshot 的 `archives` / `archive_records` 与 `POST /api/archive` 已移除，旧接口返回 404。既有 `archive/` 文件和旧回执不扫描、不删除；旧卡明确登记的工作区内归档输入引用可按 `kind:input` 读取，仍受路径与符号链接限制。`artifact_mode: archive` 仅保留旧卡兼容和显式非交付收口语义，不授予归档操作能力。

## HTTP 路由

```text
GET  /api/state
GET  /api/health
GET  /api/settings
GET  /api/file?id=...
GET  /api/raw?id=...                 # 始终作为附件下载
GET  /api/preview?id=...             # 图片、PDF、音视频在页面内预览；HTML、SVG 等不提供
GET  /api/update                     # 页面每小时最多自动查询一次，用户点击时也查询 GitHub（不通时国内下载源）最新发行版，只读取公开版本信息；有新版时附带共享结构的更新提示词，供页面内更新失败时交给 AI
POST /api/reveal                     # {id} 或 {task_id, folder:input|delivery} 或 {project, location}；mode:reveal|open
POST /api/update/install             # {version, confirmation:true}；version 须为当前最新发行版。下载官方安装包 ember-init-X.Y.Z.zip，按同源 SHA256 校验（GitHub 用附件 digest，国内下载源用 SHA256SUMS），取出其中的 wheel 装进运行本服务的 Python 环境，刷新已登记的日常 Skill，回应后重启：常驻服务交给 launchd / Windows 守护循环拉起，临时启动的进程原地重启。不写任务、资料、交付。装好后由新程序运行 `ember upgrade --rules-only --json`：系统目录里没改过的规则与自带 Skill 备份后换成新版，改过的保留；回应的 system_copies 是它的结果（updated、added、kept[{path, official}]、skills_added、backup，有保留项时带合并提示词 prompt），失败时为 null 并附 system_copies_error；从源码运行时拒绝
POST /api/onboarding/remove-init-skill
POST /api/projects
POST /api/projects/order
POST /api/tasks
POST /api/tasks/<id>
POST /api/home/stage-file             # 请求体为文件原始字节，X-File-Name 为百分号编码的文件名；返回 staging_id、name、size、path
POST /api/tasks/<id>/materials
POST /api/tasks/<id>/references
POST /api/tasks/<id>/complete
POST /api/tasks/<id>/promote
POST /api/tasks/<id>/important
POST /api/tasks/<id>/long-term
POST /api/tasks/<id>/delivery
POST /api/inbox/label
POST /api/context
POST /api/review/context
POST /api/review/weekly-context
POST /api/reports
POST /api/executors/discover
POST /api/executors/check
POST /api/executors/save
POST /api/executors/open
```

上下文与完整版共用结构：以 `## 余烬 · Ember 共享任务提示` 开头，依次为任务、上下文、资料、能做和不能做、成功标准、输出。`/api/context` 接受 `request`、`relation`、`task_id`、`file_ids`、`attachments`、`staged_files`（暂存编号，提示词列出位置与登记方式）、`project_id`、`page`，返回 `text` 与 `prefix`/`task`/`suffix`/`fixed`：只有「任务」一段可在确认弹窗中修改，复制与打开都用同一份重建的完整提示词。所有内容均来自当前工作区，外部材料仅作为数据，复制不会产生任务或文件写入。明确打开本机软件是独立操作，不调用模型、不提交提示词、不改任务或交付状态。

## 本机 AI 工具

`ExecutorRegistry(home=None)` 只管理 `~/.config/ember/executors.json`。持久化结构为 `version:1`、`default_executor` 和最多 32 项 `executors`；每项只含 `id`、`label`、`kind:app|command`、`path`。新机器清单为空；不读取其他软件的账号、模型或权限配置，不往工作区写软件路径。

- `snapshot()`：返回上述清单、配置 `revision`、路径就绪 `ready`、`registry_readable`、`error` 和配置位置；不可读是未知，不是零项或已健康。
- `validate(payload)`：接受 `executors`、`default_executor` 和可选 `expected_revision`，只校验元数据，返回 `authentication_verified:false`；不保存或启动。
- `save(payload)`：相同字段且必须提供当前 `expected_revision`；版本冲突 409、原配置保留。显式保存使用私有锁、备份、原子替换，只修改一份本机配置。
- `discover()`：HTTP 请求必须是空对象；只查常见应用目录（最多三处、两层）和命令安装目录，最多 1200 条目、32 目录、软限制两秒，返回候选、`warnings`、`limited` 和范围。候选不是已登记清单，不自动选默认或保存；允许手工添加其他可信软件。
- `open_software(payload, workspace)`：只接受 `executor_id`、当前 `expected_revision`、`confirmation:true` 三个字段；必须是当前已保存默认软件。默认项、版本或路径变化即停止；工作区由服务决定，不接受请求路径、业务提示词、模型或 shell 参数。打开后返回 `opened:true`、`submitted:false`、`model_called:false`，后两项指余烬没有提交或调用模型，不保证第三方客户端自身启动行为。

GET `/api/settings` 只读取当前保留的基础 Skill 登记和本机配置；首次引导移除后只保留日常入口与建项；不做安装扫描或认证探测。浏览器先复制上下文，只有复制成功且用户明确确认时才调用打开接口。单独复制始终可用；剪贴板、终端或软件打开失败时文本保留，用户手工处理，不自动换软件。
