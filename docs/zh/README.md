# OpenEMS 架构与业务逻辑文档（中文）

> 面向"想读懂这个项目"的开发者：先看架构，再看运行时机制，最后按业务流程逐条对照代码。
> 所有图表使用 Mermaid，GitHub / GitLab / VS Code / IntelliJ（装 Mermaid 插件）均可直接渲染。

## 文档索引

| 序号 | 文档 | 内容 | 适合谁 |
|-|-|-|-|
| 01 | [系统架构总览](./01-architecture-overview.md) | 三端拓扑、模块分层、通信方式、数据流全景 | 所有人，先读这篇 |
| 02 | [Edge 运行时与组件模型](./02-edge-runtime.md) | OSGi 组件、1 秒 Cycle 时序、Channel 双缓冲、Scheduler | 改 Edge 代码的人 |
| 03 | [设备接入与控制业务](./03-device-and-control.md) | Nature 体系、Modbus 读写时序、ESS 功率分配、状态机、EVCS 会话 | 做设备驱动/控制器的人 |
| 04 | [能源调度与电价预测](./04-energy-scheduling.md) | 遗传算法优化、TOU 电价、预测器、控制器如何执行调度 | 做能量管理算法的人 |
| 05 | [Backend 与云端业务](./05-backend.md) | Edge 上线握手、数据入库、UI/B2B 接口、Metadata、告警 | 做云端/运维的人 |
| 06 | [UI 前端与端到端场景](./06-ui-and-scenarios.md) | 上游 UI 的行为契约（Angular 数据流、实时/历史/配置三条链路）、5 个完整业务场景 | 做自研前端/联调的人（`ui/` 已删除，本篇仅描述协议行为） |
| 07 | [代码阅读地图](./07-code-reading-map.md) | 按目标查目录、按链路查入口、常见改造任务的动手路径 | 准备动手改代码的人 |
| 08 | [开源协议与商用合规](./08-license-and-commercial.md) | 双许可边界、EPL/AGPL 逐条对照、二开闭源路径、合规清单、**eastron 移除记录与自写驱动指引** | 要拿它做产品的厂商 |
| 09 | [商用落地与基线选择](./09-commercial-baseline.md) | 闭源边界、残留义务、JDK 路线、分支与 tag 选择 | 已经决定要做产品的团队 |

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
    A["01 架构总览<br/>建立全局地图"] --> B["02 Edge 运行时<br/>理解节拍与通道"]
    B --> C["03 设备与控制<br/>看懂一条控制链"]
    C --> D["04 能源调度<br/>看懂优化在算什么"]
    D --> E["05 Backend<br/>看懂数据怎么上云"]
    E --> F["06 UI 与场景<br/>把两端串起来"]
    F --> G["07 阅读地图<br/>按任务下手"]
    G --> H["08 协议合规<br/>准备商用前必读"]
```

## 如何查看

| 方式 | 步骤 | 说明 |
|-|-|-|
| **推荐：单页 HTML** | 直接双击打开 `docs/zh/index.html` | 已内联 Mermaid 运行库，**完全离线可用**，左侧带目录导航 |
| IDE 内阅读 | VS Code 装 "Markdown Preview Mermaid Support"，或 IntelliJ 装 Mermaid 插件，打开任意 `.md` | 适合边读边改 |
| 代码托管平台 | 推到 GitHub/GitLab 后直接浏览 | 平台原生渲染 Mermaid |
| 重新生成 HTML | `cd docs/zh && python build.py` | 改了 md 后执行；缺 Mermaid 库会自动下载 |

> `index.html` 由 `build.py` 从本目录的 markdown 生成，属于构建产物。若要长期维护，**以 `.md` 为准**，改完重新生成即可。

## 关于图表约定

| 图类型 | 用途 | 本篇中的例子 |
|-|-|-|
| `flowchart` | 业务流程、决策分支、模块依赖 | 控制链路、优化输入装配 |
| `sequenceDiagram` | 跨组件/跨进程的调用顺序 | Cycle、Modbus 读写、Edge 上线 |
| `stateDiagram-v2` | 状态机（ESS 启停、充电会话、UI 认证） | ESS 对称系统状态机 |
| `graph` | 部署拓扑、分层结构 | 三端部署图 |

> 说明：本文档是**代码导读**，不替代官方 Antora 文档（`doc/`）。文中路径均相对仓库根目录，行号可能随版本变动，以类名为准。
