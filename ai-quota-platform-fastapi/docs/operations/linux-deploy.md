# Linux 正常升级与新装

**简体中文** | [English](../en/operations/linux-deploy.md)

[English](../en/operations/linux-deploy.md) · [日常升级步骤](manual-update.md)

`deploy.sh` 用于正常升级和新装，默认模式是 `upgrade`。正常升级保留应用库、Redis、用户、业务/审计记录、待办、日志、配置和密钥；不会运行一次性重置/清理流程，不主动废止现有登录 token。`install` 仅接受空应用 schema 和空 Redis 逻辑库，执行当前最终全量结构与生产种子。

[reset-beta.sh 一次性重置](beta-reset.md) 会清空指定的旧内测环境。必须单独获得目标环境的明确授权。禁止将它用于日常升级或升级失败后的恢复。当前不提供旧组合进程运行兼容、旧库跨基线升级或自动回滚。本文描述代码接口，不代表目标服务器已升级或重置。

## 适用范围与准备

生产环境在私有 `.env` 或密钥管理服务中分别配置 `SECRET_KEY`、`JWT_SECRET_KEY` 和 `JWT_REFRESH_SECRET_KEY`。每项使用安全随机源独立生成至少 32 字节，各实例的同一项必须一致。启动时会拒绝空值、过短的值、内置及示例密钥和重复使用的密钥。保留符合要求的现有密钥。确需更换时，先评估对现有会话、业务指纹和密钥材料的影响，并验证恢复方案。过去共用签名密钥的环境须先配置新值，安排用户重新登录。单进程 `DEBUG` 开发留空时，进程只使用临时刷新密钥，重启后原刷新令牌失效。

适用于 Linux、系统级 systemd 和 Git 源码部署。准备 Python 3.12、Git、Node/npm、MySQL 客户端、systemd、curl，以及可访问的 MySQL/Redis。沿用实际服务用户、仓库、私有环境、数据库凭据、部署配置、密钥与证书路径，不把示例路径覆盖到真实环境。

正常升级要求完整五角色 profile、成功部署状态、实际 schema 与数据库 UUID 相互匹配，源基线不低于 1.12.10，且目标不降级。未来仅执行目标清单中版本高于 1.12.10、落在 `(数据库版本, 目标版本]` 的登记前向迁移，逐项核验 SHA 与后置验证；同 schema 更新不执行 DDL。旧迁移文件仅供追溯，不批量重放。不符合这些条件时停止并调查，不自动改成新装或清空。

### 图片依赖的离线安装与核验

原生包 `pyvips-binary` 提供 libvips。部署使用与目标 Python、CPU 和系统库匹配的预编译包。`pyvips` 的 Python 绑定只提供源码包，部署会在准备阶段校验源码哈希，用锁定的构建工具在临时环境生成纯 Python wheel，记录本次安装锁的摘要。其他运行依赖只允许预编译包。准备和正式安装共用这批离线文件，正式安装前再次核对摘要和文件哈希。

正常升级只从应用专用的原虚拟环境移除 Pillow。自行管理的安装请使用独立的新环境安装当前锁。直接在旧环境执行 `pip install -r` 会保留已移出依赖锁的包。不要清理系统 Python 或其他项目的环境。

在应用目录用部署环境的 Python 复查以下项目。

```bash
python -m pip check
python -m app.dependencies --strict
python -I tools/prepare_runtime_wheels.py --verify
```

最后一条命令检查实际加载的 libvips 版本、PNG、JPEG、WebP 和本地二维码编码。若目标平台缺少匹配的原生 wheel、离线文件校验失败或旧图像库仍可导入，请修正安装环境后重新准备。保持哈希校验开启。

## 命令与全部参数

