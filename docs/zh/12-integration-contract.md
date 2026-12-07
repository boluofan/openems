# 12 · 三方系统初版对接契约（v1.0 已确认）

> **文档状态：v1.0，2026-12-07 项目负责人已确认全部待定点，契约冻结。**（v0.2 → v1.0 的 10 项决策见 §10）
> 本文把三个独立系统之间的"接缝"逐字段写死，作为 [11 · 开发计划](./11-development-plan.md) 中 **S0 冻结契约**的产出物。
> 本文即三方共同遵守的**基线契约**：任何一方要改字段，必须走文末 §9 的变更流程。
>
> 三方系统：
> - **老平台**（充电运营平台）：`C:\dev\Projects\msxia-platfrom20`，用户与权限的唯一来源（SQLServer）
> - **EMS 后端**：`C:\dev\Projects\openems`，OpenEMS 二开分支，纯数据服务
> - **自研前端**：`C:\dev\Projects\sl-ems-frontend`，edge-console（现场）+ cloud-console（云端）
>
> 配套文档：[10 · 自研前端与登录授权方案](./10-custom-ui-and-auth.md) 讲"为什么这么设计"，本篇讲"具体怎么对接、字段长什么样"。

---

## 目录

1. [契约总览与范围](#1-契约总览与范围)
2. [已核实的关键事实（本章为调研结论，非决策）](#2-已核实的关键事实)
3. [契约一：老平台 → EMS 的认证接口](#3-契约一老平台--ems-的认证接口)
4. [契约二：token 注入与免登跳转](#4-契约二token-注入与免登跳转)
5. [契约三：EMS 后端认证服务实现](#5-契约三ems-后端认证服务实现)
6. [契约四：用户与站点权限映射](#6-契约四用户与站点权限映射)
7. [契约五：前端会话与调用链](#7-契约五前端会话与调用链)
8. [契约六：部署、端口与网络边界](#8-契约六部署端口与网络边界)
9. [契约变更规则](#9-契约变更规则)
10. [已确认决策清单（2026-12-07 项目负责人拍板）](#10-已确认决策清单2026-12-07-项目负责人拍板)
11. [附录：字段对照速查表](#11-附录字段对照速查表)

---

## 1. 契约总览与范围

### 1.1 本契约管什么

```
老平台 (用户/站点主数据)
   │  ① 提供两个内部 HTTP 接口（verify / login）
   │  ② 菜单配置 ${token} 免登入口
   ▼
EMS 后端 (认证 bundle + Metadata)
   │  ③ 调老平台接口完成认证，不自建用户体系
   │  ④ 按 edgeIds 过滤站点，提供 JSON-RPC 数据
   ▼
自研前端 (cloud-console)
      ⑤ 读 URL token 免登 / 登录页输账号密码
      ⑥ 通过 WebSocket JSON-RPC 取数
```

**本契约覆盖 6 条接缝**（对应后文 6 个契约）：

| 编号 | 接缝 | 谁产出 | 谁消费 |
|-|-|-|-|
| 契约一 | token 机制 + 认证接口（新增 `/ems/auth/verify`；登录复用现成 `/sys/login`） | 老平台 | 前端 + EMS 后端 |
| 契约二 | 菜单免登 URL 与 token 注入 | 老平台 | 前端 |
| 契约三 | `AuthUserPasswordAuthenticationService` 实现（新 bundle `io.openems.backend.authentication.platform20`） | EMS 后端 | EMS 后端内部 + 前端 |
| 契约四 | 用户 ID / 站点 ID 映射与权限过滤 | 老平台数据 + EMS Metadata | EMS 后端 |
| 契约五 | 前端会话状态机与 JSON-RPC 调用 | 前端 | EMS 后端 |
| 契约六 | 端口、反代路径、网络白名单 | 运维 | 全部 |

### 1.2 本契约不管什么

- 不管老平台自身的登录改造（它保持现状即可）
- 不管 Keycloak / OAuth —— **本项目不引入外部 IdP**，上游 `Authentication.OAuth` 由新 bundle 替代
- 不管 Edge 现场端的鉴权（edge-console 走 8085，读操作无鉴权，见 §8）
- 不管具体业务页面长什么样（那是前端视图层）

### 1.3 核心原则（贯穿全文）

> **账号唯一来源 = 老平台 SQLServer `sys_user`。EMS 不建用户、不存密码、不验签、不复制密码算法。**
> 所有认证动作最终都由老平台裁判。
>
> **v0.2 补充**：账号密码换 token 这一步**在前端直接调老平台现成的 `/sys/login`**（不新增接口、不经过 EMS 后端）；
> EMS 后端只在"token → 身份"这一步调老平台的 verify。老平台后端**新增接口总数 = 1**。

---

## 2. 已核实的关键事实（本章为调研结论，非决策）

以下均为 2026-12-04 逐文件核对源码得出的**事实**，是后续契约设计的依据。标注了出处，审核时可复核。

### 2.1 老平台侧（`msxia-platfrom20`）

| 事实 | 出处（相对老平台仓库） | 对契约的影响 |
|-|-|-|
| 认证框架是 **Apache Shiro + JWT**（jeecg-boot 体系），**不是 Keycloak** | `02_backend/.../shiro/filters/JwtFilter.java` | 认证必须对接老平台，不能配 Keycloak |
| 用户表 `sys_user`，主键 `id` 是 **String 雪花 ID**（`IdType.ASSIGN_ID`） | `02_backend/.../common/entity/SysUser.java:38-39` | `userId` 用 String，不用 Integer |
| `sys_user` 有 `username`、`password`、`salt`、`stationIds` 字段 | 同上 `:50-68,192` | `stationIds` 就是现成的用户-站点关联 |
| **`stationIds` 是逗号分隔字符串，且已写进 JWT** | `.../util/JwtUtil.java:287-292`（`STATION_ID` 分支返回 `getStationIds()`） | 用户-站点关联**不需新建表**，直接读字段即可 |
| 站点表 `sse_station`，主键 `stationId` 是 **String 雪花 ID** | `02_backend/.../device/station/entity/SseStation.java:52-53` | 站点 ID 也是 String 雪花 |
| 密码校验 = `PasswordUtil.encrypt(username, password, salt)`，PBE 加盐加密（**不是 BCrypt**），salt 在库里 | `.../system/controller/LoginController.java:146` | EMS **绝不能**自己读库比密码 |
| token 是**标准 JWT**（三段式，含 username + exp），HMAC256 密钥 = **库里的密码密文** `sys_user.password` | `JwtUtil.java:130-135`；`LoginController.java:483` | 外观随机但非纯随机串；EMS 拿不到密钥，不可能自己验签 |
| JWT 有效期 = `jeecg.loginExpireTime`，配置为 **604800000 ms（7 天）**；Redis token 缓存 = 14 天（2 倍） | `application.yml:55`；`LoginController.java:485-486` | **没有"永久 token"配置**，也不需要（§3.0） |
| 有**滑动续期** `jwtTokenRefresh()`：14 天内有请求则 JWT 过期自动续签，用户不掉线 | `ShiroRealm.java:179-193` | token 过期不影响在线用户，EMS 一次性使用更无碍 |
| token 从 `X-Access-Token` 头取，也接受 `token` URL 参数、`Authorization` 头 | `JwtFilter.java:87-96`；`CommonConstant.java:321-326` | verify 接口用 `X-Access-Token` 头传 token |
| 已有 `TokenUtils.verifyToken(request, sysBaseAPI, redisUtil)` 现成校验工具 | `TokenUtils.java`；用例 `SysAnnouncementController.java:507` | verify 接口只需一行调用，新增量极小 |
| **已有登录接口可直接用**：`POST /sys/login`（带验证码 + AES-GCM + X-Sign）、`POST /sys/mLogin`（免验证码，明文 JSON），均为 `anon` | `LoginController.java:86,553`；`ShiroConfig.java:99-100`；`login.js:22-38` | **无需新增登录接口**，前端照搬加密/签名即可（§3.2） |
| 验证码 `GET /sys/randomImage/{key}`，存 Redis 60 秒，`anon` | `LoginController.java:527-540`；`ShiroConfig.java:94` | 独立登录页保留验证码，前端调此接口取图 |
| 菜单 URL 支持 `${token}` 占位符自动替换：菜单 url 里写 `${token}`，`IframePageView` 会替换成当前登录 token | `msxia-platfrom20-frontend/src/components/layouts/IframePageView.vue:48-52` | 免登跳转**零改造老平台**，只配菜单 |
| 菜单路由在 component 含 `layouts/IframePageView` 时按 iframe 渲染 | `msxia-platfrom20-frontend/src/components/tools/UserMenu.vue:258` | 菜单项 component 填 `layouts/IframePageView` |

### 2.2 EMS 后端侧（`openems`）

| 事实 | 出处 | 对契约的影响 |
|-|-|-|
| 认证服务接口 `AuthUserPasswordAuthenticationService` 有 3 个方法：`authenticateWithPassword(u,p)`、`authenticateWithToken(token)`、`logout(token)` | `io.openems.backend.authentication.api/.../AuthUserPasswordAuthenticationService.java` | 新 bundle 实现这 3 个方法 |
| 认证结果 `PasswordAuthenticationResult(String userId, String login, String token)` 是 record | `io.openems.backend.authentication.api/.../model/PasswordAuthenticationResult.java:3` | 返回字段就这 3 个，不能加 |
| 用户查询接口 `Metadata.getUserByExternalId(String userId)` 返回 `CompletableFuture<User>` | `io.openems.backend.common/.../metadata/Metadata.java:66` | `userId` 用它当外部映射键 |
| `User` 构造含 `id/name/token/language/globalRole/hasMultipleEdges/settings`，有 `withToken()` 方法 | `io.openems.backend.common/.../metadata/User.java:17-59` | 认证成功后 `user.withToken(token)` 注入会话 token |
| `UiWebsocketImpl` 是 `ConfigurationPolicy.REQUIRE`，依赖 4 个组件：`JsonRpcRequestHandler`、`Metadata`、`Edge.Manager`、`Timedata.Dummy` | `io.openems.backend.uiwebsocket/.../UiWebsocketImpl.java` | 8082 起不来就是这几个没配（§8.2） |
| 上游默认密码认证由 `Authentication.OAuth` 提供，走 Keycloak | `io.openems.backend.authentication.oauth2/...` | 本项目**替换**它，不配 Keycloak |

### 2.3 自研前端侧（`sl-ems-frontend`）

| 事实 | 出处 | 对契约的影响 |
|-|-|-|
| 双 app：cloud-console（backend 模式，8082）+ edge-console（edge 模式，8085） | `apps/*/src/stores/session.ts` | 本契约主要管 cloud-console |
| 会话 store 已有 `connect()/login(u,p)/loginWithToken(token)/loadEdges()/selectEdge()/logout()` | `packages/shared/src/stores/session.ts` | 前端改造只需补 URL token 读取，无需重写 |
| token 存 localStorage，key = `sl-ems-token` | `apps/cloud-console/src/views/LoginView.vue:55-66` | 免登方向 session 灌 token 即可复用 |
| 登录页挂载时先 `connect()`，再尝试用本地 token 恢复会话 | `LoginView.vue:52-58` | 免登要做成"有 URL token 时跳过登录页直跳总览" |
| JSON-RPC 方法名：`authenticateWithPassword` / `authenticateWithToken` / `logout` / `getEdges` / `subscribeEdges` / `edgeRpc` / `currentData` | `packages/shared/src/protocol/methods.ts` | 与后端方法名一一对应 |
| `getEdges` 请求参数是 `{pagination:{page,limit,query}}` | `packages/shared/src/protocol/api.ts:57-62` | 站点列表按此结构解析 |
| `EdgeMetadata` 字段：`id/comment/producttype/version/role/isOnline/lastmessage/sumState/settings` | `packages/shared/src/protocol/types.ts:104-115` | 前端用 `id` 当 edgeId |

---

## 3. 契约一：认证接口与 token 机制（已按审核意见修正）

> **本节 v0.2 修正说明**：初版曾建议老平台新增 `/ems/auth/verify` + `/ems/auth/login` 两个接口。经审核意见指正并复核源码后：
> - ❌ **废弃** `/ems/auth/login` —— 老平台**已有** `/sys/login`（带验证码）和 `/sys/mLogin`（免验证码）可直接账号密码换 token，无需新增；
> - ✅ **保留但简化** `/ems/auth/verify` —— 仅用于方式①免登场景的"token → 身份"解析；老平台有现成的 `TokenUtils.verifyToken()`，新增量极小；
> - ✅ 关于 token 过期：**不存在也不需要"永久 token"**，见 §3.5 专题说明。

### 3.0 先讲清楚：老平台的 token 到底是什么（回应审核意见 1）

审核意见问"X-Access-Token 是动态随机字符串且会自动过期，怎么配置？支持永久吗？"。逐行核实 `JwtUtil.java` 后的准确答案：

| 疑问 | 事实 | 出处 |
|-|-|-|
| 是随机字符串吗？ | **不是纯随机串，是标准 JWT**（`Header.Payload.Signature` 三段式），只是外观像乱码。`Payload` 里有 `username` 和 `exp` | `JwtUtil.sign():130-135` |
| 密钥是什么？ | HMAC256 密钥 = **数据库里存的密码密文** `sys_user.password`（不是明文密码） | `LoginController.java:483` → `sign(username, syspassword)` |
| 会过期吗？ | 会。JWT `exp` = `jeecg.loginExpireTime`，当前配置 **604800000 ms = 7 天**；Redis token 缓存 = **14 天**（2 倍） | `application.yml:55`、`LoginController.java:485-486` |
| 支持"永久 token"吗？ | **没有永久 token 这个配置**，也不该有——把 `loginExpireTime` 设超大等于全局放宽所有老平台用户的会话安全，不可接受 | 设计判断 |
| 那用户操作时会掉线吗？ | 不会。老平台有**滑动续期** `jwtTokenRefresh()`：只要 14 天缓存期内有请求，JWT 过期后自动续签新 token | `ShiroRealm.java:179-193` |

**对 EMS 的结论**：EMS **完全不需要关心 token 会不会过期、也不能配置永久 token**。token 在 EMS 里只有"登录瞬间用一次"的职责：

```
老平台 token ──(一次)──verify/或直接携带──> EMS 后端认证 ──> 换成 EMS 自己的会话 token
                                              │
                                              └─ 之后 EMS 会话与老平台 token 解耦，
                                                 老平台 token 过期不影响已登录的 EMS 会话
```

- 方式①（菜单免登）：token 由老平台刚签发（新鲜），注入即用于一次性认证，不存在过期问题；
- 方式②（独立登录页）：token 由 `/sys/login` 现签，同上；
- 若 EMS 会话自身过期需要重登 → 用户回登录页重新走方式②，重新拿新 token。

> ✅ **所以审核意见 1 的担忧不成立**：不需要给老平台配永久 token，EMS 也不会因老平台 token 过期而掉线。这一条建议维持"token 一次性使用"的设计。

### 3.1 通用约定

| 项 | 值 |
|-|-|
| 老平台 Base URL | `http://<老平台内网地址>:<端口>`（由运维在 EMS 后端配置，不写死） |
| 响应包装 | 沿用老平台 `Result<T>` 结构：`{success, message, code, result}` |
| 登录类接口鉴权 | `/sys/login`、`/sys/mLogin`、`/sys/randomImage/**` 均为 Shiro `anon`（免鉴权），见 `ShiroConfig.java:94-100` |
| verify 接口鉴权 | **IP 白名单**（只允许 EMS 后端主机）+ 可选共享密钥（见 §10-Q7） |

### 3.2 方式②登录接口：复用老平台现成的 `/sys/login`（✅ Q11 已定）

**结论（Q11 确认）**：独立登录页由 **EMS 前端直接调老平台 `/sys/login`（带验证码）**，前端适配 **AES-GCM 加密 + X-Sign 签名**；`/sys/mLogin`（免验证码）**不采用**。老平台后端零改动。

> 2026-12-07 核实源码，加密细节与文档初稿有出入，以本节为准：
> - 实际算法是 **AES-128-GCM/NoPadding**（不是 CBC；"AES-EWU" 是 GCM 的中文音译误写）。前端 `aesUtil.js:105` 的 `encryptByGCM()` 用 `crypto.randomBytes(12)` 生成随机 IV，输出格式为 `base64(12字节IV ‖ 密文 ‖ 16字节tag)`；后端 `AESUtil.java:121` 以 `AES/GCM/NoPadding` + `GCMParameterSpec` 解密，前后端**天然一致**。
> - key 是 **base64 字符串**（`login.js:8` 的 `CkpVHdQaHk4O1xYyvbwDJg==`，解码后 16 字节），iv 字段（`abcdef1234567890`）在 GCM 路径下**不参与加密**，仅 `findAesKeyAndIv()` 用来判断是否开启加密。
> - `X-Sign` = `md5(升序排列的参数JSON + signatureSecret).toUpperCase()`，`signatureSecret` 见 `signMd5Utils.js:5`。

**为什么可以直接复用**（回应审核意见 2）：审核意见完全正确——既然 token 来自账号密码，且这是"EMS 界面登录"，保留验证码天经地义，**不需要我初版设想的"免验证码服务端专用接口"**。前端照搬老平台登录逻辑即可，代价只在前端。

**接口对照**：

| 接口 | 验证码 | 加密/签名 | 本契约 |
|-|-|-|-|
| **`POST /sys/login`** | 需要 | AES-128-GCM 加密 body + `X-Sign` + `X-TIMESTAMP` 头 | ✅ **采用**——独立登录页，与老平台登录体验一致 | 
| `POST /sys/mLogin` | 不需要 | 直接 JSON（无 AES/X-Sign） | ❌ 不采用——安全级别低一档，仅作后端兜底备用（§5.2） |

**`/sys/login` 调用契约**：

1. **取验证码**：`GET /sys/randomImage/{checkKey}`，`checkKey` 是前端生成的时间戳字符串；返回 base64 图片；验证码存 Redis 60 秒（`LoginController.java:527-540`）；
2. **提交登录**：`POST /sys/login`，body 是 AES-128-GCM 加密后的 JSON：

   加密前明文：
   ```json
   { "username": "zhangsan", "password": "明文密码", "captcha": "ab3d", "checkKey": "1712..." }
   ```
   - AES key：`login.js:8` 的 `loginAes.key`（生产值见 §10-Q12，**不写死在源码**）；
   - `X-Sign` = `md5(升序排列的参数JSON + signatureSecret).toUpperCase()`，`signatureSecret` 见 `signMd5Utils.js:5`（生产值见 Q12）；
   - 头：`content-type: application/json`、`X-Sign`、`X-TIMESTAMP`；
3. **响应**：`result.token`（JWT）、`result.userInfo`（含 `stationIds` 等），解密方式见 `request.js:212-229`（`decryptByGCM`）；
4. **拿到 token 后**：交给 EMS 前端的 `session.loginWithToken(token)` → JSON-RPC `authenticateWithToken` → EMS 后端 verify（§3.3）。

> ⚠️ **前端适配工作量**集中在这三点：图形验证码展示、AES-128-GCM 加解密、`X-Sign` 签名。三项都是照搬老平台前端的既有算法（`aesUtil.js`、`signMd5Utils.js`）在 Vue3/TS 下自研实现，不涉及老平台后端改动。**生产环境的 key / signatureSecret 走配置项，不从源码默认值读取**（Q12）。

### 3.3 verify 接口：`POST /ems/auth/verify`（唯一需要新增的老平台接口）

**用途**：仅方式①（菜单免登）路径需要——老平台把 token 注入 URL，EMS 前端拿到后要请老平台"验一下这个 token 是谁、有哪些站点"。方式②因为前端直接调 `/sys/login`，理论上也能复用本接口，但它不是必须。

**为什么 verify 无法完全省掉**：token 的验签密钥是数据库里的密码密文，且有效性依赖 Redis 缓存；EMS 若自己验，就得读老平台的 `sys_user.password` 并复制 JWT 校验逻辑——这正是"EMS 不碰密码"的红线。所以"token → 身份"这一步**必须由老平台回答**，新增一个极简转发接口是最小代价。

**请求**：

```http
POST /ems/auth/verify
X-Access-Token: eyJhbGciOiJIUzUxMiJ9....   ← token 放请求头（复用老平台既有约定）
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
    "edgeIds": ["edge-a001", "edge-a002"],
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
| `userId` | String | 是 | `sys_user.id`（雪花 ID）。**这是 EMS Metadata 的映射键**，见 §6 |
| `username` | String | 是 | `sys_user.username` |
| `realname` | String | 否 | `sys_user.realname`，用于前端展示 |
| `stationIds` | String[] | 是 | 从 `sys_user.stationIds` 逗号拆分。无关联返回 `[]`，**不返回 null** |
| `edgeIds` | String[] | 是 | 映射后的 OpenEMS 站点 ID，规则见 §6.2（Q1 已定：方案 A，`edgeId == stationId`） |
| `valid` | boolean | 是 | `true` 时才有 result；无效走 `success:false` |

**`edgeIds` 为空数组时（Q3 已定）**：**拒绝登录并明确提示**，不返回空站点列表。EMS 后端 `authenticateWithToken` 收到 `edgeIds: []` 时按认证失败处理，前端展示"该账号未配置可访问的 EMS 站点，请联系管理员"。

> 理由：阶段一 ALL ADMIN 模式下空列表意味着账号权限配置遗漏，静默进入空站点页会让用户困惑；显式报错便于运维定位。此行为需在 verify 实现与 bundle 认证逻辑两处一致。

**实现要求（老平台侧，极小）**：
- **直接调用现成的 `TokenUtils.verifyToken(request, sysBaseAPI, redisUtil)`**（`SysAnnouncementController.java:507` 有实际用例），它已完成 JWT 验签 + Redis 有效性判断；
- verify 通过 → 从 token 解析 username → 查 `sys_user` → 取 `id/realname/stationIds`；
- `edgeIds` 由 `stationIds` 按 §6.2 规则映射得到；
- 接口本身走 IP 白名单。

> 老平台后端**总新增量 = 1 个 Controller 方法**（约 20 行），复用全部现有校验能力，不复制任何密码/验签逻辑。

### 3.4 两条登录路径的最终形态

```
方式① 菜单免登：
  老平台菜单 ${token} 注入 URL → EMS 前端读 token
        → authenticateWithToken → EMS 后端调老平台 verify → 身份+站点 → 登录完成

方式② 独立登录页：
  EMS 登录页 →（前端直接）→ 老平台 /sys/login（带验证码/加密/签名）→ 拿 token
        → authenticateWithToken → EMS 后端调老平台 verify → 身份+站点 → 登录完成
        （也可沿用方式①同一条 verify 链路）
```

**结论**：
- 老平台后端**只需新增 1 个接口**（verify）；
- EMS 后端**只实现一次**"token → 身份"链路（`authenticateWithToken`）；
- **`/ems/auth/login` 已删除**——账号密码换 token 用老平台现成的 `/sys/login`；
- 前端"加密/签名/验证码"的适配属于一次性移植，见 §7.3。

---

## 4. 契约二：token 注入与免登跳转

**定位**：方式①（菜单免登）——利用老平台现成的 `${token}` 机制，零代码改造。

### 4.1 菜单配置（老平台侧，无需写代码）

在老平台"菜单管理"新增一条记录：

| 菜单字段 | 值 | 说明 |
|-|-|-|
| 菜单名称 | `EMS 能量管理` | 显示文本 |
| 菜单类型 | 一级菜单 / 子菜单 | 按现有层级 |
| **component** | `layouts/IframePageView` | 触发 iframe 渲染（依据：§2.1 前端 `UserMenu.vue:258`） |
| **url** | `/ems/?token=${token}` | `${token}` 会被自动替换为当前登录 token（依据：§2.1 `IframePageView.vue:48-52`） |
| 权限标识 | 按需 | 用角色授权控制谁能看到该菜单 |

> 前提是 cloud-console 部署在老平台同源路径 `/ems/`（见 §8.1）。跨域时 `${token}` 仍可注入 URL，但 WebSocket 需走反代。

### 4.2 前端免登处理（cloud-console 侧，需改造）

**契约行为**：

1. 应用启动时读取 URL query 中的 `token` 参数；
2. 若有 token：
   - 立即用 `session.connect()` 建立 WebSocket；
   - 调 `session.loginWithToken(token)` 完成认证；
   - 成功后把 token 存入 localStorage（key `sl-ems-token`），跳转到总览页；
   - **必须立即从地址栏清除 token**（用 `history.replaceState` 抹掉 query），避免 token 留在历史记录、Referer、截图中；
3. 若无 URL token，走现有逻辑：读 localStorage 的 token 尝试恢复，失败则显示登录页。

**安全约束**：

| 项 | 要求 |
|-|-|
| token 落 URL | 仅作一次性传递，落地即清；**禁止**把带 token 的 URL 存入任何日志/埋点 |
| 存储 | localStorage key `sl-ems-token`，退出登录时清除 |
| 失效处理 | token 校验失败 → 清 localStorage → 跳登录页，不无限重试 |
| 嵌入方式 | iframe 同源最简；若跨域，需后端 CORS + WebSocket 反代（§8.1） |

### 4.3 iframe 内的用户体验约定

- EMS 页面在 iframe 内全高显示，不显示自己的登录页（免登已认证）
- 若 EMS 会话过期，在 iframe 内跳 EMS 登录页；用户在 EMS 登录页重新输入（方式②），**不要求回老平台重新登录**

---

## 5. 契约三：EMS 后端认证服务实现

**定位**：新增一个 OSGi bundle `io.openems.backend.authentication.platform20`（**Q4 已定，新建文件，不改上游**），实现 `AuthUserPasswordAuthenticationService`。

### 5.1 新建 bundle 清单

| 项 | 值 |
|-|-|
| Bundle 名 | **`io.openems.backend.authentication.platform20`**（Q4 确认，原名 `...jeecg` 作废） |
| 参考模板 | `io.openems.backend.authentication.oauth2`（照其结构建，不复制其 Keycloak 逻辑） |
| 协议归属 | 自有协议可闭源（新建文件，不修改上游文件） |
| 装配方式 | 通过自建 application 模块 + `cnf/<vendor>.bnd` 装配（沿用项目既有约定） |
| 配置 PID | `Authentication.Platform20`，含老平台 baseUrl、超时、共享密钥 |
| 配置项 | 老平台 Base URL + 端口（Q5：不写死）、verify 共享密钥（Q7：可选）、生产 AES key / signatureSecret（Q12：前端侧，不写死） |

### 5.2 三个方法的实现契约（已修正）

> 修正点：`authenticateWithPassword` 不再由 EMS 后端调老平台——账号密码换 token 已在**前端**完成（§3.2）。

| 方法 | 调用链路 | 返回 |
|-|-|-|
| `authenticateWithPassword(u, p)` | **生产路径前端不走此法**（前端直接调 `/sys/login` 拿 token 后走 `authenticateWithToken`）。后端实现保留：转发到老平台 `/sys/mLogin`（免验证码）拿 token → 再走 verify 链路。作为回退/备用 | `CompletableFuture<PasswordAuthenticationResult>` |
| `authenticateWithToken(token)` | **主路径**：调老平台 `POST /ems/auth/verify` → 得 userId/edgeIds → `Metadata.getUserByExternalId(userId)` → `user.withToken(token)` | 同上 |
| `logout(token)` | **no-op**（EMS 不是会话所有者，不主动让老平台 token 失效）；仅清 EMS 侧本地会话 | `CompletableFuture<Void>` |

**关于 `authenticateWithPassword` 的取舍（Q11 已定）**：

- ✅ **方案①（采用，前端主导）**：登录页前端直接调老平台 `/sys/login`（带验证码 + AES-GCM + X-Sign），拿到 token 后调 `authenticateWithToken`。后端 `authenticateWithPassword` 保持空实现/不启用。→ 老平台后端零改动。
- ⏸ **方案②（不采用，仅兜底备用）**：若前端适配加密/签名在实际联调中遇到不可解障碍，EMS 后端 `authenticateWithPassword` 可转发到老平台**现成的** `/sys/mLogin`（免验证码、明文 JSON，§3.2）。→ 依然**不需要新增**老平台接口，但登录无验证码。**启用需走 §9 变更流程**。

两种方案的 token 都来自老平台、都汇入 `authenticateWithToken` 同一条 verify 链路，**会话语义完全一致**。

**关键约定**：

1. `PasswordAuthenticationResult` 的 `userId` 必须是老平台 `sys_user.id`（String 雪花 ID），**与 Metadata 映射键一致**；
2. `login` 字段填 `username`；
3. `token` 字段返回**老平台签发的原始 token**，保持两种方式会话语义一致；
4. `Metadata.getUserByExternalId(userId)` 找不到用户时：阶段一用 `Metadata.Dummy` 自动建 ADMIN 用户；阶段二用自研 SQLServer Metadata 按 `edgeIds` 过滤（§6）；
5. 认证失败（老平台返回 `success:false`）→ 返回失败的 `CompletableFuture`，不抛裸异常给前端。

### 5.3 与上游 OAuth 的关系

- **不配置** `Authentication.OAuth`（Keycloak），避免两个认证服务冲突；
- 确保新 bundle 是 `AuthUserPasswordAuthenticationService` 的**唯一**提供者；
- 前端 JSON-RPC 方法名不变（`authenticateWithPassword`/`authenticateWithToken`/`logout`），协议层零改动。

---

## 6. 契约四：用户与站点权限映射

**定位**：认证解决"你是谁"，本章解决"你能看哪些站点"。

### 6.1 已确认的好消息：关联字段现成

调研发现老平台 `sys_user.stationIds` 已经是逗号分隔的站点 ID 列表，并且已写进 JWT。因此：

> ✅ **不需要新建"用户-EMS站点"关联表**。阶段二可直接读 `sys_user.stationIds` 做权限过滤。

这比 [10 号文档](./10-custom-ui-and-auth.md) 和 [双登录分析](../../../sl-ems-frontend/docs/dual-login-modes.md) 里"建关联表"的设想更简单——那些文档写于发现该字段之前，本契约以此为准。

### 6.2 stationId → edgeId 映射（✅ Q1 已定：方案 A）

**问题**：老平台的 `stationId`（充电站雪花 ID，如 `STA001` / `1871...`）和 OpenEMS 的 `edgeId`（Edge 注册到 Backend 的标识）是两套不同的 ID 体系。用户 `stationIds` 里存的是前者，`getEdges` 返回的是后者，必须定义映射。

**决策（2026-12-07）**：**当前场站数量少，采用方案 A（约定相等）**：`edgeId == stationId`，即 Edge 部署时直接以老平台 `stationId` 作为 edgeId 注册。零映射表、零转换。

| 方案 | 做法 | 本契约 |
|-|-|-|
| **A. 约定相等** | Edge 注册用 `stationId` 作为 edgeId，即 `edgeId == stationId` | ✅ **当前采用** |
| **B. 映射表** | 老平台建 `sse_station.ems_edge_id` 字段或独立映射表，verify 查表返回 `edgeIds` | ⏸ **暂不采用**，场站数量上来或出现一站多 Edge / ID 无法统一时再切换 |

**契约约定**：

- `verify` 响应中的 `edgeIds` 字段**始终返回 OpenEMS edgeId**（方案 A 下与 `stationIds` 数值相同）；前端和 EMS 后端只认 `edgeIds`，不关心内部形态。`stationIds` 保留在响应中仅作审计/reference；
- Edge 部署 SOP：现场 Edge 的 `edgeId` 必须配置为老平台 `sse_station.stationId` 的原值（雪花 ID 字符串），**大小写与字符完全一致**，否则用户看不到自己的站点；
- **切换到方案 B 的触发条件**（写进变更流程，避免临时拍脑袋）：场站数超过约 50、出现一站多 Edge / 多站一 Edge、或老平台 stationId 需要重编号时。届时老平台加 `ems_edge_id` 字段并改 verify 映射逻辑，EMS 后端与前端**无需改动**（仍只认 `edgeIds`）。

### 6.3 权限过滤落点（必须服务端执行）

```
用户 token ──verify──> edgeIds=[edge-a001, edge-a002]
                          │
                          ▼
EMS Metadata.getEdges(user)  只返回 edgeId ∈ edgeIds 的站点
                          │
                          ▼
getEdges JSON-RPC 响应      前端只看到授权站点
```

**硬要求**：
- 过滤**必须在 EMS 后端做**（`Metadata`/`getEdges` 层），**不能只靠前端隐藏**——前端过滤可被绕过；
- 阶段一（快速联调）：✅ **Q10 已定允许**——`Metadata.Dummy` 返回全部站点，ALL ADMIN，不过滤；
- 阶段二（生产）：自研 SQLServer Metadata 按 `edgeIds` 过滤；
- 注意：阶段一的 ALL ADMIN 与 Q3 的"空 `edgeIds` 拒绝登录"不冲突——前者是 Metadata 层的临时放行，后者是认证层的显式校验，两者都要保留，`edgeIds: []` 时即使 Dummy 也拒绝。

### 6.4 "已配置关联"的双层含义

| 层 | 决定什么 | 在哪配 |
|-|-|-|
| 菜单权限 | 用户能否看到 EMS 入口 | 老平台菜单角色授权（§4.1） |
| 站点权限 | 用户能看到哪些 EMS 站点 | `sys_user.stationIds` → `edgeIds`（§6.2/6.3） |

两者独立：能看到菜单但无站点关联 → 进 EMS 后站点列表为空；反之无菜单则进不来。

---

## 7. 契约五：前端会话与调用链

**定位**：前端改造的最小集合，确保页面代码零改动地接入真实认证。

### 7.1 会话状态机（沿用现有实现）

```
未连接 → 连接中 → 已连接 → 已认证 → 已选站 → 已订阅
             ↑ 断线 1s 重连，重连后自动补认证/选站/订阅
```

前端 `RpcClient` 已实现该状态机，本契约不改，只约定触发方式。

### 7.2 前端调用映射表（已修正）

| 用户动作 | 前端调用 | 对外 HTTP | 对外 JSON-RPC | 后端动作 |
|-|-|-|-|-|
| 菜单免登进入 | `connect()` → `loginWithToken(urlToken)` | — | `authenticateWithToken` | bundle 调 verify |
| **登录页提交（方式②）** | 前端 `loginApi(username,pwd,captcha,key)` → 拿 token → `loginWithToken(token)` | **`POST /sys/login`**（直接调老平台，带验证码/加密/签名） | `authenticateWithToken` | bundle 调 verify |
| 取验证码 | 前端 `getCaptcha(checkKey)` | `GET /sys/randomImage/{key}` | — | 老平台出图 |
| 打开站点总览 | `loadEdges()` | — | `getEdges` | Metadata 按 edgeIds 过滤 |
| 进入站点实时 | `selectEdge(id)` + `subscribeChannels` | — | `edgeRpc` 包裹 | 转发到 Edge 8085 |
| 退出 | `logout()` | — | `logout` | bundle no-op + 清本地 |

> 关键变化：登录页**不再走 `authenticateWithPassword`**，改为"前端调 `/sys/login` 拿 token → `authenticateWithToken`"。JSON-RPC 层仍只有 token 一条路径，更简单。

### 7.3 前端需要改的代码（清单，已修正）

| 文件 | 改动 | 依赖 |
|-|-|-|
| `apps/cloud-console/src/views/LoginView.vue` | 增加 URL `token` 读取 + `replaceState` 清除；有 token 时直达总览 | 无，可先用 mock 验证 |
| **`apps/cloud-console/src/api/login.ts`（新增）** | 照老平台 `login.js` / `aesUtil.js` / `signMd5Utils.js` 的**算法自研实现**（AES-128-GCM 加密、X-Sign 签名、验证码获取）。注意合规：老平台前端是 **MIT**，可参考算法；**严禁**抄 `openems/ui/`（AGPL） | 从环境变量读 key/signatureSecret（Q12） |
| `apps/cloud-console/src/stores/session.ts` | `login(u,p)` 改为"先调 loginApi 拿 token，再 loginWithToken"；保留 `loginWithToken` 供免登用 | 上面的 login.ts |
| 环境变量 `.env.local` | 生产去掉 `VITE_USE_MOCK`，配 `VITE_WS_ENDPOINT`（同源时留空走反代）；新增老平台 Base URL（Q5）、**AES key / signatureSecret（Q12，不写死源码，生产发布替换）** | 后端就绪、网络通 |

> 除上述外，页面视图组件（OverviewView / SiteView 等）**零改动**。

> **合规提醒**：AES-GCM / MD5 签名属于通用算法，参考 MIT 协议的老平台前端实现并在 Vue3/TS 下自行重写，不构成 AGPL 风险；但**不得**引入老平台前端源码文件，也不得参考 `openems/ui/` 的任何代码。

---

## 8. 契约六：部署、端口与网络边界

### 8.1 端口与路径总表

| 服务 | 端口 | 路径 | 谁连 | 备注 |
|-|-|-|-|-|
| 老平台 Web | 现有（Q8 已定：**同源**，运维配置具体端口） | `/` | 用户浏览器 | 用户从这里点菜单 |
| **cloud-console 静态页** | 80/443 | **`/ems/`** | 用户浏览器（iframe） | 与老平台同源最简 |
| EMS 后端 WebSocket | **8082** | `/ems/ws`（反代后） | cloud-console | `Ui.Websocket` |
| EMS 后端 REST | 8084 / b2brest 8075 | — | 备用 | 非前端主链路 |
| EMS 后端 Webconsole | 8079 | `/system/console` | 运维 | 默认 admin/admin，勿暴露公网 |
| Edge WebSocket | 8085 | `/websocket` | edge-console | 读操作无鉴权，勿暴露公网 |

**同源反代约定（Q8 已定）**：**同源部署，具体端口与 `/ems/` 反代由运维配置**。nginx 把 `/ems/` 反代到 cloud-console 静态目录，`/ems/ws` 反代到 `127.0.0.1:8082`。这样 iframe 内 WebSocket 走相对路径，无跨域问题，前端调 `/sys/login` 也无需 CORS。

### 8.2 8082 启动前置条件（联调必读）

`UiWebsocketImpl` 是 `ConfigurationPolicy.REQUIRE`，**必须有配置才激活**。当前本机 8082 没起来，就是因为配置目录 `c:/openems-backend/config/` 缺依赖配置。至少要补：

| 配置文件 | 作用 |
|-|-|
| `Ui/Websocket.config` | 端口 8082（已保存） |
| `Metadata/Dummy.config` 或自研 Metadata | 用户来源 |
| `Timedata/Dummy.config` | 时序数据（无 InfluxDB 时用 Dummy） |
| `Edge/Manager.config` | Edge 管理 |
| `JsonRpcRequestHandler` | 通常由 Core 自动提供，确认激活 |

> 注意：`openems-backend-edge.jar`（BackendEdgeApp）**把 uiwebsocket 拉黑了**，cloud-console 必须连 `openems-backend.jar`（BackendApp）。这是之前联调踩过的坑。

### 8.3 网络边界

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

- 老平台 `/sys/login`（前端调）与 `/ems/auth/verify`（后端调）均走**内网/HTTPS**（Q8 已定同源）；verify 额外加 **EMS 后端 IP 白名单 + 可选共享密钥**（Q7 已定，服务器为同一内网 IP，不上 HMAC 签名）
- 8082/8085 不直接暴露公网，必须经 nginx
- 登录接口 `/sys/login` 承载明文密码（AES-GCM 加密前），**生产必须 HTTPS**，禁止公网明文
- 同源部署下前端调 `/sys/login` 无跨域问题，**不需要 CORS 配置**

---

## 9. 契约变更规则

### 9.1 冻结含义

本文审核通过后标注"已冻结"，即成为基线。**冻结 = 任何一方不得单方面改动接口形状**。

### 9.2 变更流程

1. 提出方在本文提 Issue / 评论，说明改哪个字段、为什么；
2. 三方负责人（老平台 / EMS 后端 / 前端）各自确认影响；
3. 本文版本号 +0.1，更新字段表与示例，重新标注冻结日期；
4. 三方同步改代码 → 联调验证 → 关闭 Issue；
5. **禁止**先改代码后补文档。

### 9.3 版本记录

| 版本 | 日期 | 变更 | 状态 |
|-|-|-|-|
| v0.1 | 2026-12-04 | 初版，基于三方源码核实 | 已被 v0.2 取代 |
| v0.2 | 2026-12-04 | 按首次审核意见修正：① token 机制专题说明（非随机串/无永久配置/不需配置）；② 废弃新增 `/ems/auth/login`，改为复用现成 `/sys/login`（带验证码）或 `/sys/mLogin`；老平台新增接口从 2 个减为 1 个 | 已被 v1.0 取代 |
| **v1.0** | **2026-12-07** | **项目负责人确认全部 10 项待定点**：Q1 方案 A（相等）/ Q2 `sys_user.id` / Q3 空 edgeIds 拒绝登录 / Q4 bundle 名 `platform20` / Q5 Base URL 配置项 / Q7 IP 白名单+可选共享密钥 / Q8 同源 / Q10 ALL ADMIN / Q11 `/sys/login`（AES-GCM+X-Sign）/ Q12 密钥走配置项；并核实 AES 实为 AES-128-GCM（非 CBC） | ✅ **已冻结** |

---

## 10. 已确认决策清单（2026-12-07 项目负责人拍板）

> 以下 10 项已全部确认，契约据此冻结。标 ⭐ 的原为阻塞项，现已解除。
> 后续要改任何一项，走 §9 变更流程（版本号 +0.1、三方确认）。

| 编号 | 决策项 | ✅ 最终结论 | 落地位置 |
|-|-|-|-|
| **Q1** ⭐ | `stationId → edgeId` 映射 | **方案 A：约定相等**（`edgeId == stationId`）。当前场站少，零映射表；场站多了或出现一站多 Edge 再切方案 B（映射表） | §6.2 |
| **Q2** ⭐ | `userId` 映射键 | **`sys_user.id`**（String 雪花 ID），不用 `username` | §3.3、§5.2、§11.1 |
| **Q11** ⭐ | 方式②登录接口 | **`/sys/login`**（带验证码），前端适配 **AES-128-GCM + X-Sign**；`/sys/mLogin` 不采用，仅兜底备用 | §3.2、§5.2、§7.2 |
| Q3 | `edgeIds` 为空数组 | **拒绝登录并提示**"该账号未配置可访问的 EMS 站点，请联系管理员"，不返回空站点列表 | §3.3、§6.3 |
| Q4 | 新 bundle 名称 | **`io.openems.backend.authentication.platform20`** | §5.1 |
| Q5 | 老平台 Base URL 与端口 | **配置项，不写死**（前端调 `/sys/login`、后端调 verify 都从配置读） | §3.1、§5.1 |
| ~~Q6~~ | ~~独立登录页是否保留验证码~~ | 已定：**保留**，复用 `/sys/login`；原"去掉验证码新增接口"方案废弃 | §3.2 |
| Q7 | verify 接口额外鉴权 | **IP 白名单 + 可选共享密钥**（服务器为同一内网 IP，不上 HMAC 签名） | §3.1、§8.3 |
| Q8 | 老平台 Web 端口 & `/ems/` 反代 | **同源，运维配置**具体端口；无跨域，不需 CORS | §8.1、§8.3 |
| Q9 | EMS 会话过期策略 | EMS 会话到期 → 跳 EMS 登录页重登；老平台 token 过期不影响已登录会话 | §3.0、§4.3 |
| Q10 | 阶段一 ALL ADMIN | **允许**（Dummy Metadata 返回全部站点），与 Q3 空列表拒绝并存 | §6.3 |
| Q12 | 生产 AES key / signatureSecret | **配置项，不写死**，生产发布时替换；源码里的默认值不得用于生产 | §3.2、§7.3 |

> **源码核实补充**（2026-12-07）：后端 `AESUtil.java:121` 为 `AES/GCM/NoPadding`，前端 `login.js:30` 调 `encryptByGCM()`。文档初稿的 "AES-EWU" 是 GCM 的中文音译误写，v1.0 统一为 **AES-128-GCM**。

### 10.1 决策后的待办（不属于契约变更，属于实施任务）

| 项 | 责任方 | 说明 |
|-|-|-|
| Edge 部署 SOP 固定 `edgeId = stationId` | EMS 后端 + 现场 | Q1 落地，写进部署手册 |
| 运维给老平台内网地址与端口 | 运维 | Q5/Q8，填进前后端配置 |
| 生产 AES key / signatureSecret 注入方式 | 老平台 + 前端 | Q12，环境变量或配置中心，**不进代码仓** |
| verify 接口 IP 白名单与可选共享密钥 | 老平台 | Q7，同一内网 IP 场景先白名单 |
| S0 阶段标记完成 | EMS 后端 | 同步 [11 · 开发计划](./11-development-plan.md) |

---

## 11. 附录：字段对照速查表

### 11.1 用户字段三方对照

| 含义 | 老平台 `sys_user` | verify 响应 / `/sys/login` 返回 | EMS `PasswordAuthenticationResult` | EMS `User` | 前端 |
|-|-|-|-|-|-|
| 用户唯一标识 | `id` (String 雪花) | `userId` | `userId` | `id` / externalId | `session.user` |
| 登录名 | `username` | `username` | `login` | `name` | 展示用 |
| 姓名 | `realname` | `realname` | — | — | 展示用 |
| 会话令牌 | JWT (HMAC256 密钥=密码密文, 7天+滑动续期) | `token` | `token` | `token`/`withToken()` | `sl-ems-token` |
| 站点关联 | `stationIds` (逗号串) | `stationIds` + `edgeIds` | — | 权限过滤依据 | 站点列表 |

### 11.2 站点字段对照

| 含义 | 老平台 `sse_station` | verify 响应 | OpenEMS `EdgeMetadata` |
|-|-|-|-|
| 站点标识 | `stationId` (String 雪花) | `stationIds[]` | `id`（=edgeId） |
| EMS 站点标识 | 映射得到（§6.2） | `edgeIds[]` | `id` |
| 名称 | `stationName` | — | `comment` |
| 在线状态 | `stationStat` | — | `isOnline` |

### 11.3 认证方法名对照

| 场景 | 前端/JSON-RPC | EMS bundle | 老平台 HTTP |
|-|-|-|-|
| 密码登录（方式②，推荐） | 前端调 `/sys/login` 拿 token → `authenticateWithToken` | `authenticateWithToken(token)` | `POST /sys/login`（现成，带验证码/加密/签名）+ `POST /ems/auth/verify`（新增，仅身份解析） |
| 密码登录（方式②，兜底） | `authenticateWithPassword` | `authenticateWithPassword(u,p)` | `POST /sys/mLogin`（现成，免验证码）+ `verify` |
| token 登录（方式①） | `authenticateWithToken` | `authenticateWithToken(token)` | `POST /ems/auth/verify`（新增） |
| 退出 | `logout` | `logout(token)` (no-op) | — |

> **老平台后端新增接口总数 = 1**（`/ems/auth/verify`）。`/sys/login`、`/sys/mLogin`、`/sys/randomImage` 全部现成复用。

---

> **状态**：v1.0 已于 2026-12-07 冻结（10 项待定点全部确认，见 §10）。后续修改走 §9 变更流程。
