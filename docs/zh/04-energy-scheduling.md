# 04 · 能源调度与电价预测

> 这是 OpenEMS 里"最像算法"的部分：**离线用遗传算法算出一条未来 1~2 天的充放电计划，在线每秒照着执行**。
> **本篇关键术语**（点击跳到 [00 技术名词说明](./00-技术名词说明.md)）：[能源调度](./00-技术名词说明.md#能源调度) · [遗传算法](./00-技术名词说明.md#遗传算法) · [Optimizer](./00-技术名词说明.md#Optimizer) · [GOC](./00-技术名词说明.md#GOC) · [ESH](./00-技术名词说明.md#ESH) · [Periods](./00-技术名词说明.md#Periods) · [96 点预测](./00-技术名词说明.md#96 点预测) · [Predictor](./00-技术名词说明.md#Predictor) · [TOU](./00-技术名词说明.md#TOU) · [峰谷电价](./00-技术名词说明.md#峰谷电价) · [Mode](./00-技术名词说明.md#Mode) · [甘特图](./00-技术名词说明.md#甘特图) · [需量管理](./00-技术名词说明.md#需量管理)

## 1. 全链路：谁在什么时候算、算什么

```mermaid
flowchart TB
    subgraph Input["输入（每季度重新采集）"]
        P1["预测器<br/>负荷曲线 / 发电曲线"]
        P2["电价服务<br/>购电/售电日前价格"]
        P3["Sum 组件<br/>ESS 容量·SOC·最大功率"]
        P4["Meta 组件<br/>电网购售电上限"]
    end

    subgraph Optimize["优化（异步线程，每 15 分钟）"]
        GB["GocBuilder<br/>装配 GlobalOptimizationContext"] --> PER["Periods<br/>前 6h 按 15min，之后按 1h"]
        PER --> SIM["Simulator<br/>Jenetics 遗传算法"]
        SIM --> RES["SimulationResult<br/>每周期的最优 Mode + 能量流"]
    end

    subgraph Apply["下发"]
        RES --> AS["EnergyScheduleHandler.applySchedule()<br/>写回每个控制器的计划表"]
        AS --> UI["ScheduleUpdate<br/>推送 UI 甘特图"]
    end

    subgraph Run["在线执行（每 1 秒）"]
        AS --> CP["控制器 run()<br/>getCurrentPeriod()"]
        CP --> SP["计算功率设定值<br/>含峰值/软限值裁剪"]
        SP --> ESS["ess.setActivePowerEqualsWithFilter()"]
    end

    P1 --> GB
    P2 --> GB
    P3 --> GB
    P4 --> GB
```

**核心设计思想**：把"想"和"做"彻底分开。

- 想（优化）：耗时几百毫秒到几秒，放在独立线程池，允许失败重试
- 做（执行）：每 1 秒只查一次表，纯查表 O(1)，绝不阻塞 Cycle

## 2. 一次优化运行的完整时序

```mermaid
sequenceDiagram
    autonumber
    participant T as 触发器
    participant O as Optimizer
    participant GB as GocBuilder
    participant PM as PredictorManager
    participant TM as TariffManager
    participant S as Simulator（GA）
    participant ESH as EnergyScheduleHandler
    participant C as 控制器

    T->>O: restartOptimization(reason, optimizeCurrentPeriod)
    Note over T,O: 触发源：组件激活 / 新季度前 5s /<br/>组件增删 / 控制器主动请求 / 上次失败 30s 后
    O->>O: cancel 当前 token + 取消已排任务
    O->>O: calculateAdjustedDelay()（避开季度末 35s）
    O->>O: setState(REOPTIMIZING_CURRENT 或 OPTIMIZING_FUTURE)
    O->>GB: build()
    GB->>PM: getPrediction(_sum/UnmanagedConsumptionActivePower)
    PM-->>GB: 96 点负荷预测
    GB->>PM: getPrediction(_sum/ProductionActivePower)
    PM-->>GB: 96 点发电预测
    GB->>TM: getGridBuyDayAheadPrices / getGridSellDayAheadPrices
    TM-->>GB: 15min 粒度价格表
    GB-->>O: GlobalOptimizationContext（含 Periods）
    O->>S: new Simulator(goc).runOptimization()
    loop 每 30 秒发布一次中间结果
        S->>S: 遗传算法迭代（种群 300，精英+锦标赛）
        S-->>O: INTERMEDIATE 结果
        O->>ESH: applySchedule()
    end
    S-->>O: FINAL 结果
    O->>ESH: applySchedule()
    O->>O: setState(OPTIMIZED)
    ESH-->>C: 计划表可读（TreeMap）
    C->>C: 下一周期 run() 读 getCurrentPeriod()
```

### 优化状态机

```mermaid
stateDiagram-v2
    [*] --> INACTIVE
    INACTIVE --> REOPTIMIZING_CURRENT: activate（要重算当前季度）
    INACTIVE --> OPTIMIZING_FUTURE: 新季度到来（当前季度已固定）
    REOPTIMIZING_CURRENT --> OPTIMIZING_FUTURE: 发布中间结果
    OPTIMIZING_FUTURE --> OPTIMIZED: FINAL 结果
    OPTIMIZED --> OPTIMIZING_FUTURE: 新季度开始
    OPTIMIZED --> REOPTIMIZING_CURRENT: 控制器请求重算当前季度
    OPTIMIZING_FUTURE --> REOPTIMIZING_CURRENT: 同上
    OPTIMIZING_FUTURE --> OPTIMIZING_FUTURE: 失败后 30s 重试
```

> 关键细节：`OPTIMIZED` 之后，**当前季度（第一个周期）被锁定**，GA 只优化未来周期。否则每次都重算当前周期会导致设定值抖动。

## 3. 输入是怎么装配的（GocBuilder）

```mermaid
flowchart TD
    A["now → roundDownToQuarter()"] --> B["startTime"]
    C["四条曲线的最晚时间"] --> D["endTime"]
    B --> E["PeriodsBuilder"]
    D --> E

    E --> F["0~6h：15 分钟周期（24 个）"]
    E --> G["6h 之后：1 小时周期"]

    H["负荷预测 → convertPowerToEnergy"] --> I["PeriodData.consumption<br/>actual + riskAdjusted"]
    J["发电预测 → convertPowerToEnergy"] --> K["PeriodData.production"]
    L["购电价格"] --> M["Price(actual, normalized, positiveShifted)"]
    N["售电价格"] --> M

    F --> O["GlobalOptimizationContext"]
    G --> O
    I --> O
    K --> O
    M --> O
    P["Sum: capacity / soc / maxChargePower"] --> O
    Q["Meta: gridLimit（含 JSCalendar 软限值）"] --> O
```

两个容易被忽略的设计：

| 设计 | 原因 |
|-|-|
| 前 6 小时用 15 分钟粒度、之后用 1 小时 | 近期需要精确，远期只需趋势；把决策变量从 192 降到 ~66，GA 才跑得动 |
| 价格做 `positiveShift` 平移 | 负电价时，"什么都不做 = 0 成本"会被误判为最优，平移后"用电反而赚钱"能被正确表达 |
| 负荷做风险调整 `1 + 0.2·p³` | 预测偏差大时保守一些，避免 SOC 见底 |

## 4. 算法：其实不是线性规划，是遗传算法

很多人第一反应是"这就是个 LP/MILP"。实际实现用的是 **Jenetics 遗传算法**（`io.openems.wrapper` 里有 OSGi 包装），原因很实在：**约束非线性、目标函数分段、还带软惩罚，LP 建模成本高且容易无解**。

| 参数 | 值 | 含义 |
|-|-|-|
| 基因 | `IntegerChromosome(0..组合数)` | 每个周期选一种 Mode 组合 |
| 种群 | 300 | 平衡质量与耗时 |
| 选择 | Elite + Tournament | 保留最优 + 锦标赛竞争 |
| 变异 | Mutator 0.05 + ShiftMutator 0.2 | 单点变异 + 时段平移（把充电窗口整体挪动） |
| 交叉 | SinglePointCrossover 0.2 | |
| 终止 | `bySteadyFitness(500)` | 连续 500 代无提升即停 |
| 并行 | `CPU-1` 线程池，最低优先级 | 不抢占 Cycle 的 CPU |

### 单周期仿真：四步循环

```mermaid
flowchart LR
    A["① 构造可行域<br/>EnergyFlow.Model.from()<br/>ESS 功率/容量、电网上下限"] --> B["② 施加每个 Mode<br/>commitEss / commitGrid<br/>addManagedConsumption"]
    B --> C["③ ef.solve()<br/>得到本周期能量流"]
    C --> D["④ 评估<br/>成本/收益/软约束"]
    D --> E["⑤ 递推 SOC<br/>calculateInitialEnergy()"]
    E --> A
```

### 目标函数是"字典序"，不是加权求和

```
1. hardConstraintViolations        越少越好（硬约束：SOC 越界、超电网限值、满电还充电）
2. 自定义约束（如"目标时刻必须满电"）
3. gridBuyCostScore                越低越好（购电成本，含 1.17 效率惩罚）
4. gridBuyEnergyWh                 越低越好（同等成本下少买电）
5. 自定义约束（售电相关）
6. gridSellRevenueScore            越高越好
7. gridSellEnergyWh                越高越好
8. modePreferencePenalty           越低越好（避免频繁切换 Mode）
9. softConstraintViolations        越低越好（切换次数、模式偏好）
```

**为什么用字典序**：加权求和需要"1 元 = 多少 Wh"这种拍脑袋的换算；字典序表达的是"先保证不越界，再省钱，再平滑"，业务语义更清晰，也不会因为量纲差异导致某个目标被淹没。

## 5. Mode：控制器的"可选动作"

调度不是直接算"功率 = 3500W"，而是让每个控制器提供若干**语义化动作**，由算法选择：

| Mode（以 TimeOfUseTariff 为例） | 含义 | 能量流影响 |
|-|-|-|
| `BALANCING` | 零电网交换（自平衡） | 储能吸收全部波动 |
| `CHARGE_GRID` | 从电网充电 | 增加购电，提升 SOC |
| `DISCHARGE_GRID` | 放电上网 | 增加售电，降低 SOC |
| `DELAY_CHARGE` | 推迟充电（等更便宜的电价） | 约束充电时段 |
| `LIMIT_CHARGE` | 限制充电功率（防逆流/防超容） | 上限约束 |
| `DELAY_DISCHARGE` | 推迟放电（等更高电价） | 约束放电时段 |
| `DISCHARGE_CONSUMPTION` | 只供本地负荷，不上网 | 售电为 0 |
| `AVOID_GRID_SELL_LIMIT` | 规避售电限值 | 上限约束 |

组合起来就是一个"策略序列"，这正是 GA 要搜索的空间。

## 6. 在线执行：TOU 控制器的 run() 在干什么

```mermaid
flowchart TD
    A["run() 每 1 秒"] --> B{"mode == OFF ?"}
    B -->|是| C["把 GridOptimizedCharge 控制器<br/>重新启用，本控制器让位"]
    B -->|否| D["禁用 GridOptimizedCharge"]

    D --> E["p = energyScheduleHandler.getCurrentPeriod()"]
    E --> F{"p == null ?<br/>（还没算出计划）"}
    F -->|是| G["回退到默认策略<br/>或不做动作"]
    F -->|否| H["realGridPower = gridActivePower + essActivePower"]

    H --> I{"p.mode 是哪种？"}
    I -->|BALANCING| J["setPoint = realGridPower"]
    I -->|CHARGE_GRID| K["setPoint = -chargePower + min(0, realGridPower)<br/>再与防峰值取大"]
    I -->|LIMIT_CHARGE| L["setPoint = 限充功率"]
    I -->|DELAY_DISCHARGE| M["混合逆变器需扣除 DC 放电量"]

    J --> N["postProcess：软限值/售电硬限值裁剪"]
    K --> N
    L --> N
    M --> N

    N --> O["写通道：_setStateMachine / _setQuarterlyPrices<br/>累加 CHARGED_TIME / DELAYED_TIME"]
    O --> P["ess.setActivePowerEqualsWithFilter(setPoint)"]
```

要点：

1. **查表 + 翻译**，不做二次优化——真正的智能在优化阶段
2. **一定有兜底**：计划为 null 时不能让 ESS 失控
3. **可观测**：把当前 Mode、季度电价、充/延时累计时长都写成通道，UI 才能画出"为什么现在在充电"

## 7. 电价服务：多 Provider + 优雅降级

```mermaid
flowchart TD
    A["TariffManager<br/>持有 List&lt;TimeOfUseTariff&gt;"] --> B["按配置顺序取第一个 provider"]
    B --> C{"provider 有数据？"}
    C -->|是| D["TimeOfUsePrices.from(now, prices)<br/>裁掉已过期时段"]
    C -->|否| E["返回 EMPTY_PRICES"]
    D --> F["GocBuilder 使用"]
    E --> F

    subgraph Provider["Provider 内部（以 aWATTar 为例）"]
        P1["@Activate 启动 executor"] --> P2["HTTP GET 价格 API"]
        P2 --> P3{"成功？"}
        P3 -->|是| P4["解析 → 小时价复制 4 份成 15min 表<br/>AtomicReference 缓存"]
        P3 -->|否| P5["保留上一轮价格<br/>置 HTTP_STATUS_CODE = 0"]
        P4 --> P6["下一次：下一个整点"]
        P5 --> P6
    end
```

**降级策略是分层的**：

| 层级 | 失败表现 | 系统行为 |
|-|-|-|
| HTTP 失败 | `HTTP_STATUS_CODE = 0` | **保留上一次价格**，继续用旧价调度 |
| 从未成功过 | `EMPTY_PRICES` | 优化退化为"纯自消费"（自发自用，不套利） |
| 价格缺一段 | `from(now, …)` 裁前缀 | 缺的时段视为无价格，优化避开该时段决策 |
| 附加费解析失败 | catch | 用 `EMPTY_TOU_MANUAL_HELPER`（不含税费的裸电价） |

两代实现并存：旧式（aWATTar、Tibber、EWS…各自 `ScheduledExecutorService` + OkHttp）；新式（`SpotTariffProvider` → `EntsoeSpotTariff` / `SmardSpotTariff` → `TouSpotTariffImpl` 叠加附加费）。

## 8. 预测器：调度器的"眼睛"

```mermaid
flowchart LR
    subgraph PM["PredictorManager（按 predictor_ids 顺序尝试）"]
        A1["SimilardayModel<br/>同星期几历史日均"]
        A2["ProfileClusteringModel<br/>聚类 + 随机森林"]
        A3["Production.LinearModel<br/>天气 + 线性回归"]
        A4["PersistenceModel<br/>昨天=明天"]
        A5["LSTM<br/>自研神经网络"]
    end
    A1 --> R{"非空预测？"}
    A2 --> R
    A3 --> R
    A4 --> R
    A5 --> R
    R -->|第一个非空| OUT["Prediction<br/>96 点 15min 曲线"]
    OUT --> GB["GocBuilder"]
```

| 预测器 | 适用 | 输入 | 特点 |
|-|-|-|-|
| `SimilardayModel` | 负荷 | 过去数周同时刻历史 | 简单稳健，冷启动友好 |
| `ProfileClusteringModel` | 负荷 | 历史 + 日历特征 + 训练模型 | 精度最高，需离线训练模型 |
| `Production.LinearModel` | 光伏发电 | 天气预报 + 历史发电 | 下雪天自动降级到 Persistence |
| `PersistenceModel` | 兜底 | 最近 7 天 | "昨天怎么样，明天就怎么样" |
| `LSTM` | 负荷 | 历史序列 | 实验性质，需模型文件 |

缓存策略：`AbstractPredictor` 内部按季度判断，`now > prediction.getFirstTime()` 才重算——**每小时最多算一次**，不会拖累 Cycle。

## 9. 一个真实场景：为什么昨天省了 12 元

假设某工商业站点，配置了 TOU 控制器 + 100kWh 储能：

| 时刻 | 电价 | 优化器决策 | 实际动作 |
|-|-|-|-|
| 02:00 | 0.28 元/kWh（谷） | `CHARGE_GRID` | 以 20kW 充电至 95% |
| 08:00 | 0.95 元/kWh（峰） | `DISCHARGE_CONSUMPTION` | 放电覆盖厂区负荷 |
| 11:30 | 光伏大发 | `LIMIT_CHARGE` | 限制充电避免逆流罚款 |
| 14:00 | 0.78 元/kWh | `BALANCING` | 平滑光伏波动 |
| 18:00 | 1.12 元/kWh（尖峰） | `DISCHARGE_GRID` + 防峰值 | 放电并压低需量 |

优化器在 01:45（新季度前）就基于当天电价与负荷预测算好了这套计划，后面每秒只是"照着剧本演"。

## 10. 本篇关键文件

| 文件 | 作用 |
|-|-|
| `io.openems.edge.energy/src/io/openems/edge/energy/EnergySchedulerImpl.java` | 调度组件：收集可调度控制器、持有 Optimizer |
| `.../optimizer/Optimizer.java` | 何时跑、跑多久、结果何时发布（全部时间语义） |
| `.../optimizer/Simulator.java` | GA 引擎配置 + `simulatePeriod()` 单周期仿真 |
| `io.openems.edge.energy.api/.../simulation/EnergyFlow.java` | 约束系统：可行域、提交、求解 |
| `io.openems.edge.energy.api/.../simulation/GocBuilder.java` | 输入装配（预测 + 电价 + ESS + 电网） |
| `io.openems.edge.energy.api/.../handler/EnergyScheduleHandler.java` | 控制器与优化器的契约 |
| `io.openems.edge.controller.ess.timeofusetariff/.../EnergyScheduler.java` | 最完整的 ESH 实现示例 |
| `io.openems.edge.controller.ess.timeofusetariff/.../Utils.java` | `calculateApplyMode()`：计划 → 功率设定值 |
| `io.openems.edge.core/src/io/openems/edge/core/price/TariffManagerImpl.java` | 电价 provider 选择与降级 |
| `io.openems.edge.core/src/io/openems/edge/core/predictormanager/PredictorManagerImpl.java` | 预测器选择与 `_sum` 自动求和 |
