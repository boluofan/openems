# 07 · 代码阅读地图

> 不按目录从头读（5654 个 Java 文件，读不完），按**目标**找入口。
> **本篇关键术语**（点击跳到 [00 技术名词说明](./00-技术名词说明.md)）：[Cycle](./00-技术名词说明.md#Cycle) · [Channel](./00-技术名词说明.md#Channel) · [Nature](./00-技术名词说明.md#Nature) · [ESS](./00-技术名词说明.md#ESS) · [EVCS](./00-技术名词说明.md#Evcs) · [SoC](./00-技术名词说明.md#SoC) · [TOU](./00-技术名词说明.md#TOU) · [GOC](./00-技术名词说明.md#GOC) · [OSGi](./00-技术名词说明.md#OSGi) · [bundle](./00-技术名词说明.md#bundle) · [Modbus](./00-技术名词说明.md#Modbus) · [Webconsole](./00-技术名词说明.md#Webconsole)

## 1. 目录速查

| 目录 | 是什么 | 什么时候去 |
|-|-|-|
| `io.openems.common/` | 跨端公共库：JSON-RPC、类型、工具、异常、OEM | 写 RPC、用工具类、找枚举 |
| `io.openems.edge.common/` | Edge 内核基础：Channel、Doc、组件基类、状态机、测试工具 | 写组件、写测试、搞不懂通道 |
| `io.openems.edge.core/` | Edge 运行时：Cycle、ComponentManager、Sum、Meta、AppManager、PredictorManager、TariffManager | 改运行时行为、加全局服务 |
| `io.openems.edge.<xxx>.api/` | 能力接口（nature） | 加新设备前先看要实现哪个接口 |
| `io.openems.edge.<类别>.<厂商>/` | 具体设备驱动（meter/battery/batteryinverter/evcs/evse/io/…） | 对接硬件 |
| `io.openems.edge.controller.<类型>/` | 控制算法 | 改控制策略 |
| `io.openems.edge.scheduler.*/` | 控制器执行顺序 | 调整执行次序 |
| `io.openems.edge.energy/` + `.energy.api/` | 能源调度优化 | 改优化算法/约束 |
| `io.openems.edge.predictor.*/` | 负荷/发电预测 | 改预测模型 |
| `io.openems.edge.timeofusertariff.*/` | 电价获取 | 接入新电价源 |
| `io.openems.edge.timedata.*/` | Edge 本地时序存储（rrd4j/influxdb） | 断线补发、本地历史 |
| `io.openems.edge.bridge.*/` | 协议桥（modbus/mqtt/http/onewire） | 加协议、调通信参数 |
| `io.openems.backend.*/` | 云端 | 改数据入库、接口、告警 |
| `io.openems.edge.application/` | EdgeApp.bndrun（决定哪些 bundle 被打包） | 新 bundle 不生效时 |
| `cnf/` | bnd/checkstyle/formatter 配置 | 构建、格式、依赖 |
| `ui/` | Angular 前端 | 改页面 |
| `tools/` | docker、集成测试、发布脚本 | 本地跑起来、出包 |

## 2. 按目标找入口

| 我想… | 从这里开始读 | 然后看 |
|-|-|-|
| 理解整体怎么跑起来 | `io.openems.edge.core/.../cycle/CycleWorker.java` | `CycleImpl` → `Scheduler` → 任一控制器 `run()` |
| 对接一台新设备 | 找一个同协议同类设备，如 `io.openems.edge.meter.socomec` | `Config` → `Impl` → `bnd.bnd` → `readme.adoc` |
| 写一个新控制器 | `io.openems.edge.controller.ess.balancing`（最短最清晰） | `ControllerEssBalancingImpl` + `MyConfig` + `BalancingImplTest` |
| 搞懂储能怎么被控制 | `ManagedSymmetricEss` | `ess.core/power/PowerDistributionHandler` → `ess.generic.symmetric` |
| 搞懂充电桩 | `io.openems.edge.evcs.api/.../Evcs.java` | `evcs.keba` → `evcs.cluster` |
| 改优化策略 | `io.openems.edge.energy/.../optimizer/Optimizer.java` | `Simulator` → `EnergyFlow` → `controller.ess.timeofusetariff/EnergyScheduler` |
| 接入新电价源 | `io.openems.edge.timeofusertariff.awattar`（旧式）或 `...spottariff`（新式） | `TariffManagerImpl` 的 provider 选择逻辑 |
| 改数据入库 | `io.openems.backend.timedata.influx/.../TimedataInfluxDb.java` | `SendChannelValuesWorker`（上游）→ UI 查询（下游） |
| 加一个 RPC 方法 | `io.openems.common/.../jsonrpc/request/` 建类 | 后端 `CoreJsonRpcRequestHandlerImpl`；Edge 侧 `ComponentJsonApi` |
| 加一个页面 | `ui/src/app/app-routing.module.ts` | `edge/live/...` 找一个相似页面 → `AbstractFormlyComponent` |
| 本地跑起来 | `tools/docker/`、`README.md`、Gitpod | `io.openems.edge.application/EdgeApp.bndrun` |

## 3. 五个常见改造任务的动手路径

### 任务 A：新增一台 Modbus 电表

```mermaid
flowchart LR
    A["1. 复制同类 bundle<br/>meter.socomec → meter.newvendor"] --> B["2. 改 bnd.bnd<br/>Bundle-Name / -buildpath"]
    B --> C["3. 改 Config<br/>IP / Port / UnitId / id"]
    C --> D["4. 改 Impl<br/>defineModbusProtocol() 寄存器表"]
    D --> E["5. 改 readme.adoc"]
    E --> F["6. 写 test/...Test.java<br/>用 Dummy 数据验通道"]
    F --> G["7. gradlew :bundle:test checkstyleMain"]
    G --> H["8. tools/prepare-commit.sh<br/>自动加入 bndrun 并 resolve"]
```

必查清单：`bnd.bnd` 的 `-buildpath` 要包含 `io.openems.edge.meter.api`、`io.openems.edge.bridge.modbus`、`io.openems.edge.common`；实现类要 `implements ElectricityMeter, OpenemsComponent` 及父接口。

### 任务 B：新增一个控制器

```mermaid
flowchart TD
    A["1. 确定它属于哪类<br/>Controller（ESS/EVCS/IO/通用）"] --> B["2. 复制 controller.ess.balancing"]
    B --> C["3. Config：@ObjectClassDefinition<br/>id/alias/enabled + 业务参数"]
    C --> D["4. Impl：@Component + @Designate<br/>@Reference 注入 ess/meter"]
    D --> E["5. run() 里：读通道 → 算 → 写 setNextWrite"]
    E --> F["6. MyConfig（test 目录）+ Test<br/>ControllerTest + TestCase input/output"]
    F --> G["7. 决定它在 Scheduler 里的位置"]
```

**run() 写法三原则**：不阻塞、不抛未捕获异常、不直接操作设备对象。

### 任务 C：接入一个新的电价 API

1. 复制 `io.openems.edge.timeofusertariff.awattar`
2. `Config` 里放 API URL / token / zone
3. `Impl` 实现 `TimeOfUseTariff`，返回 `TimeOfUsePrices`（15 分钟一格，单位 元/MWh）
4. 失败时**保留旧价格**，只改状态通道
5. 保证 `TariffManager` 能按 `tariff_ids` 顺序选中它

### 任务 D：加一个全局告警规则

1. 在 Edge 侧定义一个 `StateChannel`（`Level.WARNING/FAULT`）
2. 在组件 `run()` 或事件回调里根据条件置位
3. 它会自动汇总到 `_sum/State`，云端 `SumStateHandler` 负责发邮件
4. 若需要独立通知渠道，在 `io.openems.backend.alerting` 新增 `Handler`

### 任务 E：给 UI 加一个新图表

1. 在 `edge/history/` 下找结构相同的图（如 `common/grid`）
2. 继承 `AbstractHistoryChart`，实现 `getChartData()` 返回输入通道与计算函数
3. 在 `history(customHeaders)` 路由与 `navigation` 里注册
4. 新文案补齐 9 个语言文件

## 4. 调试手段

| 手段 | 怎么做 | 适用 |
|-|-|-|
| Cycle 日志 | `CycleLogVerbosity` 调到 COMPONENTS/CONTROLLERS | 定位某个控制器耗时或报错 |
| `DEBUG_*` 通道 | 控制器/驱动的写通道都有镜像 | 看"到底下发了什么" |
| Web Console | 访问 Edge 的 `:8080/system/console`（Felix） | 看组件状态、配置、bundle |
| 系统日志 | UI → 设置 → 系统日志（`SystemLogNotification`） | 现场无需 SSH |
| 状态通道 | `_sum/State` + 组件级 `Level` 通道 | 快速判断故障类别 |
| Modbus 调试 | 桥接 `logVerbosity` 调 DEBUG | 看收发报文 |
| 时序回溯 | 云端 InfluxDB 按 `edge` tag 查 | 复盘某时刻发生了什么 |

## 5. 术语表

| 术语 | 全称/含义 | 备注 |
|-|-|-|
| Cycle | 运行周期（默认 1s） | Edge 的心跳 |
| Channel | 数据通道 | 组件间唯一通信方式 |
| Nature | 设备能力接口 | 如 `ManagedSymmetricEss` |
| ESS | Energy Storage System 储能系统 | `ess.*` bundle |
| EVCS | Electric Vehicle Charging Station 充电桩 | 交流/直流桩 |
| EVSE | Electric Vehicle Supply Equipment 供电设备 | 新一代抽象，比 EVCS 更细 |
| SoC | State of Charge 荷电状态 | 0~100% |
| SoH | State of Health 健康度 | 电池老化程度 |
| TOU | Time of Use 分时电价 | `timeofusertariff.*` |
| GOC | Global Optimization Context | 一次优化的全局输入 |
| ESH | Energy Schedule Handler | 控制器与优化器的契约 |
| Balancing | 零电网交换控制 | 让电网功率趋近 0 |
| Peak Shaving | 削峰 | 限制最大需量 |
| Curtailment | 弃光/限功率 | 防逆流、防超容 |
| Grid Limit | 电网接入限值 | `Meta` 组件配置 |
| AppManager | 组件安装编排器 | UI 的 "App Center" |

## 6. 建议的 3 天速通路线

| 时间 | 做什么 | 产出 |
|-|-|-|
| 第 1 天上午 | 读 [01](./01-architecture-overview.md) + [02](./02-edge-runtime.md)，跑起 Docker demo | 能在 UI 上看到模拟数据 |
| 第 1 天下午 | 读 [03](./03-device-and-control.md)，跟一遍 `controller.ess.balancing` 的 run() 与测试 | 能解释"为什么设 6000W" |
| 第 2 天上午 | 读 [04](./04-energy-scheduling.md)，看一次 `ScheduleUpdate` 在 UI 上的甘特图 | 能解释优化器在优化什么 |
| 第 2 天下午 | 读 [05](./05-backend.md)，用 Influx 查一条曲线 | 能追一条数据从设备到 UI |
| 第 3 天 | 读 [06](./06-ui-and-scenarios.md)，动手改一个小功能（如加一个 DEBUG 通道并显示） | 打通端到端改动 |

## 7. 容易浪费时间的地方

| 行为 | 为什么浪费时间 | 更好的做法 |
|-|-|-|
| 从 `io.openems.common` 开始读工具类 | 几千个方法，读完也记不住 | 用到哪个查哪个 |
| 想搞清所有 213 个 edge bundle | 大多数是厂商驱动，结构完全一样 | 只读同类的 1~2 个代表 |
| 直接改 `bnd.bnd` 后跑全量 build | 单次全量构建很慢 | 先单 bundle `:xxx:test` |
| 在 `run()` 里加日志调试 | 每秒刷屏，且影响周期 | 用 DEBUG 通道 + 状态通道 |
| 忽略 Scheduler 顺序 | 控制器互相覆盖，现象诡异 | 先确认 `FixedOrder` 列表 |
