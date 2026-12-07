# OpenEMS 架构与业务逻辑文档（中文）

> 面向"想读懂这个项目"的开发者：先看架构，再看运行时机制，最后按业务流程逐条对照代码。
> 所有图表使用 Mermaid，GitHub / GitLab / VS Code / IntelliJ（装 Mermaid 插件）均可直接渲染。

## 文档索引

| 序号 | 文档 | 内容 | 适合谁                               |
|-|-|-|-----------------------------------|
| 00 | [技术名词说明](./00-技术名词说明.md) | 全部专业术语统一汇总：是什么 + 在 OpenEMS 里干什么，可按 `Ctrl+F` 搜索、从任意文档点击跳转 | 所有人，**按需检索** |
| 01 | [系统架构总览](./01-architecture-overview.md) | 三端拓扑、模块分层、通信方式、数据流全景 | 所有人，先读这篇                          |
| 02 | [Edge 运行时与组件模型](./02-edge-runtime.md) | OSGi 组件、1 秒 Cycle 时序、Channel 双缓冲、Scheduler | 改 Edge 代码的人                       |
| 03 | [设备接入与控制业务](./03-device-and-control.md) | Nature 体系、Modbus 读写时序、ESS 功率分配、状态机、EVCS 会话 | 做设备驱动/控制器的人                       |
| 04 | [能源调度与电价预测](./04-energy-scheduling.md) | 遗传算法优化、TOU 电价、预测器、控制器如何执行调度 | 做能量管理算法的人                         |
| 05 | [Backend 与云端业务](./05-backend.md) | Edge 上线握手、数据入库、UI/B2B 接口、Metadata、告警 | 做云端/运维的人                          |
| 06 | [UI 前端与端到端场景](./06-ui-and-scenarios.md) | 上游 UI 的行为契约（Angular 数据流、实时/历史/配置三条链路）、5 个完整业务场景 | 做自研前端/联调的人（`ui/` 已删除，本篇仅描述协议行为）   |
| 07 | [代码阅读地图](./07-code-reading-map.md) | 按目标查目录、按链路查入口、常见改造任务的动手路径 | 准备动手改代码的人                         |
| 08 | [开源协议与商用合规](./08-license-and-commercial.md) | 双许可边界、EPL/AGPL 逐条对照、二开闭源路径、合规清单、**eastron 移除记录、katek/KACO 排除记录与自写驱动指引** | 要拿它做产品的厂商                         |
| 09 | [商用落地与基线选择](./09-commercial-baseline.md) | 闭源边界、残留义务、JDK 路线、分支与 tag 选择 | 已经决定要做产品的团队                       |
| 10 | [自研前端与登录授权方案](./10-custom-ui-and-auth.md) | 双前端架构、双连接抽象、菜单免登 + 独立登录页、用户体系与权限模型、部署与合规边界 | 做前端 / 做登录对接 / 定部署方案的人             |
| 11 | [项目开发计划](./11-development-plan.md) | 开发方向与原则、三线并行策略、S0~S6 阶段拆分（任务/交付物/验收标准）、依赖图、风险登记册 | 要动手排期与执行开发的人                      |
| 12 | [三方系统初版对接契约](./12-integration-contract.md) | 老平台/EMS 后端/前端三方的字段级对接契约（**v1.0 已冻结**）：认证接口、token 免登、认证服务、权限映射、部署端口、10 项已确认决策、变更规则 | 三方联调对接的人                       |

## 一句话理解这个项目

OpenEMS 是**一套用 Java 写的、以 1 秒为节拍的工业控制系统**，只不过它控制的是"电"：

- 每个设备（电表、逆变器、电池、充电桩）被抽象成一个 OSGi 组件，对外只暴露**通道（Channel）**；
- 采集与控制都发生在每 1 秒一次的 **Cycle** 里：先刷新输入通道 → 让各控制器算 → 再写回设备；
- 控制器之间**不直接调用**，全靠读写通道 + 调度顺序解耦；
- 云端只是"汇集 + 存储 + 转发"，真正的实时控制永远在本地 Edge 完成（断网也能跑）。

## 三个必须先建立的心智模型

**1. 通道是唯一的数据总线**

```
设备寄存器 ──读──> Channel(nextValue) ──processImage──> Channel(value) ──读──> 控制器
                        ▲                                                    │
                        └────────────── 控制器写 setNextWrite ◄───────────────┘
```

控制器只和 Channel 打交道，永远不知道对面是 Modbus、MQTT 还是 UDP。

**2. 一切按"节拍"运行，不是事件回调**

`CycleWorker` 每秒触发 7 个同步事件（BEFORE_PROCESS_IMAGE → … → AFTER_WRITE），所有组件、桥接、控制器都挂在这些事件上，顺序固定、可预测——这是它能做到 PLC 级控制的根本。

**3. 优化是"离线算、在线用"**

能源调度优化（遗传算法）在**后台线程**每 15 分钟算一次未来 1~2 天的计划，结果写进每个控制器的 `EnergyScheduleHandler`；控制器在每秒的 `run()` 里只做一件事：查"当前这个 15 分钟该干什么"并执行。

## 推荐阅读顺序

```mermaid
flowchart LR
    Z["00 技术名词<br/>术语不懂先查"] --> A["01 架构总览<br/>建立全局地图"]
    A --> B["02 Edge 运行时<br/>理解节拍与通道"]
    B --> C["03 设备与控制<br/>看懂一条控制链"]
    C --> D["04 能源调度<br/>看懂优化在算什么"]
    D --> E["05 Backend<br/>看懂数据怎么上云"]
    E --> F["06 UI 与场景<br/>把两端串起来"]
    F --> G["07 阅读地图<br/>按任务下手"]
    G --> H["08 协议合规<br/>准备商用前必读"]
    H --> I["09 商用基线<br/>选定分支与 JDK"]
    I --> J["10 自研前端与登录<br/>落地 UI 与授权"]
    J --> K["11 开发计划<br/>排期并执行"]
    K --> L["12 对接契约<br/>三方字段级对齐（v1.0 已冻结）"]
```