| 命令 | 当前行为 |
| --- | --- |
| `show-config` | 显示选定路径和服务，不读取环境值或输出密码。 |
| `set-default --config PATH` | 保存 Git 本地 `bustoken.deployConfig`；不初始化、不部署。 |
| `inspect` | 检查仓库和本机应用服务。 |
| `init --mode install` | 只为新装创建五角色 profile；已有 profile 不重新初始化。 |
| `plan --mode upgrade` | 只读核验基线、目标、前向迁移及服务计划；默认模式也是 upgrade。 |
| `apply --mode upgrade` | 正常发布目标版本并验证，保留数据库、Redis、日志、用户和配置。 |
| `plan/apply --mode install` | 空库新装预览/执行；有数据时拒绝。 |
| `verify-current [--record]` | 核验已经手工完成的当前安装；加 `--record` 才登记成功状态，不部署代码。 |
| `status` / `health` / `logs` | 查看阶段、五角色健康或服务日志。 |

| 参数 | 说明 |
| --- | --- |
| `--repo PATH` | 实际仓库绝对路径；外置入口必须指定。 |
| `--config PATH` | 可选的非默认 profile 路径；省略时沿用 Git 本地保存的路径。 |
| `--ref FULL_SHA` | 固定已审阅目标完整提交，包含入口、代码与迁移。默认本地 origin/main 不代表已联网刷新。 |
| `--fetch` | fetch origin 对象和引用，不 pull、不先覆盖在线文件。 |
| `--mode upgrade` / `--mode install` | 默认正常升级；新装必须显式指定 install。 |
| `--retry-run EXACT_RUN_ID` | 重试符合条件的失败运行，保持原模式、固定目标与原输入；只有已记录数据库核验完成才跳过应用 SQL。 |
| `--draft` / `--interactive` | init 的草稿或交互方式。 |
| `--record` | 仅用于 verify-current；全部核验通过后写入当前状态和私有验收回执。 |
| `--lang zh` / `--lang en` | 切换提示语言，不改变行为。 |

正常入口没有 rebuild、reset 选择器或备份参数，也不提供旧 resume/rollback/adopt/repair-layout/service-plan 流程。内部 runner 参数由入口提供，不手工指定。本轮流程不自动生成备份；正常升级仍须保留已有数据、日志和备份。

## 获取新入口，保留在线跟踪文件

