# 08 开源协议与二次开发合规

> 面向"国内厂商想拿 OpenEMS 做 EMS / 光储充产品二开"的场景。
> 本文只做**协议事实核查 + 技术性合规分析**，不构成法律意见；正式商用前请让你的法务或外部律师复核第 8 节的落地清单。
> 所有结论均标注了仓库内的实测依据（文件路径 / 条款号 / commit），可自行验证。
> **本篇关键术语**（点击跳到 [00 技术名词说明](./00-技术名词说明.md)）：[EPL-2.0](./00-技术名词说明.md#EPL-2.0) · [AGPL-3.0](./00-技术名词说明.md#AGPL-3.0) · [LGPL-3.0](./00-技术名词说明.md#LGPL-3.0) · [著佐权](./00-技术名词说明.md#著佐权) · [Modified Works](./00-技术名词说明.md#Modified Works) · [闭源](./00-技术名词说明.md#闭源) · [分发](./00-技术名词说明.md#分发) · [SaaS](./00-技术名词说明.md#SaaS) · [SBOM](./00-技术名词说明.md#SBOM) · [bndrun](./00-技术名词说明.md#bndrun) · [bundle](./00-技术名词说明.md#bundle)

---

## 0. 先给结论

**能做，但不能整仓闭源。** 这个项目的协议是**按部件分开的**，不是"整个项目 AGPL"：

| 部件 | 实际协议 | 能否闭源商用 | 你需要履行的义务 |
|-|-|-|-|
| **OpenEMS Edge**（`io.openems.edge.*`） | **EPL-2.0** | ✅ **可以** | 你**修改过的 EPL 代码**要开源 + 随附源码获取声明 |
| **OpenEMS Backend**（`io.openems.backend.*`） | **EPL-2.0** | ✅ **可以** | 同上；纯 SaaS 部署不触发任何义务 |
| **你新增的自研 bundle** | 你自己的协议 | ✅ 完全闭源 | 不得复制 EPL 源码进去 |
| **OpenEMS UI**（`ui/`） | **AGPL-3.0** | ❌ **不行** | 改动即须开源整个前端；或不用它 |
| `io.openems.edge.meter.eastron` | `Proprietary (for now)` | ❌ **禁止使用** | 无授权即不可用；**本仓库已移除**，需要时自写驱动（§4.1.1） |
| `io.openems.edge.katek.edcom` | **LGPL-3.0** | ✅ 已排除 | 与 KACO 驱动一并从 `EdgeApp.bndrun` 摘除；源码目录保留但不装配、不分发 |

**一句话策略**：`Edge/Backend 二开 + 自有模块闭源 + 前端自研（或前端开源）` —— 这是这个协议组合下唯一干净的商业化路径。

```mermaid
flowchart TD
    A["你要交付的产品形态"] --> B{"会修改 EPL 源码吗"}
    B -->|"只新增 bundle 与配置"| C["需开源的面最小<br/>仅需源码声明"]
    B -->|"要改 core / common / api"| D["必须开源这些改动<br/>建议以 patch 形式发布"]
    C --> E{"前端用哪套"}
    D --> E
    E -->|"仓库自带 UI"| F["AGPL 生效<br/>须向用户提供前端源码"]
    E -->|"自研前端调 JSON-RPC"| G["前端无开源义务"]
    F --> H["可商用<br/>但前端与主题定制须开源"]
    G --> I["可完全闭源商用"]
```

---

## 1. 协议事实核查（仓库实测）

### 1.1 官方声明

`README.md` 第 78-93 行是唯一的整体声明，明确定义了双许可边界：

| 范围 | 协议 | README 原文位置 |
|-|-|-|
| OpenEMS Edge、OpenEMS Backend | EPL-2.0 | `README.md:80-86` |
| OpenEMS UI | AGPL-3.0 | `README.md:88-93` |

根目录同时存在两份协议全文：`LICENSE-EPL-2.0`、`LICENSE-AGPL-3.0`；`ui/LICENSE` 单独放了一份 AGPL-3.0 全文，`ui/package.json` 也标了 `"license": "AGPL-3.0"`。

### 1.2 bundle 级实测统计

Java 源文件**没有**逐文件协议头（`grep "Eclipse Public License" --include=*.java` 结果为 0），协议以每个 bundle 的 `bnd.bnd` 中 `Bundle-License` 字段为准。全仓统计：

| `Bundle-License` 取值 | 数量 |
|-|-|
| `https://opensource.org/licenses/EPL-2.0` | **246** |
| `https://opensource.org/licenses/LGPL-3.0` | 1 |
| `Proprietary (for now)` | 1 |

两个例外：

- `io.openems.edge.katek.edcom/bnd.bnd` → LGPL-3.0（KATEK 的 BMS 通信库，`com.ed.*` 包）
- `io.openems.edge.meter.eastron/bnd.bnd` → `Proprietary (for now)`，`Bundle-Vendor` 是 `Microcare (Destrier Electronics Pty Ltd)`

> ⚠️ 上游（`2026.11.0`）的默认发行装配里**两个都带着**：`EdgeApp.bndrun` 原第 180/408 行是 katek、原第 188/415 行是 eastron。也就是说**上游构建出来的 Edge 发行包自带一个无授权私有 bundle**。
>
> **本仓库状态**：`eastron` 已于 2026-12-01 移除（目录 + 装配两处，提交 `77de65c705`），详见 §4.1；`katek` 与唯一消费者 `io.openems.edge.kaco.blueplanet.hybrid10` 已于 2026-12-07 一并从 `EdgeApp.bndrun` 的 `-runrequires` / `-runbundles` 摘除，**源码目录保留、不删除**，详见 §4.2。剩余两个 KACO bundle（`batteryinverter.kaco.blueplanetgridsave`、`pvinverter.kaco.blueplanet`）走 Modbus，不依赖 EDCOM，予以保留。

### 1.3 协议变更历史（很重要）

```
2017-03-31  79441cdbf  Add license file for AGPL
2017-03-31  e7b6533f6  Set license to AGPL
2018-02-08  14790ff43  Create LICENSE
2018-05-13  92d6da31c  Relicense OpenEMS Edge + Backend to EPL-2.0   ← 分水岭
```

结论：

- **2018-05-13 之前的版本只有 AGPL-3.0**，拿老 tag 做闭源二开是实打实的侵权；
- 2018-05-13 之后 Edge/Backend 稳定 EPL-2.0，已持续 8 年，不是临时政策；
- UI **从未**改成 EPL，一直是 AGPL-3.0。

### 1.4 贡献者授权链条

`.github/CONTRIBUTING.md` 第 10-20 行写明：贡献即同意按所在目录的协议授权（Edge/Backend → EPL-2.0，UI → AGPL-3.0）。**没有**签署把版权转让给协会的 CLA。这意味着：

- ✅ 上游对已发布版本给你的 EPL 授权是**不可撤销**的，你 lock 住 commit 就安全；
- ⚠️ 但上游**无法**代表所有历史贡献者给你一份"整仓商业授权"——所以别指望"找协会买一份授权就能整仓闭源 UI"这种操作；UI 若要闭源，只能去找 AGPL 代码的实际版权人逐个谈，或干脆不用。

---

## 2. EPL-2.0 逐条对照你的诉求

EPL-2.0 是**弱著佐权（weak copyleft）**，保护范围是"模块/文件级"，不是"整个程序级"。这正好是硬件厂商做二开最舒服的协议。

| 你的问题 | 依据条款 | 答案 |
|-|-|-|
| 能闭源分发衍生品吗 | §1 `Modified Works` 定义 | ✅ 能。只有"对 Program 内容增删改"产生的部分才受约束，你自己的独立模块不受约束 |
| 能卖钱吗 | §4 `COMMERCIAL DISTRIBUTION` | ✅ 能，明确允许，还给了商业分发者的赔偿（indemnity）安排 |
| 做成 SaaS 要开源吗 | 全文无网络条款 | ✅ **不用**。EPL 只在 `Distribute`（分发/使他人可获得副本）时触发，纯云端托管不触发 |
| 改了核心要开源吗 | §3.1(a) | ⚠️ 要。分发时 Program 必须同时以源码形式可得，并附带"源码依本协议可得"的声明及获取方式 |
| 能换成我自己的 EULA 发给客户吗 | §3.1(b) | ⚠️ 可以，但要满足 4 个条件：免责声明、不限制 §3.2 的源码权利、下游继续受 §3 约束 |
| 能删掉版权/商标声明吗 | §3.3 | ❌ 不能删除，但可以追加你自己的声明 |
| 专利风险 | §2.2 | ✅ 贡献者给你专利授权；你若就该代码发起专利诉讼，授权自动终止 |
| 能用 OpenEMS 商标吗 | 协议未授予 | ❌ 不能（详见第 7 节） |

### 2.1 关键机制：什么算 "Modified Works"

EPL-2.0 §1 原文（`LICENSE-EPL-2.0:41-48`）：

> "Modified Works" shall mean any work ... that results from an addition to, deletion from, or modification of the contents of the Program, including ... any new file in Source Code form that contains any contents of the Program. **Modified Works shall not include works that contain only declarations, interfaces, types, classes, structures, or files of the Program solely in each case in order to link to, bind by name, or subclass the Program or Modified Works thereof.**

这段是整份协议对你最有价值的一句话：**"为了链接、按名绑定、继承而只包含声明/接口/类型"的作品，不算 Modified Works。**

翻译成工程语言：

| 你的动作 | 判定 | 能否闭源 |
|-|-|-|
| 新建 bundle，`import io.openems.edge.ess.api.*`，实现 `SymmetricEss` | 仅为链接而引用接口 → 独立模块 | ✅ 可闭源 |
| 写 `@Component` 控制器，注入 `@Reference` 的 EPL 服务 | 独立模块 | ✅ 可闭源 |
| 继承 `AbstractOpenemsComponent`，逻辑全自己写 | 属于"subclass"用途，实践上按独立模块处理 | ✅ 可闭源（但建议优先用组合而非继承，减少争议） |
| 把 `SumImpl` 的代码拷进你的包改名 | 新文件**含 Program 内容** → Modified Work | ❌ 必须 EPL |
| 直接改 `io.openems.edge.core` 里的文件 | Modified Work | ❌ 必须 EPL 开源该改动 |
| 给你的私有 bundle 打 EPL 模块的 patch | Modified Work | ❌ 必须开源 |

**工程建议**：把"改核心"降到最低。EPL 的红利就在于——你用**新增 bundle + OSGi 服务 + Channel** 扩展出来的东西全部可以闭源，只要不动人家的文件。做光储充 EMS，设备驱动、策略控制器、云端业务、App 几乎全都可以落在"新增 bundle"这一类里。

---

## 3. 最大的坎在 UI：AGPL-3.0

### 3.1 AGPL 到底卡在哪

AGPL-3.0 比 GPL 多一条 §13（Remote Network Interaction）：**只要用户能通过网络与你的修改版交互，你就必须向他们提供完整对应的源码。**

对你的场景意味着：

- 你把 Edge 装进柜子卖给客户，客户用浏览器打开 Web UI → 这就是"通过网络交互" → 触发 §13；
- 你**没有**把 Angular 代码编译进硬件，只是让 Edge 托管静态文件 → 依然是分发 + 网络交互，双重触发；
- 你**改了一个 logo、换了一套配色**（`ui/src/themes/` 下改文件） → 这就是"修改版" → **必须开源你改过的整个前端**。

> 换 logo 也算修改，这是很多人栽跟头的地方。AGPL 不看改动大小，看是否形成"基于该作品的修改版"。

### 3.2 三种处置方案

> **本项目已选定方案 C 并落地（2026-12-01）：`ui/` 目录整体删除，共 1644 个跟踪文件。** 下表的 A / B 保留在此，仅作为决策依据与备选路线存档。

| 方案 | 做法 | 成本 | 闭源程度 | 适用 |
|-|-|-|-|-|
| **A. 原样使用** | 前端一个字节不改，部署时附"源码见 https://github.com/OpenEMS/openems 某 commit" | 极低 | 前端不闭源，但也没你的东西 | 内部试点、 demo、非商业项目 |
| **B. Fork 并开源前端** | 改品牌、加页面，把 fork 的 UI 仓库公开（AGPL），后端与 Edge 保持闭源 | 中 | **前端开源、后端闭源** | 大多数厂商的现实选择；前端通常不是核心 IP |
| **C. 自研前端（✅ 已采用）** | 不碰 `ui/`，自己写 Web/App，通过 Edge 的 `Controller.Api.Websocket`（默认 8085）走 JSON-RPC | 高（上游 UI 约 985 个 ts 文件 / 10.4 万行） | **完全闭源** | 要做品牌化产品、要上小程序/App、有前端团队 |

**方案 C 的法律边界**（关键）：

- 自研前端通过 **WebSocket + JSON-RPC 协议**与 Edge 通信，属于**独立程序之间的网络通信**，不构成 AGPL 意义上的"结合成一个作品"——这也是几乎所有商业公司绕开 AGPL 的标准做法；
- 但你不能把 AGPL 前端的代码片段、组件、样式表复制进你的新前端；
- 你也不能把两者打进**同一个构建产物**（比如把 Angular 源码和自己的代码混在一个 `ng build` 里）——那会被视为一个作品；
- 你的 Edge 是 EPL，本来就不受 AGPL 传染，两边通过 socket 通信是干净的。

### 3.3 别指望"买一份授权"

仓库内**没有任何** UI 商业授权的入口，`README.md` 只提到可以加入 OpenEMS Association（会员制，用于社区与路线图影响力，不是授权买卖）。理论上你可以直接联系 AGPL 代码的版权人（协会 + FENECON + 各贡献者）谈双许可，但 8 年、几十家贡献者的版权分散，实操难度极高。**方案 B 或 C 更现实。**

### 3.4 删除 `ui/` 时连带改了什么（已执行）

删目录很简单，难的是把围绕它的**构建与工具链**一并摘干净，否则会在 CI 或打包时才炸。2026-12-01 实际改动如下：

| 文件 | 改动 | 不改的后果 |
|-|-|-|
| `ui/`（1644 个文件） | 整体删除 | — |
| `.github/workflows/build.yml` | 删除 `build-ui` job | CI 每次 push 尝试 `npm ci` 失败 |
| `.github/workflows/release.yml` | 删除 `build-ui` job；`release` 的 `needs` 去掉它；移除 `openems-ui.tar.xz` 产物 | 打 tag 时 release 流程失败或发布空产物 |
| `.github/workflows/docker.yml` | 矩阵去掉 `ui-edge` / `ui-backend` | 构建镜像时 Dockerfile 不存在 |
| `tools/docker/ui/` | 整目录删除 | 同上 |
| `tools/gitpod/openems-ui/` | 整目录删除 | — |
| `tools/common.sh` | `common_build_ui` 改为明确报错；**Android / iOS / `create_ios_app_release` 三个函数整体删除**（145 行）；`common_build_edge_and_ui_in_parallel` 只构建 Edge | 调用方拿到晦涩的 `npm: command not found`，或读到永远执行不到的死代码 |
| `tools/drone/openems-android.sh` | 删除（构建 `openems-android` 镜像，全仓库无调用者） | 误导维护者以为还有 App 构建能力 |
| `tools/deploy/ios/` | 整目录删除（Fastlane 与版本号 Ruby 脚本，仅被已删除的 iOS 函数引用） | 无用工具链残留 |
| `tools/create-release.sh` | 删除（整条流程依赖 FENECON 内网 `origin`、`git-flow`、`code` 命令与 `ui/` 的 changelog 文件，且末段自带 `git push`） | 走到一半必然失败，还可能误推到上游仓库 |
| `tools/build-debian-package.sh` | 去掉 UI 打包段（不再复制 `ui/target`、不再写 changelog.json） | 打包脚本因 `ui/target` 不存在而中断 |
| `tools/prepare-commit.sh` | 末尾删除前端 `npm install` / `ng lint` / `ng build` / Karma 段落 | 每次提交前整理脚本都在最后一步炸掉 |
| `.github/dependabot.yml` | 删除 npm `/ui` 生态 | 每周对不存在的目录开依赖 PR |
| `codecov.yml` | 删除 `openems_ui` 组件 | 覆盖率报告出现空组件 |
| `.ona/automations.yaml` | 删除 `installUiDeps` 任务与 `uiDevServer` 服务 | 每任务失败一次 |
| `.gitpod.yml` | 删除 UI 任务与 4200 端口 | 启动即失败 |
| `.github/skills/oe-ui-test/` | 整目录删除 | 指向不存在目录的技能说明 |
| `.devcontainer/Dockerfile`、`.gitpod.Dockerfile` | 保留 Node 安装（无害，见下） | — |

**刻意保留的部分**：

- `tools/debian/etc/nginx/conf.d/80.conf` **保留**。它把 `/websocket` 反代到 8085、`/rest/` 反代到 8084，正是自研前端要用的入口契约；只是 docroot `/usr/share/openems/www` 由你的前端产物填充。
- `tools/prepare-commit.sh` 里的 `ui` 目录名白名单**保留**。那只是遍历目录时的跳过列表，目录不存在则无影响。
- `.devcontainer` / `.gitpod.Dockerfile` 里的 Node 安装**保留**。它们不参与产品构建，删掉反而增加与上游的 diff。

---

## 4. 两个必须处理的 bundle

### 4.1 `io.openems.edge.meter.eastron` — ✅ 已移除

```
Bundle-License: Proprietary (for now)
Bundle-Vendor: Microcare (Destrier Electronics Pty Ltd)
```

`Proprietary (for now)` 的法律含义是：**作者保留所有权利，没有给你任何使用许可**。"代码在公开仓库里"不等于"你可以用"。

**它原本提供什么**（供参考，代码已不在仓库中）：Eastron / Microcare SDM 系列导轨电表的 Modbus 驱动，两个 Factory-PID：

| Factory-PID | 设备 | 说明 |
|-|-|-|
| `Meter.Eastron.SDM120` | SDM120 | 单相导轨电表 |
| `Meter.Microcare.SDM630` | SDM630 / SDM72D-M-2 | 三相导轨电表 |

**已执行的处理（2026-12-01）**：

| 步骤 | 动作 | 状态 |
|-|-|-|
| 1 | 删除 `io.openems.edge.meter.eastron/` 整个目录（19 个被跟踪文件，经 `git rm -r`，可从 git 历史恢复） | ✅ |
| 2 | 从 `EdgeApp.bndrun` 摘掉 `-runrequires` 与 `-runbundles` 各一条 | ✅ 现 205 requires / 349 bundles，无残留 |
| 3 | 全仓检索 `eastron` / `microcare`，确认无其他模块引用 | ✅ 仅剩 `io.openems.edge.core` 的 App 死链 |

**移除后对功能的影响**：**零**（前提是不接 SDM120 / SDM630）。它只是设备驱动，不参与任何核心控制逻辑——控制器只认 `ElectricityMeter` 的通道，与具体哪家驱动无关；体积与启动耗时的差异可忽略。

**唯一的遗留：一处 App 死链。** `io.openems.edge.core` 里的下列代码仍指向已删除的 bundle：

- `io.openems.edge.app.meter.EastronMeter`（`@Component(name = "App.Meter.Eastron")`）
- `io.openems.edge.app.common.components.CommonComponents#internMeter()`
- `io.openems.edge.app.common.props.MeterIntegrationUtil#resolveInternMeterDependencyAndGetMeterId()`

这些类**编译期不依赖** eastron bundle（只生成配置 JSON），所以不删也不影响编译与单测。后果只有一个：如果有人通过上游 AppManager 点"Eastron 电表"安装向导，会尝试创建不存在的 `Meter.Microcare.SDM630` 组件而失败。

本项目前端自研、不走上游 AppManager，因此**保留死链**（选方案 A）。这样做的好处是**一个上游文件都不用改**，EPL 开源义务面压到最小。若将来要用 AppManager，再一并清理这三个文件（属修改上游文件，对应 patch 需开源）。

---

#### 4.1.1 以后现场要接 SDM 系列表：自写驱动

这是**纯工作量问题，不是合规问题**。EPL-2.0 允许你自由编写、闭源分发自己的驱动，寄存器映射照着厂商手册做即可。

```mermaid
flowchart TD
    A["现场遇到导轨电表"] --> B{"是 SDM120 / SDM630 吗"}
    B -->|是| C["私有驱动已移除，必须自写"]
    B -->|否| D["先查现成 EPL 驱动 io.openems.edge.meter.*"]
    D --> E{"找到可用驱动"}
    E -->|是| F["直接配置使用"]
    E -->|否| C
    C --> G["克隆 chint 骨架 — Config / 接口 / Impl / bnd.bnd / readme"]
    G --> H["按厂商手册把寄存器映射到 ElectricityMeter 通道"]
    H --> I["装进自建 application 的 bndrun，不动上游 EdgeApp.bndrun"]
    I --> J["现场验证 — 电压 / 电流 / 有功 / 电能方向"]
    J --> K{"读数与表盘一致"}
    K -->|否| L["排查字节序 / 寄存器基址偏移 +1 / unitId"]
    L --> J
    K -->|是| M["闭源发布，Bundle-License 填自有协议"]
```

**推荐模板：`io.openems.edge.meter.chint`**（EPL-2.0，6 个文件 436 行，是本仓库里最精简的 Modbus 电表驱动，且同样是"单相 + 三相"两款，结构可以 1:1 对照）：

| 要写的文件 | 参照 | 作用 |
|-|-|-|
| `Config.java` | `chint/ddsu666/Config.java` | `@ObjectClassDefinition` 配置项：`modbus_id`、`modbusUnitId`、`type`（GRID / PRODUCTION / CONSUMPTION）、`invert`、`phaseRotation` |
| `<Name>.java`（接口） | `chint/ddsu666/MeterChintDdsu666.java` | 继承 `OpenemsComponent`，声明 `@Nature` 或直接 `extends ElectricityMeter` |
| `<Name>Impl.java` | `chint/dtsu666/MeterChintDtsu666Impl.java` | 核心：`extends AbstractOpenemsModbusComponent`，实现 `ElectricityMeter, ModbusComponent, ModbusSlave`，在 `defineModbusProtocol()` 里用 `FC3ReadHoldingRegistersTask` / `FC4ReadInputRegistersTask` + `FloatDoublewordElement` / `UnsignedWordElement` 把寄存器映射到 `ElectricityMeter.ChannelId.*` |
| `bnd.bnd` | `io.openems.edge.meter.chint/bnd.bnd` | `-buildpath` 加 `io.openems.edge.meter.api`、`io.openems.edge.bridge.modbus`、`io.openems.edge.common`；`Bundle-License` 填**你自己的**协议（可闭源） |
| `readme.adoc` | 同上目录 | bnd 构建要求，缺了会报错 |

**关键映射点**（少一个现场就显示不全）：

| 通道 | 必填性 |
|-|-|
| `ACTIVE_POWER` | 必须（控制器全靠它，防逆流/需量/三相平衡都读这个） |
| `ACTIVE_CONSUMPTION_ENERGY` / `ACTIVE_PRODUCTION_ENERGY` | 必须（按 `type` 区分方向，否则电费统计错） |
| `VOLTAGE_L1/L2/L3`、`CURRENT_L1/L2/L3` | 三相表必须（三相平衡控制器依赖） |
| `FREQUENCY`、`REACTIVE_POWER`、`VOLTAGE_L1_L2` 等 | 可选，有就填 |

**四个实操注意点**：

1. **字节序**：SDM 系列默认是大端，用 `FloatDoublewordElement` 通常直接可读；若读到乱数，换 `FloatDoublewordElement` 的 `byteOrder` 或在 `Config` 里加个 `invert` 开关。
2. **寄存器基址偏移**：手册里的地址多数是"协议地址"，部分厂商手册写的是"寄存器号"，两者差 1，接线后先单个读数验证，别一次写完再调。
3. **装进自己的装配**：不要把新 bundle 加进上游 `EdgeApp.bndrun`（那算修改上游文件），加到你自建的 `com.sl.ems.application` 的 `.bndrun` 里。
4. **⚠️ 寄存器资料要自己从厂商官网取。** 被删的 bundle 里曾附带 `doc/SDM120-MODBUS_Protocol.pdf` 与 `doc/SDM630Register1-5.pdf`，这两个 PDF 也在 `git rm` 范围内（已删除）。它们随私有 bundle 授权分发，**不要从 git 历史恢复它们当作开发依据**——请到厂商官网下载公开版数据手册，避免在"资料获取"环节再引入一个授权瑕疵。

**工作量参考**：单款表约 1~2 人天（含现场读数验证）；两款表共用一套骨架，第二款通常半天。


### 4.2 `io.openems.edge.katek.edcom` — ✅ 已排除装配

**这个 bundle 是什么**：KATEK Memmingen GmbH 的 **EDCOM 8.1 协议 Java 库**（版权归 KATEK，LGPL-3.0），由 FENECON 包装成 OSGi bundle。它**不实现任何 OpenEMS 组件**，只提供底层协议栈：通过 TCP 9760 端口 + mDNS（`_centurio._tcp.local.`）发现并连接 KATE/KACO 的 10 kW 混合逆变器，做设备发现、读运行数据/参数、写配置与控制命令、事件通知。唯一消费者是 `io.openems.edge.kaco.blueplanet.hybrid10`（KACO blueplanet hybrid 10 驱动）；`com.ed.*` 包就是 KATEK 原码，每个 Java 文件头部都带 LGPL 声明。

**如果要用它，LGPL 的义务是**（动态链接场景，OSGi 天然满足）：保留声明、附 LGPL 全文；允许最终用户**替换**库（OSGi 可替换 bundle）；你若改了库本身，修改部分须 LGPL。另有针对 **User Product** 的反 Tivoization 条款（LGPLv3 §4 Installation Information）：面向消费者的整机须提供"安装并运行修改后版本"所需信息（固件签名不锁死、允许侧载 bundle）。工控柜/工商业储能一般不算 User Product，风险低；户用一体机要留意。

**本仓库的选择**：非 KATEK 场景不分发它，义务直接归零。已执行（2026-12-07）：

| 步骤 | 动作 | 状态 |
|-|-|-|
| 1 | 从 `EdgeApp.bndrun` 的 `-runrequires` 摘掉 `io.openems.edge.katek.edcom` | ✅ |
| 2 | 从 `-runbundles` 摘掉 `io.openems.edge.katek.edcom` | ✅ |
| 3 | 同步摘掉 `io.openems.edge.kaco.blueplanet.hybrid10` 两处（唯一消费者，留着会让 resolve 因缺包失败） | ✅ |
| 4 | **保留**两个 bundle 的源码目录（不 `git rm`），仅不装配、不进发行包 | ✅ |
| 5 | 确认无其他 bundle 依赖 EDCOM；另两个 KACO bundle 走 Modbus，保留 | ✅ |

**为什么保留源码目录**：LGPL 义务在**分发**时触发，不是在仓库里存在时触发。保留源码便于日后现场真出现 KACO 逆变器时快速恢复；删除目录则要从 git 历史取回，且与 eastron（无授权、必须彻底删除）的处理逻辑不同，不要混为一谈。

**如何恢复**（若现场确定要接 KACO hybrid 10）：把上面 4 行按字母序加回 `EdgeApp.bndrun` 的 `-runrequires` / `-runbundles`，重跑 `resolve.EdgeApp`，并履行 LGPL 义务——随发行包附 LGPL-3.0 全文、保留 KATEK 版权声明、确保用户可替换该 bundle；户用产品再评估 §4 Installation Information。注意：这些改动属于修改上游装配文件，须计入 §7.2 的源码声明。

---

## 5. 第三方依赖

`EdgeApp.bndrun` 里除 `io.openems.*` 外还有约 40 个外部 bundle。抽查结果：

| 依赖 | 协议 | 备注 |
|-|-|-|
| `com.fazecast.jSerialComm` 2.11.4 | **LGPL-3.0 或 Apache-2.0 双许可** | 实测其 `pom` 同时声明两者 → **选 Apache-2.0**，无 LGPL 义务 |
| `org.apache.felix.*`、`org.osgi.*`、`org.ops4j.pax.logging` | Apache-2.0 | 无义务 |
| `com.google.gson` / `guava` / `protobuf` / `okhttp` / `opencsv` | Apache-2.0 | 无义务 |
| `javax.jmdns` | Apache-2.0 / LGPL 双许可 | 选 Apache-2.0 |
| `com.sun.jna` | Apache-2.0 / LGPL 双许可 | 选 Apache-2.0 |

`cnf/pom.xml` 已经是 SBOM 形态（bnd 的 `-pom` 生成），可以直接用于依赖协议扫描。**建议**：交付前跑一次 `mvn license:aggregate-add-third-party` 或 CycloneDX，把结果作为合规证据留档。

---

## 6. 商标：协议不等于品牌授权

EPL-2.0 和 AGPL-3.0 **都不授予商标权**。这意味着：

| 可以 | 不可以 |
|-|-|
| 在文档里写"基于 OpenEMS Edge（EPL-2.0）开发" | 把产品命名为 "OpenEMS xxx"、"OpenEMS EMS 2000" |
| 在 `NOTICE` 里致谢上游 | 使用 OpenEMS / FEMS 的 logo、域名、视觉标识 |
| 说明兼容性 | 宣称"OpenEMS 官方"、"官方认证"（除非真的拿到授权） |

"FEMS" 是 FENECON 的商业产品名，比 "OpenEMS" 更敏感——绝对不能出现在你的产品名里。

---

## 7. 落地合规清单

### 7.1 研发侧

- [ ] **锁定基线**：fork 时记录 `commit hash` + 日期 + `LICENSE-EPL-2.0` / `LICENSE-AGPL-3.0` 快照，存进内部合规档案（本文实测基线：tag `2026.11.0` / commit `3eb006a`，2026-10-30）
- [x] **目录划分** ✅ 2026-12-07 已完成：以目录名区分代码归属，边界写在 [13 · §4](./13-closed-source-deployment.md) 与本文 §7.4
  - `io.openems.*/`（仓库根目录，244 个上游 EPL bundle，**现状就在这里改**；任何改动都是 Modified Work）
  - `com.sl.*/`（**根目录一级**，自研 bundle 与私有协议驱动，闭源；创建步骤见 [13 · §4](./13-closed-source-deployment.md)）
  - 上游改动**不建副本目录**，用 git 提交历史追踪（当前 6 行），出货时在 `SOURCE-OFFER.txt` 列修改清单
- [x] ~~**禁止跨层复制**~~ ✅ 2026-12-07 已接入 CI：脚本 [`tools/check-compliance.py`](../../tools/check-compliance.py)，独立 workflow [`compliance.yml`](../../.github/workflows/compliance.yml) 调用；本地直接跑 `python3 tools/check-compliance.py`。脚本与 workflow 均为新增文件，不扩大上游 diff，能力边界见 §7.4
- [x] ~~**剔除 eastron**~~ ✅ 2026-12-01 已移除（目录 + bndrun 两处，App 死链保留）
- [x] ~~**非 KATEK 场景剔除 katek**~~ ✅ 2026-12-07 已排除装配（`EdgeApp.bndrun` 四处，连同唯一消费者 KACO hybrid10；源码目录保留）
- [x] ~~**前端决策**：方案 A/B/C 三选一~~ ✅ 选定方案 C：`ui/` 已整体删除（2026-12-01，1644 个文件，含 `ui/AGENTS.md`），配套清理见 §3.4

### 7.2 交付侧（每个出货版本）

- [ ] 发行包内附 `LICENSE-EPL-2.0` 全文
- [ ] 附 `SOURCE-OFFER.txt`：**从 [`SOURCE-OFFER.template.txt`](./SOURCE-OFFER.template.txt) 复制填写**，模板已含 8 节（产品信息 / 上游基线 / 获取方式 / 修改清单 / 独立模块 / 第三方组件 / 权利保留 / 出货勾选）。核心必填项：
  - 声明"本产品包含依 EPL-2.0 分发的 OpenEMS 代码，源码依该协议可得"
  - 获取地址（可长期访问的 URL 或书面索取方式）
  - 你修改过的文件清单 / patch（当前基线：`EdgeApp.bndrun` 的 eastron 与 katek/kaco 两批移除）
  - 上游基线 commit `3eb006a`
- [ ] 设备 Web 界面或说明书里提供源码获取入口（AGPL 若走方案 B，此处须能直接下载前端源码）
- [ ] 保留所有原始版权、专利、商标声明（EPL §3.3）

### 7.3 法务 / 商务侧

- [ ] **软著登记**：二开代码可以登记，但不要把 EPL/AGPL 代码登记为"自主原创"；登记材料里如实说明"基于 OpenEMS（EPL-2.0）修改"，避免后续被认定为虚假申报
- [ ] **投标 / 客户尽调材料**：准备一份《开源合规声明》，说明用了哪些开源组件、协议、义务履行方式。国企/央企光储项目越来越常问这个
- [ ] **供应商条款**：如果你的 EPC 分包商也改代码，合同里要求他们把 EPL 改动回传给你，避免源码义务失控
- [ ] **出口/认证**：协议本身不影响 CE / 3C / 并网认证，但认证机构可能要求提供软件物料清单

### 7.4 CI 合规边界检查（`tools/check-compliance.py`）

自研 bundle 放**根目录一级**的 `com.sl.*/`（与上游 bundle 同级），只允许 `import` / `extends` / `implements` 上游类型。检查脚本 [`tools/check-compliance.py`](../../tools/check-compliance.py) 由**独立**的 [`compliance.yml`](../../.github/workflows/compliance.yml) 调用；本地直接跑 `python3 tools/check-compliance.py`。脚本与 workflow 都是新增文件，未改动上游 `build.yml` 与 `build.gradle.kts`，因此不扩大 EPL 开源面。

| 检查项 | 拦截内容 | 能力 |
|-|-|-|
| `namespace` | `com.sl.*/` 下声明 `package io.openems.*`，或源码落在 `io/openems/` 路径 | **强**：硬规则，零误报；import 不受限 |
| `clones` | 自研方法体与上游任一方法体相似度 ≥ 65%（归一化 token 的 5-gram Jaccard，≥ 25 token 才参与） | **较强**：能抓到"复制后改名/改注释"；高度重写的代码抓不到，仍需评审 |
| `upstream` | 相对基线 `3eb006a` 修改 `io.openems.*` 任何文件（含未提交改动） | **强**：git diff 事实判定；白名单仅允许 eastron 整体删除与 `EdgeApp.bndrun` 那 6 行装配摘除 |
| `sdk` | `com.sl.*/` 内嵌 `.jar`/`.so`/`.dll`，`-includeresource` 嵌 jar，已知高风险依赖，`System.loadLibrary`/`Native.load` | **弱**：只能做粗筛。许可证判定与链接方式无法由 CI 可靠判断，后两项只告警不阻断 |

**关键结论**：三个坑里，前两个（复制上游实现、改上游 core）可以用 CI 强拦截；第三个（厂商 SDK 的 LGPL/GPL 义务）**不能只靠 CI**——静态分析无法判断 SDK 许可证与链接语义，必须由人工在引入依赖时确认，并把结论写进 `SOURCE-OFFER.txt` 的第三方组件清单。

- 克隆检测的阈值与基线写在脚本顶部常量，调整后须同步本节；
- 确需修改上游文件时，走「更新脚本白名单 + 在 `SOURCE-OFFER.txt` 登记修改清单」两步，diff 保留在 git 提交历史中（不建 patch 副本目录），缺一不可；
- 脚本在基线 tag 缺失时会自动从 `origin` 拉取 `2026.11.0`；离线环境可用 `--no-fetch` 跳过该项（会给出告警）。

---

## 8. 风险矩阵

| 风险 | 触发条件 | 后果 | 缓解 |
|-|-|-|-|
| 被认定未履行 EPL 源码义务 | 改了 core 但没发布源码，且被上游/竞品/客户发现 | 停止分发、补开源、赔偿；商誉损失 | 用 patch 管理改动，出货即发布 |
| 前端 AGPL 违规 | 从 git 历史恢复 `ui/` 并改品牌 | 同上，且 AGPL 惩罚性更强（覆盖整个前端） | ✅ 已整体删除；自研前端另仓 |
| 用了 eastron 私有 bundle | 直接发默认发行包（或从 git 历史误恢复该目录） | 被 Microcare 主张侵权 | ✅ 已从本仓库移除；自建 bndrun 里不要再加回 |
| 误把 katek 打进发行包 | 从上游 `EdgeApp.bndrun` 重新生成装配，或未履行 LGPL 义务 | 触发 LGPL 声明/替换义务，户用产品还有反 Tivoization 要求 | ✅ 已排除装配；若恢复须连同 KACO 驱动一起加回并履行 LGPL |
| 把 EPL 代码抄进私有模块 | 图省事复制实现 | 私有模块被迫开源，商业价值丧失 | ✅ CI 强拦截（`namespace` + `clones`，见 §7.4）+ 代码评审兜底 |
| 用了 2018 年前的版本 | 拿了老 tag | 实际是 AGPL 义务，全栈开源 | 只用 2018-05-13 之后的版本 |
| 商标侵权 | 产品名叫 "OpenEMS xxx" | 被要求改名、下架 | 只做"基于…开发"的表述 |
| 上游未来换协议 | 几年后上游改 AGPL | 已获授权不可撤销，但你无法升级 | 锁定 fork，做长期维护准备 |

---

## 9. 三条路线怎么选

| 路线 | 前端 | 需开源的部分 | 适合谁 |
|-|-|-|-|
| **保守**：全量二开 + UI 原样 | 上游 UI 不改 | 无（只需指向上游源码） | 做内部试点、验证可行性、POC |
| **主流**：Edge/Backend 二开 + 前端 fork 并开源 | 你的品牌 UI，AGPL 公开 | 你改过的 EPL 代码 + 整个前端 | 大多数设备厂商；前端开源不影响卖硬件 |
| **彻底**：Edge/Backend 二开 + 自研前端/App/小程序 | 完全自研 | 仅你改过的 EPL 代码 | 要做品牌化产品、要上移动端、有前端团队 |

对光储充 EMS 的具体判断：

- **核心 IP 在哪？** 在你的设备驱动适配（华为/阳光/比亚迪/宁德/固德威的 PCS、BMS、电表协议）、你的策略控制器（需量控制、防逆流、峰谷套利、需量申报）、你的云端运营平台。这些**全都可以做成闭源 bundle**，因为 EPL 允许。
- **前端是不是核心 IP？** 通常不是。开源一个 Angular 前端，客户拿去也拼不出你的硬件适配和策略。所以**方案 B 的性价比最高**。
- **什么绝对不能碰？** 不要试图把 UI 改成闭源——这是唯一会真正咬人的地方。

---

## 10. 常见误区速查

| 说法 | 对不对 | 正解 |
|-|-|-|
| "OpenEMS 是 AGPL，所以完全不能商用" | ❌ | Edge/Backend 是 EPL-2.0，2018 年起就是；只有 UI 是 AGPL |
| "AGPL 只要不修改就不用开源" | ⚠️ 半对 | 不分发、不提供网络服务才真没事；一旦交付设备或对外提供 Web 界面，至少要给出源码获取途径 |
| "OSGi 是动态链接，所以随便用" | ⚠️ 半对 | 只 import 接口可以；复制实现进自己的包就变 Modified Work |
| "国内 AGPL 执行不了" | ❌ | 中国是伯尔尼公约成员国，国内已有法院认可 GPL 系许可效力的判例，不要赌 |
| "内部改了自己用，不发出去就没事" | ✅ | 对。EPL/AGPL 都只在分发（AGPL 还包括网络交互）时触发 |
| "开源就是免费，不能收费" | ❌ | EPL §4 明确允许商业分发，你可以卖硬件、卖服务、卖订阅 |
| "加入协会就等于买了商业授权" | ❌ | 会员是社区参与，不是授权买卖 |

---

## 11. 免责声明

本文基于 2026-11-29 的仓库快照（commit `4eef7fc24`）做技术性核查，协议条款解读为工程视角的通行理解，**不构成法律意见**。涉及具体产品出货、软著登记、投标响应时，请由你的法务团队或外部律师结合产品形态出具正式意见。协议文本以 `LICENSE-EPL-2.0`、`LICENSE-AGPL-3.0` 原文为准。
