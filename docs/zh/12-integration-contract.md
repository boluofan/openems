# 12 · 三方系统对接契约（v1.0 已冻结）

> **状态**：v1.0，2026-12-07 三方确认并冻结。本文只描述最终确定方案，变更走 §9。
>
> **三方系统**
> - **老平台**（充电运营平台）：`C:\dev\Projects\msxia-platfrom20`，用户与站点的唯一来源（SQLServer `sys_user` / `sse_station`）
> - **EMS 后端**：`C:\dev\Projects\openems`，OpenEMS 二开分支，纯数据服务
> - **自研前端**：`C:\dev\Projects\sl-ems-frontend`，**已定：自研 + WebSocket JSON-RPC**，含 edge-console（现场）与 cloud-console（云端）
>
> 配套：[10 · 自研前端与登录授权方案](./10-custom-ui-and-auth.md) 说明设计背景；[11 · 开发计划](./11-development-plan.md) 说明实施排期。字段级对接以本文为准。

---

## 目录

1. [总览](#1-总览)
2. [认证接口](#2-认证接口)
3. [免登跳转](#3-免登跳转)
4. [EMS 后端认证服务](#4-ems-后端认证服务)
5. [用户与站点权限映射](#5-用户与站点权限映射)
6. [前端会话与调用链](#6-前端会话与调用链)
7. [部署、端口与网络边界](#7-部署端口与网络边界)
8. [冻结决策清单](#8-冻结决策清单)
9. [契约变更规则](#9-契约变更规则)
10. [附录：字段对照速查](#10-附录字段对照速查)

---

## 1. 总览

### 1.1 系统边界

```
老平台（用户/站点主数据）
   ├─ 新增 1 个内部接口：POST /ems/auth/verify（token → 身份）
   ├─ 现成复用：POST /sys/login、GET /sys/randomImage/{key}
   └─ 菜单配置 ${token} 免登入口
           ▼
EMS 后端（认证 bundle + Metadata）
   ├─ 调 verify 完成"token → 身份"，不建用户体系、不验签、不存密码
   ├─ 按 edgeIds 过滤站点
   └─ 通过 WebSocket JSON-RPC 对外提供数据
           ▼
自研前端（cloud-console）
   ├─ 菜单免登读 URL token；登录页直调 /sys/login 拿 token
   └─ 通过 WebSocket JSON-RPC 取数
```

### 1.2 契约覆盖的接缝

| 编号 | 接缝 | 谁产出 | 谁消费 |
|-|-|-|-|
| 一 | 认证接口（新增 verify；复用 /sys/login） | 老平台 | 前端 + EMS 后端 |
| 二 | 菜单免登 URL 与 token 注入 | 老平台 | 前端 |
| 三 | `AuthUserPasswordAuthenticationService` 实现（新 bundle `io.openems.backend.authentication.platform20`） | EMS 后端 | EMS 后端内部 + 前端 |
| 四 | 用户 ID / 站点 ID 映射与权限过滤 | 老平台数据 + EMS Metadata | EMS 后端 |
| 五 | 前端会话状态机与 JSON-RPC 调用 | 前端 | EMS 后端 |
| 六 | 端口、反代路径、网络白名单 | 运维 | 全部 |

### 1.3 冻结原则

- **账号唯一来源 = 老平台 SQLServer `sys_user`**。EMS 不建用户、不存密码、不验签、不复制密码算法；所有认证由老平台裁判。
- 账号密码换 token 在**前端**直调 `/sys/login`；EMS 后端只在"token → 身份"调用 verify。
- 老平台后端**新增接口总数 = 1**（verify）。不引入 Keycloak / OAuth，上游 `Authentication.OAuth` 由新 bundle 替代。
- 前端为自研，通过 WebSocket JSON-RPC 调用后端；不复制 `openems/ui/`（AGPL）任何代码。

---

## 2. 认证接口

### 2.1 token 机制

- token 是**标准 JWT**（`Header.Payload.Signature`），HMAC256 密钥为库中密码密文 `sys_user.password`，有效期 = `jeecg.loginExpireTime`（当前 **7 天**），Redis 缓存 14 天。
- 老平台有滑动续期 `jwtTokenRefresh()`：缓存期内有请求则自动续签，用户不掉线。
- **不存在也不需要"永久 token"配置**——设超大有效期等于全局放宽所有用户会话安全。
- token 在 EMS 中**只在登录瞬间用一次**，换成 EMS 会话后即与老平台 token 解耦；老平台 token 过期不影响已登录的 EMS 会话。EMS 会话自身到期则回 EMS 登录页重登（方式②）。

### 2.2 方式②登录：`POST /sys/login`（前端直调）

独立登录页由前端直接调老平台现成的 `/sys/login`，**带验证码**，老平台后端零改动。

**算法**：AES-128-GCM/NoPadding（`AESUtil.java:121`、`aesUtil.js:105`）。`encryptByGCM()` 用 `crypto.randomBytes(12)` 生成随机 IV，输出 `base64(12字节IV ‖ 密文 ‖ 16字节tag)`；后端 `AES/GCM/NoPadding` + `GCMParameterSpec` 解密，前后端一致。key 是 base64 字符串（解码后 16 字节），iv 字段在 GCM 路径下不参与加密，仅用于判断是否开启加密。

| 接口 | 验证码 | 加密/签名 | 状态 |
|-|-|-|-|
| `POST /sys/login` | 需要 | AES-128-GCM 加密 body + `X-Sign` + `X-TIMESTAMP` 头 | ✅ 采用 |
| `POST /sys/mLogin` | 不需要 | 直接 JSON（无 AES/X-Sign） | 不采用，仅极端情况兜底，启用需走 §9 |

**调用契约**：

1. **取验证码**：`GET /sys/randomImage/{checkKey}`，`checkKey` 为前端生成的时间戳字符串；返回 base64 图片；验证码存 Redis 60 秒（`LoginController.java:527-540`）。
2. **提交登录**：`POST /sys/login`，body 为 AES-128-GCM 加密后的 JSON：

   ```json
   { "username": "zhangsan", "password": "明文密码", "captcha": "ab3d", "checkKey": "1712..." }
   ```

   - AES key：从环境变量读生产值（§8 决策 Q12，**不写死源码**）；
   - `X-Sign` = `md5(升序排列的参数JSON + signatureSecret).toUpperCase()`，`signatureSecret` 同样走配置；
   - 头：`content-type: application/json`、`X-Sign`、`X-TIMESTAMP`。
3. **响应**：`result.token`（JWT）、`result.userInfo`（含 `stationIds` 等），解密见 `request.js:212-229`（`decryptByGCM`）。
4. **拿到 token 后**：交前端 `session.loginWithToken(token)` → JSON-RPC `authenticateWithToken` → EMS 后端调 verify（§2.3）。

> 前端适配三件事：图形验证码展示、AES-128-GCM 加解密、`X-Sign` 签名。照搬老平台前端既有算法（`aesUtil.js`、`signMd5Utils.js`，MIT）在 Vue3/TS 下自研实现，不涉及老平台后端改动；严禁复制 `openems/ui/`（AGPL）代码。

### 2.3 校验接口：`POST /ems/auth/verify`（唯一新增接口）

**请求**：

```http
POST /ems/auth/verify
X-Access-Token: eyJhbGciOiJIUzUxMiJ9....
Content-Type: application/json

{}
```

**响应 200（有效）**：

```json
{
  "success": true,
  "code": 0,
  "message": "",
  "result": {
    "userId": "1871234567890123456",
    "username": "zhangsan",
    "realname": "张三",
    "stationIds": ["STA001", "STA002"],
    "edgeIds": ["STA001", "STA002"],
    "valid": true
  }
}
```

**响应（无效/过期）**：

```json
{ "success": false, "code": 401, "message": "token无效或已过期", "result": null }
```

**字段定义**：

| 字段 | 类型 | 必填 | 说明 |
|-|-|-|-|
| `userId` | String | 是 | `sys_user.id`（雪花 ID），**EMS Metadata 的映射键**（§5） |
| `username` | String | 是 | `sys_user.username` |
| `realname` | String | 否 | `sys_user.realname`，前端展示用 |
| `stationIds` | String[] | 是 | 从 `sys_user.stationIds` 逗号拆分；无关联返回 `[]`，不返回 null |
| `edgeIds` | String[] | 是 | 映射后的 OpenEMS 站点 ID，规则见 §5.2（方案 A：`edgeId == stationId`） |
| `valid` | boolean | 是 | `true` 时才有 result；无效走 `success:false` |

**`edgeIds: []` 行为**：**拒绝登录并提示**"该账号未配置可访问的 EMS 站点，请联系管理员"，不返回空站点列表。EMS 后端 `authenticateWithToken` 收到空数组按认证失败处理，前端展示上述提示。此行为在 verify 实现与 bundle 认证逻辑两处一致。

**实现要求（老平台侧）**：

- 直接调用现成的 `TokenUtils.verifyToken(request, sysBaseAPI, redisUtil)`（用例见 `SysAnnouncementController.java:507`），已完成 JWT 验签 + Redis 有效性判断；
- verify 通过 → 从 token 解析 username → 查 `sys_user` → 取 `id/realname/stationIds`；
- `edgeIds` 由 `stationIds` 按 §5.2 规则映射得到；
- 接口走 IP 白名单 + 可选共享密钥（§7.3）。

> 老平台后端总新增量 = 1 个 Controller 方法（约 20 行），复用现有校验能力。

### 2.4 通用约定

| 项 | 值 |
|-|-|
| 老平台 Base URL | `http://<老平台内网地址>:<端口>`（配置项，不写死，§8-Q5） |
| 响应包装 | 老平台 `Result<T>`：`{success, message, code, result}` |
| 登录类接口鉴权 | `/sys/login`、`/sys/randomImage/**` 为 Shiro `anon`（免鉴权），见 `ShiroConfig.java:94-100` |
| verify 接口鉴权 | IP 白名单 + 可选共享密钥（§7.3、§8-Q7） |

### 2.5 两条登录路径

```
方式① 菜单免登：
  老平台菜单 ${token} 注入 URL → EMS 前端读 token
        → authenticateWithToken → EMS 后端调 verify → 身份+站点 → 登录完成

方式② 独立登录页：
  EMS 登录页 →（前端直接）→ 老平台 /sys/login（验证码/加密/签名）→ 拿 token
        → authenticateWithToken → EMS 后端调 verify → 身份+站点 → 登录完成
```

两条路径拿到 token 后完全同构，后端只实现一次 `authenticateWithToken`。

---

## 3. 免登跳转

### 3.1 菜单配置（老平台侧，无需写代码）

| 菜单字段 | 值 |
|-|-|
| 菜单名称 | `EMS 能量管理` |
| 菜单类型 | 一级菜单 / 子菜单，按现有层级 |
| **component** | `layouts/IframePageView`（依据 `UserMenu.vue:258`） |
| **url** | `/ems/?token=${token}`（依据 `IframePageView.vue:48-52`） |
| 权限标识 | 按需，用角色授权控制谁能看到菜单 |

### 3.2 前端免登处理（cloud-console 侧）

1. 应用启动读取 URL query 中的 `token` 参数；
2. 若有 token：`session.connect()` → `session.loginWithToken(token)` → 成功后存 localStorage（key `sl-ems-token`）→ 跳总览页；**立即用 `history.replaceState` 清除地址栏 token**，避免留在历史记录、Referer、截图中；
3. 若无 URL token：读 localStorage 的 token 尝试恢复，失败则显示登录页。

**安全约束**：

| 项 | 要求 |
|-|-|
| token 落 URL | 仅作一次性传递，落地即清；禁止把带 token 的 URL 写入任何日志/埋点 |
| 存储 | localStorage key `sl-ems-token`，退出登录时清除 |
| 失效处理 | 校验失败 → 清 localStorage → 跳登录页，不无限重试 |
| 嵌入方式 | iframe 同源（§7.1），无需 CORS |

### 3.3 iframe 内体验

- EMS 页面在 iframe 内全高显示，免登已认证时不显示自己的登录页；
- EMS 会话过期则在 iframe 内跳 EMS 登录页，用户重新输入（方式②），不要求回老平台重新登录。

---

## 4. EMS 后端认证服务

### 4.1 bundle 清单

| 项 | 值 |
|-|-|
| Bundle 名 | `io.openems.backend.authentication.platform20`（§8-Q4） |
| 参考模板 | `io.openems.backend.authentication.oauth2`（照结构建，不复制其 Keycloak 逻辑） |
| 协议归属 | 自有协议可闭源（新建文件，不修改上游文件） |
| 装配方式 | 自建 application 模块 + `cnf/<vendor>.bnd`，不改 `BackendApp.bndrun` |
| 配置 PID | `Authentication.Platform20` |
| 配置项 | 老平台 Base URL + 端口（Q5）、verify 共享密钥（Q7，可选）、接口超时 |

### 4.2 三个方法的实现契约

| 方法 | 调用链路 | 返回 |
|-|-|-|
| `authenticateWithToken(token)` | **唯一主路径**：调 `POST /ems/auth/verify` → 得 userId/edgeIds → `Metadata.getUserByExternalId(userId)` → `user.withToken(token)` | `CompletableFuture<PasswordAuthenticationResult>` |
| `authenticateWithPassword(u, p)` | **不启用**（前端直调 `/sys/login`，§8-Q11）；空实现 | 同上 |
| `logout(token)` | **no-op**（EMS 不是会话所有者，不主动让老平台 token 失效），仅清 EMS 侧本地会话 | `CompletableFuture<Void>` |

**关键约定**：

1. `PasswordAuthenticationResult` 的 `userId` 必须是 `sys_user.id`（String 雪花 ID），与 Metadata 映射键一致；
2. `login` 字段填 `username`；
3. `token` 字段返回老平台签发的原始 token；
4. `Metadata.getUserByExternalId(userId)` 找不到用户时：阶段一用 `Metadata.Dummy` 自动建 ADMIN 用户；阶段二用自研 SQLServer Metadata 按 `edgeIds` 过滤（§5）；
5. 认证失败（verify 返回 `success:false`，含 `edgeIds: []`）→ 返回失败的 `CompletableFuture`，不抛裸异常给前端。

### 4.3 与上游 OAuth 的关系

- 不配置 `Authentication.OAuth`（Keycloak），确保新 bundle 是 `AuthUserPasswordAuthenticationService` 的唯一提供者；
- 前端 JSON-RPC 方法名不变（`authenticateWithPassword` / `authenticateWithToken` / `logout`），协议层零改动。

---

## 5. 用户与站点权限映射

### 5.1 关联字段

老平台 `sys_user.stationIds` 已是逗号分隔的站点 ID 列表且已写进 JWT。**不新建用户-站点关联表**，阶段二直接读该字段做权限过滤。

### 5.2 `stationId → edgeId` 映射（方案 A）

当前场站数量少，采用**方案 A：约定相等**——`edgeId == stationId`，Edge 部署时直接以老平台 `stationId` 作为 edgeId 注册，零映射表、零转换。

- `verify` 响应中 `edgeIds` 始终返回 OpenEMS edgeId（方案 A 下与 `stationIds` 数值相同）；前端与 EMS 后端只认 `edgeIds`。`stationIds` 保留仅作审计/reference。
- **Edge 部署 SOP**：现场 Edge 的 `edgeId` 必须配置为老平台 `sse_station.stationId` 的原值（雪花 ID 字符串），大小写与字符完全一致，否则用户看不到自己的站点。
- **切换到方案 B（映射表）的触发条件**：场站数超过约 50、出现一站多 Edge / 多站一 Edge、或 stationId 需要重编号。届时老平台加 `ems_edge_id` 字段并改 verify 映射逻辑，EMS 后端与前端无需改动（仍只认 `edgeIds`）。

### 5.3 权限过滤落点（必须服务端执行）

```
用户 token ──verify──> edgeIds=[STA001, STA002]
                          │
                          ▼
EMS Metadata.getEdges(user)  只返回 edgeId ∈ edgeIds 的站点
                          │
                          ▼
getEdges JSON-RPC 响应      前端只看到授权站点
```

- 过滤**必须在 EMS 后端**（`Metadata`/`getEdges` 层）执行，不能只靠前端隐藏；
- 阶段一（快速联调）：`Metadata.Dummy` 返回全部站点，ALL ADMIN，不过滤（§8-Q10）；
- 阶段二（生产）：自研 SQLServer Metadata 按 `edgeIds` 过滤；
- 阶段一的 ALL ADMIN 与"`edgeIds: []` 拒绝登录"并存：前者是 Metadata 层临时放行，后者是认证层显式校验，`edgeIds: []` 时即使 Dummy 也拒绝。

### 5.4 "已配置关联"的双层含义

| 层 | 决定什么 | 在哪配 |
|-|-|-|
| 菜单权限 | 用户能否看到 EMS 入口 | 老平台菜单角色授权（§3.1） |
| 站点权限 | 用户能看到哪些 EMS 站点 | `sys_user.stationIds` → `edgeIds`（§5.2/5.3） |

两者独立：能看到菜单但无站点关联 → 站点列表为空；无菜单则进不来。

---

## 6. 前端会话与调用链

### 6.1 会话状态机

```
未连接 → 连接中 → 已连接 → 已认证 → 已选站 → 已订阅
             ↑ 断线 1s 重连，重连后自动补认证/选站/订阅
```

前端 `RpcClient` 已实现，本契约不改，只约定触发方式。

### 6.2 前端调用映射表

| 用户动作 | 前端调用 | 对外 HTTP | 对外 JSON-RPC | 后端动作 |
|-|-|-|-|-|
| 菜单免登进入 | `connect()` → `loginWithToken(urlToken)` | — | `authenticateWithToken` | bundle 调 verify |
| 登录页提交（方式②） | `loginApi(username,pwd,captcha,key)` → 拿 token → `loginWithToken(token)` | `POST /sys/login`（前端直调老平台） | `authenticateWithToken` | bundle 调 verify |
| 取验证码 | `getCaptcha(checkKey)` | `GET /sys/randomImage/{key}` | — | 老平台出图 |
| 打开站点总览 | `loadEdges()` | — | `getEdges` | Metadata 按 edgeIds 过滤 |
| 进入站点实时 | `selectEdge(id)` + `subscribeChannels` | — | `edgeRpc` 包裹 | 转发到 Edge 8085 |
| 退出 | `logout()` | — | `logout` | bundle no-op + 清本地 |

JSON-RPC 层只有 token 一条认证路径（前端拿 token 后统一走 `authenticateWithToken`）。

### 6.3 前端需改的代码

| 文件 | 改动 | 依赖 |
|-|-|-|
| `apps/cloud-console/src/views/LoginView.vue` | 增加 URL `token` 读取 + `replaceState` 清除；有 token 时直达总览 | 无，可先用 mock 验证 |
| `apps/cloud-console/src/api/login.ts`（新增） | 自研实现 AES-128-GCM 加密、X-Sign 签名、验证码获取（算法参考 MIT 的老平台前端，**严禁**抄 `openems/ui/`） | 从环境变量读 key/signatureSecret（Q12） |
| `apps/cloud-console/src/stores/session.ts` | `login(u,p)` 改为"先调 loginApi 拿 token，再 loginWithToken"；保留 `loginWithToken` 供免登用 | 上面的 login.ts |
| 环境变量 `.env.local` | 生产去掉 `VITE_USE_MOCK`，配 `VITE_WS_ENDPOINT`（同源时留空走反代）；新增老平台 Base URL、AES key / signatureSecret（生产发布替换） | 后端就绪、网络通 |

除上述外，页面视图组件（OverviewView / SiteView 等）零改动。

---

## 7. 部署、端口与网络边界

### 7.1 端口与路径总表

| 服务 | 端口 | 路径 | 谁连 | 备注 |
|-|-|-|-|-|
| 老平台 Web | 现有（同源，运维配置具体端口） | `/` | 用户浏览器 | 用户从这里点菜单 |
| **cloud-console 静态页** | 80/443 | **`/ems/`** | 用户浏览器（iframe） | 与老平台同源 |
| EMS 后端 WebSocket | **8082** | `/ems/ws`（反代后） | cloud-console | `Ui.Websocket` |
| EMS 后端 REST | 8084 / b2brest 8075 | — | 备用 | 非前端主链路 |
| EMS 后端 Webconsole | 8079 | `/system/console` | 运维 | 默认 admin/admin，勿暴露公网 |
| Edge WebSocket | 8085 | `/websocket` | edge-console | 读操作无鉴权，勿暴露公网 |

**同源反代（Q8）**：具体端口与 `/ems/` 反代由运维配置。nginx 把 `/ems/` 反代到 cloud-console 静态目录，`/ems/ws` 反代到 `127.0.0.1:8082`。iframe 内 WebSocket 走相对路径，无跨域；前端调 `/sys/login` 无需 CORS。

### 7.2 8082 启动前置条件

`UiWebsocketImpl` 是 `ConfigurationPolicy.REQUIRE`，必须有配置才激活。至少补：

| 配置文件 | 作用 |
|-|-|
| `Ui/Websocket.config` | 端口 8082 |
| `Metadata/Dummy.config` 或自研 Metadata | 用户来源 |
| `Timedata/Dummy.config` | 时序数据（无 InfluxDB 时用 Dummy） |
| `Edge/Manager.config` | Edge 管理 |
| `JsonRpcRequestHandler` | 通常由 Core 自动提供，确认激活 |

> cloud-console 必须连 `openems-backend.jar`（BackendApp）；`openems-backend-edge.jar`（BackendEdgeApp）把 uiwebsocket 拉黑，永远等不到 8082。

### 7.3 网络边界

```
公网/办公网
   │ ① 用户浏览器 → 老平台 / EMS 前端（同源）
   ▼
DMZ / 应用区
   │ ② EMS 后端 8082 ← 前端 WebSocket（反代）
   │ ③ EMS 后端 ──内网+白名单──> 老平台 /ems/auth/*
   ▼
内网数据区
      老平台 SQLServer(sys_user/sse_station) + Redis(token)
```

- `/sys/login`（前端调）与 `/ems/auth/verify`（后端调）均走内网/HTTPS；verify 额外加 **EMS 后端 IP 白名单 + 可选共享密钥**（服务器为同一内网 IP，不上 HMAC 签名）。
- 8082/8085 不直接暴露公网，必须经 nginx。
- `/sys/login` 承载明文密码（加密前），**生产必须 HTTPS**，禁止公网明文。
- 同源部署下前端调 `/sys/login` 无跨域，不需要 CORS 配置。

---

## 8. 冻结决策清单

以下 12 项为 2026-12-07 三方确认的最终结论，是本文的冻结基线。

| 编号 | 决策项 | 最终结论 | 落地位置 |
|-|-|-|-|
| Q1 | `stationId → edgeId` 映射 | **方案 A：约定相等**（`edgeId == stationId`）；场站增多或出现一站多 Edge 时按 §5.2 触发条件切方案 B | §5.2 |
| Q2 | `userId` 映射键 | **`sys_user.id`**（String 雪花 ID），不用 `username` | §2.3、§4.2、§10.1 |
| Q3 | `edgeIds` 为空数组 | **拒绝登录并提示**"该账号未配置可访问的 EMS 站点，请联系管理员" | §2.3、§5.3 |
| Q4 | 新 bundle 名称 | `io.openems.backend.authentication.platform20` | §4.1 |
| Q5 | 老平台 Base URL 与端口 | **配置项，不写死**（前端调 `/sys/login`、后端调 verify 都从配置读） | §2.4、§4.1 |
| Q6 | 独立登录页是否保留验证码 | **保留**，复用 `/sys/login` | §2.2 |
| Q7 | verify 接口额外鉴权 | **IP 白名单 + 可选共享密钥**（同一内网 IP，不上 HMAC 签名） | §2.4、§7.3 |
| Q8 | 老平台 Web 端口 & `/ems/` 反代 | **同源，运维配置**具体端口；无跨域，不需 CORS | §7.1、§7.3 |
| Q9 | EMS 会话过期策略 | EMS 会话到期 → 跳 EMS 登录页重登；老平台 token 过期不影响已登录会话 | §2.1、§3.3 |
| Q10 | 阶段一 ALL ADMIN | **允许**（Dummy Metadata 返回全部站点），与 Q3 空列表拒绝并存 | §5.3 |
| Q11 | 方式②登录接口 | **`/sys/login`**（带验证码），前端适配 AES-128-GCM + X-Sign；`/sys/mLogin` 不采用，仅兜底备用 | §2.2、§4.2、§6.2 |
| Q12 | 生产 AES key / signatureSecret | **配置项，不写死**，生产发布时替换；源码默认值不得用于生产 | §2.2、§6.3 |

---

## 9. 契约变更规则

### 9.1 冻结含义

本文标注"已冻结"即成为基线。**冻结 = 任何一方不得单方面改动接口形状**。

### 9.2 变更流程

1. 提出方在本文提 Issue / 评论，说明改哪个字段、为什么；
2. 三方负责人（老平台 / EMS 后端 / 前端）各自确认影响；
3. 本文版本号 +0.1，更新字段表与示例，重新标注冻结日期；
4. 三方同步改代码 → 联调验证 → 关闭 Issue；
5. **禁止**先改代码后补文档。

### 9.3 版本

| 版本 | 日期 | 状态 |
|-|-|-|
| **v1.0** | **2026-12-07** | ✅ 已冻结（12 项决策全部确认） |

---

## 10. 附录：字段对照速查

### 10.1 用户字段三方对照

| 含义 | 老平台 `sys_user` | verify 响应 / `/sys/login` 返回 | EMS `PasswordAuthenticationResult` | EMS `User` | 前端 |
|-|-|-|-|-|-|
| 用户唯一标识 | `id` (String 雪花) | `userId` | `userId` | `id` / externalId | `session.user` |
| 登录名 | `username` | `username` | `login` | `name` | 展示用 |
| 姓名 | `realname` | `realname` | — | — | 展示用 |
| 会话令牌 | JWT (HMAC256 密钥=密码密文, 7天+滑动续期) | `token` | `token` | `token`/`withToken()` | `sl-ems-token` |
| 站点关联 | `stationIds` (逗号串) | `stationIds` + `edgeIds` | — | 权限过滤依据 | 站点列表 |

### 10.2 站点字段对照

| 含义 | 老平台 `sse_station` | verify 响应 | OpenEMS `EdgeMetadata` |
|-|-|-|-|
| 站点标识 | `stationId` (String 雪花) | `stationIds[]` | `id`（=edgeId） |
| EMS 站点标识 | 映射得到（§5.2） | `edgeIds[]` | `id` |
| 名称 | `stationName` | — | `comment` |
| 在线状态 | `stationStat` | — | `isOnline` |

### 10.3 认证方法名对照

| 场景 | 前端/JSON-RPC | EMS bundle | 老平台 HTTP |
|-|-|-|-|
| 密码登录（方式②） | 前端调 `/sys/login` 拿 token → `authenticateWithToken` | `authenticateWithToken(token)` | `POST /sys/login` + `POST /ems/auth/verify` |
| token 登录（方式①） | `authenticateWithToken` | `authenticateWithToken(token)` | `POST /ems/auth/verify` |
| 退出 | `logout` | `logout(token)` (no-op) | — |

> 老平台后端新增接口总数 = 1（`/ems/auth/verify`）；`/sys/login`、`/sys/randomImage` 现成复用。
