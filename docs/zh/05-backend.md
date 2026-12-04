# 05 · Backend 与云端业务

> Backend 的定位不是"控制者"，而是**接入网关 + 数据仓库 + 消息路由**。它从不参与实时控制。
> **本篇关键术语**（点击跳到 [00 技术名词说明](./00-技术名词说明.md)）：[Backend](./00-技术名词说明.md#Backend) · [两段式握手](./00-技术名词说明.md#两段式握手) · [apikey](./00-技术名词说明.md#apikey) · [JWT](./00-技术名词说明.md#JWT) · [edgeId](./00-技术名词说明.md#edgeId) · [Edge Manager](./00-技术名词说明.md#Edge Manager) · [Metadata](./00-技术名词说明.md#Metadata) · [Timedata](./00-技术名词说明.md#Timedata) · [InfluxDB](./00-技术名词说明.md#InfluxDB) · [timestampedData](./00-技术名词说明.md#timestampedData) · [断线补发](./00-技术名词说明.md#断线补发) · [Alerting](./00-技术名词说明.md#Alerting) · [多租户 SaaS](./00-技术名词说明.md#多租户 SaaS) · [B2B 接口](./00-技术名词说明.md#B2B 接口)

## 1. Backend 组成全景

```mermaid
graph TB
    subgraph EdgeSide["接入侧"]
        E["OpenEMS Edge<br/>Controller.Api.Backend"]
    end

    subgraph Gateway["接入网关进程（BackendEdgeApp）"]
        APP["Backend.Edge.App :8081<br/>apikey 认证<br/>连接聚合"]
    end

    subgraph Main["主进程（BackendApp）"]
        MGR["Edge Manager :8083<br/>JWT 认证 + 消息分发"]
        CORE["Core.JsonRpcRequestHandler<br/>请求路由"]
        TDM["Core.TimedataManager<br/>多时序库聚合"]
        META["Metadata<br/>Odoo / File"]
        ALERT["Alerting<br/>离线与故障告警"]
        UI["Ui.Websocket :8082"]
        B2BWS["B2B.Websocket :8076"]
        B2BREST["B2B.Rest :8075"]
    end

    subgraph Storage["存储"]
        INFLUX[("InfluxDB<br/>measurement: data / avg / max")]
        PG[("Postgres<br/>edge.device")]
        ODOO[("Odoo<br/>用户 / 角色 / 邮件")]
    end

    subgraph Client["客户端"]
        U["Angular UI"]
        T["第三方系统"]
    end

    E -->|WebSocket + Apikey| APP
    APP -->|WebSocket + JWT| MGR
    MGR --> TDM
    MGR --> META
    MGR --> ALERT
    MGR --> UI
    MGR --> CORE
    TDM --> INFLUX
    META --> PG
    META --> ODOO
    CORE --> B2BWS
    CORE --> B2BREST
    UI --> U
    B2BWS --> T
    B2BREST --> T
```

**为什么拆成两个进程**：Edge 在公网、用简单 apikey；主进程在内网、用短时 JWT。网关进程只做"认证 + 连接复用 + 汇总"，被攻破也拿不到主进程的密钥。

## 2. Edge 上线握手（两段式）

```mermaid
sequenceDiagram
    autonumber
    participant E as Edge<br/>Controller.Api.Backend
    participant APP as Backend.Edge.App :8081
    participant MGR as Edge.Manager :8083
    participant META as Metadata.Odoo
    participant UI as UI Websocket

    Note over E,APP: 第一段：Edge ↔ 网关
    E->>APP: WS 握手<br/>Header: Apikey / Instance-Id
    APP->>APP: authenticateApikey()
    APP->>META: 查 apikeysToEdgeIds 映射（来自 Odoo/Postgres）
    META-->>APP: edgeId
    alt apikey 无效
        APP-->>E: Close(POLICY_VALIDATION)
    else 认证通过
        APP->>APP: wsData.setEdgeId(edgeId)
    end

    Note over APP,MGR: 第二段：网关 ↔ 主进程
    APP->>MGR: WS 握手<br/>Authorization: Bearer JWT（HMAC256，5min）
    MGR->>MGR: SecretTokenVerifier.verify()
    MGR-->>APP: updateMetadataCache（apikey→edgeId 全量）
    MGR-->>APP: allSyncableEntries（静态配置同步）

    Note over E,MGR: 上线后
    E->>APP: edgeConfig 通知（组件清单）
    APP->>MGR: 转发
    MGR->>UI: 广播 EdgeConfigChanged
    E->>APP: timestampedData（全量通道值）
    APP->>MGR: 转发
    MGR->>MGR: announceOnline() → edge.setOnline(true)
```

### 数据上行的三种消息

| 消息 | 触发 | 内容 | 去向 |
|-|-|-|-|
| `timestampedData` | 每 Cycle 采集，值变化即发 | 变化的通道值 + 时间戳 | 时序库（`measurement=data`） |
| `aggregatedData` | 每 5 分钟 | 上一完整 5 分钟窗口的平均/最大 | `measurement=avg`、`measurement=max` |
| `connectedEdges` | 网关每 5 秒（有变化才发） | 在线 edge 列表 + 网关指标 | 在线状态 + `backend0/*` 指标 |

```mermaid
sequenceDiagram
    autonumber
    participant CYC as Cycle（Edge）
    participant SW as SendChannelValuesWorker
    participant APP as Backend.Edge.App
    participant MGR as Edge.Manager
    participant CACHE as EdgeCache
    participant DB as InfluxDB
    participant UI as UI Websocket

    CYC->>SW: AFTER_PROCESS_IMAGE → collectData()
    SW->>SW: 过滤 WRITE_ONLY / 低 persistencePriority
    SW->>SW: 与上次发送对比，只留变化值（300s 强制全量）
    SW->>APP: timestampedData
    APP->>MGR: 转发
    MGR->>CACHE: updateCurrentData()
    MGR->>DB: timedataManager.write(edgeId, data)
    MGR->>UI: sendSubscribedChannels → currentData 推送

    Note over SW: 每 5 分钟另起聚合任务
    SW->>APP: aggregatedData（随机延迟 0~4.5min 打散）
    APP->>MGR: 转发
    MGR->>DB: 写入 avg / max measurement
```

**断线补发**：`ResendHistoricDataWorker` 在重连后从 Edge 本地时序库取断线期间数据，用 `resendData` 补上，避免云端出现数据空洞。

## 3. InfluxDB 存储模型

一条数据点长这样（`TimedataInfluxDb.writeData()`）：

```
measurement = "data"
tags        = { edge: 123 }
fields      = { "ess0/Soc": 87, "meter0/ActivePower": -1250.0 }
time        = 1733011200000  (ms)
```

| 元素 | 含义 | 注意事项 |
|-|-|-|
| `measurement` | `data`（原始）/ `avg`（5min 均值）/ `max`（日最大值） | 可配置 |
| tag `edge` | 数字 Edge-ID | **edgeId 必须是数字**，否则跳过写入 |
| field key | `componentId/ChannelId` 字符串 | 即 `ChannelAddress` |
| field value | long / double / boolean / 可转数字的字符串 | 字符串不可转数字则丢弃 |
| precision | `data` 用 ms，`avg` 用 s | 写入精度影响查询粒度 |

**聚合库的设计**（`io.openems.backend.timedata.aggregatedinflux`）：

- AVG 点：每 5 分钟写入 `avg` measurement
- MAX 点：每天 **23:55 之后**，把当天最大值写入 `max` measurement（时间戳截断到 0 点）
- 目的：让 UI 查询"一年趋势"时不用扫全量原始点

## 4. UI 查询历史数据

```mermaid
sequenceDiagram
    autonumber
    participant UI as Angular UI
    participant UWS as Ui.Websocket
    participant RH as Core.EdgeRpcRequestHandler
    participant TDM as TimedataManager
    participant DB as InfluxDB

    UI->>UWS: edgeRpc { payload: queryHistoricTimeseriesData }
    UWS->>RH: handleRequest（虚拟线程池执行）
    RH->>RH: 识别为历史查询，不转发 Edge
    RH->>TDM: queryHistoricData(edgeId, from, to, channels, resolution)
    TDM->>DB: 依次查询各 Timedata 实现（缺失通道继续问下一个）
    DB-->>TDM: 表格数据
    TDM->>TDM: DbDataUtils.normalizeTable()（补齐时间轴、空值处理）
    TDM-->>RH: JsonrpcResponseSuccess
    RH-->>UWS: 响应
    UWS-->>UI: 响应（id 匹配 Promise）
    UI->>UI: AbstractHistoryChart.fillChart() 渲染
```

**为什么历史查询不转发给 Edge**：Edge 磁盘小、带宽有限，历史数据都在云端 InfluxDB 里；只有"实时值"才需要 Edge 参与。

## 5. Metadata：站点与用户的"档案库"

| 维度 | `metadata.odoo`（生产） | `metadata.file`（开发/单机） |
|-|-|-|
| Edge 来源 | Postgres `edge.device` 表 | 本地 JSON 文件 |
| apikey→edgeId | 内存 `EdgeCache`（支持千级站点） | 文件内映射 |
| 用户与角色 | Odoo `res.users` + 角色映射 | 固定 admin |
| 写回 | 周期批写 `is_online`/`lastmessage`/`sum_state` | 不回写 |
| 邮件 | Odoo 邮件模板 | 无 |
| 适用 | 多租户 SaaS | 本地开发 |

`UpdateMetadataCache.Notification` 是二者的统一出口：把"apikey → edgeId"全量映射推给网关进程，网关据此做认证，**认证过程不需要访问数据库**。

## 6. 告警业务

```mermaid
flowchart TD
    A["Edge 事件"] -->|ON_SET_ONLINE| B["Alerting 组件"]
    A -->|ON_SET_SUM_STATE| B
    B --> C{"配置启用了哪类告警？"}
    C -->|notifyOnOffline| D["OfflineEdgeHandler"]
    C -->|notifyOnSumStateChange| E["SumStateHandler"]
    D --> F["生成 Message<br/>id = edgeId（用于去重）"]
    E --> F
    F --> G["MessageScheduler<br/>PriorityQueue 按 notifyStamp 排序"]
    G --> H{"到点了，再校验实时状态"}
    H -->|仍离线/仍故障| I["Mailer.sendMail()<br/>Odoo 邮件模板"]
    H -->|已恢复| J["丢弃（不发误报）"]
    I --> K["tryReschedule()<br/>升级或重发"]
```

设计要点：

1. **去重**：同一 edge 只保留一条在队消息（`Map<id, Message>`）
2. **发送前二次校验**：排队期间恢复了就不发，避免"刚修好就收到告警"
3. **可升级**：`update()` 调整下次通知时间，支持"离线 1 小时 → 4 小时 → 1 天"的递进提醒
4. **异步**：固定 4 线程池，队列超 50 告警，绝不阻塞主流程

## 7. 对外接口一览

| 接口 | 端口 | 认证 | 能力 | 谁用 |
|-|-|-|-|-|
| `Ui.Websocket` | 8082 | Token / 密码 / OAuth | 全部 UI 功能：Edge 列表、订阅、历史、配置、用户设置 | 官方 UI |
| `Backend2Backend.Websocket` | 8076 | HTTP Basic | 订阅多站点实时值（2s 推送）、转发全部 edgeRpc | 第三方平台 |
| `Backend2Backend.Rest` | 8075 | HTTP Basic | 同步 JSON-RPC（无推送） | 简单脚本/集成 |
| `Backend.Edge.App` | 8081 | Apikey | Edge 接入 | Edge |

**UI 侧的请求分两类**：

- **订阅类**（`subscribeChannels` / `subscribeEdges`）：由 `UiWebsocketImpl.edgeSubscriptions` 维护 `edgeId → Set<WsData>`，Edge 每来一批数据就推给订阅者
- **请求类**：走 `Core.JsonRpcRequestHandler`，本地能答的就地答（历史数据、站点列表），需要 Edge 参与的用 `edgeRpc` 转发

## 8. Backend 开发注意事项

| 场景 | 注意点 |
|-|-|
| 新增 JSON-RPC 方法 | 在 `CoreJsonRpcRequestHandlerImpl` 注册，注意权限校验（是否要求已登录、是否要求 edge 属于该用户） |
| 新增时序库实现 | 实现 `Timedata` 接口，注意 `TimedataManager` 会按 `timedata_ids` 顺序调用全部实现 |
| 处理大数据量查询 | 用 `submitQueryRequest` 的虚拟线程池，别在主线程跑 |
| 修改 Influx schema | 会破坏历史数据兼容性，需评估迁移 |
| 多租户隔离 | 每个请求都要校验 `edgeId` 是否属于当前 user，`User` 的 `edgeIds` 是唯一依据 |

## 9. 本篇关键文件

| 文件 | 作用 |
|-|-|
| `io.openems.backend.edge.manager/.../OnNotification.java` | **所有 Edge 上行消息的唯一分发中心** |
| `io.openems.backend.edge.manager/.../EdgeManagerImpl.java` | Edge 注册表、JWT 校验、在线状态 |
| `io.openems.backend.edge.application/.../BackendEdgeServerApp.java` | 网关进程：apikey 段与 JWT 段的衔接 |
| `io.openems.edge.controller.api.backend/.../SendChannelValuesWorker.java` | 上行策略：增量 / 300s 全量 / 5min 聚合 |
| `io.openems.backend.core/.../jsonrpcrequesthandler/EdgeRpcRequestHandler.java` | UI→Edge 请求的分流 |
| `io.openems.backend.core/.../timedatamanager/TimedataManagerImpl.java` | 多时序库聚合读写 |
| `io.openems.backend.timedata.influx/.../TimedataInfluxDb.java` | Influx 写入 schema 的唯一真相 |
| `io.openems.backend.uiwebsocket/.../OnRequest.java` | UI 全部 JSON-RPC 方法与限流 |
| `io.openems.backend.metadata.odoo/.../MetadataOdoo.java` | Edge/User 缓存、Postgres + Odoo 双写 |
| `io.openems.backend.alerting/.../Alerting.java` | 告警 Handler 注册与事件路由 |
