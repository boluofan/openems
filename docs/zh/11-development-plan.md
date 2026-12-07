# 11 · 项目开发计划

> 本篇承接 [10 · 自研前端与登录授权方案](./10-custom-ui-and-auth.md)。第 10 篇回答"做成什么样"，本篇回答"按什么顺序做、每步交付什么、做到什么程度算完成"。
>
> 计划覆盖**三条工作线**：老平台（充电运营平台）后端、OpenEMS 后端（本项目二开分支）、自研前端仓库 `sl-ems-frontend`。前端骨架与 mock 模式（P0）已完成，本篇从 P1 开始展开。
> **本篇关键术语**（点击跳到 [00 技术名词说明](./00-技术名词说明.md)）：[S0~S6](./00-技术名词说明.md#S0~S6) · [三线并行](./00-技术名词说明.md#三线并行) · [契约冻结](./00-技术名词说明.md#契约冻结) · [edge-console](./00-技术名词说明.md#edge-console) · [mock 模式](./00-技术名词说明.md#mock 模式) · [JWT](./00-技术名词说明.md#JWT) · [service.ranking](./00-技术名词说明.md#service.ranking) · [UNSATISFIED](./00-技术名词说明.md#UNSATISFIED) · [JDK](./00-技术名词说明.md#JDK) · [assembleEdge](./00-技术名词说明.md#assembleEdge) · [resolve.EdgeApp](./00-技术名词说明.md#resolve.EdgeApp) · [pnpm](./00-技术名词说明.md#pnpm)

## 0. 一页看懂整体计划

### 0.1 开发总方向

四句话概括，后面所有阶段都服从这四条：

1. **认证先行**：整个系统的钥匙是"老平台用户 → EMS 会话"这条链路，它不通，后面所有页面都是空壳。所以先打通认证内核，再谈业务页面。
2. **接口契约先冻结**：老平台仅需新增 `/ems/auth/verify`（账号密码换 token 复用现成 `/sys/login`），其入参出参已定稿在 [12 · 契约 v1.0](./12-integration-contract.md)，三条线可并行。
3. **共享层优先**：前端 `packages/shared` 的协议层与主题 token 是两端共用地基，任何新页面先复用再自造。
4. **mock 兜底、增量交付**：后端没就绪时用 mock 模式推进 UI；每阶段都能独立演示、独立验收，不搞"憋大招式"一次性上线。

### 0.2 阶段与里程碑总表

| 阶段 | 名称 | 主要产出 | 前置 | 对应第 10 篇 |
|---|---|---|---|---|
| S0 | 准备与契约冻结 | 分支规范、接口契约文档、环境清单 | — | — |
| S1 | 认证内核打通 | 老平台**仅 1 个** `/ems/auth/verify` + `authentication.platform20` bundle + 8082 可用 | S0 | P1 后端部分 |
| S2 | 前端接入真实认证 | 菜单免登 + 独立登录页直调 `/sys/login`，前端脱离 mock | S1（可并行开发） | P1 前端部分 |
| S3 | 实时数据联调 | 真实站点列表/能量流/历史曲线跑通 | S1 + S2 | P3 数据部分 |
| S4 | 权限隔离 | 关联表 + SQLServer Metadata，用户只看自己的站 | S3 | P2 |
| S5 | 现场端交付 | edge-console 功能补齐 + 随 Debian 包出货 | S3（可并行） | P3 现场部分 |
| S6 | 生产加固与上线 | 限流/HTTPS/日志/合规扫描/灰度 | S4 + S5 | — |

**已完成**：P0（前端仓库骨架、双端应用、协议层、mock 模式），见 [第 10 篇 §7](./10-custom-ui-and-auth.md)。

**关键路径**：`S0 → S1 → S2 → S3 → S4 → S6`。S5 挂在 S3 之后、可与 S4 并行。

### 0.3 三线并行关系

```mermaid
graph LR
    subgraph A["A 线 · 老平台（jeecg）"]
        A1["A1 新增 /ems/auth/verify"]
        A2["A2 复用现成 /sys/login（零改动）"]
        A3["A3 菜单配 /ems/?token=${token}"]
        A4["A4 用现成 sys_user.stationIds"]
    end
    subgraph B["B 线 · OpenEMS 后端"]
        B1["B1 新建 authentication.platform20 bundle"]
        B2["B2 自建 application + bnd 装配"]
        B3["B3 8082 依赖组件配齐"]
        B4["B4 SQLServer Metadata + edgeIds 过滤"]
    end
    subgraph C["C 线 · 前端 sl-ems-frontend"]
        C1["C1 URL token 免登"]
        C2["C2 登录页直调 /sys/login（AES-GCM+X-Sign）"]
        C3["C3 同源部署 + ws 反代"]
        C4["C4 功能补齐 / 现场端完善"]
    end

    A1 --> B1
    A2 --> B1
    B1 --> B2 --> B3
    B3 --> C3
    A1 --> C1
    A2 --> C2
    A4 --> B4
    C3 --> C4
```

**并行要点**：S0 冻结契约后，A 线（接口实现）、C 线（前端免登改造）可立即启动；B 线依赖 A 线接口可用才能做端到端联调，但代码骨架可同步开发。

---

## 1. 开发规范与通用约束

### 1.1 三条硬约束（每阶段都要复查）

| 约束 | 要求 | 违反后果 |
|---|---|---|
| 优先新增文件，不改上游文件 | 新 bundle 用独立目录 + 自建 application 模块 + `cnf/<vendor>.bnd`；不改 `BackendApp.bndrun`、`cnf/build.bnd` | EPL 开源义务绑定在被修改文件上，触发源码公开 |
| 绝不复制 `ui/` 代码 | 只参考功能清单；DTO 从 EPL 侧 `io.openems.common/.../jsonrpc/` 生成 | 上游 UI 为 AGPL-3.0，复制即触发传染 |
| 不恢复 `io.openems.edge.meter.eastron` | 现场接 SDM 表照 `io.openems.edge.meter.chint` 自写驱动 | 该 bundle 为 `Proprietary (for now)`，无授权 |

### 1.2 语言与提交规范

- 代码注释、Javadoc、commit message、文档一律**中文**；标识符（类名/方法名/变量名/ChannelId）保持英文。
- 上游文件只在改到时增量翻译改动区域的注释，不做全仓库批量翻译。
- **禁止 `git push`**（含强制推送），只本地 `git add` / `git commit`，推送由用户自行完成。
- 每个阶段结束单独提交一次，commit 前缀用 `[Auth]` / `[Web]` / `[Docs]` / `[Bundle]` 区分工作线。

### 1.3 验证命令速查

| 场景 | 命令 |
|---|---|
| 前端类型检查 | `cd C:\dev\Projects\sl-ems-frontend && pnpm typecheck` |
| 前端构建 | `pnpm build`（`dev:cloud` = 5175，`dev:edge` = 5174） |
| OpenEMS 编译 | `.\gradlew.bat assembleEdge` / `buildBackend` |
| OSGi 解析 | `.\gradlew.bat :io.openems.backend.application:resolve.BackendApp` |
| 端口确认 | `netstat -ano \| findstr :8082` |
| 文档重建 | `cd C:\dev\Projects\openems\docs\zh && python build.py` |

> 构建 JDK 用 `C:\dev\JDK\jdk-21.0.9+10`（系统 `JAVA_HOME` 默认指向 JDK 11，CLI 构建必须显式覆盖）。

### 1.4 每阶段的"完成定义"（DoD）

一个阶段只有同时满足下面四条才算完成：

1. 交付物已落地到对应仓库并能编译/构建通过；
2. 验收标准里列的检查项全部有实际结果（命令输出或截图）；
3. 涉及的配置、接口契约已同步进文档；
4. 代码已本地提交（不推送），commit message 为中文。

---

## 2. 阶段依赖总图

```mermaid
flowchart TD
    S0["S0 准备与契约冻结"] --> S1["S1 认证内核打通"]
    S0 --> C1["C 线前端改造<br/>（mock 下并行）"]
    S1 --> S2["S2 前端接入真实认证"]
    C1 --> S2
    S1 --> S3["S3 实时数据联调"]
    S2 --> S3
    S3 --> S4["S4 权限隔离"]
    S3 --> S5["S5 现场端交付"]
    S4 --> S6["S6 生产加固与上线"]
    S5 --> S6
```

**为什么认证排在最前**：老平台 JWT 的签名密钥是用户密码、验签依赖 Redis，EMS 不可能自己验——这条事实决定了必须先有"转发校验"的内核，否则前端拿到 token 也没有任何地方能验。

---

## 3. 各阶段详细任务

### S0 · 准备与契约冻结

**目标**：把"谁提供什么"写死，让三线可以并行开工，避免后期返工。

**前置**：无。

**任务清单**：

| 编号 | 任务 | 涉及位置 |
|---|---|---|
| S0-1 | 建立三方分支规范：老平台 `feature/ems-auth`、OpenEMS `base-pro`（保持）、前端独立仓库 `main` | 三个仓库 |
| ~~S0-2~~ | ~~冻结 `/ems/auth/verify` 契约~~ ✅ 已并入 S0-3 | — |
| S0-3 | ✅ **冻结完成**：[契约 v1.0](./12-integration-contract.md)（2026-12-07）覆盖 `/ems/auth/verify` 与现成 `/sys/login` 的对接字段，10 项待定点全部确认 | [12 · 三方对接契约](./12-integration-contract.md) |
| S0-4 | ✅ **已定**：userId 映射键用 `sys_user.id`（String 雪花 ID，Q2），写入关联表设计 | 老平台 |
| S0-5 | 列出本机联调环境清单：SQLServer、Redis、老平台后端、JDK 21、Node 22 + pnpm 11 | 环境 |
| S0-6 | 确认内网 IP 白名单策略与 HTTPS 证书（生产预置，本地可 HTTP） | 运维 |

**交付物**：接口契约文档（含示例请求/响应）、关联表字段设计、环境清单。

**验收标准**：
- 三方对同一份契约文档签字确认（口头确认也需留在会议记录里）；
- `docs/zh/10-custom-ui-and-auth.md` §3.4 的表格与契约文档一致。

**风险与回退**：契约变更必须走"改文档 → 通知三线 → 同步改"流程，禁止口头改字段。

---

### S1 · 认证内核打通（关键路径）

**目标**：让一个老平台 token 能在 EMS 后端换成合法会话，8082 端口真正可用。

**前置**：S0 完成；老平台 `/ems/auth/verify` 可调用（`/sys/login` 为现成接口，无需老平台改造）。

#### S1-A · 老平台侧（A 线）

| 编号 | 任务 | 说明 |
|---|---|---|
| S1-A1 | 新增 `EmsAuthController.java` | 放在 `jeecg-boot-module-system` 的 `org.jeecg.modules.ems.controller` 包下 |
| S1-A2 | 实现 `POST /ems/auth/verify` | 读 `X-Access-Token` 头 → 复用 `ShiroRealm.checkUserTokenIsEffect()` 的查库 + Redis 逻辑 → 返回 userId/username/edgeIds |
| ~~S1-A3~~ | ~~实现 `POST /ems/auth/login`~~ | **已取消**（v1.0 契约 Q11）：账号密码换 token 由前端直接调老平台现成的 `/sys/login`（带验证码 + AES-128-GCM + X-Sign），老平台零改动 |
| S1-A4 | verify 接口加防护 | IP 白名单 + 可选共享密钥（Q7，同一内网 IP）；防暴力限流复用 jeecg 现有 Redis 计数；`/sys/login` 自带验证码，无需额外加 |
| S1-A5 | 接口加内网访问限制 | 仅允许 EMS 后端 IP，不暴露公网 |

> 参考现成模式：`CasClientController.java:78-81` 的"外部身份 → 签发 JWT → 写 Redis"，`JwtUtil.sign` + `PREFIX_USER_TOKEN` 可直接复用。

#### S1-B · OpenEMS 后端侧（B 线）

| 编号 | 任务 | 说明 |
|---|---|---|
| S1-B1 | 新建 bundle `io.openems.backend.authentication.platform20` | 目录/`.classpath`/`bnd.bnd`/`readme.adoc`，结构照 `io.openems.backend.authentication.oauth2` |
| S1-B2 | 实现 `AuthUserPasswordAuthenticationService` | 三方法：`authenticateWithToken` 调 `/ems/auth/verify`（主路径）；`authenticateWithPassword` 空实现/不启用（前端直调 `/sys/login`，Q11）；`logout` no-op（EMS 不是会话所有者） |
| S1-B3 | 返回 `PasswordAuthenticationResult` | `new PasswordAuthenticationResult(userId, login, token)`，`userId` 用 S0-4 冻结的映射键 |
| S1-B4 | 写 `Config.java` | 配置老平台 base URL、接口超时、可选共享密钥（Q7）；`ConfigurationPolicy.REQUIRE`。**无"永久 token"配置**（契约 v1.0 §3.0） |
| S1-B5 | 自建 application 模块 + `cnf/<vendor>.bnd` | **不改** `BackendApp.bndrun`；新 bndrun 里纳入新 bundle，排除上游 `authentication.oauth2` 避免两个实现竞争 |
| S1-B6 | 配齐 8082 的 4 个必需组件 | `JsonRpcRequestHandler`（Core 自带）、`Metadata.Dummy`、`Edge.Manager`、`Timedata.Dummy`，缺一个 8082 都不会监听 |
| S1-B7 | 本地验证 8082 监听 | `netstat -ano \| findstr :8082`，确认 `0.0.0.0:8082 LISTENING` |

> 易踩坑：用户之前跑的 `openems-backend-edge.jar`（BackendEdgeApp）在 `-runblacklist` 里明确排除了 `uiwebsocket`，**永远等不到 8082**。联调必须启动 `openems-backend.jar`（BackendApp）或自建的 vendor app。

#### S1-C · 联调验证（A+B 会合）

| 编号 | 任务 |
|---|---|
| S1-C1 | curl 直调 `/ems/auth/verify`，并确认 `/sys/login` 前端调用链（AES-128-GCM + X-Sign）可拿 token，核对字段与契约一致 |
| S1-C2 | 用 JSON-RPC 客户端（前端 mock 关闭）发 `AuthenticateWithTokenRequest`，确认返回 success + token + user |
| ~~S1-C3~~ | ~~发 `AuthenticateWithPasswordRequest`~~ **已取消**（Q11）：方式②由前端直调 `/sys/login`，后端不做密码校验，不需验证此路径 |

**交付物**：1 个新增老平台接口（verify）+ 认证 bundle + vendor application + 8082 可用 + 单元测试。

**验收标准**：
- `curl -X POST http://<老平台>/ems/auth/verify -H "X-Access-Token: <JWT>"` 返回 `{valid:true, userId, edgeIds, ...}`；
- `netstat -ano | findstr :8082` 有监听；
- `AuthenticateWithTokenRequest` 返回 `result: {token, user, edges}`，且 `user.id` 与老平台 `sys_user.id` 一致；
- 前端直接调 `/sys/login` 能拿 token（验证码 + AES-128-GCM + X-Sign），空 `edgeIds` 被拒绝登录（Q3）；
- `./gradlew.bat checkstyleMain` 零警告，`resolve` 后 bndrun 的 `git diff` 为空。

**风险与回退**：
- 若 S1-B5 的 OSGi 装配出现两个认证服务竞争 → 用 `service.ranking` 提高本项目实现的优先级，或在 vendor app 里排除 oauth2；
- 若老平台验签依赖的 Redis 环境本地不通 → S1 先在老平台测试环境做，EMS 侧用固定测试 token 打桩联调。

---

### S2 · 前端接入真实认证

**目标**：前端脱离 mock，两种登录方式都能真正进入系统。

**前置**：S1 完成（代码可在 mock 下先写）。

| 编号 | 任务 | 涉及文件 |
|---|---|---|
| S2-1 | 改造会话初始化：URL `token` 参数 → `loginWithToken`；读完立即 `history.replaceState` 清除参数 | `apps/cloud-console/src/views/LoginView.vue`、`src/stores/session.ts` |
| S2-2 | 独立登录页**前端直调 `/sys/login`**：验证码 + AES-128-GCM 加密 + X-Sign 签名，拿 token 后走 `loginWithToken`；UI 文案标明"使用充电运营平台账号登录" | `apps/cloud-console/src/api/login.ts`（新增）、`LoginView.vue` |
| S2-3 | 关闭日志里的 token 打印；错误提示统一为"账号或密码错误/登录已过期" | 同上 |
| S2-4 | 生产 WebSocket 改同源 `/ems/ws`；Vite dev 配 proxy 到 8082 | `apps/cloud-console/vite.config.ts`、`packages/shared/src/protocol/factories.ts` |
| S2-5 | 构建产物部署到老平台 nginx `/ems/` 路径，配 `/ems/ws` → 8082 反代 | 运维 nginx 配置 |
| S2-6 | 老平台菜单管理加记录：`/ems/?token=${token}`，按角色授权 | 老平台菜单管理 |
| S2-7 | 联合验证：菜单点击进入（方式①）+ 独立登录页输入（方式②） | 两端 |

**交付物**：可真实登录的 cloud-console + nginx 配置 + 菜单配置。

**验收标准**：
- 在老平台点菜单能免登进入 EMS 站点列表，浏览器地址栏**看不到** token；
- 直接访问 `/ems/login` 输入老平台账号密码（含图形验证码）能进入，网络面板确认先调 `/sys/login` 再调 `authenticateWithToken`；
- 浏览器 DevTools 的网络面板确认 WebSocket 走 `/ems/ws`（同源），无跨域报错；
- 删除 `.env.local` 的 `VITE_USE_MOCK` 后功能仍正常。

**风险与回退**：
- token 出现在 URL 会有短时泄露窗口 → 前端读取后立刻 `replaceState`，且老平台菜单用 iframe 同源加载；
- iframe 内直连 `localhost:8082` 必失败 → 走同源反代，不要图省事直连。

---

### S3 · 实时数据联调

**目标**：把 mock 数据换成真实设备数据，验证协议层的边界处理在生产环境成立。

**前置**：S1 + S2。

| 编号 | 任务 | 涉及位置 |
|---|---|---|
| S3-1 | 启动正确的后端 app（自建 vendor app / BackendApp），配齐 8082 依赖 | 服务端 |
| S3-2 | 站点总览：`getEdges` 真实返回，验证在线状态、SumState 徽标、搜索筛选 | `OverviewView.vue` |
| S3-3 | 站点实时：`subscribeChannels` 订阅 → `currentData` 回填 → 能量流图按真实功率渲染 | `SiteView.vue`、`EnergyFlowChart.vue` |
| S3-4 | 验证实时链边界：切页不白屏（currentData 缓存）、重连后自动补订阅、同 id 合并不重复 | `use-realtime.ts`、`RpcClient` |
| S3-5 | 历史分析：接 Timedata，`queryHistoricTimeseriesData/Energy` 的 DAY/WEEK/MONTH/YEAR/CUSTOM 五档验证 | edge-console `HistoryView.vue` |
| S3-6 | 验证历史链边界：500ms 防抖、响应 id 校验丢弃过期结果、无时序库时给"历史不可用"提示而非空图 | `use-history.ts` |
| S3-7 | 现场端直连 8085 联调（需另起 Edge App），验证读操作无需登录 | edge-console |

**交付物**：真实数据跑通的站点总览/实时/历史页面 + 联调记录。

**验收标准**：
- 三个页面数据来自真实 Edge，非 mock；
- 断网重连后订阅自动恢复，不手工刷新；
- 历史查询快速切换周期不出现旧数据串台；
- 无 Timedata 时页面有明确提示，不是空白图表。

**风险与回退**：
- 上游 Timedata 依赖 InfluxDB，本地没起 → 阶段一配 `Timedata.Dummy`，历史功能暂标"不可用"；
- 现场 Edge 只在我方测试环境，联调窗口需提前约。

---

### S4 · 权限隔离

**目标**：实现"已配置关联"的真实含义——用户只能看到自己被授权的站点。

**前置**：S3。

| 编号 | 任务 | 涉及位置 |
|---|---|---|
| S4-1 | 老平台建关联表 `ems_user_edge`（user_id、edge_id、授权时间、状态），配管理界面 | 老平台 SQLServer |
| S4-2 | `/ems/auth/verify` 返回该用户的 `edgeIds` 数组（方案 A：`edgeId == stationId`，Q1） | 老平台 |
| S4-3 | 新建 SQLServer Metadata bundle：实现 `getUserByExternalId`，按 userId 映射用户并带上 edgeIds | `io.openems.backend.metadata.sqlserver`（新建） |
| S4-4 | 前端 `getEdges()` 按 edgeIds 过滤；后端 `getEdges` 也做一次服务端过滤（不能只靠前端） | Metadata + `OverviewView.vue` |
| S4-5 | 越权测试：A 用户 token 手动请求 B 用户的 edgeId，必须被拒 | 测试 |
| S4-6 | 替换 S1 阶段的 `Metadata.Dummy`，确认 Dummy 不再出现在 vendor app 装配里 | vendor bndrun |

**交付物**：关联表 + SQLServer Metadata + 双层权限过滤 + 越权测试报告。

**验收标准**：
- 用不同用户分别登录，站点列表各不相同且与其授权一致；
- 伪造/篡改 edgeId 的请求被后端拒绝（前端过滤不算数）；
- 生产配置里不再有 `Metadata.Dummy`（它会给任何认证用户 ADMIN）。

**风险与回退**：
- 老平台用户与 Edge 站点的关联关系若尚未建立，先导入存量数据或暂时全授权，但**不能带着 Dummy 上生产**。

---

### S5 · 现场端交付（可与 S4 并行）

**目标**：edge-console 功能补齐，并让现场设备出厂自带配置页。

**前置**：S3。

| 编号 | 任务 | 涉及位置 |
|---|---|---|
| S5-1 | 补齐现场配置能力：组件安装/启停、通道读写与写值调试、网络配置 | `edge-console` 各 View |
| S5-2 | 确认写操作需 ADMIN 的约束在 UI 上有体现（无权限时禁用按钮） | 同上 |
| S5-3 | 现场端弱网适配：重连提示、断网状态标识、请求超时降级 | `RpcClient` + 页面 |
| S5-4 | `pnpm build:edge` 产物复制到 `tools/debian/usr/share/openems/www/` | 前端打包脚本 |
| S5-5 | 修改 `tools/build-debian-package.sh`：在 `clean_deb_template()` **之后**复制前端产物 | 打包脚本（本项目自有，非上游） |
| S5-6 | 验证 Debian 包内含 `/usr/share/openems/www/index.html`，nginx 的 `/websocket → 8085`、`/rest/ → 8084` 反代生效 | 打包验证 |

**交付物**：完整 edge-console + 可出货的 Debian 包。

**验收标准**：
- `build-debian-package.sh` 产出的包解压后能在 `usr/share/openems/www` 看到前端静态文件；
- 现场 Edge 上打开设备 IP 能看到配置页，读操作无需登录；
- **不修改任何上游 Java/bnd 文件**。

**风险与回退**：
- `clean_deb_template()` 会 `git clean` 未跟踪文件 → 复制动作必须放在清理之后，否则白做（详见 [Edge 交付说明](../../../sl-ems-frontend/docs/edge-deployment.md)）。

---

### S6 · 生产加固与上线

**目标**：达到可交付给客户的质量与安全水位。

**前置**：S4 + S5。

| 编号 | 任务 | 说明 |
|---|---|---|
| S6-1 | `/sys/login` 全链路 HTTPS；密码不明文日志、不明文落库；AES key / signatureSecret 走配置项（Q12） | 安全 |
| S6-2 | 限流与失败锁定：登录接口、verify 接口均加频率限制 | 老平台 |
| S6-3 | 安全审计：token 不落 localStorage（内存或 httpOnly cookie）、URL token 即时清理、iframe 同源 | 前端 |
| S6-4 | 合规扫描：`pnpm licenses` 确认无 AGPL 传递依赖；`git diff` 确认未改上游文件 | 前端 + OpenEMS |
| S6-5 | 依赖与 SBOM 更新：`cnf/pom.xml`、`gradle.lockfile` 如有变更需复核 | OpenEMS |
| S6-6 | 全量验证：`checkstyleAll` → `build` → `resolve` → bndrun diff 为空；前端 `typecheck` + `build` | CI |
| S6-7 | 灰度上线：先内部用户 → 小范围站点 → 全量；保留 mock/旧版回退开关 | 运维 |
| S6-8 | 交付文档归档：把本计划各阶段的验收记录、接口契约、部署手册汇总 | 文档 |

**交付物**：生产版本 + 验收报告 + 运维手册。

**验收标准**：
- CI 四项全绿，无 checkstyle 警告，bndrun 无意外 diff；
- 合规扫描无 AGPL 依赖，无上游文件被修改；
- 灰度期间无认证失败率异常、无越权访问告警。

---

## 4. 风险登记册

| 风险 | 影响 | 应对 |
|---|---|---|
| 误用 `openems-backend-edge.jar`（黑名单排除了 uiwebsocket） | 8082 永远不起，联调卡死 | 只用 BackendApp 或自建 vendor app；`netstat` 确认后再排错 |
| 8082 的 4 个 REQUIRE 依赖没配齐 | 组件处于 UNSATISFIED，端口不监听 | S1-B6 清单逐项核对 |
| 想让 EMS 自己验老平台 JWT | 密钥是用户密码且依赖 Redis，实现不了 | 坚持"转发给老平台校验"，不复制密码算法 |
| 误改 `BackendApp.bndrun` 装配新 bundle | 触发 EPL 开源义务 | 自建 application 模块 + `cnf/<vendor>.bnd` |
| 前端 iframe 内直连 `localhost:8082` | 跨域失败 | 同源 `/ems/ws` 反代 |
| token 留在 URL / localStorage | 泄露风险 | `replaceState` 清除 + 仅内存保存 |
| 带 `Metadata.Dummy` 上生产 | 任何认证用户都是 ADMIN | S4-6 明确替换并验证 |
| 前端打包产物被 `clean_deb_template()` 清掉 | Debian 包里没有配置页 | 复制动作放在清理之后 |
| 历史页依赖 InfluxDB 但没起 | 空白图表引发误解 | 明确提示"历史不可用"，mock 模式保留演示 |
| pnpm 11 构建白名单位置变了 | esbuild 脚本被拦截 | 写在 `pnpm-workspace.yaml` 的 `onlyBuiltDependencies` |

---

## 5. 计划与既有文档的对应关系

| 文档 | 定位 |
|---|---|
| [10 · 自研前端与登录授权方案](./10-custom-ui-and-auth.md) | **做什么**：双前端架构、两种登录、权限模型、部署边界（已定稿） |
| [本篇 · 项目开发计划](./11-development-plan.md) | **怎么做**：阶段拆分、任务清单、验收标准、依赖与风险 |
| [12 · 三方系统初版对接契约](./12-integration-contract.md) | **对接字段**：S0 冻结契约的产出物，三方接口字段级定义（✅ v1.0 已冻结，10 项待定点全部确认） |
| [前端协议对接说明](../../../sl-ems-frontend/docs/protocol.md) | 协议字段逐条实证与踩坑记录 |
| ~~[双登录方式详细分析](../../../sl-ems-frontend/docs/dual-login-modes.md)~~ | ⚠️ **历史调研稿，已作废**：含已废弃的后端 `/ems/login` 方案，勿据此实施；以 [12 · 契约 v1.0](./12-integration-contract.md) 为准 |
| [演示模式说明](../../../sl-ems-frontend/docs/mock-mode.md) | 无后端时的 UI 验证手段 |
| [Edge 交付说明](../../../sl-ems-frontend/docs/edge-deployment.md) | S5 的打包步骤细节 |
| [06 · 上游 UI 行为契约](./06-ui-and-scenarios.md) | 上游功能清单（仅参考，不复制代码） |
| [09 · 商用落地与基线选择](./09-commercial-baseline.md) | 合规边界与闭源要求 |

> 本篇的阶段编号（S0~S6）与第 10 篇的实施状态（P0~P3）是**细化关系**：S0/S1/S2 属于 P1，S3/S5 属于 P3，S4 属于 P2，S6 为新增的生产化阶段。

---

## 6. 下一步建议

按依赖顺序，**现在就可以启动**的是三件互不阻塞的事：

1. ~~**S0-2/S0-3**：冻结接口契约~~ ✅ **已完成**（契约 v1.0，2026-12-07），无需再做；
2. **S1-A1~A5**：老平台仅新增 `/ems/auth/verify`，`/sys/login` 现成复用；
3. **S2-1~S2-4**：前端在 mock 下先完成免登与登录页直调 `/sys/login` 的改造（关闭 mock 即可切真实）。

B 线的 bundle 骨架（S1-B1~B4）也可同步开工，等 A 线接口就绪再联调。
