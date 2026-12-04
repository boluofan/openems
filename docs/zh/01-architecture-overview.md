# 01 · 系统架构总览

> **本篇关键术语**（点击跳到 [00 技术名词说明](./00-技术名词说明.md)）：[Edge](./00-技术名词说明.md#Edge) · [Backend](./00-技术名词说明.md#Backend) · [UI](./00-技术名词说明.md#UI) · [三端拓扑](./00-技术名词说明.md#三端拓扑) · [分层解耦](./00-技术名词说明.md#分层解耦) · [Cycle](./00-技术名词说明.md#Cycle) · [Channel](./00-技术名词说明.md#Channel) · [Nature](./00-技术名词说明.md#Nature) · [Scheduler](./00-技术名词说明.md#Scheduler) · [Sum 组件](./00-技术名词说明.md#Sum 组件) · [edgeRpc](./00-技术名词说明.md#edgeRpc) · [B2B 接口](./00-技术名词说明.md#B2B 接口)

## 1. 这是什么系统

OpenEMS 是一套**分层解耦的能源管理系统**，把"现场实时控制"和"云端集中监控"彻底分开：

| 层 | 组件 | 部署位置 | 核心职责 | 断网时 |
|-|-|-|-|-|
| 现场层 | OpenEMS Edge | 工控机/嵌入式（1GB RAM 级） | 采集设备、执行控制算法、本地保底运行 | **继续正常工作** |
| 云端层 | OpenEMS Backend | 服务器 JVM | 汇集多站点数据、存储时序、转发指令、告警 | 失去监控，控制不受影响 |
| 展示层 | OpenEMS UI | 浏览器/手机 App | 实时监控、历史分析、配置下发 | 无法访问 |

这个设计决定了整个代码库的取舍：**Edge 里不允许出现"重"依赖**（无 Spring、无数据库、内存受限），一切以 1 秒节拍内的确定性为优先；而 Backend 可以随意用 Postgres、InfluxDB、Odoo。

> 注：表中"展示层"是上游通用模型。本项目的上游 UI 已删除，改为**自研双前端**（现场配置端 + 云平台管理端），详见 [10 · 自研前端与登录授权方案](./10-custom-ui-and-auth.md)。

## 2. 部署拓扑

```mermaid
graph TB
    subgraph Site["现场（每站点一套 Edge）"]
        direction TB
        Devices["物理设备<br/>电表 / 逆变器 / 电池 / 充电桩 / IO"]
        Bridge["协议桥接 bundle<br/>modbus · mqtt · http · onewire · ocpp"]
        Edge["OpenEMS Edge<br/>OSGi + Felix<br/>1s Cycle"]
        LocalDB["本地时序存储<br/>rrd4j / influxdb"]
        Devices <--> Bridge
        Bridge <--> Edge
        Edge --> LocalDB
    end

    subgraph Cloud["云端"]
        direction TB
        EdgeApp["Backend Edge App :8081<br/>apikey 认证 + 连接聚合"]
        EdgeMgr["Edge Manager :8083<br/>JWT 认证 + 消息分发"]
        Core["Backend Core<br/>JsonRpc 路由 / Timedata 管理"]
        Influx[("InfluxDB<br/>时序数据")]
        Meta[("Odoo + Postgres<br/>站点与用户元数据")]
        Alerting["Alerting<br/>离线/故障告警"]
        UIws["UI Websocket :8082"]
        B2B["B2B WS :8076 / REST :8075"]
        EdgeApp --> EdgeMgr
        EdgeMgr --> Core
        Core --> Influx
        Core --> Meta
        Core --> Alerting
        Core --> UIws
        Core --> B2B
    end

    subgraph Client["客户端"]
        Browser["浏览器 / 手机 App<br/>Angular + Ionic"]
        Third["第三方系统"]
    end

    Edge -. "WebSocket + Apikey" .-> EdgeApp
    Browser -. "WebSocket + Token" .-> UIws
    Third -. "Basic Auth" .-> B2B
```

> 关键细节：Edge 并不是直连 Edge Manager，而是先连 **Backend Edge App（8081）** 做 apikey 认证，再由 Edge App 用 **JWT（HMAC256，5 分钟有效）** 连 Edge Manager（8083）。这是一层"接入网关"，让公网只暴露一个简单的认证入口。

## 3. 代码分层与依赖方向

```mermaid
graph TD
    subgraph App["应用装配层（只做打包，不含业务）"]
        EdgeAppB["io.openems.edge.application<br/>EdgeApp.bndrun"]
        BackendAppB["io.openems.backend.application<br/>BackendApp.bndrun"]
    end

    subgraph Domain["业务 bundle 层（一个设备/功能 = 一个 bundle）"]
        Ctrl["io.openems.edge.controller.*<br/>控制算法"]
        Dev["io.openems.edge.meter/battery/ess/evcs/evse.*<br/>设备驱动"]
        Sched["io.openems.edge.scheduler.*<br/>执行顺序"]
        Predictor["io.openems.edge.predictor.*<br/>负荷/发电预测"]
        Tariff["io.openems.edge.timeofusertariff.*<br/>电价"]
        BackendSvc["io.openems.backend.*<br/>metadata / timedata / websocket / alerting"]
    end

    subgraph Api["接口层（nature / api）"]
        Nature["*.api bundle<br/>ManagedSymmetricEss · SymmetricEss<br/>ElectricityMeter · Evcs · EssDcCharger ..."]
        CtrlApi["io.openems.edge.controller.api<br/>Controller"]
    end

    subgraph Core["内核层"]
        EdgeCore["io.openems.edge.core<br/>Cycle · ComponentManager · Sum · Meta<br/>AppManager · PredictorManager · TariffManager"]
        EdgeCommon["io.openems.edge.common<br/>Channel · Doc · 状态机 · 测试工具"]
        Common["io.openems.common<br/>JSON-RPC · 类型 · 工具 · 异常"]
        Wrapper["io.openems.wrapper<br/>第三方库 OSGi 包装"]
    end

    App --> Domain
    Domain --> Api
    Domain --> EdgeCore
    Api --> EdgeCommon
    EdgeCore --> EdgeCommon
    EdgeCommon --> Common
    Domain --> Common
    Wrapper -.-> Core
```

**依赖铁律**：`*.api` 只定义接口和通道，绝不允许反向依赖具体实现；驱动 bundle 之间互不引用，只通过 nature 接口协作。想加新设备？新建 bundle 实现已有 nature 即可，不用改任何既有代码。

## 4. 三种通信方式

| 通道 | 协议 | 使用方 | 特点 |
|-|-|-|-|
| Edge ⇄ Backend | WebSocket + JSON-RPC | `Controller.Api.Backend` | 双向、长连接、断线重连 + 历史补发 |
| UI ⇄ Backend | WebSocket + JSON-RPC | `Ui.Websocket` | 请求/响应 + 服务端主动推送（订阅） |
| UI ⇄ Edge（本地） | HTTP + REST/JSON-RPC | `Controller.Api.Rest` | 现场调试，无需云端 |

**JSON-RPC 消息三种形态**（`io.openems.common.jsonrpc`）：

```jsonc
// 1) 请求
{ "jsonrpc": "2.0", "id": "uuid", "method": "edgeRpc", "params": { "edgeId": "edge0", "payload": {...} } }
// 2) 成功响应
{ "jsonrpc": "2.0", "id": "uuid", "result": {...} }
// 3) 通知（无 id，服务端主动推）
{ "jsonrpc": "2.0", "method": "edgeRpc", "params": { "edgeId": "edge0", "payload": { "method": "currentData", ... } } }
```

`edgeRpc` 是**信封**：Backend 不认识业务细节时，原样转发给 Edge，由 Edge 的 `ComponentJsonApi` 处理，再把结果原路带回。这就是"云端不侵入业务"的实现方式。

## 5. 数据流全景（一张图看懂数据从哪来到哪去）

```mermaid
flowchart LR
    subgraph E["Edge 内部"]
        direction TB
        D["设备<br/>寄存器/报文"] -->|Modbus 读| CH["Channel<br/>nextValue"]
        CH -->|每周期| PI["processImage<br/>value 生效"]
        PI --> SUM["_sum 汇总组件<br/>总功率/总SOC"]
        PI --> C["控制器 run()<br/>算设定值"]
        SUM --> C
        C -->|setNextWrite| CHW["Channel<br/>setActivePower"]
        CHW -->|EXECUTE_WRITE| D
        PI -->|增量+5min聚合| UP["SendChannelValuesWorker"]
    end

    subgraph B["Backend"]
        UP -->|timestampedData| MGR["Edge Manager"]
        MGR --> CACHE["EdgeCache<br/>内存最新值"]
        MGR --> TS[("InfluxDB")]
        CACHE -->|currentData 推送| UIWS["UI Websocket"]
        TS -->|queryHistoric*| UIWS
    end

    subgraph U["UI"]
        UIWS --> WS["Websocket 服务"]
        WS --> EDGE["Edge 模型<br/>currentData BehaviorSubject"]
        EDGE --> SIG["DataService signal"]
        SIG --> VIEW["页面/图表"]
    end
```

**三条主干链路**，后面每篇文档都会反复出现：

1. **上行实时**：设备 → Channel → 控制器/Sum → `timestampedData` → EdgeCache → `currentData` → UI
2. **下行控制**：UI 表单 → `updateComponentConfig` → Edge ComponentManager 写配置 → OSGi 组件重建 → 新参数生效
3. **历史回放**：InfluxDB ← 聚合写入；UI 发 `queryHistoricTimeseriesData` → Backend 直接查 Influx → 返回表格

## 6. 一个请求的完整生命周期（以"改充电桩最大电流"为例）

```mermaid
sequenceDiagram
    autonumber
    participant U as 用户
    participant UI as Angular UI
    participant BW as Backend UI Websocket
    participant BR as Backend EdgeRpcRequestHandler
    participant EM as Backend Edge Manager
    participant E as Edge Controller.Api.Backend
    participant CM as ComponentManager
    participant CP as 充电桩组件

    U->>UI: 在表单里改 MaxCurrent
    UI->>BW: updateComponentConfig（edgeRpc 信封）
    BW->>BR: handleRequest
    BR->>EM: 转发 EdgeRpcRequest
    EM->>E: WebSocket 下发
    E->>CM: updateComponentConfig(componentId, properties)
    CM->>CM: 写入 Felix ConfigAdmin（持久化到磁盘）
    CM->>CP: 销毁旧实例 + 用新配置重新 activate
    CP-->>CM: 新配置生效
    CM-->>E: 返回成功
    E-->>BR: JsonrpcResponseSuccess
    BR-->>BW: 原样回传
    BW-->>UI: 响应（id 匹配 Promise）
    UI-->>U: Toast "保存成功" + 表单 markPristine
    Note over CP,E: 下个 Cycle 起，控制器按新参数下发功率
```

注意最后一句：**配置变更不立即控制设备**，而是等下一个 Cycle 由控制器自然执行——这保证了控制的单一入口。

## 7. 各篇文档要点速查

| 想搞清楚 | 去哪看 | 关键类 |
|-|-|-|
| 1 秒里到底发生了什么 | [02](./02-edge-runtime.md) | `CycleWorker.forever()` |
| 控制器凭什么能控设备 | [03](./03-device-and-control.md) | `ManagedSymmetricEss`、`EssPower` |
| 电费怎么省下来的 | [04](./04-energy-scheduling.md) | `Optimizer`、`Simulator` |
| 数据怎么上云、怎么查 | [05](./05-backend.md) | `SendChannelValuesWorker`、`TimedataInfluxDb` |
| UI 上数字为什么实时跳 | [06](./06-ui-and-scenarios.md) | `Edge.currentData`、`LiveDataService` |
| 我要加个新设备 | [07](./07-code-reading-map.md) | `AbstractOpenemsModbusComponent` |
