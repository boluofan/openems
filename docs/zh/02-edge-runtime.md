# 02 · Edge 运行时与组件模型

> 这一篇解释"1 秒里到底发生了什么"。看懂它，再复杂的控制器也只是"在这个节拍里读写几个通道"。
> §2 用 Spring Boot 类比解释 OSGi/Felix 这套框架，不熟悉 OSGi 的读者建议先读它。
> **本篇关键术语**（点击跳到 [00 技术名词说明](./00-技术名词说明.md)）：[OSGi](./00-技术名词说明.md#OSGi) · [Felix](./00-技术名词说明.md#Apache Felix) · [bundle](./00-技术名词说明.md#bundle) · [SCR](./00-技术名词说明.md#SCR) · [Cycle](./00-技术名词说明.md#Cycle) · [CycleWorker](./00-技术名词说明.md#CycleWorker) · [Channel](./00-技术名词说明.md#Channel) · [双缓冲](./00-技术名词说明.md#双缓冲) · [processImage](./00-技术名词说明.md#processImage) · [setNextWrite](./00-技术名词说明.md#setNextWrite) · [Doc](./00-技术名词说明.md#Doc) · [StateChannel](./00-技术名词说明.md#StateChannel) · [Scheduler](./00-技术名词说明.md#Scheduler) · [_sum/State](./00-技术名词说明.md#_sum/State)

## 1. 运行时由谁驱动

```mermaid
graph LR
    F["Apache Felix<br/>OSGi 框架"] --> SCR["Declarative Services<br/>组件生命周期"]
    SCR --> CYC["Cycle 组件<br/>immediate=true"]
    CYC --> W["CycleWorker<br/>AbstractWorker 线程"]
    W -->|每 1000ms| LOOP["forever()"]
    W --> EA["EventAdmin<br/>同步事件总线"]
    LOOP --> EA
    EA --> COMPS["所有监听组件<br/>桥接 / Sum / 控制器 / IO"]
    CYC --> CM["ComponentManager<br/>组件注册表 + 配置"]
    CM --> SCR
```

三个角色缺一不可：

- **Felix + SCR**：负责"谁存在"（组件装配、依赖注入、配置变更后重建实例）
- **CycleWorker**：负责"什么时候干活"，一个死循环线程，`getCycleTime()` 默认 1000ms
- **EventAdmin**：负责"通知谁"，**同步**派发，谁监听谁就在当前线程里执行

## 2. OSGi/Felix 是什么：用 Spring Boot 类比理解

### 2.1 先定性：规范、实现、框架、工具

最常混淆的是"OSGi"和"Felix"的关系——就像 JDBC 与 MySQL 驱动、Servlet 与 Tomcat：

| 名词 | 本质 | 在本仓库的角色 | Spring Boot 里的类比 |
|-|-|-|-|
| **Java** | 编程语言 | 写驱动、控制器用的语言 | 同样是 Java |
| **OSGi** | 一套**模块化规范**（OSGi Alliance 制定） | 定义 bundle、生命周期、服务注册表等规则 | 类似 Jakarta EE / Servlet 规范；更贴近 JPMS 模块系统 |
| **Apache Felix** | OSGi 规范的**实现**（一组 Java jar） | 运行时框架，加载 bundle、管理组件 | Spring IoC 容器（管理生命周期与依赖）+ 内嵌 Web 容器 |
| **SCR / Declarative Services** | OSGi 的组件编程模型 | 解释 `@Component` / `@Reference` / `@Activate` | Spring 的 `@Component` / `@Autowired` / `@PostConstruct` |
| **ConfigAdmin / Metatype / FileInstall** | OSGi 标准服务 | 读取 `felix.cm.dir/*.config`，动态创建设备实例 | `@ConfigurationProperties` + 配置中心 + 配置刷新 |
| **EventAdmin** | 事件发布/订阅总线 | Cycle 各阶段 Topic、告警广播 | `ApplicationEventPublisher` + `@EventListener` |
| **Webconsole** | 运行时管理界面 | 看组件状态、在线改配置 | Spring Boot Actuator |
| **bnd / Bndtools** | **构建工具**（不是运行时） | 从 `bnd.bnd` 生成 `MANIFEST.MF`、解析 bundle 依赖 | Gradle + Spring Boot Gradle 插件（但 bnd 还负责模块装配，职责更重） |

一句话：**OSGi 是规范，Felix 是实现，SCR 是组件模型，bnd 是构建工具**。OpenEMS Edge 就是一个普通 Java 进程——`java -Dfelix.cm.dir=/etc/openems/ -jar openems-osgi.jar`（见 `io.openems.edge.application/readme.md`）。

### 2.2 注解对照：从 Spring 视角看 SCR

下面"5. 组件模型"一节表格里的注解，换个角度再列一次：

| OpenEMS / OSGi | Spring Boot | 说明 |
|-|-|-|
| `@Component(name="...", immediate=true)` | `@Component("...")` | 声明组件；`immediate=true` 表示配置一到位就激活 |
| `@Designate(ocd=Config.class, factory=true)` | `@ConfigurationProperties` + 多实例配置 | 绑定配置接口；`factory=true` 允许按 Component-ID 创建多个实例 |
| `@Reference(target="(&(id=meter0)(enabled=true))")` | `@Qualifier("meter0")` + 条件注入 | 按属性过滤器注入依赖组件，找不到就不激活 |
| `@Activate` / `@Deactivate` | `@PostConstruct` / `@PreDestroy` | 生命周期回调 |
| OSGi Service Registry | Spring IoC 容器 | 服务的注册与查找中心 |

### 2.3 本质差异：模块化隔离 vs 扁平类路径

类比只能帮助理解，两者有一处根本不同——**Bundle 有独立 ClassLoader**：

```mermaid
graph LR
    subgraph OSGi["OSGi / OpenEMS：模块化隔离"]
        direction TB
        B1["Bundle A<br/>独立 ClassLoader"]
        B2["Bundle B<br/>独立 ClassLoader"]
        B3["Bundle C<br/>独立 ClassLoader"]
        B1 -. "Import-Package<br/>显式声明" .-> B2
        B2 -. "服务接口" .-> B3
    end
    subgraph Spring["Spring Boot：扁平类路径"]
        direction TB
        JAR["一个 fat jar · 单一 ClassLoader"]
        A1["应用类"]
        A2["spring-boot.jar"]
        A3["驱动 jar（全部可见）"]
        JAR --- A1
        JAR --- A2
        JAR --- A3
    end
```

这些差异的实际影响：

1. **依赖冲突可控**：213 个 Edge bundle 里很多带第三方协议库。Spring Boot 扁平类路径下，两个驱动依赖同一个库的不同版本就会冲突；OSGi 里每个 bundle 有自己的 ClassLoader + 版本化的 `Import-Package`，互不干扰。
2. **按需装配**：同一个 Edge 镜像，现场接哪种设备由 `EdgeApp.bndrun` 的 `-runbundles` 决定；Spring Boot 通常打 fat jar 全带上，靠 profile / 条件 Bean 做裁剪，粒度没这么细。
3. **组件在线启停**：改 `.cfg` 后 ConfigAdmin + SCR 在不重启进程的前提下重建组件（就是 [01](./01-architecture-overview.md) §6"改配置 → 组件重建"链路的本质）。Spring Boot 里等价操作通常要 Actuator refresh 或重启容器。
4. **Nature 天然映射 OSGi 服务**：[03](./03-device-and-control.md) 讲的"加设备只新增 bundle"靠的是服务注册表 + 显式接口声明；Spring Boot 用 `@Autowired` 按类型注入也能做，但没有 bundle 级的模块边界与依赖隔离。

### 2.4 为什么 EMS 领域选 OSGi 而不是 Spring Boot

官方维护者给出的选型理由（社区帖，见本篇末"出处"）：设备种类多、控制算法多，正好匹配 OSGi bundle 的"按需装载"；硬件虽同类但能力抽象统一（也就是 Nature），契合 service/provider 架构；代码库大、开发者多，严格的接口/实现分离避免面条代码；选型还受 Eclipse SmartHome / openHAB 成功经验影响。

代价也要知道：**依赖是运行时的，编译期发现不了**——服务缺失时组件只是"不激活"，现场表现为"配了但没起来"，要去 Felix Webconsole 看组件状态；`Import-Package` 漏写会在运行时抛 `ClassNotFoundException`；"父接口必须显式写全"（见 [03](./03-device-and-control.md)）也是同一类问题。

## 3. 一个 Cycle 的完整时序（核心）

`CycleWorker.forever()` 的 8 个阶段是硬编码顺序，任何组件都不能插队：

```mermaid
sequenceDiagram
    autonumber
    participant W as CycleWorker
    participant EA as EventAdmin
    participant C as 各组件（桥接/设备）
    participant S as Sum 组件
    participant SC as Scheduler
    participant CT as Controller

    W->>W: SDNotify.sendWatchdog()（喂系统看门狗）
    W->>EA: ① TOPIC_CYCLE_BEFORE_PROCESS_IMAGE
    EA->>C: 桥接开始读设备（Modbus 读寄存器等）
    W->>C: ② 对每个 enabled 组件执行 channel.nextProcessImage()
    Note over C: 此刻「下一值」正式变成「当前值」<br/>控制器读到的都是同一时刻快照
    W->>S: ③ Sum 汇总（总功率、总 SOC、总购电…）
    W->>S: ④ Sum 自身 nextProcessImage()
    W->>EA: ⑤ TOPIC_CYCLE_AFTER_PROCESS_IMAGE
    W->>EA: ⑥ TOPIC_CYCLE_BEFORE_CONTROLLERS
    W->>SC: ⑦ 遍历 Scheduler.getControllers()
    SC->>CT: 按顺序执行 controller.run()
    CT->>C: 计算并写入 setNextWrite（此时不生效）
    W->>EA: ⑧ TOPIC_CYCLE_AFTER_CONTROLLERS
    W->>EA: ⑨ TOPIC_CYCLE_BEFORE_WRITE
    W->>EA: ⑩ TOPIC_CYCLE_EXECUTE_WRITE
    EA->>C: 桥接把 setNextWrite 真正写到设备
    W->>EA: ⑪ TOPIC_CYCLE_AFTER_WRITE
    W->>W: 记录 MeasuredCycleTime
```

对应代码（`io.openems.edge.core/.../cycle/CycleWorker.java`）：

```java
triggerEvent(TOPIC_CYCLE_BEFORE_PROCESS_IMAGE);
// 切 process image（排除 Sum，Sum 单独处理）
components.forEach(c -> c.channels().forEach(ch -> ch.nextProcessImage()));
sumComponent.updateChannelsBeforeProcessImage();
sumComponent.channels().forEach(ch -> ch.nextProcessImage());
triggerEvent(TOPIC_CYCLE_AFTER_PROCESS_IMAGE);
triggerEvent(TOPIC_CYCLE_BEFORE_CONTROLLERS);
// 调度器 → 控制器
triggerEvent(TOPIC_CYCLE_AFTER_CONTROLLERS);
triggerEvent(TOPIC_CYCLE_BEFORE_WRITE);
triggerEvent(TOPIC_CYCLE_EXECUTE_WRITE);
triggerEvent(TOPIC_CYCLE_AFTER_WRITE);
```

### 为什么顺序不能变

| 顺序 | 如果颠倒会发生什么 |
|-|-|
| 先 processImage 再读设备 | 控制器读到的是**上一秒**的数据，控制滞后一拍 |
| 先写设备再跑控制器 | 控制设定值永远晚 1 秒生效 |
| Sum 在控制器之后汇总 | 控制器拿到的总功率是旧值，功率分配会震荡 |

### 异常隔离

每个 Phase、每个 Controller 的 `run()` 都被单独 try-catch 包裹：

- 某个控制器抛异常 → 只置 `_setRunFailed(true)`，其他控制器照常执行
- 某个 Phase 抛异常 → 记录日志，继续下一个 Phase，**Cycle 永不中断**

这是工控系统的底线：宁可某个功能失效并报警，也不能整个系统停摆。

## 4. Channel：双缓冲的数据总线

每个组件持有若干个 Channel，每个 Channel 内部有两个值：

```mermaid
stateDiagram-v2
    [*] --> Empty
    Empty --> HasNextValue: 桥接读寄存器 / 控制器 setNextWrite
    HasNextValue --> HasNextValue: 同一周期内多次写（后者覆盖）
    HasNextValue --> InProcessImage: nextProcessImage()
    InProcessImage --> HasNextValue: 下一周期又写入新值
    InProcessImage --> Stale: 超过 3 个周期未更新
    Stale --> HasNextValue: 重新收到值
    note right of InProcessImage
        value() 读的是这个
        setNextValue() 写的是 nextValue
    end note
```

| 操作 | 写入目标 | 谁能看到 |
|-|-|-|
| `channel.setNextValue(v)` | 下一值 | 本周期内 `getNextValue()` |
| `channel.nextProcessImage()` | 提升为当前值 | 下周期起 `value()` |
| `channel.setNextWrite(v)` | 写请求 | 桥接在 EXECUTE_WRITE 阶段消费 |

**写通道的正确姿势**：

```java
// ✅ 推荐：统一入口，自动处理类型与调试镜像
ChannelUtils.setValue(this, ChannelId.FORCE_CHARGE, true);

// ⚠️ 仅在实现 nature 默认方法时使用
this.getSetActivePowerEqualsChannel().setNextWrite(value);

// ❌ 禁止：绕过封装，丢失类型检查与镜像逻辑
this.channel(ChannelId.X).setNextValue(v);
```

**状态通道（StateChannel）**是特殊 Channel，值为 `Level` 枚举（OK / INFO / WARNING / FAULT），组件的所有异常都以状态通道形式暴露，最终汇总到 `_sum/State`，UI 顶部那盏"系统状态灯"就是它。

## 5. 组件模型：一个设备是怎么被装起来的

```mermaid
sequenceDiagram
    autonumber
    participant FS as 配置文件<br/>felix.cm.dir/*.config
    participant CA as Felix ConfigAdmin
    participant SCR as SCR（DS）
    participant CMP as 组件实例
    participant CM as ComponentManager
    participant BUS as EdgeConfig 总线

    FS->>CA: 启动时加载所有组件配置
    CA->>SCR: 通知配置可用
    SCR->>SCR: 解析 @Reference（依赖的其他组件）
    alt 依赖全部满足
        SCR->>CMP: new + @Activate(config)
        CMP->>CMP: 注册 Channel（Doc → Channel 实例）
        CMP->>CM: 注册到组件表
        CM->>BUS: 触发 EdgeConfig 变更
        BUS-->>SCR: UI 可读到新组件
    else 依赖缺失（如 ess_id 指向不存在的组件）
        SCR->>SCR: 组件保持 UNSATISFIED，不激活
        Note over SCR: UI 上表现为"组件未运行"<br/>通道 _sum/State 报警
    end
```

关键注解与含义：

| 注解 | 作用 | 容易踩的坑 |
|-|-|-|
| `@Component(name="...", immediate=true)` | 声明 OSGi 组件 | `name` 是兼容性契约，改名会让旧配置失效 |
| `@Designate(ocd=Config.class, factory=true)` | 绑定配置接口，允许多实例 | 忘记 `factory=true` 就只能有一个实例 |
| `@Activate` | 配置到位后初始化 | 此处不要做耗时操作，会阻塞启动 |
| `@Deactivate` | 关闭时清理线程/连接 | 忘了停线程会导致内存泄漏与端口占用 |
| `@Reference` | 注入依赖组件 | 引用 `target` 过滤条件写错 → 组件永远不激活 |

**配置持久化**：所有组件配置以 Felix ConfigAdmin 格式落在 `felix.cm.dir`（默认 `c:/openems/config`）目录下，一个组件一个 `.config` 文件。所以"改配置"本质是**改文件 + 重建实例**，这也解释了为什么 UI 保存后组件会重启。

## 6. ComponentManager：组件的"户籍科"

`io.openems.edge.common.component.ComponentManager` 是所有组件的注册表，最常用的四个方法：

```java
OpenemsComponent getComponent(String componentId);              // 找不到就抛异常
OpenemsComponent getPossiblyDisabledComponent(String id);       // 允许拿到已禁用的
<T extends OpenemsComponent> List<T> getEnabledComponentsOfType(Class<T> type);
EdgeConfig getEdgeConfig();                                     // 全量配置快照 → 给 UI
```

**用得多，但要注意**：`getComponent()` 在 `run()` 里每秒钟调用会带来字符串查找开销，高频路径应缓存引用（或在 `@Activate` 里解析一次）。这也是为什么越来越多控制器改用 `@GenerateTargetsFromReferences` 生成强类型引用目标。

## 7. Scheduler：控制器的执行顺序

控制器之间没有直接调用，**执行先后完全由 Scheduler 决定**，这本身就是一种"隐式耦合"，必须显式设计：

| Scheduler 实现 | 排序规则 | 典型用途 |
|-|-|-|
| `Scheduler.AllAlphabetically` | 按 Component-ID 字母序 | 开发调试 |
| `Scheduler.FixedOrder` | 手工指定 ID 列表 | 生产环境（推荐） |
| `Scheduler.Daily` | 按时间段切换不同顺序 | 峰谷时段策略不同 |
| `Scheduler.JSCalendar` | 按日历事件切换 | 复杂排班 |

**顺序设计的经验法则**（来自实际控制链）：

```mermaid
flowchart LR
    A["限值类控制器<br/>LimitTotalDischarge<br/>FixStateOfCharge"] --> B["功率设定类<br/>FixActivePower<br/>Balancing"]
    B --> C["优化调度类<br/>TimeOfUseTariff<br/>GridOptimizedCharge"]
    C --> D["安全兜底类<br/>EmergencyCapacityReserve<br/>Limiter14a"]
    D --> E["IO / 充电桩类<br/>Evcs / IO"]
```

原则：**约束越"硬"的越靠后**，因为后执行的会覆盖先执行的写入值，让安全策略拥有最终否决权。

## 8. Edge 启动过程（从进程到可服务）

```mermaid
sequenceDiagram
    autonumber
    participant OS as systemd / 启动脚本
    participant JVM as JVM（java -jar openems-edge.jar）
    participant F as Felix
    participant LOG as core.logger
    participant CYC as Cycle
    participant API as Api.Rest / Api.Backend

    OS->>JVM: 启动
    JVM->>F: 加载 EdgeApp.bndrun 中所有 bundle
    F->>F: 按 startlevel 依次启动<br/>scr → configadmin → eventadmin → fileinstall → pax-logging
    F->>LOG: 启动日志服务（16）
    F->>CYC: 启动 Cycle 组件 → CycleWorker 线程开始跑
    CYC->>CYC: 第一圈读取所有组件状态
    F->>API: 启动本地 REST（:8080）与上云 WebSocket
    API-->>OS: 就绪（SDNotify 通知 systemd）
```

到这一步，即使云端不可达，Edge 也已经能独立完成全部现场控制——上云只是附加能力。

## 9. 内存与性能约束（写代码时必须想着）

Edge 跑在 1GB RAM、2 核的设备上，所以：

| 约束 | 具体表现 | 应对 |
|-|-|-|
| 堆内存小 | `-Xmx` 通常 256~512MB | 不要缓存大数组；历史数据落盘而非入内存 |
| 单核可用 | Cycle 只有 1 秒预算 | 单次 `run()` 控制在毫秒级；重计算放 Worker 线程 |
| 无 GC 停顿容忍 | 大对象分配会造成周期抖动 | 复用对象、避免装箱、少用 Stream 处理热路径 |
| 磁盘小 | 4GB | 时序数据保留期短；日志分级 |

**判断"这段代码能不能放 run() 里"的标准**：如果它可能耗时超过 10ms，就必须挪到 Worker / Executor 里异步做，`run()` 只负责读结果。

## 10. 本篇涉及的关键文件

| 文件 | 作用 |
|-|-|
| `io.openems.edge.core/src/io/openems/edge/core/cycle/CycleWorker.java` | 1 秒节拍的全部顺序 |
| `io.openems.edge.core/src/io/openems/edge/core/cycle/CycleImpl.java` | Cycle 组件本体、通道、Scheduler 引用 |
| `io.openems.edge.common/src/io/openems/edge/common/event/EdgeEventConstants.java` | 全部事件主题常量 |
| `io.openems.edge.common/src/io/openems/edge/common/channel/Channel.java` | 双缓冲与写入语义 |
| `io.openems.edge.common/src/io/openems/edge/common/channel/Doc.java` | 通道元数据（类型/单位/访问模式） |
| `io.openems.edge.common/src/io/openems/edge/common/component/ComponentManager.java` | 组件注册表接口 |
| `io.openems.edge.core/src/io/openems/edge/core/sum/SumImpl.java` | 全局汇总逻辑 |
| `io.openems.edge.scheduler.api/.../Scheduler.java` | 调度器接口 |
| `io.openems.edge.application/EdgeApp.bndrun` | `-runfw`（Felix 7.0.5）与各 OSGi 服务的装配清单 |
| `io.openems.edge.application/readme.md` | Edge 启动命令（普通 Java 进程 + Felix） |
| `io.openems.edge.controller.ess.balancing/src/.../ControllerEssBalancingImpl.java:30-48` | `@Component` / `@Reference` 的真实写法 |

### 出处

- 官方文档 `doc/modules/ROOT/pages/edge/architecture.adoc` §"High-Level programming language"：Edge/Backend 均为 Java，硬实时不在 EMS 职责范围。
- 官方社区帖 `community.openems.io/t/reasoning-behind-usage-of-eclipse-ide-in-combination-with-osgi-bundles/861`（Stefan Feilmeier）：选择 Java 与 OSGi 的理由。
- 本仓库 `io.openems.edge.application/EdgeApp.bndrun:1, 23-27, 510-519`：Felix Framework 7.0.5、SCR、ConfigAdmin、EventAdmin、FileInstall、Metatype 的版本与 startlevel。
