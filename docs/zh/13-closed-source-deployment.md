# 13 · 闭源商用与两种部署形态的开源边界

> 本文回答一个具体问题：**产品要闭源商用、核心代码不给客户，到底哪些代码必须开源或开放，哪些可以完全闭源？**
> 场景限定为本项目实际情况：Edge 部署在客户厂区，EMS 平台大概率走 SaaS，也可能因隐私/数据安全整体私有化到客户内网；后续还要对接大量私有协议的电器设备。
> 本文只写**最终做法与交付清单**。协议条款依据见 [08 · 协议事实](./08-license-and-commercial.md)，版本与 JDK 基线见 [09 · 商用落地](./09-commercial-baseline.md)。

**关键术语**（点击跳转）：[EPL-2.0](./00-技术名词说明.md#EPL-2.0) · [Modified Works](./00-技术名词说明.md#Modified Works) · [分发](./00-技术名词说明.md#分发) · [SaaS](./00-技术名词说明.md#SaaS) · [闭源](./00-技术名词说明.md#闭源) · [bundle](./00-技术名词说明.md#bundle) · [SBOM](./00-技术名词说明.md#SBOM)

---

## 0. 一句话结论

**你的核心代码能否闭源，只由两件事决定：① 有没有"分发"；② 有没有"改上游文件"。**

- 私有协议设备驱动、策略控制器、认证服务都是**新增 bundle** → 天然闭源，做得再多也不触发开源义务；
- Backend 跑在你自己服务器（SaaS）→ **不构成分发**，零义务；
- 唯一要"开源"的，是**你改过的那几个上游文件**——当前基线只有 `EdgeApp.bndrun` 的 6 行删除。

注意：这里说的"开源"不是把产品公开，而是**那几个被你改过的上游文件以 EPL-2.0 提供源码**。

---

## 1. 先分清三个词

| 词 | 含义 | 对应到本项目 |
|-|-|-|
| **开源** | 以 EPL-2.0 授权公开**你改过的**上游文件源码 | 仅 `EdgeApp.bndrun` 6 行删除所在文件 |
| **开放获取** | 给一份声明 + 地址，指向**未改的**上游代码 | 上游代码本来就在 GitHub，指个 commit `3eb006a` 即可，不需要开放你自己的东西 |
| **闭源** | 自研代码谁也不给 | 自研 bundle、自研前端、SaaS 后端 |

```mermaid
flowchart TD
    A["一段代码要不要公开?"] --> B{"是不是你改过的上游文件?"}
    B -->|"是"| C["以 EPL 开源该文件<br/>真正的开源义务"]
    B -->|"否, 是新增 bundle"| D["独立模块 → 闭源"]
    A --> E{"有没有分发?"}
    E -->|"SaaS 自营服务器"| F["连声明都不用附"]
    E -->|"二进制交给客户"| G["附协议全文 + SOURCE-OFFER"]
```

---

## 2. 两个开关与一条关键例外

### 2.1 开关一：有没有"分发"

EPL-2.0 只在 `Distribute`（分发，即使他人可获得副本）时触发，**全文无网络条款**（与 AGPL 的本质区别）。

| 部署形态 | 是否分发 | 后果 |
|-|-|-|
| Backend 跑在你自己服务器，客户远程访问 | ❌ 否 | **零义务**：不用附协议全文、不用附 SOURCE-OFFER、改过的上游文件也不用公开 |
| Edge 装在客户厂区 | ✅ 是 | 触发 Edge 的附随义务（很轻，见 §3） |
| Backend 部署到客户内网 | ✅ 是 | 额外触发 Backend 的附随义务 |

> 运维含义：**SaaS 是最大的合规红利**。哪怕 Backend 里改过上游代码，只要不把二进制交出去，就没有 EPL 源码义务。

### 2.2 开关二：有没有改上游文件

EPL-2.0 §1 的例外条款是整个闭源方案的支点：

> "仅为链接、按名绑定、继承而包含声明/接口/类型的作品，不算 Modified Works。"

工程语言：**新建 bundle、只 import 上游接口、实现自己的逻辑 = 法律上不算"改了人家东西"**。

| 动作 | 判定 | 闭源 |
|-|-|-|
| 新增 bundle，`import io.openems.edge.ess.api.*`，实现 `SymmetricEss` | 独立模块 | ✅ |
| `@Component` 注入 `@Reference` 的 EPL 服务 | 独立模块 | ✅ |
| 只引用 `ChannelId` 常量、继承接口默认方法 | 独立模块 | ✅ |
| 把上游某个 `Impl` 的实现代码复制进你的包改名 | 新文件含 Program 内容 → Modified Work | ❌ |
| 修改 `io.openems.edge.core` 里的文件 | Modified Work | ❌ |
| 改 `bnd.bnd` / `bndrun` 装配配置 | **配置也算源码** → Modified Work | ❌ |

> ⚠️ 三个会毁掉闭源的坑：复制上游实现代码、改上游 core 加接口或修 bug、图省事把上游装配文件直接改掉。前两者必须开源对应文件；第三者正是本项目已有的 6 行 diff（见 §5）。

---

## 3. 场景 A：SaaS 方案（大概率）

**Backend 跑在你自己服务器，Edge 在客户厂区。**

### 3.1 Backend 层：零义务

- 不构成分发 → 不附 `LICENSE-EPL-2.0`、不附 `SOURCE-OFFER.txt`、改过的上游文件也不用公开；
- 认证 bundle `io.openems.backend.authentication.platform20`（[契约 v1.0 §4](./12-integration-contract.md)）是新增文件 → 闭源；
- 云端业务、元数据、告警等自研代码 → 闭源。

### 3.2 Edge 层：轻量附随义务

Edge 在客户厂区 = 分发，但**只需要做三件事**：

1. 随包放一份 `LICENSE-EPL-2.0` 全文；
2. 放一份 `SOURCE-OFFER.txt`：声明"本产品包含依 EPL-2.0 分发的 OpenEMS 代码，源码依该协议可得，获取地址……"；
3. 提供一个可长期访问的源码地址或书面索取邮箱——指向上游 commit `3eb006a` 即可，因为上游代码本来就公开。

模板已备好：[`SOURCE-OFFER.template.txt`](./SOURCE-OFFER.template.txt)，8 节结构，填写「【】」字段即可。

### 3.3 前端层：完全闭源

- 自研前端在独立仓库 `sl-ems-frontend`，走 WebSocket JSON-RPC；
- 不涉及 AGPL：上游 `ui/` 已整体删除（[08 · §3.4](./08-license-and-commercial.md)），不存在"网络交互触发 AGPL §13"的路径；
- 前端代码交付给客户浏览器也不构成 EPL 代码的分发。

### 3.4 私有协议设备驱动

Edge 侧要接的私有协议设备（PCS、BMS、电表、充电桩），全部按 §4 的配方做成新增 bundle → **100% 闭源**，且不影响 Edge 那份声明（独立模块不是 Modified Work）。

---

## 4. 私有协议设备驱动：闭源配方

以"某厂家 PCS 走私有 TCP 协议、某厂家 BMS 走私有 CAN 帧"为例，每类设备建一个 bundle：

```
com.<厂>.edge.pcs.<vendor>/
  ├─ Config.java       配置项，自己写
  ├─ <Vendor>.java     接口，extends OpenemsComponent
  ├─ <Vendor>Impl.java 实现 SymmetricEss / ElectricityMeter 等上游接口
  ├─ bnd.bnd           -buildpath 只 import 上游 API；Bundle-License 填自有协议
  └─ readme.adoc
```

**做法要点**：

| 步骤 | 做法 | 为什么闭源 |
|-|-|-|
| 1 | 只 `import io.openems.edge.ess.api.*`、`io.openems.edge.common.component.*` 等接口 | EPL §1 例外：仅为链接而引用接口 |
| 2 | 只用上游 `ChannelId` 常量，自定义 Nature 放在自己的 bundle 里 | 不往 `io.openems.edge.*` 包里加东西 |
| 3 | 协议解析、寄存器映射、控制策略全自己写 | 不含任何 Program 实现代码 |
| 4 | 装进**自建** `com.<厂>.ems.application` 的 `.bndrun` | 不改上游 `EdgeApp.bndrun` |
| 5 | `Bundle-License` 填自有协议，不填 EPL | 明确主张闭源 |

**三个不能踩的坑**：

- ❌ 复制上游 `AbstractOpenemsComponent` 或某个 `Impl` 的实现代码过来改——那一刻你的 bundle 变成 Modified Work，必须 EPL 公开；
- ❌ 为接设备去改上游 core 加接口——那个文件要开源，且污染后续每次升级；
- ❌ 厂商 SDK 若是 LGPL/GPL，静态链接会把义务带进你的 bundle——优先按公开协议文档自己实现；必须用时选动态加载或独立进程。

**CI 拦截情况**：前两项已由 `tools/check-compliance.py` 强拦截（独立 `compliance.yml` workflow，本地 `python3 tools/check-compliance.py`，能力边界见 [08 · §7.4](./08-license-and-commercial.md)）；第三项 CI 只能粗筛嵌入式二进制与已知依赖，**许可证结论必须人工确认并写入 `SOURCE-OFFER.txt`**。

> 参考骨架：[`io.openems.edge.meter.chint`](../../io.openems.edge.meter.chint)（EPL，最精简的 Modbus 驱动）。**只参考结构，不复制实现代码**。

---

## 5. 场景 B：全量私有化到客户内网

**Backend + Edge 都部署到客户内网。**

### 5.1 比 SaaS 多出来的只有一件事

Backend 也变成"分发"，所以 Backend 交付包里同样放：

- `LICENSE-EPL-2.0` 全文；
- `SOURCE-OFFER.txt`（同一份模板，交付形态填"Edge+私有化 Backend"）。

`io.openems.backend.authentication.platform20` 仍是新增 bundle → **闭源**。上游 Backend 代码未改 → 指向 commit 即可。

### 5.2 Edge 部分与场景 A 完全相同

见 §3.2。前端部署到客户 nginx 也是自研代码 → 闭源。

### 5.3 结论

**私有化并不比 SaaS 多开源一行代码**，只是多附一份声明和协议全文。所以建议直接按私有化的标准一次性把合规材料备齐（见 §7），SaaS 时用不上也不亏，客户临时要求改私有化时不用补作业。

---

## 6. 把开源面压到最小：当前的 6 行 diff

严格讲，EPL 的 `Source Code` 定义**包含配置文件**——改 `EdgeApp.bndrun` 的一行 `-runbundles` 也算 Modified Work。本项目相对基线 commit `3eb006a` 的真实 diff 是：

| 提交 | 文件 | 改动 | 行数 |
|-|-|-|-|
| `77de65c705` | `io.openems.edge.application/EdgeApp.bndrun` | 移除无授权 eastron 装配 | 2 行 |
| `3f8efc98b5` | 同上 | 移除 katek + KACO hybrid10 装配 | 4 行 |
| **合计** | | | **6 行** |

> 这 6 行已如实登记在 [`SOURCE-OFFER.template.txt`](./SOURCE-OFFER.template.txt) §4 的修改清单与补丁清单里。

**为什么不把它消掉**：上游原始 `EdgeApp.bndrun` 里带着**无授权的 eastron** 和 **LGPL 的 katek**，不能简单恢复原样；要真正零 diff 得把整套装配迁到自建 application + 自己的 bndrun，并确认构建链再也不碰上游文件，工程与验证成本不小。**6 行 diff 的披露成本几乎为零**，换来的是"仓库里没有任何无授权组件引用"的清晰状态，非常划算。

**以后所有新增一律走"新增 bundle + 自建装配"**，让这 6 行成为永久性的全部开源面。任何不得不改上游的地方，用 `upstream-patches/` 目录以 patch 形式管理，出货时随源码一并提供。

---

## 7. 每个出货版本的交付清单

| 材料 | 来源 | 适用 |
|-|-|-|
| `LICENSE-EPL-2.0` 全文 | 仓库根目录 | 所有分发形态（Edge / 私有化 Backend） |
| `SOURCE-OFFER.txt` | 从 [`SOURCE-OFFER.template.txt`](./SOURCE-OFFER.template.txt) 复制填写 | 同上；SaaS 不需要 |
| 可长期访问的源码地址或书面索取邮箱 | 自行准备 | 同上 |
| 修改清单 + patch 文件 | `upstream-patches/`，当前为 6 行装配移除 | 同上 |
| SBOM | `cnf/pom.xml`（bnd `-pom` 生成） | 审计/投标常要求 |
| 独立模块声明 | `SOURCE-OFFER.txt` §5，填写自研 bundle 清单 | 同上 |
| 双许可组件选择记录 | jSerialComm / jmdns / jna 均选 Apache-2.0 | 同上 |

**配套动作**：

- 软著登记如实写"基于 OpenEMS（EPL-2.0）修改"，不要把 EPL 代码登记为自主原创；
- 产品名不得含 OpenEMS / FEMS 商标（协议不授予商标权）；
- 授权你的 EPC 分包商改代码时，合同要求 EPL 改动回传，避免源码义务失控。

---

## 8. 两种形态对照速查

| 项 | SaaS + Edge 在客户 | 全量私有化 |
|-|-|-|
| Backend 是否分发 | ❌ | ✅ |
| Backend 需附协议 + 声明 | ❌ | ✅ |
| Edge 需附协议 + 声明 | ✅ | ✅ |
| 需开源的自有代码 | 仅改过的上游文件（6 行所在文件） | 同左，另加改过的 Backend 文件 |
| 自研 bundle / 前端 | 闭源 | 闭源 |
| 源码义务差异 | 私有化多一份声明，不多开源一行 | — |

---

## 9. 免责声明

本文基于仓库基线 `2026.11.0` / commit `3eb006a` 的协议事实与工程结构，属**技术性合规分析，不构成法律意见**。条款原文以 `LICENSE-EPL-2.0` 为准；正式出货、软著登记与投标响应前，请由法务或外部律师结合具体产品形态复核。
