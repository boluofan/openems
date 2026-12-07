# 10 · 自研前端与登录授权方案

> 本篇是**本项目自己的落地方案**，与 06 篇（上游 UI 行为契约）、08/09 篇（协议合规）配套阅读。
>
> 上游 `ui/` 已删除（2026-12-01）。前端一律自研，代码在**独立仓库** `C:\dev\Projects\sl-ems-frontend`，不进本仓库的 Gradle/bnd 构建链。本篇说明"做成什么样、怎么登录、怎么部署、边界在哪"，协议行为细节见 [06](./06-ui-and-scenarios.md)，法律依据见 [08](./08-license-and-commercial.md) 与 [09](./09-commercial-baseline.md)。
>
> ⚠️ **认证方案以 [12 · 三方对接契约 v1.0](./12-integration-contract.md) 为准**。本篇认证章节已按 v1.0 重写：账号密码换 token 由**前端直调老平台现成的 `/sys/login`**（验证码 + AES-128-GCM + X-Sign），老平台**仅新增 1 个** `/ems/auth/verify`；原"新增 `/ems/auth/login`、后端转发账号密码"的设想已整体删除，不再作为兜底方案保留。bundle 名为 `io.openems.backend.authentication.platform20`。
> **本篇关键术语**（点击跳到 [00 技术名词说明](./00-技术名词说明.md)）：[双前端](./00-技术名词说明.md#双前端) · [edge-console](./00-技术名词说明.md#edge-console) · [cloud-console](./00-技术名词说明.md#cloud-console) · [EmsApi](./00-技术名词说明.md#EmsApi) · [RpcClient](./00-技术名词说明.md#RpcClient) · [DTO](./00-技术名词说明.md#DTO) · [edgeRpc](./00-技术名词说明.md#edgeRpc) · [菜单免登](./00-技术名词说明.md#菜单免登) · [独立登录页](./00-技术名词说明.md#独立登录页) · [IdP](./00-技术名词说明.md#IdP) · [认证](./00-技术名词说明.md#认证) · [授权](./00-技术名词说明.md#授权) · [站点权限](./00-技术名词说明.md#站点权限) · [JWT](./00-技术名词说明.md#JWT) · [mock 模式](./00-技术名词说明.md#mock 模式)

## 0. 先给结论

| 问题 | 结论 |
|---|---|
| 前端要不要分两个？ | **分两个应用**：现场配置端 + 云平台管理端，共用一套 monorepo 和共享包 |
| 放哪儿？ | **独立仓库** `sl-ems-frontend`，不放进 `io.openems.edge.ui`（避免 Node 工具链回流、命名误导、合规边界变脏） |
| 合规吗？ | **合规**：只参考上游 UI 的功能清单，不复制任何源码/组件/样式；DTO 从 EPL 侧 `io.openems.common` 生成 |
| 用户从哪来？ | **不建自己的用户库**，账号唯一来源是老平台（充电运营平台）的 SQLServer `sys_user` |
| 怎么登录？ | **两种方式并存**：老平台菜单免登（主）+ EMS 独立登录页（备），都汇入同一后端认证内核 |
| 要引入 Keycloak 吗？ | **不要**。上游默认走 Keycloak，本项目认证全部对接老平台：token 走 `/ems/auth/verify`，密码走 `/sys/login`（前端直调） |

---

## 1. 双前端架构

### 1.1 为什么拆两个应用

两个前端的用户、部署位置、发布节奏完全不同，硬塞一个代码库只会互相拖累：

| 维度 | 现场配置端 `edge-console` | 云平台管理端 `cloud-console` |
|---|---|---|
| 用户 | 安装商 / 调试工程师 | 运营 / 管理员 |
| 站点 | 单站点，直连 Edge **8085** | 多站点，连 Backend **8082** |
| 鉴权 | 读操作无需登录，写操作需 ADMIN | 登录 + 角色 + 站点权限 |
| 功能重心 | 组件安装、通道读写、网络配置 | 站点列表、告警、跨站历史、用户管理 |
| 发布 | 随设备固件走，保守 | 快速迭代 |

**但拆应用不等于拆仓库**。两者共用 JSON-RPC 客户端、DTO 类型、设计 token、能量流图、ECharts 封装约 60~70%，所以放在一个 monorepo 里：

```
sl-ems-frontend/
├─ packages/shared/        # 共享层：协议客户端 + DTO + composables + 主题 + 会话 store
├─ apps/edge-console/      # 现场配置端（dev 5174）
└─ apps/cloud-console/     # 云平台管理端（dev 5175）
```

### 1.2 双连接抽象：页面代码零分支

同一套页面要跑在"直连 Edge"和"连 Backend"两种模式下，差异全部收敛在传输层：

```mermaid
graph LR
    subgraph Apps["两个应用"]
        EC["edge-console"]
        CC["cloud-console"]
    end
    subgraph Shared["packages/shared"]
        API["EmsApi<br/>统一调用面"]
        CLIENT["RpcClient<br/>状态机 + UUID 匹配 + 重连"]
        EDGET["EdgeTransport<br/>直连 8085"]
        BACKT["BackendTransport<br/>连 8082 + edgeRpc 包装"]
    end
    EC --> API
    CC --> API
    API --> CLIENT
    CLIENT --> EDGET
    CLIENT --> BACKT
    EDGET -.->|JSON-RPC| E["Edge Api.Websocket<br/>:8085"]
    BACKT -.->|JSON-RPC| B["Backend Ui.Websocket<br/>:8082"]
```

关键机制（详细契约见 [06](./06-ui-and-scenarios.md)）：

- **状态机**：未连接 → 连接中 → 已连接 → 已认证 → 已选站 → 已订阅；重连后自动补齐认证/选站/订阅；
- **实时**：`subscribeChannels` 同 id 合并、`currentData` 做缓存（切页不白屏）；
- **历史**：`queryHistoricTimeseriesData/Energy` 走 500ms 防抖 + 响应 id 校验丢弃过期结果；
- **edgeRpc**：Backend 模式把站点级请求包进 `edgeRpc` 信封，响应解两层（本项目踩过的坑见 [协议对接说明](../../../sl-ems-frontend/docs/protocol.md)）。

### 1.3 视觉方案

视觉 token 提炼自老平台前端（MIT）的**数值参数**——主色 `#1890FF` / 品牌蓝 `#377DFF`、语义色橙/红/绿/黄、侧栏 208px、顶栏 59px、多页签 45px、圆角 4px（卡片 14px）。布局为"左侧菜单 + 蓝底顶栏 + 可关闭页签 + 内容区"。

**只取数值，不复制样式表、组件或 jeecg 业务代码**。能量流环形图用自研 SVG 实现四扇区 + 流向箭头 + 中心 SoC，不参考上游 D3 实现。

---

## 2. 用户体系：唯一来源是老平台

### 2.1 老平台认证事实（源码查证）

账号密码**不迁移、不复制、不新建**，由充电运营平台（jeecg-boot 体系）统一管理：

| 项 | 事实 |
|---|---|
| 框架 | **Apache Shiro + JWT**，不是 Keycloak |
| 用户库 | SQLServer `sys_user` |
| 登录接口 | `POST /sys/login`，前端先做 AES-GCM 加密 + `X-Sign` / `X-TIMESTAMP` 签名 |
| token 传递 | 响应体返回，前端存 `Access-Token`，请求头 `X-Access-Token` |
| token 校验 | `ShiroRealm.checkUserTokenIsEffect()` → 查库 + 查 Redis 缓存 |
| 签名密钥 | **`JwtUtil.sign(username, syspassword)`——密钥就是用户密码**；验签依赖 Redis 状态 |
| 密码算法 | `PasswordUtil.encrypt(username, password, salt)`，**PBE 加盐加密**（`PBEWithMD5AndDES` + 迭代），非 BCrypt |

**两条硬推论**：

1. **OpenEMS 不能自己验签老平台 token**——拿不到作为密钥的用户密码，也不该共享 Redis 状态。必须由老平台自己校验，OpenEMS 只当"询问方"。
2. **EMS 不能自己读库比密码**——那等于复制一套用户体系和密码算法。必须把账号密码转发给老平台校验。

### 2.2 为什么不用上游默认的 Keycloak

OpenEMS 上游的 `Authentication.OAuth` bundle 走外部 Keycloak IdP（默认 `http://localhost:7900`），所以原版没有内置账号。但那是**上游默认实现，不是不可改的约束**。本项目的认证是 OSGi 服务接口（`AuthUserPasswordAuthenticationService`），可以新增一个实现替换掉，不改动任何上游文件——既贴合业务（复用 SQLServer 用户），又符合 [08 篇](./08-license-and-commercial.md) 的闭源边界要求。

---

## 3. 登录与访问：两种方式并存

### 3.1 总览

```mermaid
flowchart TD
    A["老平台创建用户<br/>SQLServer sys_user"] --> B{"用户如何进入 EMS？"}
    B -->|方式① 菜单免登| C["菜单 URL: /ems/?token=${token}<br/>IframePageView 自动替换 token"]
    B -->|方式② 独立登录页| D["访问 /ems/login<br/>输入老平台账号密码"]
    C --> E["EMS 前端拿到 token"]
    D --> F["前端直调老平台 /sys/login<br/>验证码 + AES-128-GCM + X-Sign"]
    F --> E
    E --> G["authenticateWithToken<br/>→ Backend :8082"]
    G --> H["自研认证 bundle<br/>调老平台 /ems/auth/verify"]
    H --> I["拿 userId + edgeIds<br/>→ Metadata 登录"]
    I --> J["getEdges / subscribeChannels<br/>进入站点页"]
```

两条路径只在"token 怎么拿到"处不同，拿到后**完全同构**。后端只实现一次 `authenticateWithToken`。方式②由前端直接调老平台现成的 `/sys/login`，**后端不参与账号密码校验**（`authenticateWithPassword` 不启用）。

### 3.2 方式①：老平台菜单免登（推荐主路径）

**现成能力**：老平台 `IframePageView.vue` 第 48-55 行原生支持 `${token}` 占位符——菜单 URL 写 `${token}`，框架自动替换为当前登录 token 再加载 iframe。**老平台零代码改造**，只需在菜单管理加一条记录。

```mermaid
sequenceDiagram
    autonumber
    participant U as 用户
    participant LP as 老平台菜单
    participant IF as IframePageView
    participant FE as EMS 前端
    participant BE as EMS 认证 bundle
    participant OP as 老平台校验接口

    U->>LP: 点击「光储充 EMS」菜单
    LP->>IF: url = /ems/?token=${token}
    IF->>IF: 替换为当前 Access-Token
    IF->>FE: iframe 加载 /ems/?token=<JWT>
    FE->>FE: onMounted 读 URL token → 存内存
    FE->>FE: history.replaceState 清掉 URL 中的 token
    FE->>BE: AuthenticateWithTokenRequest
    BE->>OP: POST /ems/auth/verify（X-Access-Token）
    OP-->>BE: {userId, username, edgeIds, valid}
    BE-->>FE: 认证成功
    FE->>FE: getEdges → 进入站点页
```

**落地要点**：

- 菜单 URL 配 `/ems/?token=${token}`；`internalOrExternal` 决定 iframe 内嵌还是新窗口。
- "已配置关联"= 两层：菜单权限（谁能看到入口，老平台角色授权）+ 站点权限（登录后能看到哪些站，EMS Metadata 按 `edgeIds` 过滤）。
- 前端读到 token 后立刻 `history.replaceState` 清除 URL 参数，防历史记录/访问日志泄露。

### 3.3 方式②：EMS 独立登录页（补充路径）

适合收藏夹直达、菜单未授权但需受控访问的场景。**前端直接调老平台现成的 `/sys/login`**（契约 v1.0 Q11），EMS 后端不参与账号密码校验。

```mermaid
sequenceDiagram
    autonumber
    participant U as 用户
    participant FE as EMS 登录页
    participant OP as 老平台 /sys/login
    participant BE as EMS 认证 bundle

    U->>FE: 打开 /ems/login
    U->>FE: 输入账号密码 + 图形验证码
    FE->>OP: GET /sys/randomImage/{checkKey} 取验证码
    FE->>OP: POST /sys/login（AES-128-GCM 加密 body + X-Sign）
    OP->>OP: Shiro 校验密码 + Redis 验证码 + 签 JWT
    OP-->>FE: {token, userInfo}
    FE->>BE: AuthenticateWithTokenRequest（token）
    BE->>OP: POST /ems/auth/verify
    OP-->>BE: {userId, username, edgeIds, valid}
    BE-->>FE: 认证成功（token 存内存）
    FE->>FE: getEdges → 进入站点页
```

**前端适配三件事**（照搬老平台前端既有算法，MIT 协议，自研实现；严禁复制 `openems/ui/` 的 AGPL 代码）：

1. 图形验证码 `GET /sys/randomImage/{checkKey}`（`checkKey` 为前端时间戳字符串，base64 图片，Redis 缓存 60 秒）；
2. AES-128-GCM 加密 body：随机 12 字节 IV 拼在密文头、16 字节 tag 在尾，整体 base64；key 走配置项（Q12，不写死源码）；
3. `X-Sign = md5(升序参数 JSON + signatureSecret).toUpperCase()` + `X-TIMESTAMP` 头；`signatureSecret` 同样走配置项。

密码走此路径**必须 HTTPS**。UI 上标明"使用充电运营平台账号登录"，避免用户误以为是独立系统。空 `edgeIds` 时拒绝登录并提示（Q3）。

### 3.4 老平台的接口清单

**新增仅 1 个**，其余全部现成复用（契约 v1.0）：

| 接口 | 来源 | 用途 | 请求 / 返回 |
|---|---|---|---|
| `POST /ems/auth/verify` | **本项目新增** | 校验 token（两方式共用） | 头 `X-Access-Token: <JWT>` → `{userId, username, edgeIds, valid}` |
| `POST /sys/login` | 老平台现成 | 账号密码换 token（方式②） | AES-128-GCM 加密 body + `X-Sign` → `{token, userInfo}` |
| `GET /sys/randomImage/{checkKey}` | 老平台现成 | 图形验证码（方式②） | `checkKey` 为时间戳字符串 → base64 图片 |

verify 接口走内网 + IP 白名单 + 可选共享密钥（Q7，同一内网 IP），复用现有 Shiro/密码逻辑，不复制用户体系。`CasClientController.java:78-81` 的"外部身份 → 签发 JWT → 写 Redis"模式可直接借鉴（`JwtUtil.sign` + `PREFIX_USER_TOKEN`）。

### 3.5 Bundle 实现要点

新增 `io.openems.backend.authentication.platform20`，实现 `AuthUserPasswordAuthenticationService` 三方法，装配进自定义 application 模块 + `cnf/<vendor>.bnd`（**不改** `BackendApp.bndrun`）：

| 方法 | 方式① | 方式② | 实现 |
|---|---|---|---|
| `authenticateWithToken(token)` | ✅ | ✅ | **唯一主路径**：调 `/ems/auth/verify` → `new PasswordAuthenticationResult(userId, login, token)` |
| `authenticateWithPassword(u, p)` | — | ❌ | **不启用**（契约 v1.0 Q11）：方式②由前端直调 `/sys/login`，后端不做账号密码校验 |
| `logout(token)` | ✅ | ✅ | **no-op**（EMS 不是会话所有者，不主动让老平台 token 失效），仅清 EMS 侧本地会话 |

`OnRequest` 随后用 `metadata.getUserByExternalId(userId)` 找到 User 完成登录——这段是上游逻辑，无需改动。

---

## 4. 权限模型："关联"怎么落地

认证解决"你是谁"，授权解决"你能看什么"，两者分开：

```
老平台用户  ←关联→  EMS 可访问站点列表（edgeIds）
     │                      │
     │ 认证：token / 密码    │ 授权：getEdges 按 edgeIds 过滤
     ↓                      ↓
认证 bundle 拿到 userId → Metadata 按关联表过滤站点 → 用户只看到自己的站
```

| 阶段 | 做法 | 特点 |
|---|---|---|
| 一（快速跑通） | `Metadata.Dummy` + 菜单权限控制入口 | `getUserByExternalId` 自动建 ADMIN 用户，登录用户均可见全部站点 |
| 二（生产） | 老平台建关联表（如 `ems_user_edge`），EMS 自研 Metadata 从 SQLServer 读 | 按 `edgeIds` 过滤 `getEdges()`，实现真正的用户-站点隔离 |

> 阶段一不要直接用于生产——Dummy 的 `createUser(login, login, login, true)` 会给任何通过认证的用户 ADMIN 权限。

---

## 5. 部署与交付

### 5.1 两个前端的落点

| 前端 | 部署位置 | 服务对象 | 说明 |
|---|---|---|---|
| `cloud-console` | 老平台 nginx 的 `/ems/` 路径，**同源 iframe 嵌入** | 运营 / 管理员 | 与老平台同域，避免 iframe 跨域；WebSocket 走同源 `/ems/ws` 反代到 8082 |
| `edge-console` | 随 Edge Debian 包交付到 `/usr/share/openems/www` | 现场人员 | 不改任何 Java/bnd 文件，只在打包环节复制 `dist/` |

### 5.2 现场端随包交付

`tools/build-debian-package.sh` 的 `clean_deb_template()` 会 `git clean` 掉未跟踪文件，所以复制时机必须在打包脚本内、清理之后。具体步骤见 [Edge 交付说明](../../../sl-ems-frontend/docs/edge-deployment.md)。

### 5.3 端口对照（联调必读）

| 端口 | 服务 | 谁连 |
|---|---|---|
| 8085 | Edge `Controller.Api.Websocket` | `edge-console` |
| **8082** | Backend `Ui.Websocket` | `cloud-console` |
| 8078 / 8079 | Felix HTTP / Webconsole | **前端不连**（`BackendApp` 用 8079，`BackendEdgeApp` 用 8078） |
| 8075 | `b2brest` | B2B 对接，非前端 |

> 联调必须启动 `openems-backend.jar`（BackendApp）。`openems-backend-edge.jar`（BackendEdgeApp）把 `uiwebsocket` 明确拉黑，永远等不到 8082。
> 本地无后端时用前端 mock 模式（`VITE_USE_MOCK=true`）跑 UI，见 [演示模式说明](../../../sl-ems-frontend/docs/mock-mode.md)。

---

## 6. 合规边界（与 08/09 篇对齐）

| 红线 | 本项目做法 |
|---|---|
| 上游 `ui/` 是 AGPL-3.0 | 只参考功能清单，**不复制**源码 / 组件 / 样式 / D3 图表实现 |
| DTO 类型来源 | 从 EPL 侧 `io.openems.common/.../jsonrpc/{base,request,response,notification}` 的消息契约生成 |
| 视觉 token | 只取老平台（MIT）的色值/尺寸**数值**，不复制样式表或业务代码 |
| 独立程序判定 | 前端与后端是两个独立制品，仅通过 WebSocket 网络通信——不构成 AGPL 的"结合成一个作品"（[09 §2.1](./09-commercial-baseline.md)） |
| Node 工具链 | 不引入本仓库；前端独立仓库、独立 CI |
| bundle 装配 | 新增认证 bundle 用自建 application 模块 + `cnf/<vendor>.bnd`，不改上游 `bndrun`（[08 §1.1](./08-license-and-commercial.md)） |
| 依赖扫描 | 发布前 `pnpm licenses` 确认无 AGPL 传递依赖 |

---

## 7. 实施状态与顺序

| 阶段 | 内容 | 状态 |
|---|---|---|
| P0 | 前端骨架、双端应用、协议层、mock 模式 | ✅ 已完成（`sl-ems-frontend`，typecheck/build 全通过） |
| P1 | 老平台新增 `/ems/auth/verify`；新增认证 bundle；前端 URL token 免登 + 登录页直调 `/sys/login` | 待实施 |
| P2 | 关联表 + 自研 SQLServer Metadata，做用户-站点权限隔离 | 待实施 |
| P3 | 真实设备/历史数据联调，补齐告警、通道配置等页面 | 待实施 |

**P1 内部顺序**：老平台接口 → 认证 bundle → 前端改造（可与前两步并行）。前端改造不依赖后端就绪，可先用 mock 验证。

> 本篇只交代"做什么"与阶段顺序。每个阶段的具体任务拆解、交付物、验收标准、三线并行关系与风险登记册，见 [11 · 项目开发计划](./11-development-plan.md)。

---

## 8. 本篇关键文件

| 文件 | 作用 |
|-|-|
| `sl-ems-frontend/README.md` | 前端仓库总览、快速开始 |
| `sl-ems-frontend/docs/protocol.md` | JSON-RPC 契约要点与踩坑记录 |
| ~~`sl-ems-frontend/docs/dual-login-modes.md`~~ | ⚠️ **历史调研稿，已作废**：其中"后端 `/ems/auth/login`"方案已被契约 v1.0 删除，勿据此实施；现行方案看 [12 · §3](./12-integration-contract.md) |
| ~~`sl-ems-frontend/docs/authentication-and-integration.md`~~ | ⚠️ **历史调研稿，已作废**：Keycloak 相关讨论已定案（不采用），仅留档；现行方案看 [12 篇](./12-integration-contract.md) |
| `sl-ems-frontend/docs/edge-deployment.md` | 现场端随 Debian 包交付 |
| `sl-ems-frontend/docs/mock-mode.md` | 本地演示模式 |
| `../io.openems.backend.authentication.api/src/.../AuthUserPasswordAuthenticationService.java` | 可替换的认证服务接口（EPL） |
| 老平台 `IframePageView.vue:48-55` | `${token}` 占位符原生支持（菜单免登的基础） |
