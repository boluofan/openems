# 06 · UI 前端与端到端场景

> **重要前提：`ui/` 已从本仓库整体删除（2026-12-01）。** 本篇保留下来，是为了说明**上游 UI 的行为契约**——前端自研时，你需要对齐的协议、订阅链路、状态机都在这里。文中所有 `ui/src/...` 路径均指上游代码，可用 `git show 17793cf23a:ui/...` 只读查看，**不得复制进自研前端**（AGPL-3.0 传染）。
>
> 前面几篇是"分部件"，这一篇把它们串成**用户真实经历的流程**。
>
> **本篇讲"上游 UI 的行为契约"，自研前端的落地方案（双端架构、登录授权、部署）见 [10 · 自研前端与登录授权方案](./10-custom-ui-and-auth.md)。** 两篇配合：本篇回答"协议要求怎么走"，10 篇回答"我们的前端怎么做"。
> **本篇关键术语**（点击跳到 [00 技术名词说明](./00-技术名词说明.md)）：[UI](./00-技术名词说明.md#UI) · [行为契约](./00-技术名词说明.md#行为契约) · [JSON-RPC](./00-技术名词说明.md#JSON-RPC) · [WebSocket](./00-技术名词说明.md#WebSocket) · [edgeRpc](./00-技术名词说明.md#edgeRpc) · [Angular](./00-技术名词说明.md#Angular) · [_sum/State](./00-技术名词说明.md#_sum/State) · [甘特图](./00-技术名词说明.md#甘特图)

## 1. UI 架构：三层结构

```mermaid
graph TD
    subgraph Shell["应用外壳"]
        APP["AppComponent<br/>ion-app / 头部 / 底部导航 / Toast"]
        ROUTE["AppRoutingModule<br/>login · overview · device/:edgeId"]
    end

    subgraph Feature["业务功能"]
        IDX["index/<br/>登录 + 电站列表"]
        EDGE["edge/<br/>live · history · settings · schedule"]
        USER["user/<br/>个人设置 · 主题"]
    end

    subgraph Shared["共享层"]
        WS["Websocket 服务<br/>连接/重连/认证/分派"]
        WD["WsData<br/>UUID → Promise 匹配"]
        MODEL["Edge / EdgeConfig<br/>Component / Channel 模型"]
        DS["DataService<br/>currentValue signal"]
        CHART["AbstractHistoryChart<br/>图表基类"]
        FORMLY["AbstractFormlyComponent<br/>表单基类"]
        JRP["jsonrpc/<br/>请求/响应/通知类"]
    end

    subgraph Theme["主题层"]
        TH["src/themes/openems/<br/>环境、图标、样式变量"]
    end

    SHELL --> Feature
    Feature --> Shared
    Shared --> JRP
    Theme -.->|构建期替换| Shell
```

**关键设计**：`DataService` 是抽象类，`/live` 路由下提供 `LiveDataService`（实时订阅），`/history` 下提供 `HistoryDataService`（历史查询）。同一批组件在两种模式下复用，只是数据来源不同——这是 UI 代码量能控制住的原因。

## 2. 连接状态机（所有 UI 功能的前置条件）

```mermaid
stateDiagram-v2
    [*] --> WEBSOCKET_NOT_YET_CONNECTED
    WEBSOCKET_NOT_YET_CONNECTED --> WEBSOCKET_CONNECTING: 调用 connect
    WEBSOCKET_CONNECTING --> WEBSOCKET_CONNECTED: socket open
    WEBSOCKET_CONNECTING --> WEBSOCKET_NOT_YET_CONNECTED: 失败后 1s 重试
    WEBSOCKET_CONNECTED --> AUTHENTICATED: 有 token 自动登录<br/>或用户输密码
    WEBSOCKET_CONNECTED --> NOT_AUTHENTICATED: 无 token
    NOT_AUTHENTICATED --> AUTHENTICATED: 登录成功
    AUTHENTICATED --> EDGE_SELECTED: 进入设备路由
    EDGE_SELECTED --> EDGE_SUBSCRIBED: subscribeEdges 完成
    EDGE_SUBSCRIBED --> AUTHENTICATED: 返回电站列表
    AUTHENTICATED --> WEBSOCKET_CONNECTING: 连接断开
```

每个请求都声明自己的**最低状态**（`AbstractJsonrpcRequest.requiredState`），`JsonrpcRequestStateHandler` 会在发送前自动补齐（重连 → 认证 → 选 Edge → 订阅）。所以业务代码不用关心"现在连上没有"。

## 3. 三条核心数据链路

### 3.1 实时值链路（每 1 秒级推送）

```mermaid
sequenceDiagram
    autonumber
    participant B as Backend
    participant WS as Websocket
    participant ED as Edge 模型
    participant LDS as LiveDataService
    participant DS as DataService（signal）
    participant C as 页面组件

    B-->>WS: notification edgeRpc{payload: currentData}
    WS->>WS: handleEdgeRpcNotification()<br/>校验 edgeId 与当前 Edge 一致
    WS->>ED: handleCurrentDataNotification()
    ED->>ED: currentData.next(new CurrentData(params))<br/>（BehaviorSubject，含 summary 计算）
    ED-->>LDS: 订阅回调
    LDS->>DS: currentValue.set({ allComponents })
    DS-->>C: Angular effect() 触发
    C->>C: onCurrentData() / 更新 formly 视图 / 刷新图表标注
```

**注意**：`currentData` 是 `BehaviorSubject`，新订阅者会立刻收到最后一个值——所以切页面时不会白屏等 1 秒。

### 3.2 历史查询链路

```mermaid
sequenceDiagram
    autonumber
    participant U as 用户
    participant P as Pickdate 组件
    participant S as Service
    participant CH as AbstractHistoryChart
    participant B as Backend

    U->>P: 选择"最近 7 天"
    P->>S: historyPeriod.next(new HistoryPeriod(from, to))
    S-->>CH: 订阅触发 updateChart()
    CH->>CH: calculateResolution(from, to) → 选 5min/1h/1d
    CH->>B: queryHistoricTimeseriesData（edgeRpc）
    B-->>CH: 时序表格
    CH->>CH: fillChart() → Chart.js 渲染
    Note over S: 500ms 内的相同请求会合并；<br/>响应 id 不匹配则丢弃（防过期）
```

### 3.3 配置下发链路

```mermaid
sequenceDiagram
    autonumber
    participant U as 用户
    participant F as Formly 表单
    participant E as Edge 模型
    participant WS as Websocket
    participant B as Backend
    participant CM as Edge ComponentManager
    participant CP as 组件

    U->>F: 修改"最大充电功率"
    F->>F: 仅收集 dirty 字段
    F->>E: updateComponentConfig(componentId, properties)
    E->>WS: sendStateFullRequest(UpdateComponentConfigRequest)
    WS->>B: edgeRpc
    B->>CM: 转发到 Edge
    CM->>CM: 写 ConfigAdmin 文件
    CM->>CP: 销毁实例 → 用新配置重建
    CP-->>CM: 组件重新激活
    CM-->>B: 成功
    B-->>WS: 响应
    WS-->>E: Promise resolve
    E-->>F: Toast + markAsPristine
    Note over CP: 下个 Cycle 起按新参数运行
```

## 4. 端到端场景一：早上打开 App 看电站状态

```mermaid
sequenceDiagram
    autonumber
    participant U as 用户
    participant UI as Angular
    participant BW as Backend UI WS
    participant META as Metadata
    participant EM as Edge Manager
    participant ED as Edge

    U->>UI: 打开 App
    UI->>BW: 连接 + authenticateWithToken（cookie）
    BW->>META: 校验 token → User（含可访问 edgeIds）
    META-->>BW: 用户与站点列表
    BW-->>UI: AuthenticatedResponse
    UI->>BW: getEdgesRequest
    BW-->>UI: 站点列表（含在线状态、sumState）
    U->>UI: 点进某个电站
    UI->>BW: getEdgeRequest / subscribeEdgesRequest
    BW-->>UI: Edge 基本信息 + 标记订阅
    ED-->>BW: （持续）timestampedData
    BW-->>UI: currentData 推送
    UI->>UI: 首页卡片显示 SOC / 光伏 / 负荷 / 电网
    Note over UI: 5 秒检查一次 lastUpdated，<br/>超 20 秒显示"下拉刷新"
```

## 5. 端到端场景二：储能按电价自动充放电（最完整的业务闭环）

```mermaid
sequenceDiagram
    autonumber
    participant P as 预测器
    participant T as 电价服务
    participant O as 优化器
    participant C as TOU 控制器
    participant E as ESS
    participant M as 电表
    participant B as Backend
    participant UI as UI

    Note over O: 每 15 分钟（新季度前 5s）
    O->>P: 负荷 / 发电预测
    O->>T: 未来 24h 电价
    O->>O: 遗传算法求解 → 计划表
    O->>C: applySchedule()（写入 TreeMap）

    loop 每 1 秒
        M->>C: 电网功率 / 负荷功率（通道）
        E->>C: 当前 SOC / 可充放电功率
        C->>C: getCurrentPeriod() → 当前 Mode
        C->>C: 计算 setPoint（含防峰值、软限值）
        C->>E: setActivePowerEqualsWithFilter(setPoint)
        E->>E: EssPower 分配 → 逆变器执行
    end

    E-->>B: 通道值上行（SOC、功率、StateMachine）
    O-->>B: ScheduleUpdate（计划甘特图）
    B-->>UI: currentData + schedule
    UI->>UI: 展示"当前：谷电充电中"、未来计划曲线
```

**这条链路串起了 4 篇文档**：预测（本篇 04）→ 调度（04）→ 设备控制（03）→ 数据上云与展示（05/06）。

## 6. 端到端场景三：设备通信中断 → 用户收到告警

```mermaid
sequenceDiagram
    autonumber
    participant DEV as Modbus 设备
    participant BR as Modbus 桥接
    participant CMP as 组件
    participant SUM as Sum
    participant B as Backend
    participant AL as Alerting
    participant UI as UI
    participant MAIL as 邮件

    DEV--xBR: 连续 3 次无响应
    BR->>CMP: COMMUNICATION_FAILED = true
    CMP->>CMP: 通道 Level.FAULT 置位
    CMP->>SUM: 汇总到 _sum/State = FAULT
    SUM-->>B: 上行 sum_state 变化
    B->>AL: 事件 ON_SET_SUM_STATE
    AL->>AL: SumStateHandler 生成消息（去重）
    AL->>AL: 排队，到点前二次校验
    AL->>MAIL: 发邮件（Odoo 模板）
    B-->>UI: currentData（sum state = FAULT）
    UI->>UI: 顶部状态灯变红 + 组件页显示故障通道
    Note over DEV,BR: 恢复后：状态通道复位 →<br/>邮件不再升级，UI 自动恢复绿色
```

## 7. 端到端场景四：安装一个新组件（AppManager）

OAST 里的"App Center"不是简单表单，而是一套**声明式安装编排**：

```mermaid
flowchart TD
    A["UI: 选择一个 App<br/>（如 '光伏自消费'）"] --> B["GetAppAssistant<br/>返回需要用户填的参数"]
    B --> C["用户填写 → SubmitAppCenterRequest"]
    C --> D["AppManagerImpl 校验参数"]
    D --> E["AppInstallWorker<br/>按 App 定义的组件清单逐个创建"]
    E --> F{"依赖顺序"}
    F -->|先| G["createComponentConfig<br/>（电表/逆变器）"]
    F -->|后| H["createComponentConfig<br/>（控制器，引用前面的 ID）"]
    G --> I["写入 ConfigAdmin → 组件激活"]
    H --> I
    I --> J["AppSynchronizeWorker<br/>校验实际配置与期望一致"]
    J --> K["返回安装结果 → UI 刷新组件树"]
```

要点：**App 只是"批量创建组件"的模板**，没有引入新的运行时机制——这也是为什么它能在现场低配设备上跑。

## 8. UI 开发注意事项

| 场景 | 注意点 |
|-|-|
| 新增页面 | 在 `app-routing.module.ts` 注册；带 `componentId` 的页面放 `navigation-routing` 下 |
| 订阅通道 | 用 `edge.subscribeChannels(ws, id, [...])`，**同 id 的订阅会合并**，别每次渲染都发新请求 |
| 新文案 | 必须加到全部 9 个语言文件（cz/de/en/es/fr/ja/lt/nl/sv），否则静默回退英文 |
| 新图表 | 继承 `AbstractHistoryChart`，实现 `getChartData()`；分辨率由基类算 |
| 新表单 | 优先用 `AbstractFormlyComponent`，自动处理实时值刷新与 dirty 提交 |
| 请求乱序 | 历史查询用 `activeQueryData === response.id` 丢弃过期响应 |
| 主题/品牌 | 放 `src/themes/<oem>/`，不要硬编码在业务代码里 |

## 9. 本篇关键文件

| 文件 | 作用 |
|-|-|
| `ui/src/app/app-routing.module.ts` | 全部路由拓扑 |
| `ui/src/app/shared/service/websocket.ts` | 建连、1s 重连、消息分派、状态机 |
| `ui/src/app/shared/service/wsdata.ts` | UUID → Promise 的请求匹配 |
| `ui/src/app/shared/components/edge/edge.ts` | `currentData` / `config` 两个 BehaviorSubject |
| `ui/src/app/shared/components/edge/edgeconfig.ts` | 配置 → 组件/通道/工厂模型 |
| `ui/src/app/edge/live/livedataservice.ts` | 实时值 → signal |
| `ui/src/app/shared/components/chart/abstracthistorychart.ts` | 历史查询 + 渲染主流程 |
| `ui/src/app/shared/components/shared/oe-formly-component.ts` | 表单视图 → `updateComponentConfig` |
| `ui/src/themes/openems/` | 主题与 OEM 定制 |
