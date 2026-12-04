# 03 · 设备接入与控制业务

> 这一篇回答两个问题：**设备数据怎么变成通道值**，**控制器的意图怎么变成设备动作**。
> **本篇关键术语**（点击跳到 [00 技术名词说明](./00-技术名词说明.md)）：[Nature](./00-技术名词说明.md#Nature) · [SymmetricEss](./00-技术名词说明.md#SymmetricEss) · [ManagedSymmetricEss](./00-技术名词说明.md#ManagedSymmetricEss) · [ElectricityMeter](./00-技术名词说明.md#ElectricityMeter) · [Evcs](./00-技术名词说明.md#Evcs) · [ESS](./00-技术名词说明.md#ESS) · [SoC](./00-技术名词说明.md#SoC) · [有功功率](./00-技术名词说明.md#有功功率) · [Modbus](./00-技术名词说明.md#Modbus) · [Controller](./00-技术名词说明.md#Controller) · [Balancing](./00-技术名词说明.md#Balancing) · [EssPower](./00-技术名词说明.md#EssPower) · [充电会话](./00-技术名词说明.md#充电会话) · [instanceof 陷阱](./00-技术名词说明.md#instanceof 陷阱) · [消纳](./00-技术名词说明.md#消纳)

## 1. Nature 体系：设备能力的"接口分类学"

OpenEMS 不按"品牌/型号"分类设备，而按**能力**。一个设备只要实现了某个 nature，就能被对应的控制器使用——这就是"换设备不用改算法"的原因。

```mermaid
classDiagram
    class OpenemsComponent {
        <<interface>>
        +id() String
        +channels() Collection
        +isEnabled() boolean
    }

    class SymmetricEss {
        <<interface>>
        +getSoc() Value~Integer~
        +getCapacity() Value~Integer~
    }
    class AsymmetricEss {
        <<interface>>
    }
    class ManagedSymmetricEss {
        <<interface>>
        +applyPower(int activePower, int reactivePower)
        +setActivePowerEquals(int)
        +setActivePowerLessOrEquals(int)
        +getAllowedChargePower() Value~Integer~
    }
    class ManagedAsymmetricEss {
        <<interface>>
    }
    class ElectricityMeter {
        <<interface>>
        +getActivePower() Value~Integer~
        +getActivePowerL1L2L3() Value~Integer~
    }
    class Battery {
        <<interface>>
        +getSoc() Value~Integer~
    }
    class SymmetricBatteryInverter {
        <<interface>>
    }
    class Evcs {
        <<interface>>
        +getStatus() Value~Status~
        +getEnergySession() Value~Integer~
    }
    class ManagedEvcs {
        <<interface>>
        +setChargePowerLimit(int)
    }
    class EvseChargePoint {
        <<interface>>
    }
    class EssDcCharger {
        <<interface>>
    }

    OpenemsComponent <|-- SymmetricEss
    SymmetricEss <|-- AsymmetricEss
    SymmetricEss <|-- ManagedSymmetricEss
    ManagedSymmetricEss <|-- ManagedAsymmetricEss
    AsymmetricEss <|-- ManagedAsymmetricEss
    OpenemsComponent <|-- ElectricityMeter
    ElectricityMeter <|-- EvseChargePoint
    OpenemsComponent <|-- Battery
    OpenemsComponent <|-- SymmetricBatteryInverter
    OpenemsComponent <|-- Evcs
    Evcs <|-- ManagedEvcs
    OpenemsComponent <|-- EssDcCharger
```

### 最容易踩的坑：父接口必须显式写全

```java
// ❌ 错误：只写子接口
public class MyEssImpl extends AbstractOpenemsComponent implements ManagedSymmetricEss { }

// ✅ 正确：把父接口全部列出
public class MyEssImpl extends AbstractOpenemsComponent
        implements ManagedSymmetricEss, SymmetricEss, OpenemsComponent { }
```

原因：OpenEMS 判断"这个组件是不是 ESS"靠的是 `instanceof SymmetricEss`。Java 的 `instanceof` 确实会传递，但 **bnd/OSGi 生成 `Provide-Capability` 与 UI 的 nature 探测都基于显式声明的接口列表**，缺一个就会出现"UI 上看不到这个组件能当 ESS 用"的诡异现象。

### 常见 nature 与实现者

| Nature | 含义 | 典型实现 | 使用它的控制器 |
|-|-|-|-|
| `ManagedSymmetricEss` | 可被调度充放电的储能 | `ess.generic.symmetric`、`ess.fenecon.commercial40`、`ess.cluster` | FixActivePower、Balancing、TimeOfUseTariff… |
| `ElectricityMeter` | 电表（可量测功率/电量） | `meter.socomec`、`meter.janitza`、`meter.virtual` | Balancing、PeakShaving |
| `Battery` | 电池本体（SOC/电压/温度） | `battery.fenecon.home`、`battery.pylontech` | ESS Generic 内部 |
| `SymmetricBatteryInverter` | 电池逆变器 | `batteryinverter.kaco.blueplanetgridsave` | ESS Generic 内部 |
| `Evcs` / `ManagedEvcs` | 充电桩（可限制功率） | `evcs.keba`、`evcs.ocpp.*`、`evcs.cluster` | EVCS 控制器、集群限功率 |
| `EssDcCharger` | 直流侧充电器（如光伏 DC 接入） | `bosch.bpts5hybrid` | Sum 的发电汇总 |

## 2. 设备接入之一：Modbus（最常见）

一个 Modbus 设备 bundle 由三部分组成：`Config`（IP/端口/单元 ID）、`*Impl`（继承 `AbstractOpenemsModbusComponent`）、`ModbusProtocol`（寄存器映射）。

```java
// 典型写法：在 defineModbusProtocol() 里声明寄存器 → 通道的映射
@Override
protected ModbusProtocol defineModbusProtocol() {
    return new ModbusProtocol(this,
        new FC3ReadRegistersTask(3000, Priority.HIGH,
            m(Keba.ChannelId.STATUS, new UnsignedWordElement(3000)),
            m(Keba.ChannelId.CHARGING_POWER, new SignedDoublewordElement(3002),
                new ElementToChannelScaleFactorConverter(1.0/1000))));
}
```

### 读流程（每个 Cycle 的 BEFORE_PROCESS_IMAGE）

```mermaid
sequenceDiagram
    autonumber
    participant W as CycleWorker
    participant BR as AbstractModbusBridge
    participant MW as ModbusWorker
    participant PR as ModbusProtocol
    participant DEV as 物理设备
    participant CH as Channel

    W->>BR: TOPIC_CYCLE_BEFORE_PROCESS_IMAGE
    BR->>MW: onBeforeProcessImage()
    MW->>PR: 取所有待读任务，按 Priority 排序
    Note over MW: 合并连续寄存器为一次 FC3/FC4 请求<br/>（减少往返次数）
    MW->>DEV: 串行/并行发送 Modbus 请求
    DEV-->>MW: 原始字节
    MW->>PR: element.decode(bytes)
    PR->>CH: channel.setNextValue(值)
    Note over CH: 下一阶段统一 nextProcessImage()<br/>整批数据同一时刻生效
```

### 写流程（每个 Cycle 的 EXECUTE_WRITE）

```mermaid
sequenceDiagram
    autonumber
    participant CT as 控制器
    participant CH as Channel
    participant W as CycleWorker
    participant MW as ModbusWorker
    participant DEV as 物理设备

    CT->>CH: setNextWrite(5000)（如设定功率）
    W->>MW: TOPIC_CYCLE_EXECUTE_WRITE
    MW->>CH: 收集所有 setNextWrite 请求
    MW->>PR: element.encode(5000)
    MW->>DEV: FC6/FC16 写寄存器
    DEV-->>MW: ACK 或异常码
    MW->>CH: 成功则更新写入状态，失败则重试/报警
```

**为什么读写分两个阶段**：读在前给控制器最新输入，写在后保证"一周期内所有控制结果同时下发"，避免中间态导致设备反复动作。

### 通信失败处理

| 现象 | 处理 |
|-|-|
| 单次超时 | 本轮跳过，通道标记 stale，下轮重试 |
| 连续失败 | `ModbusWorker` 触发 `retryModbusCommunication()`，通道 `COMMUNICATION_FAILED` 置位 |
| 设备寄存器非法 | `IllegalArgumentException` 被捕获，记日志，不影响其他设备 |
| 桥接整体不可用 | 所有挂在该桥上的组件通道变 stale，`_sum/State` 报警 |

## 3. 设备接入之二：HTTP / UDP（轮询型）

以 KEBA 充电桩（UDP）为例，模式是"独立 Worker 线程 + 回调写通道"：

```mermaid
flowchart LR
    A["@Activate 启动<br/>AbstractImmediateWorker"] --> B["监听 UDP:7090"]
    B --> C["收到报文<br/>关键词/值 文本协议"]
    C --> D["解析为 ChannelId → 值"]
    D --> E["channel.setNextValue()"]
    C --> F["每个 Device 实例回调<br/>onReceive(ip, payload)"]
    F --> D
    E --> G["下个 Cycle processImage"]
```

HTTP 型设备（逆变器、电表 API）用 `io.openems.edge.bridge.http` 的 `CycleSubscriber`，在固定事件上发起非阻塞请求，回调里写通道。**共同约束**：`run()` / 回调里绝不阻塞等待网络。

## 4. ESS 控制链路：从"我要 5000W"到"逆变器真的输出"

这是整个项目最值得理解的一条链路，它把"算法"和"硬件"隔开。

```mermaid
flowchart TD
    A["控制器 run()<br/>计算 setPoint = 5000"] --> B["ess.setActivePowerEqualsWithFilter(5000)"]
    B --> C["写入 Channel<br/>SET_ACTIVE_POWER_EQUALS.setNextWrite(5000)"]
    C --> D{"Cycle: BEFORE_WRITE"}
    D --> E["EssPower 组件<br/>PowerDistributionHandler.onBeforeWriteEvent()"]
    E --> F["收集：设定值 + 各 ESS 当前功率<br/>+ 允许充放电功率 + 逆变器精度"]
    F --> G["功率分配求解<br/>LinearSolver / GoalType"]
    G --> H["对每个 ManagedSymmetricEss 调 applyPower()"]
    H --> I["ESS Generic<br/>拆成 battery + batteryInverter 两层"]
    I --> J["BatteryInverter 通过 Modbus<br/>写功率设定寄存器"]
    J --> K["Cycle: AFTER_WRITE"]
    K --> L["读回实际功率<br/>计算偏差 → 下周期修正"]
```

### 为什么要经过 EssPower 这层"中间人"

| 场景 | 问题 | EssPower 的解法 |
|-|-|-|
| 多个 ESS 并联 | 谁出多少？ | 按 SOC/容量/权重分配，支持"均分"和"优先某一台" |
| 不对称三相 | 每相功率不同 | `ManagedAsymmetricEss` 分发，带 `PhaseRotation` 校正 |
| 逆变器有精度死区 | 指令 5000 实际 4950 | `InverterPrecision` 建模，避免反复抖动 |
| 充放电能力受限 | 电池只能充 3000 | `getAllowedChargePower()` 裁剪，超出直接限幅 |
| 效率损耗 | 充 1kWh 只能放出 0.9kWh | 分配层用 `DISCHARGE_EFFICIENCY_FACTOR = 0.95` 裁剪可放电量；优化层用 `EFFICIENCY_FACTOR = 1.17` 折算成本 |

### 关键约束：单个控制器不能"抢"设备

同一台 ESS 被多个控制器写，**后写的覆盖先写的**（因为都是 `setNextWrite`）。所以：

- 生产环境用 `Scheduler.FixedOrder` 明确顺序；
- 安全类控制器（`LimitTotalDischarge`、`EmergencyCapacityReserve`）放最后，拥有否决权；
- 冲突排查：看 `_sum/EssActivePower` 与各控制器通道的 `DEBUG_*` 镜像。

## 5. ESS Generic 启动状态机

`io.openems.edge.ess.generic.symmetric` 把"电池"和"逆变器"组合成一个可调度的 ESS，启动有严格顺序（先电池后逆变器，关机反之）：

```mermaid
stateDiagram-v2
    [*] --> UNDEFINED
    UNDEFINED --> START_BATTERY: 命令 Start
    START_BATTERY --> START_BATTERY_INVERTER: 电池就绪（电压/温度/SOC 正常）
    START_BATTERY_INVERTER --> STARTED: 逆变器并网成功
    STARTED --> STOP_BATTERY_INVERTER: 命令 Stop / 故障 / 维护
    STOP_BATTERY_INVERTER --> STOP_BATTERY: 逆变器停机完成
    STOP_BATTERY --> STOPPED: 电池断开
    STOPPED --> START_BATTERY: 重新启动
    STARTED --> ERROR: 关键故障（过压/过温/通信中断）
    ERROR --> UNDEFINED: 故障清除 + 复位
    STARTED --> MAINTENANCE: 进入维护模式
    MAINTENANCE --> STARTED: 退出维护
```

对应源码目录：`io.openems.edge.ess.generic/src/io/openems/edge/ess/generic/symmetric/statemachine/`，每个状态一个 `*Handler.java`（`StartBatteryHandler`、`StartBatteryInverterHandler`、`StartedHandler`…）。

**看懂状态机的窍门**：`StateMachine` 只做"当前状态 → 调用对应 Handler → Handler 返回下一状态"，真正的逻辑都在 Handler 里，一个文件一个状态，非常线性。

## 6. EVCS：充电会话业务

充电桩比储能多一层"会话"概念：一次插枪到拔枪，会产生一条独立的电量记录。

```mermaid
stateDiagram-v2
    [*] --> NOT_READY_FOR_CHARGING: 未插枪 / RFID 未授权
    NOT_READY_FOR_CHARGING --> READY_FOR_CHARGING: 插枪 + 授权完成
    READY_FOR_CHARGING --> CHARGING: 车辆请求充电 + 控制器下发功率 > 0
    CHARGING --> READY_FOR_CHARGING: 车辆暂停 / 功率限为 0
    CHARGING --> NOT_READY_FOR_CHARGING: 拔枪（ENERGY_SESSION 归档）
    READY_FOR_CHARGING --> ERROR: 设备故障
    CHARGING --> ERROR: 设备故障 / 漏电保护
    ERROR --> NOT_READY_FOR_CHARGING: 复位
```

关键通道（`io.openems.edge.evcs.api.Evcs`）：

| 通道 | 含义 | 业务价值 |
|-|-|-|
| `STATUS` | 上面状态机的当前值 | UI 显示"充电中/待机/故障" |
| `ENERGY_SESSION` | 本次会话已充电量（Wh） | 计费、报表 |
| `CHARGE_POWER` | 当前充电功率 | 负荷控制依据 |
| `MAXIMUM_POWER` / `MINIMUM_POWER` | 设备能力上下限 | 限幅 |
| `SET_CHARGE_POWER_LIMIT` | 调度写入的功率上限 | 控制入口 |

### 多桩限功率（Cluster）

一个站点多台桩、总容量有限时，由 `io.openems.edge.evcs.cluster` 统一分配：

```mermaid
flowchart LR
    A["_sum 剩余可用功率<br/>= 电网上限 - 其他负荷"] --> B["EvcsCluster<br/>分配策略"]
    C["各桩：状态 / 最小功率 / 最大功率 / 已分配"] --> B
    B --> D["桩1: setChargePowerLimit"]
    B --> E["桩2: setChargePowerLimit"]
    B --> F["桩3: 0（排队）"]
    D --> G["下一周期读回实际功率<br/>闭环修正"]
```

分配原则通常是"先保证已在充电的车，再按顺序启动新车"，避免所有车同时低功率充电（效率低）。

## 7. IO 与其它外设

`io.openems.edge.io.*`（WAGO、KMTronic、Shelly、GPIO…）实现 `DigitalOutput` / `DigitalInput` nature，被 `controller.io.*` 使用：

- `Io.FixDigitalOutput`：固定输出（如常开继电器）
- `Io.ChannelSingleThreshold`：单通道阈值触发
- `Io.HeatingElement`：按光伏余电分级投入加热棒（**典型"消纳"业务**）
- `Io.HeatPump.SgReady`：通过 SG-Ready 接口控制热泵

这类业务的价值在于：**把"多余的光伏电"变成"热水/热量"**，而不是低价卖回电网。

## 8. 通道设计规范（写驱动必看）

```java
public enum ChannelId implements io.openems.edge.common.channel.ChannelId {
    // 只读测量值：声明单位与持久化优先级
    ACTIVE_POWER(Doc.of(INTEGER)//
            .unit(Unit.WATT)//
            .persistencePriority(PersistencePriority.HIGH)), //

    // 只写指令：声明访问模式，并镜像到调试通道
    SET_ACTIVE_POWER(Doc.of(INTEGER)//
            .unit(Unit.WATT)//
            .accessMode(AccessMode.WRITE_ONLY)//
            .onChannelSetNextWriteMirrorToDebugChannel(ChannelId.DEBUG_SET_ACTIVE_POWER)), //

    // 故障状态：Level 决定 UI 告警级别
    COMMUNICATION_FAILED(Doc.of(Level.FAULT)//
            .text("Modbus communication failed"));
}
```

| 约定 | 原因 |
|-|-|
| 测量值带 `unit()` | UI 自动格式化（W/kW、Wh/kWh）与图表坐标轴 |
| 指令通道 `WRITE_ONLY` | 防止被误读为测量值；UI 不显示历史曲线 |
| 指令配 `DEBUG_*` 镜像 | 现场排查"到底下发了多少" |
| 故障用 `Level.FAULT/WARNING` | 自动汇总到 `_sum/State` 并触发云端告警 |
| `persistencePriority` 明确设置 | 决定是否上云、是否入库（`LOW` 的不存） |

## 9. 本篇关键文件

| 文件 | 说明 |
|-|-|
| `io.openems.edge.ess.api/src/io/openems/edge/ess/api/ManagedSymmetricEss.java` | 储能控制接口与 `applyPower` |
| `io.openems.edge.ess.core/src/io/openems/edge/ess/core/power/PowerDistributionHandler.java` | 多 ESS 功率分配算法 |
| `io.openems.edge.ess.generic/src/io/openems/edge/ess/generic/symmetric/statemachine/` | ESS 启停状态机 |
| `io.openems.edge.bridge.modbus/src/io/openems/edge/bridge/modbus/api/AbstractModbusBridge.java` | Modbus 读写事件入口 |
| `io.openems.edge.bridge.modbus/src/io/openems/edge/bridge/modbus/api/worker/ModbusWorker.java` | 任务合并、重试、超时 |
| `io.openems.edge.bridge.modbus/src/io/openems/edge/bridge/modbus/api/AbstractOpenemsModbusComponent.java` | 驱动基类 |
| `io.openems.edge.evcs.api/src/io/openems/edge/evcs/api/Evcs.java` | 充电桩通道定义 |
| `io.openems.edge.evcs.core/src/io/openems/edge/evcs/core/EvcsPowerComponent.java` | 多桩功率分配入口 |