按[日常升级第 1 步](manual-update.md#1-沿用原配置并取得固定入口)，先进入现有仓库根目录，以仓库所有者 fetch，将目标 `deploy.sh` 用 `git show` 保存到仓库外的 mktemp 目录，再用 `bash` 和 `--repo` 调用。不要先 pull 或覆盖已跟踪文件。`REVIEWED_FINAL_MAIN_FULL_SHA` 必须替换为本次修正最终合入 main 的完整提交。

不指定 `--config` 的 `show-config`、plan 和 apply 自动沿用 `bustoken.deployConfig`，无需再问用户未知路径；只有非默认 profile 才显式指定其原路径。已有 profile 不再 init。命令不包含密码，也不要 source/eval 环境文件。

## 环境参数差异确认

保持原 `.env`、密码、JWT/凭据加密密钥、证书及引用路径。必要非敏感参数逐项按目标版本审核，不覆盖整份 `.env.example`。当前只运行独立五角色，业务 Poller 与审计消费者分别覆盖自己所属任务；不要继续使用旧组合运行配置或旧任务清单。

各后台角色可使用下列完整所属任务集；若使用显式名单，核对必需业务/审计任务，`*` 不会让 Poller 执行审计消费者任务。

```dotenv
POLLER_ENABLED_JOBS=*
POLLER_DISABLED_JOBS=
AUDIT_CONSUMER_ENABLED_JOBS=*
AUDIT_CONSUMER_DISABLED_JOBS=
```

正常升级保留原管理员和用户，不重新创建账号、不提高 `AUTH_TOKEN_NOT_BEFORE`；现有登录 token 按原有效期和认证规则继续使用。新装或独立重置的空库由正式 bootstrap 创建管理员：`INIT_ADMIN_USERNAME` 为 1–50 字符且无首尾空白，`INIT_ADMIN_PASSWORD` 至少 8 位并含大写、小写和数字。生产 seed 不创建业务用户或真实密码，不把初始化密码放入命令。

## 已完成手工部署的核验与登记

手工发布当前五角色、导入当前 full/seed 并不自动更新旧 `state.json`。不要把旧记录里的 1.12.8 改成 1.12.10：这会跳过实际结构、数据库身份和运行版本检查。`verify-current` 只接受已经完成的当前 1.12.10+ 安装，不部署、迁移旧数据、向应用库导入 SQL、初始化账号、修改环境或服务，也不清理日志和 Redis。

先在原 profile 逐项记录实际五角色、每个 HTTP 健康地址、每个 unit 的进程/内存预算、真实主机内存及系统/数据库预留，设置原站点 `frontend_health_url` 和实际 Nginx 用户 `frontend_user`。服务名称可自定义，多个业务 Poller 也必须逐一登记；不要用示例覆盖私有路径。运行中的 unit、进程参数和 profile 必须一致。进程必须晚于当前源码、依赖和环境的发布时间启动；核验不替你重启服务。

保持当前已部署代码与固定入口相同，使用当前完整提交，先检查、再登记：

```bash
BUSTOKEN_CURRENT="$(sudo -u "$BUSTOKEN_OWNER" git -C "$BUSTOKEN_REPO" rev-parse HEAD)"

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  verify-current --repo "$BUSTOKEN_REPO" --ref "$BUSTOKEN_CURRENT"

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  verify-current --record --repo "$BUSTOKEN_REPO" --ref "$BUSTOKEN_CURRENT"
```

核验要求干净工作树、当前版本元数据、实际进程与五角色职责、已安装依赖、应用及部署凭据指向相同 MySQL UUID/schema、当前完整结构、有效管理员、Redis 身份、全部角色健康、spool 写入能力和真实前端 HTTP 内容。会获取部署锁、创建后删除自己的随机结构参考库，并进行临时 spool 写入/fsync 探测；不改应用库或 Redis 业务数据。部署数据库账号须有创建/删除参考库的权限。失败不登记；存在 pending 部署、数据库身份不符或运行版本不符时停止调查。

systemd 可能把空凭据列表也显示为 `SetCredential=[unprintable]` 或 `LoadCredential=[unprintable]`。核验和正常升级通过系统自带的 `busctl` 读取对应的实际数组，空列表允许继续；有额外凭据、总线查询失败或返回格式不明时仍拒绝，不输出凭据名称、路径或内容。无需为此清空 unit 指令、变更日志或关闭核验。

不加 `--record` 保持原部署状态；加该参数也只在全部通过后写入私有回执及当前 schema/UUID/提交指纹，不复制旧迁移回执，不伪造部署阶段。登记完成后再做正常 upgrade 计划。它不把尚未重建的旧 1.12.8 环境转换成受支持基线。

### 小内存主机的起步预算

以实际 3719 MiB、4 核内测机为例，五角色各一个进程：网关 768 MiB、管理和业务 Poller 各 384 MiB、审计查询与审计消费者各 256 MiB，上限合计 2048 MiB；`host_memory_mb=3719`、`reserved_memory_mb=1536`。内存上限不是预分配，余量留给 MySQL、Redis、Nginx、系统和维护；不能把 8192 MiB 的示例当作真实容量。依据实际并发、任务积压、`MemoryCurrent`、`MemoryPeak`、OOM 与重启记录调整，不能把此示例当作压力测试结论。

## 沿用现有文件日志

正常 upgrade 保留现有 systemd unit、Uvicorn 日志配置、文件路径及轮转规则，不把 append 文件日志改成 journal。`logs` 读取原 unit 的 stdout/stderr 文件和 Uvicorn YAML/JSON 中的文件 handler（包括 access.log），再附服务生命周期 journal；按服务用户权限读取，不输出环境或日志配置中的其他值。它不创建、清理或改写日志。若提示某文件无法读取，检查原路径权限；不要用切换日志方式绕过。新装范本采用 journal，不代表已有安装必须切换。

## 日常升级

已有受支持基线按[手工正常升级](manual-update.md)执行 `show-config` → `plan --mode upgrade --ref FULL_SHA` → `apply --mode upgrade --ref FULL_SHA`，全程使用同一目标。正常升级不清库、不清 Redis、不清历史日志、上传内容或待办，不改变密钥/配置路径，不强制用户重新登录。

失败处理以回执为准。准备阶段明确未动服务和数据库（`services_touched=false`、`database_changed=false`）时，修正原因后可沿原基线重新普通 plan/apply。若已停服务但 `database_changed=false` 明确尚无应用 SQL 执行意图，可显式 `--retry-run EXACT_RUN_ID`，保持原输入重试完整正常部署，仍执行计划 SQL。数据库已核验（`database_verified=true`）后发布/健康失败，可使用 `plan/apply --retry-run EXACT_RUN_ID`，保持原模式、目标 SHA、原 profile/环境内容与路径、数据库 UUID 及已核验 schema；重新构建、发布和检查，不重放应用 full/seed 或迁移 SQL，仍执行结构与身份验证。已记录 SQL 执行意图但未核验、部分执行或不确定 DDL 继续拒绝，不能手改 state 或盲目重放。具体命令见[失败分类与重试](manual-update.md#4-失败后定位)。这不恢复旧运行兼容，也不是回滚；独立内测重置不能用于正常失败恢复。

## 新环境安装

新主机先准备仓库、服务用户、私有配置、数据库权限、空应用 schema 和空 Redis 逻辑库。按上方入口准备得到 `BUSTOKEN_REPO`、`BUSTOKEN_ENTRY_DIR` 和固定 `BUSTOKEN_TARGET`；只有尚无 profile 的新装才选择新配置路径并执行：

```bash
BUSTOKEN_NEW_CONFIG='/your/new/private/deploy.json'

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  init --repo "$BUSTOKEN_REPO" --config "$BUSTOKEN_NEW_CONFIG" \
  --mode install --interactive --ref "$BUSTOKEN_TARGET"

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  plan --repo "$BUSTOKEN_REPO" --config "$BUSTOKEN_NEW_CONFIG" \
  --mode install --ref "$BUSTOKEN_TARGET"

sudo env BUSTOKEN_DEPLOY_PYTHON=python3.12 bash "$BUSTOKEN_ENTRY_DIR/deploy.sh" \
  apply --repo "$BUSTOKEN_REPO" --config "$BUSTOKEN_NEW_CONFIG" \
  --mode install --ref "$BUSTOKEN_TARGET"
```

已有环境不能用 install 覆盖数据；已有 profile 无需重复 init。正常升级不会清空 Redis，独立重置时 Redis DB 必须确认由本应用独占。

## 五角色与 Nginx

| 角色 | 入口 | 边界 |
| --- | --- | --- |
| 管理 | `app.management:app` | 登录、配置与管理 API。 |
| 网关 | `app.gateway:app` | 模型请求与流式转发。 |
| 审计查询 | `app.audit:app` | 请求审计与操作审计查询。 |
| 审计消费者 | `python -m app.audit_consumer` | 审计持久化和投影任务。 |
| 业务 Poller | `python -m app.poller` | 业务任务、结算与恢复。 |

正常升级沿用已有五角色服务、端口和 Nginx 分流。只有首次安装或这次从旧内测布局切换到五角色时，才按[路由范本](examples/nginx-service-routing.conf)人工合并网关/审计分流。管理沿用原管理端口，无旧 URL 兼容代理。保留原 Nginx 站点、域名、TLS 与静态 root/alias；部署脚本不替换或重载 Nginx。

审计匹配须先于宽泛 `/api/v1` 正则，管理 fallback 不能以 `^~` 抢走审计路由。首次切换时核对实际端口、URI、代理头和 SSE 配置，`nginx -t` 成功后手工 reload。配置 `frontend_health_url` 核验真实静态 HTTP；管理健康不能代替网关、审计、消费者和静态入口验收。

来源地址用于登录限流及 IP 白名单。三个代理 location 都须显式设置 `X-Real-IP $remote_addr`、`X-Forwarded-For $proxy_add_x_forwarded_for` 与 `X-Forwarded-Proto $scheme`；location 中已有 `proxy_set_header` 时，不能依赖 server 层同名配置的继承。应用只读取 Uvicorn 规范化后的客户端地址，HTTP 角色只监听本机回环且仅信任 `127.0.0.1` 的代理头，不使用 `--forwarded-allow-ips '*'`。若 Nginx 前还有负载均衡，仅将真实入口网段列入 Nginx 的可信代理配置，不能信任任意来源头。升级代码不自动修改或重载现有 Nginx；核对实际生效配置后再手工应用。

## 历史边界
