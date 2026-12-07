# 09 商用落地：闭源边界、JDK 与基线选择

> 承接 [08 开源协议与商用合规](./08-license-and-commercial.md)，解决三个决定产品路线的问题：
> ① "Edge + Backend 闭源 + 自研 Web 前端"能否完美闭源；
> ② JDK 要不要跟着升到 25，砍掉 App 有没有帮助；
> ③ 基于哪个分支 / tag 二开。
>
> 核查基线：上游 `OpenEMS/openems`，本仓库快照 `4eef7fc24`（2026-11-29，位于 `develop`）。
> **本篇关键术语**（点击跳到 [00 技术名词说明](./00-技术名词说明.md)）：[闭源](./00-技术名词说明.md#闭源) · [残留义务](./00-技术名词说明.md#残留义务) · [EPL-2.0](./00-技术名词说明.md#EPL-2.0) · [AGPL-3.0](./00-技术名词说明.md#AGPL-3.0) · [JDK](./00-技术名词说明.md#JDK) · [基线](./00-技术名词说明.md#基线) · [CalVer](./00-技术名词说明.md#CalVer) · [cherry-pick](./00-技术名词说明.md#cherry-pick) · [信创](./00-技术名词说明.md#信创) · [bndrun](./00-技术名词说明.md#bndrun) · [Gradle](./00-技术名词说明.md#Gradle)

---

## 0. 三问三答

| 问题 | 结论 |
|-|-|
| Edge + Backend 闭源 + 自研 Web 前端，能完美闭源吗 | **产品代码可以 100% 闭源，但"零合规动作"做不到**。Edge 出货必须随附 EPL 协议 + 源码可得声明；改过的 EPL 文件必须开源。前端自研这条路在法律和架构上都成立。 |
| 不要 App，JDK 能不能降低 | **两者毫无关系**。App 是 Capacitor/Ionic 的 Node/TS 构建，不参与 Java 编译。JDK 要求只由 `java_source` / `javac.release` / `-runee` 决定。 |
| 该基于哪个版本 | **tag `2026.11.0`**（2026-10-31 发布，Java 21）。不要用 `develop`，也不要用 `main` 的 HEAD。 |

---

## 1. "完美闭源"要拆成三件事看

很多厂商把"闭源"理解成一句话，实际上它是三个独立命题，可行性完全不同：

| 层次 | 含义 | 能否做到 |
|-|-|-|
| **A. 产品代码闭源** | 我写的代码不给别人看 | ✅ **100% 可以**。EPL 只管 EPL 自己的部分 |
| **B. 零合规动作** | 什么都不用声明、不用附协议 | ❌ **做不到**。EPL §3.1(a) 是分发时的硬性义务 |
| **C. 零 EPL 修改** | 一个上游文件都不改，义务降到最低 | ⚠️ **可以逼近，但要刻意设计** |

### 1.1 残留义务清单（无法规避的 5 条）

| # | 义务 | 触发条件 | 成本 |
|-|-|-|-|
| 1 | 随发行包附 `LICENSE-EPL-2.0` 全文（§3.2(b)） | 分发 Edge 二进制 | 极低，复制文件 |
| 2 | 附带"源码依 EPL-2.0 可得 + 获取方式"的书面声明（§3.1(a)） | 分发 Edge 二进制 | 极低，一个 `SOURCE-OFFER.txt` |
| 3 | 你**修改过**的 EPL 文件必须以 EPL 开源 | 分发含修改的版本 | 取决于你改了多少 —— 这才是要控制的核心 |
| 4 | 不得删除原有版权/商标声明（§3.3） | 任何分发 | 零 |
| 5 | 不得新增限制性条款（§3.1(b)） | 分发 | 零 |

**注意第 3 条的边界**：EPL 的 `Source Code` 定义包含**配置文件**。也就是说，**你改 `EdgeApp.bndrun` 里的一行 `-runbundles`，严格讲也算 Modified Work**。

### 1.2 把第 3 条压到 0 的做法

| 常见动作 | 会不会触发开源 | 正确做法 |
|-|-|-|
| 把自己的 bundle 加进 `EdgeApp.bndrun` | ⚠️ 会（改了上游文件） | **自建** `com.sl.ems.application` 模块，用自己的 `.bndrun`，完全不碰上游装配文件 |
| 改 `cnf/build.bnd`（加私有仓库、改编译级别） | ⚠️ 会 | 新增 `cnf/<厂>.bnd` 放自己的配置，bnd 会合并 `cnf/*.bnd` |
| 新增设备驱动 bundle | ✅ 不会 | 标准做法，全部闭源 |
| 新增控制器 bundle | ✅ 不会 | 同上 |
| 新增 nature 接口（自己定义 Channel） | ✅ 不会 | 在自己的 bundle 里定义，别往 `io.openems.edge.ess.api` 里加 |
| 修上游 core 的 bug | ❌ 会 | 要么等上游修，要么接受"这一个文件开源"——影响面通常只有 1~3 个文件 |
| 把 EPL 源码复制进自己包 | ❌ 会 | 绝对禁止；只允许 `import` |

> 结论：**"零 EPL 修改"是可达的工程目标**，代价是自建 application 模块 + 自管配置。做到之后，你唯一要开源的只有"上游原样代码"——而那份东西本来就在 GitHub 上，你只要指个 commit 就算履行义务。

### 1.3 后端还有个额外红利

`Backend` 如果**只做 SaaS**（你自己的服务器上跑，不交付给客户），EPL 只在 `Distribute`（分发）时触发，**SaaS 不构成分发** → 连第 1、2 条义务都不需要。

但注意：国内光储项目的 Backend 经常要**私有化部署到业主机房**，那就是分发，义务照常。

---

## 2. 自研前端的法律安全性（这条最关键）

### 2.1 架构事实：UI 本来就是独立制品

不是"我们认为它是独立程序"，而是**上游就是这么打包的**，有三条硬证据：

| 证据 | 内容 |
|-|-|
| Release 资产 | 每个 release 只有三个产物：`openems-edge.jar`、`openems-backend.jar`、**`openems-ui.tar.xz`** —— 前端是独立压缩包，不在 jar 里 |
| 部署方式 | `tools/build-debian-package.sh` 把 UI 放到 `/usr/share/openems/www`，`tools/debian/DEBIAN/postinst:61` 启动的是 **nginx** |
| 代码事实 | `io.openems.edge.*` 全仓**没有**任何 `org.osgi.service.http` 静态资源服务实现，Edge 进程根本不托管前端文件 |

UI 通过 WebSocket 连 Edge 的 `Controller.Api.Websocket`（默认 8085）或 Backend 的 `Ui.Websocket`（8082）。**这就是标准的"两个独立程序 + 网络协议"结构**，与你自研前端连 Edge 的方式完全一致。

### 2.2 三条会把 AGPL 带进你代码库的路径

| 污染路径 | 后果 | 正确做法 |
|-|-|-|
| 复制 `ui/src/app/shared/jsonrpc/**` 的 TS 类定义 | 你的前端变成 AGPL 衍生作品 | **从 EPL 侧生成**：DTO 在 `io.openems.common/src/io/openems/common/jsonrpc/{request,response,notification,base}`，属 EPL-2.0，可从 Java 注解/字段生成 TS 类型 |
| 复制组件、主题、SCSS、i18n 文案（`ui/src/themes/`、`ui/src/assets/`） | 同上 | 全部自己设计；图表库、表单库用开源替代 |
| 把 `ui/` 源码放进同一个构建产物（同 monorepo 同 `ng build`） | 被认定为一个作品 | 物理隔离两个仓库，接口只走 WebSocket |

**最省事的做法**：fork 之后**第一件事就是删掉 `ui/` 目录**。既避免误用，也向审计者证明你没在用 AGPL 代码。

### 2.3 自研前端要实现的协议面

好消息是协议全部定义在 EPL 侧（`io.openems.common`）。你至少要覆盖：

| 能力 | 对应请求类（EPL 侧路径） |
|-|-|
| 认证与订阅 | `AuthenticateWithPassword` / `AuthenticateWithToken`、`SubscribeEdges` |
| 实时数据 | `SubscribeChannels` + `CurrentData` 通知 |
| 历史数据 | `QueryHistoricTimeseriesData` / `QueryHistoricTimeseriesEnergy` |
| 配置读写 | `GetEdgeConfig`、`UpdateComponentConfig` |
| 组件元数据 | `GetChannelsValues` / `ComponentJsonApi` |

> 好处：这套 JSON-RPC 协议是**上游的稳定对外契约**（Backend 与 Edge 之间也用它），比 UI 的 TypeScript 内部结构稳定得多，你自研前端反而更容易长期维护。
>
> 本节只列"要覆盖哪些能力"。本项目已按此落地了双前端（现场端 + 云端）、协议客户端与登录授权方案，**详见 [10 · 自研前端与登录授权方案](./10-custom-ui-and-auth.md)**。

---

## 3. 必须清理的清单

| 对象 | 问题 | 处置 |
|-|-|-|
| `ui/` | AGPL-3.0 | ✅ **已移除**（2026-12-01）：目录整体删除（1644 个文件），并连带清理 CI / docker / gitpod / debian 打包 / dependabot / codecov 中的前端链路，明细见 `08-license-and-commercial.md` §3.4 |
| `io.openems.edge.meter.eastron` | `Proprietary (for now)`，无授权 | ✅ **已移除**（2026-12-01）：bundle 目录已删，`EdgeApp.bndrun` 两处引用已摘；`io.openems.edge.core` 的 `EastronMeter` App 保留为死链（本项目用自研前端，不走上游 AppManager）。现场若要接 SDM 系列表，按 `08-license-and-commercial.md` §4.1 自写驱动 |
| `io.openems.edge.katek.edcom` | LGPL-3.0 | ✅ 已排除装配（2026-12-07）：连同唯一消费者 `io.openems.edge.kaco.blueplanet.hybrid10` 一并从 `EdgeApp.bndrun` 摘除四处；源码目录保留，不分发 |
| `com.fazecast.jSerialComm` | LGPL-3.0 / Apache-2.0 双许可 | 显式选 Apache-2.0 |
| `javax.jmdns`、`com.sun.jna` | 双许可 | 同样选 Apache-2.0 |

---

## 4. JDK：真实来源、升级路径、与 App 的关系

### 4.1 JDK 版本由三处决定，跟前端无关

| 位置 | 内容 | 作用 |
|-|-|-|
| `gradle.properties:1-2` | `java_source=25` / `java_target=25` | Gradle toolchain + `options.release` |
| `cnf/build.bnd:71-73` | `javac.source/target/release: 25` | bnd 编译级别 |
| `*.bndrun:2` | `-runee: JavaSE-25` | **运行时**最低要求，三个装配文件都有 |

前端走的是 `ui/package.json` + Node，**完全不参与 Java 编译**。砍掉 App 只是删掉 `@capacitor/*` 这十几个 npm 依赖（`ui/package.json:24-42`），对 JDK 零影响。

> 顺带澄清一个易混点：OpenEMS 里的 "App" 有两个含义——Capacitor 的**移动端 App**（你说不要的那个），和 Edge 的 `io.openems.edge.core.appmanager`（**边缘侧的"应用商店"机制**，Java 写的，EPL）。后者是 Edge 的功能，不是移动端，别一起删了。

### 4.2 JDK 升级路径（实测时间线）

| 阶段 | 起止 | 依据 |
|-|-|-|
| Java 17 | ~ 2024-02-20 | — |
| **Java 21** | **2024-02-21 ~ 2026-10-30** | `0f0628dd2` CI: Update Workflows to use JDK 21（#2550） |
| **Java 25** | **2026-10-31 ~ 现在** | `7a520d6ac` [Common] Update to Java 25 🚀（#3544） |

**关键事实：Java 25 落地才 1 个月，而且只存在于 `develop`。** 最近一次发布 `2026.11.0`（2026-10-31 10:34）的提交 `3eb006a` 早于 Java 25 提交一天，实测其配置仍是：

```
gradle.properties  → java_source=21 / java_target=21
cnf/build.bnd      → javac.source: 21 / javac.target: 21
EdgeApp.bndrun     → -runee: JavaSE-21
```

也就是说：**用最新稳定版，JDK 21 就够。** Java 25 会随下一个版本（2026.12.0，预计这几天）进入正式发布。

### 4.3 建议

| 选项 | 评价 |
|-|-|
| **JDK 21（推荐）** | LTS，支持到 2028+；与 2026.11.0 完全匹配；信创生态成熟 |
| JDK 25 | LTS，但项目上仅 1 个月；国产 JDK 发行版（毕昇、Dragonwell、Kona）跟进较慢 |
| JDK 17 | 需要改 3 处配置 + 处理依赖（Gradle 9.x 最低 17，部分库已要求 21），**不建议**，收益为零 |

**信创环境是决定性因素**：麒麟 V10 / 统信 UOS + 鲲鹏 / 飞腾 的镜像里，预装和验证最充分的是 OpenJDK 17/21。选 21 能省掉大量适配工作，选 25 你可能是第一个在该平台跑起来的团队。

> 如果你确实想统一到 25：等 `2026.12.0` 发布、观察一个月，再整体 rebase。改动只有 `java_source` / `javac.*` / `-runee` 三处，成本很低，不必现在冒险。

---

## 5. 基线选择

### 5.1 上游分支模型

```mermaid
flowchart LR
    D["develop<br/>默认分支 活跃开发"] -->|"每月切一次"| M["main<br/>稳定主干"]
    M -->|"打 tag"| T1["2026.10.0<br/>Java 21"]
    M -->|"打 tag"| T2["2026.11.0<br/>Java 21 最新稳定"]
    D -->|"2026-10-31 引入 Java 25"| D2["develop 现在需要 JDK 25"]
    D2 -->|"下个版本"| T3["2026.12.0<br/>将是 Java 25"]
```

| 事实 | 说明 |
|-|-|
| 默认分支是 `develop` | 上游 GitHub 的 HEAD 指向 `develop`，不是 `main` |
| `main` 是发布主干 | 每次 release 从 `main` 打 tag |
| 版本号是 CalVer | `YYYY.N.0`，每月 1 个（2026.9.0 发于 08-31，2026.10.0 发于 10-01，2026.11.0 发于 10-31） |
| **没有 LTS** | 92 个分支里 `release/*` 只有 `release/2024.12.1` 一个特例，**上游不做长期维护分支**，bug 修在 `develop`，随下个月版本发 |

### 5.2 为什么不能用 `develop`

| 指标 | 实测 |
|-|-|
| `2026.11.0` 之后 develop 新增提交 | **58 个**（2026-10-30 → 2026-11-29） |
| 期间引入的破坏性变更 | Java 21 → 25 |
| 稳定性保证 | 无。develop 是日常合并分支，未经过发布验证 |

跟 `develop` 意味着你每个月都在处理别人未验证的改动——这是二开项目最容易死的地方。

### 5.3 推荐基线：`2026.11.0`

| 候选 | 发布日 | JDK | 评价 |
|-|-|-|-|
| **`2026.11.0`** | 2026-10-31 | 21 | ✅ **推荐**。最新稳定，含 OCPP 2.0、三款壁挂桩、动态电价升级 |
| `2026.10.0` | 2026-10-01 | 21 | 保守备选，比最新版少一个月的修复 |
| `2026.9.0` | 2026-08-31 | 21 | 太旧，缺 10/11 月的设备驱动 |
| `2026.12.0` | 预计 2026-12-01 前后 | 25 | 如果你想一步到位用 25，可以等它以稳定版形式发布后再评估一个月 |

**为什么不是"越老越稳"**：这个项目没有补丁分支，老版本不会收到修复，只会"更旧"而不是"更稳"。**最新 tag 就是最稳的版本**，这是 CalVer + 月度发布项目的特性。

### 5.4 你需要的维护模型

拿到 tag 之后不要原地用，要建立自己的三层分支：

```
upstream/2026.11.0         ← 只读，永不提交（打 tag 的原始快照）
  └─ vendor/main           ← 你的产品主线（私有代码全在这里）
       ├─ vendor/release/1.0   ← 出货分支，只接受 hotfix
       └─ vendor/next          ← 下一个上游版本的升级试验田
```

> 这里的 `upstream/2026.11.0` 是**分支名**（对应 `upstream` remote 的 tag 快照），不是磁盘目录。上游代码实际位于仓库根目录的 `io.openems.*/` 中，自研 bundle 放根目录一级 `com.sl.*/`，创建步骤见 [13 · §4](./13-closed-source-deployment.md)。

升级节奏建议：**每季度评估一次上游**，只 cherry-pick 安全修复和你需要的设备驱动，不做全量 rebase。全量 rebase 留到大版本（如每年一次）。

### 5.5 你本地 fork 的现状与操作

当前 fork `boluofan/openems` 只有 `develop`，**没有任何 tag**，且工作分支叫 `base-pro`。需要补上游 remote 和 tag。以下命令请你自己执行（我不操作远程仓库）：

```bash
# 1. 加官方 remote（你的 fork 是 origin）
git remote add upstream https://github.com/OpenEMS/openems.git

# 2. 拉取官方 tag（只拉 refs，不动工作区）
git fetch upstream --tags

# 3. 从稳定 tag 建自己的基线分支
git switch -c vendor/base-2026.11.0 2026.11.0

# 4. 验证 JDK 要求（应输出 21）
git show HEAD:gradle.properties | head -2
git show HEAD:io.openems.edge.application/EdgeApp.bndrun | head -2
```

> `git fetch` 只读远端、不改工作区，安全。之后的 `git push` 仍由你本人完成。

---

## 6. 一页纸 checklist

**开工前**
- [ ] `git fetch upstream --tags`，从 `2026.11.0` 开 `vendor/base-2026.11.0`
- [x] ~~删除 `ui/` 目录~~ ✅ 2026-12-01 已完成（含 CI / docker / 打包脚本的连带清理）
- [x] ~~移除 `eastron`（bndrun 两处 + 构建排除）~~ ✅ 2026-12-01 已完成
- [x] ~~确认不需要 `katek`（LGPL，不用就不打包）~~ ✅ 2026-12-07 已排除装配（连同 KACO hybrid10 驱动）
- [ ] 装 JDK 21（不是 25）

**架构**
- [ ] 自建 `com.sl.ems.application` 模块 + 自己的 `.bndrun`，不改上游 `EdgeApp.bndrun`
- [x] ~~私有 bundle 放独立容器目录，CI 禁止其出现 `io.openems` 包内实现代码~~ ✅ 2026-12-07 已接入 `tools/check-compliance.py`（独立 `compliance.yml` workflow + 本地 `python3 tools/check-compliance.py`），均为新增文件不扩大上游 diff。私有 bundle 实际放**根目录一级** `com.sl.*/`（bnd 不识别嵌套子目录，创建步骤见 [13 · §4](./13-closed-source-deployment.md)）；拦截能力与边界见 [08 · §7.4](./08-license-and-commercial.md)
- [ ] 自研前端从 `io.openems.common` 的 JSON-RPC DTO 生成 TS 类型，禁止复制 `ui/src`

**交付**
- [ ] 发行包附 `LICENSE-EPL-2.0`
- [ ] 附 `SOURCE-OFFER.txt`：从 `docs/zh/SOURCE-OFFER.template.txt` 复制填写，含声明 + 上游 commit（`3eb006a`）+ 你的 patch 清单 + 获取地址
- [ ] 私有化部署 Backend 同样要附（SaaS 则不需要）
- [ ] 软著登记注明"基于 OpenEMS（EPL-2.0）修改"

**长期**
- [ ] 建 `vendor/main` / `vendor/release/1.0` / `vendor/next` 三层分支
- [ ] 每季度评估一次上游，只 cherry-pick 关键修复
- [ ] 关注上游 Java 25 的落地情况，`2026.12.0` 之后再考虑跟进