## 如何查看

| 方式 | 步骤 | 说明 |
|-|-|-|
| **推荐：单页 HTML** | 直接双击打开 `docs/zh/index.html` | 已内联 Mermaid 运行库，**完全离线可用**，左侧带目录导航 |
| IDE 内阅读 | VS Code 装 "Markdown Preview Mermaid Support"，或 IntelliJ 装 Mermaid 插件，打开任意 `.md` | 适合边读边改 |
| 代码托管平台 | 推到 GitHub/GitLab 后直接浏览 | 平台原生渲染 Mermaid |
| 重新生成 HTML | `cd docs/zh && python build.py` | 改了 md 后执行；缺 Mermaid 库会自动下载 |

> `index.html` 由 `build.py` 从本目录的 markdown 生成，属于构建产物。若要长期维护，**以 `.md` 为准**，改完重新生成即可。

## ⚠️ 已作废方案清单（勿据此实施）

开发过程中曾评估、后经审核或源码核实**废弃**的方案汇总于此。文档中若仍出现这些字样，均为历史留档或反例说明，**不是现行做法**。

| 已作废方案 | 现行做法 | 作废依据 |
|-|-|-|
| 老平台新增 `POST /ems/auth/login`（账号密码换 token，后端转发屏蔽加密细节） | **前端直调老平台现成的 `/sys/login`**（验证码 + AES-128-GCM + X-Sign），老平台零改动 | [12 · 契约 v1.0 Q11](./12-integration-contract.md)；老平台 `LoginController.java:86` 已有该接口 |
| 老平台一次新增 2 个认证接口（verify + login） | **仅新增 1 个** `/ems/auth/verify`；登录接口、验证码接口全部现成复用 | [12 · §3](./12-integration-contract.md) |
| 后端 `authenticateWithPassword` 转发账号密码 | **不启用**；两条登录路径都汇入 `authenticateWithToken` → verify | [12 · §5.2](./12-integration-contract.md) |
| 免验证码的 `/sys/mLogin` 作为正式登录路径 | **不采用**（安全级别低一档），仅作极端情况下的兜底，启用需走变更流程 | [12 · §3.2 / Q11](./12-integration-contract.md) |
| 认证走 Keycloak / OAuth（上游默认） | **不引入 Keycloak**，全部对接老平台 Shiro + JWT | [12 · §2](./12-integration-contract.md)、[10 · §2.2](./10-custom-ui-and-auth.md) |
| "永久 token" / "固定 token 配置项" | **不存在也不需要**；JWT 有效期 7 天，靠老平台菜单免登无感续期 | [12 · §3.0](./12-integration-contract.md) |
| bundle 名 `io.openems.backend.authentication.jeecg` | `io.openems.backend.authentication.platform20` | [12 · Q4](./12-integration-contract.md) |
| \"AES-EWU\" 算法名 | **AES-128-GCM**（源核实：`AESUtil.java:121`、`aesUtil.js:105`）；旧写法是中文音译误写 | [12 · §3.2](./12-integration-contract.md) |
| `stationId → edgeId` 映射表（方案 B） | **阶段一用方案 A（相等）**，场站增多或出现一站多 Edge 时再切 B | [12 · §6.2 / Q1](./12-integration-contract.md) |
| `io.openems.edge.meter.eastron`（私有无授权） | **已彻底删除**；现场接 SDM 表照 `io.openems.edge.meter.chint` 自写驱动 | [08 · §4.1](./08-license-and-commercial.md) |
| `io.openems.edge.katek.edcom` + `kaco.blueplanet.hybrid10`（LGPL） | **已从 EdgeApp.bndrun 摘除**，源码目录保留；需要时加回装配即可 | [08 · §4.2](./08-license-and-commercial.md) |
| 上游 `ui/`（AGPL） | **已整体删除**，前端全自研（独立仓库） | [08 · §3.4](./08-license-and-commercial.md) |

> 前端仓库的两份早期调研稿 `sl-ems-frontend/docs/dual-login-modes.md` 与 `authentication-and-integration.md` 亦已标记作废，内含废弃的 `/ems/auth/login` 与 Keycloak 方案，勿据此实施。

## 交付模板

| 文件 | 用途 | 何时用 |
|-|-|-|
| [`SOURCE-OFFER.template.txt`](./SOURCE-OFFER.template.txt) | EPL-2.0 源码可得声明模板（8 节，含修改清单与出货勾选） | 每个 Edge / 私有化 Backend 出货版本，复制后填写「【】」字段随包交付 |

## 关于图表约定

| 图类型 | 用途 | 本篇中的例子 |
|-|-|-|
| `flowchart` | 业务流程、决策分支、模块依赖 | 控制链路、优化输入装配 |
| `sequenceDiagram` | 跨组件/跨进程的调用顺序 | Cycle、Modbus 读写、Edge 上线 |
| `stateDiagram-v2` | 状态机（ESS 启停、充电会话、UI 认证） | ESS 对称系统状态机 |
| `graph` | 部署拓扑、分层结构 | 三端部署图 |

> 说明：本文档是**代码导读**，不替代官方 Antora 文档（`doc/`）。文中路径均相对仓库根目录，行号可能随版本变动，以类名为准。
