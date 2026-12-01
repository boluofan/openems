# AGENTS.md

本文件面向在本仓库工作的 AI 编码助手与人类开发者，说明项目结构、约定与验证方式。**修改代码前请先读本文。**

> ⚠️ **本仓库不是上游仓库**，而是基于 OpenEMS 官方 `2026.11.0`（commit `3eb006a`，2026-10-30）的**厂商二开分支**，目标是闭源商用。
> 动手前务必读 §1.1 的边界约束——改错地方会触发 EPL 开源义务，复制错代码会引入 AGPL 传染。

---

## 1. 项目概览

OpenEMS（商业发行版为 FEMS）是一套模块化能源管理系统，由三个可独立部署的部分组成：

| 组成 | 代码位置 | 职责 | 运行环境 |
|-|-|-|-|
| Edge | `io.openems.edge.*` | 现场侧采集与控制：对接设备、执行控制算法、按 PLC 级周期运行 | 低功耗工控机/嵌入式（约 1 GB RAM、2 核、4 GB 磁盘） |
| Backend | `io.openems.backend.*` | 云端聚合、监控、远程下发 | 服务器 JVM |
| UI | **已从本仓库移除**（2026-12-01） | 前端由自研实现，独立仓库、独立构建；本仓库只提供 WebSocket JSON-RPC 服务端 | 自研 Web 前端 + 独立部署的 Web 服务器 |

**技术栈**

- **Java 21**（`gradle.properties` 的 `java_source`/`java_target`、`cnf/build.bnd` 的 `javac.source/target/release`、三个 `.bndrun` 的 `-runee` 全部为 21）
- Gradle 9.8.1（Wrapper）+ bnd/OSGi workspace（bnd 7.4.0），运行时为 Apache Felix
- JUnit 5（Jupiter）、Mockito、Checkstyle 11.1.0、JaCoCo 0.8.15
- **无 Node/npm 依赖**：`ui/` 已删除，仓库内不再有前端构建链路，也不再需要 Node 工具链

**规模参考**：约 213 个 Edge bundle、22 个 Backend bundle、5580 个 `.java` 文件。因此"全局搜索 + 就近模仿"远比凭空设计抽象更可靠。

**许可证**：Edge/Backend 为 EPL-2.0（弱著佐权，允许闭源商用）。上游 UI 为 AGPL-3.0，已整体移除，本仓库不再包含任何 AGPL 代码。详见 `docs/zh/08-license-and-commercial.md`。

### 1.1 本项目定位与边界（先读这段）

| 项 | 值 |
|-|-|
| 基线 | 上游 tag `2026.11.0`，commit `3eb006a`（2026-10-30） |
| JDK | **21**（不是 25；上游在 `2026-10-31` 才把 develop 升到 25，尚未进入任何稳定版） |
| 协议 | Edge/Backend = EPL-2.0（模块级弱著佐权，允许闭源）；上游 UI 为 AGPL-3.0，**已整体移除**，仓库内不再有 AGPL 代码 |
| 产品策略 | Edge + Backend 闭源商用；前端自研（仅 Web，不做 App），走 WebSocket JSON-RPC |

**三条硬约束**

1. **优先新增文件，不要修改上游文件。** EPL 的开源义务绑定在"被修改的文件"上。需要装配新 bundle 时自建 application 模块与自己的 `.bndrun`，不要把条目写进 `io.openems.edge.application/EdgeApp.bndrun`；需要改构建配置时新增 `cnf/<vendor>.bnd`（bnd 会合并 `cnf/*.bnd`），不要改 `cnf/build.bnd`。**确需修改上游文件时先告知用户**——这些改动日后必须开源。
2. **`ui/` 已于 2026-12-01 整体删除，禁止重新引入或从上游拷贝。** 上游 UI 是 AGPL-3.0，通过网络提供服务即触发全套源码开放义务。自研前端的协议类型一律从 **EPL 侧**的 `io.openems.common/src/io/openems/common/jsonrpc/`（`base/request/response/notification`）生成，不要参考上游 `ui/src/app/shared/jsonrpc/` 的实现细节。若因查阅历史需要临时取回，用 `git show 17793cf23a:ui/...` 只读查看，**不得落地到工作区**。
3. **`io.openems.edge.meter.eastron` 已从本仓库移除，不要恢复、不要加回装配。** 其 `Bundle-License` 为 `Proprietary (for now)`，等于无授权。已于 2026-12-01 删除目录并从 `EdgeApp.bndrun` 摘除两处引用（选保留 App 死链的方案，避免改上游文件）。**遗留**：`io.openems.edge.core` 的 `EastronMeter`（`App.Meter.Eastron`）等 3 处代码仍指向它，属已知死链，本项目不走上游 AppManager 故无害；**不要**为了"清理干净"去改这些上游文件。现场若要接 SDM120 / SDM630 等导轨表，在自己新建的 bundle 里重写 Modbus 驱动，照 `io.openems.edge.meter.chint` 的结构，详见 `docs/zh/08-license-and-commercial.md` §4.1.1。

`io.openems.edge.katek.edcom` 为 LGPL-3.0，非 KATEK 电池场景不要打包。完整合规清单见 `docs/zh/09-commercial-baseline.md`。

---

## 2. 仓库结构

```
openems/
├─ io.openems.common/            跨端公共库（JSON-RPC、类型、工具、异常）
├─ io.openems.common.bridge.http/ 公共 HTTP 桥接
├─ io.openems.core.*/            核心运行时（logger、referencetarget）
├─ io.openems.wrapper/           第三方库的 OSGi 包装
├─ io.openems.oem.openems/       OEM 定制入口
├─ io.openems.edge.<domain>.*/   Edge bundle：一个目录 = 一个 OSGi bundle
├─ io.openems.backend.<domain>.*/Backend bundle
├─ io.openems.edge.application/ EdgeApp.bndrun（Edge 运行时装配清单）
├─ io.openems.backend.application/ BackendApp.bndrun
├─ io.openems.backend.edge.application/ BackendEdgeApp.bndrun
├─ cnf/                          bnd 工作区配置：build.bnd、checkstyle.xml、formatter.properties、pom.xml(SBOM)
├─ doc/                          Antora 文档站（modules/ROOT/pages）
├─ tools/                        docker、integration_tests、发布与提交脚本
└─ gradle/build-logic/           Gradle 约定插件（bundle-aggregates 等）
```

> 上游的 `ui/`（Angular/Ionic，AGPL-3.0）已整体删除，本仓库不含任何前端代码与 Node 构建链路。

**单个 bundle 的标准布局**（以 `io.openems.edge.evse.chargepoint.keba` 为例）：

```
<bundle>/
├─ bnd.bnd          Bundle 元信息与 -buildpath / -testpath
├─ src/             Java 源码（注意：不是 src/main/java）
├─ test/            测试源码（注意：不是 src/test/java）
├─ doc/             可选，状态机/时序图等设计文档（*.md）
├─ readme.adoc      Bundle 说明，会被聚合进 Antora 文档
├─ bin/ bin_test/ generated/   构建产物，已 gitignore
```

`settings.gradle.kts` 只显式 `include` 了少数工程，其余子工程由 bnd workspace 自动发现——**新建 bundle 不需要手改 settings.gradle.kts**。

---

## 3. 构建与验证

Windows（PowerShell，本仓库当前开发环境）：

```powershell
.\gradlew.bat :io.openems.edge.controller.ess.balancing:test
.\gradlew.bat :io.openems.edge.controller.ess.balancing:checkstyleMain
.\gradlew.bat checkstyleAll          # 提交前必做，零警告
.\gradlew.bat buildEdge              # 产出 build/openems-edge.jar
.\gradlew.bat buildBackend           # 产出 build/openems-backend.jar
.\gradlew.bat :io.openems.backend.application:resolve.BackendApp
```

Linux/macOS 把 `.\gradlew.bat` 换成 `./gradlew`。

**UI：本仓库不含前端代码，也没有 Node 构建链路。** 前端自研并放在独立仓库，只通过 WebSocket JSON-RPC 与 Edge（`Controller.Api.Websocket`，默认 8085）或 Backend（`Ui.Websocket`，默认 8082）通信。Deploy 时前端静态文件由独立 Web 服务器托管（上游 Debian 包的 nginx 约定：docroot `/usr/share/openems/www`，并把 `/websocket` 反代到 8085、`/rest/` 反代到 8084，可直接沿用）。

**CI 校验顺序**（`.github/workflows/build.yml`，等同"提交前对照表"）：
`checkstyleAll` → `build` → `resolve` → 校验 `EdgeApp.bndrun` / `BackendApp.bndrun` 的 `git diff` 必须为空。

**约束**

- 优先跑最小范围任务（单 bundle 的 `test`/`checkstyleMain`），不要动辄全量构建。
- 除非明确要求，不要启动长时间阻塞或 watch 类命令（`--continuous`）。
- 不要升级依赖、Gradle Wrapper、插件，也不要引入新框架。

---

## 4. Edge 组件开发范式

一个设备/控制器 bundle 通常由三件套组成：`Config.java`、`*Impl.java`、`*Test.java`。

**1）配置接口**（OSGi Metatype）

```java
@ObjectClassDefinition(name = "EVSE Charge-Point KEBA P30 (via UDP)", //
		description = "...")
public @interface Config {

	@AttributeDefinition(name = "Component-ID", description = "Unique ID of this Component")
	String id() default "evseChargePoint0";

	@AttributeDefinition(name = "Alias", ...)
	String alias() default "";

	@AttributeDefinition(name = "Is enabled?", ...)
	boolean enabled() default true;

	String webconsole_configurationFactory_nameHint() default "... [{id}]";
}
```

`id` / `alias` / `enabled` / `webconsole_configurationFactory_nameHint` 是约定字段，几乎所有组件都有。

**2）组件实现**

```java
@Designate(ocd = Config.class, factory = true)
@Component(//
		name = "Controller.Symmetric.Balancing", // 名称属于兼容性契约，不要随意改
		immediate = true, //
		configurationPolicy = ConfigurationPolicy.REQUIRE //
)
@GenerateTargetsFromReferences({ "ess", "meter" })
public class ControllerEssBalancingImpl extends AbstractOpenemsComponent
		implements Controller, OpenemsComponent, ModbusSlave, ControllerEssBalancing {
	// @Reference 注入依赖组件；@Activate / @Deactivate 管理生命周期
}
```

**3）Nature（设备能力）**

- 设备能力用 nature 接口表达：`ManagedSymmetricEss`、`SymmetricEss`、`ElectricityMeter`、`EssDcCharger`、`EvseChargePoint` 等。
- **实现类必须显式列出子 nature 的所有父接口**，否则 OpenEMS 的 nature 探测会失效（例如实现了 `ManagedSymmetricEss` 就必须同时 `implements SymmetricEss`）。这是最容易踩的坑。

**4）Channel（运行时数据通道）**

- 在 bundle 内定义 `interface Xxx extends OpenemsComponent`，其中嵌套 `enum ChannelId implements io.openems.edge.common.channel.ChannelId`，用 `Doc.of(...)` 声明类型、单位、访问模式、枚举值。
- 写通道优先用 `ChannelUtils.setValue(component, ChannelId, value)`，不要调用生成的 `_setXxx()` 或直接 `channel.setNextValue()`。
- 只写的通道通常配一个 `DEBUG_*` 镜像通道：`.onChannelSetNextWriteMirrorToDebugChannel(...)`，便于现场调试。
- ChannelId 是对外契约（UI、持久化、Modbus 映射都依赖它），**改名/删除等同于破坏性变更**。

**5）运行时模型**

- 逻辑由周期/事件驱动，主题见 `EdgeEventConstants`；控制器实现 `run()`，按 scheduler 顺序执行。
- 多组件依赖可用 `@GenerateTargetsFromReferences({ "ess", "meter" })` 生成强类型引用目标（`io.openems.common.referencetarget` + `io.openems.core.referencetarget`），避免在业务代码里散落字符串 Component-ID 查找。
- 改控制器时要一并考虑：调度顺序、通道相互影响、ESS/电网/PV/负载的能量流符号、现场可观测性（日志与调试通道）。
- Modbus 设备沿用 `io.openems.edge.bridge.modbus` 的 protocol/register 映射写法，不要自造解析层。

**6）可参考的入口 bundle**

- 控制器：`io.openems.edge.controller.ess.balancing`
- 充电桩：`io.openems.edge.evse.chargepoint.keba`、`io.openems.edge.evse.chargepoint.mennekes`
- 复制模式前，先对照读同 bundle 的 `Config.java`、`*Impl.java`、`*Test.java`。

**7）新增 bundle 的检查清单**

1. 目录名 = bundle 名（`io.openems.edge.<domain>.<vendor>`）。
2. `bnd.bnd` 写明 `Bundle-Name`、`Bundle-Vendor`、`Bundle-License`、`Bundle-Version: 1.0.0.${tstamp}`，`-buildpath` 按 `LC_ALL=C` 字母序排列。
3. 需要被打进镜像的，`tools/prepare-commit.sh` 会把它加入 `EdgeApp.bndrun` 并重新 resolve；手工改 bndrun 时保持 `-runrequires` / `-runbundles` 有序。
4. 补 `readme.adoc`（首行 `= 标题`），`copyBundleReadmes` 依此生成文档导航。
5. 只有在明确需要时才新增 bundle/组件。

---

## 5. 编码规范（Java）

- **格式**：每个改动的 Java 文件都必须等价于 Eclipse "Source > Format" + "Source > Organize Imports"，profile 用内置 `Eclipse [built-in]`，配置见 `cnf/formatter.properties`。详见 `.github/skills/oe-java-format/SKILL.md`。
- **行尾 `//`**：JDT 格式化器把行尾 `//` 视为强制换行。只在需要保持链式调用分行时使用，不要句句都加；**改动文件时已有的 `//` 必须保留**。
- **导入顺序**：静态导入在前，随后 `java` → `javax` → `org` → `com` → 其他包（字母序）；禁止未使用导入与通配导入。
- **Checkstyle**：`cnf/checkstyle.xml`，`maxWarnings = 0`，`ignoreFailures = false`。提交前 `.\gradlew.bat checkstyleAll` 必须干净。
- **注释**：优先自解释的命名与结构；只解释非显而易见的意图、约束、权衡。**本项目新增的代码注释一律用中文**（见 §8「语言约定」）。既有英文注释采取**增量翻译**策略：改到哪个文件，就顺手把该文件里被触碰区域的英文注释译成中文；没碰到的文件不去翻，避免制造与上游冲突的大 diff。
- **复用**：先用现成工具类，别手写轮子——`io.openems.common.utils.*`（`JsonUtils`、`TextProvider`、`ReflectionUtils`）、`io.openems.edge.common.channel.ChannelUtils` 等，测试代码同理。
- **风格**：小步、聚焦的 diff；除显式要求外保持既有行为；跟随邻近代码的既有模式，不要先加抽象。
- **依赖**：`cnf/pom.xml` 必须显式声明所有编译期/运行期实际用到的 Maven 依赖（含传递依赖，跳过 `optional`/`provided`/`test`），使其可当完整 SBOM 使用；加依赖后跑一次 `resolve.*` 任务验证。

---

## 6. 测试（Java）

- 统一用 **JUnit 5（Jupiter）**，禁止 JUnit 4；同一测试类不得混用。
- 测试放在 bundle 的 `test/` 目录（bnd 约定），包名与源码一致。
- 基础设施优先复用现成设施，而不是自造 harness：
  - `io.openems.edge.common.test.ComponentTest`、`AbstractComponentTest`、`TestCase`
  - `io.openems.edge.controller.test.ControllerTest`
  - Dummy 组件：`DummyManagedSymmetricEss`、`DummyElectricityMeter`、`DummyPower` 等
  - 配置用 builder：`MyConfig.create().setId("ctrl0").build()`
- 典型控制器测试：注入 `@Reference` 替身 → `activate(MyConfig...)` → 连续 `next(new TestCase().input(...).output(...))`。见 `io.openems.edge.controller.ess.balancing/test/.../BalancingImplTest.java`。
- 只测用例与可观察行为，不测私有方法/内部小工具；一个测试对应一条行为规则；参数化仅在 setup/断言相同、仅输入输出不同的场景使用。
- 不启动完整 OSGi 运行时，除非既有测试风格如此。
- 详细规则见 `.github/skills/oe-junit/SKILL.md`。

---

## 7. 前端（自研，不在本仓库）

> `ui/` 已于 2026-12-01 整体删除（1644 个文件）。上游 UI 是 AGPL-3.0，通过网络对外提供服务即触发完整源码开放义务，与"后端闭源商用"的产品策略直接冲突，因此彻底移除。**不要从上游或 git 历史恢复 `ui/` 到工作区。**

**自研前端必须遵守的边界**

1. **协议类型来源**：从 EPL 侧的 `io.openems.common/src/io/openems/common/jsonrpc/{base,request,response,notification}` 生成 TypeScript 类型；也可以抓取运行中实例的真实报文反向推导。**不要**参考上游 `ui/src/app/shared/jsonrpc/` 的类实现。
2. **三不复制**：组件/指令/管道、主题与 SCSS、i18n 文案与语言包。
3. **不做同一构建产物**：前端独立仓库、独立 CI、独立发布，只通过 WebSocket + JSON-RPC 与 Edge/Backend 通信——这是两个独立程序间的网络通信，不构成结合作品。
4. **对接端口**：Edge 本地 `Controller.Api.Websocket`（默认 8085）、REST 8084；Backend 侧 `Ui.Websocket`（默认 8082）、`B2B` REST 8075 / WebSocket 8076。
5. **可编辑属性白名单**：`updateComponentConfig` 能改哪些属性由 `io.openems.edge.common` 的 `ComponentConfigGuard.UPDATABLE_PROPERTIES` 决定，新增可编辑属性时要在这侧（EPL 代码）同步，而不是在前端硬编码。

历史代码仅供查阅（只读，勿落地）：

```bash
git show 17793cf23a:ui/src/app/shared/jsonrpc/base.ts   # 仅用于理解报文结构
```

---

## 8. Git 与提交

- 分支模型（厂商二开）：当前工作分支为 `base-pro`（指向 tag `2026.11.0`）；后续按 `vendor/main`（产品主线，私有代码在此）、`vendor/release/<x.y>`（出货分支，只收 hotfix）、`vendor/next`（上游升级试验田）、`feature/<短主题>`（临时特性，kebab-case）演进。**上游基线 commit 只读，不要直接在其上提交。**
- 升级上游：只 cherry-pick 安全修复与所需设备驱动，不做全量 rebase；每季度评估一次。
- **未经用户明确确认不得创建提交**；改动默认留在工作区待评审。
- **禁止 `git push` 及任何推送/强推操作**——推送由仓库所有者本人执行。
- 提交前建议跑 `tools/prepare-commit.sh`：它会补齐空 `test/` 目录的 `.gitignore`、重置 `.classpath`、按 `LC_ALL=C` 排序各 `bnd.bnd` 的 `-buildpath`、重建并 resolve 三个 `.bndrun`、执行 `./gradlew build`。**末尾的前端 lint/构建/测试段已随 `ui/` 一并删除**，脚本现在纯 Java 流程。
- 直接跑过 `resolve.*` 后务必 `git diff` 检查 bndrun：bnd 会把新条目追加到末尾导致乱序，需要手工重排。

### 语言约定（强制）

**代码注释、commit message、文档一律用中文；标识符保持在英文。**

上游代码的英文注释不搞全仓库批量翻译（会导致与上游的 diff 全面冲突、后续 cherry-pick 寸步难行），采用**增量翻译**：改到哪个文件，就顺手把该文件里被修改/新增区域的注释译成中文；未触碰的文件与未触碰的段落保持原文。

| 对象 | 语言 | 说明 |
|-|-|-|
| 新增代码注释、Javadoc | **中文** | 新写的注释必须是中文 |
| 改到既有文件时的注释 | **增量中文** | 只翻译本次改动涉及的类/方法/字段及其上下文注释；同一文件里没碰到的其它部分不动 |
| 未触碰的上游文件 | 保持英文 | 不为「统一语言」单独发起翻译提交 |
| commit message | **中文** | 可保留上游惯用标签前缀，如 `[Edge] 移除无授权的私有电表驱动`；正文用中文 |
| 文档（`docs/`、`AGENTS.md`、`readme.adoc`、发布说明） | **中文** | 面向上游提交的补丁除外 |
| 类名、方法名、变量名、包名、`ChannelId` 常量 | 英文 | 属对外契约，不因语言约定改动 |
| 日志文案（`logInfo` 等） | 中文 | 但**已被外部系统/告警规则匹配的字符串不要改** |
| 面向上游的 PR / issue / 补丁说明 | 英文 | 提交给 OpenEMS 上游时用英文，本仓库内部用中文 |

例外：`i18n` 资源文件、协议字段名、第三方库要求的格式字符串，按原规范处理，不受本约定影响。

**增量翻译的边界**：一次改动的注释翻译量应与改动量成正比。若某文件只是改了一行，就不要顺带把它 800 行注释全译了——那会让 review 和上游合并都变痛。大范围翻译只在「该文件本就要大改」或「用户明确要求」时做。

---

## 9. 常见陷阱

| 现象 | 原因与处理 |
|-|-|
| 编译通过但运行期 `ClassNotFoundException` / 组件不激活 | `bnd.bnd` 的 `-buildpath` 漏了依赖 bundle；OSGi 靠它算 Import-Package |
| 新 bundle 打包后不生效 | 未进入 `EdgeApp.bndrun` 的 `-runrequires`/`-runbundles`，或 resolve 顺序被打乱 |
| nature 探测不到设备 | 实现类没有显式列出子 nature 的父接口 |
| 改了 ChannelId 后历史数据/前端异常 | ChannelId 是对外契约，改名即破坏兼容 |
| Checkstyle 报 warning 导致构建失败 | `maxWarnings = 0`，不是提示而是阻断 |
| 测试目录找不到 | 测试在 `test/`，不是 `src/test/java` |
| 格式化后 diff 巨大 | 未用 `cnf/formatter.properties` 的 Eclipse profile，或丢了行尾 `//` 强制换行标记 |
| 执行 `npm` / `ng` 命令报错 | `ui/` 已删除，本仓库没有 Node 工程；前端在独立仓库 |
| bndrun 出现无意义 diff | `resolve` 后未重排序；CI 会用 `git diff --exit-code` 拦截 |
| 编译报 "release 25 not supported" 之类 | 环境装了 JDK 25 或 17；本项目基线是 **21**，编译与运行都用 21 |
| 改一行上游文件后被迫开源 | EPL 的 Source Code 定义**包含配置文件**；改 `EdgeApp.bndrun`、`cnf/build.bnd` 同样算 Modified Work，应改用自建 application 模块与 `cnf/<vendor>.bnd` |
| 自研前端被动变成 AGPL | 从 git 历史取回了 `ui/src` 的 TS 类型、组件、样式或 i18n 文案；协议类型应从 `io.openems.common/src/io/openems/common/jsonrpc/` 生成 |
| 发行包夹带无授权代码 | 上游 `EdgeApp.bndrun` 默认含 `Proprietary (for now)` 的 eastron；本仓库已移除，注意别从旧 commit 恢复目录或加回 `-runbundles` |
| 现场要接 SDM 系列电表却找不到驱动 | eastron 已移除；新建自己的 bundle 重写 Modbus 驱动（照 `io.openems.edge.meter.chint`），不要恢复私有 bundle |
| 运行期缺 `org.osgi.service.http` 静态资源能力 | Edge 进程不托管前端文件；UI 由独立 Web 服务器（上游 Debian 包用 nginx）提供 |
| commit message 或**新增**注释写成了英文 | 违反 §8「语言约定」；改用中文重写（提交未推送时可用 `git reset --soft` 重排），内容不动 |
| 想「把注释统一成中文」而全仓库批量替换 | 违反增量策略：未触碰的上游文件保持英文；批量翻译会造成巨型 diff 与上游合并冲突，只翻本次改动涉及的区域 |

---

## 10. 给 AI 助手的操作准则

**要做的**

- 先读邻近实现与配套测试，再动手；优先复用既有工具类、Channel 模式、测试夹具。
- 改动后跑最窄的验证：单 bundle `test` + `checkstyleMain`。本仓库不含前端，无需任何 Node 相关检查。
- 变更用户可见行为时，同步更新测试、`readme.adoc` 或 `doc/` 下的设计文档。
- **写注释、commit message、文档时用中文**（见 §8「语言约定」）；标识符保持英文。改到既有文件时顺手把该文件被触碰区域的英文注释译成中文，其它文件不动。
- 报告结果时说明：改了哪些文件、跑了哪些命令、哪些没验证以及原因。

**不要做的**

- 不要顺手重构无关代码、改依赖版本、引入新框架。
- 不要把上游 `ui/` 从 git 历史恢复到工作区，也不要复制其代码、主题、样式或 i18n 文案到自研前端。
- 不要为图省事把新增 bundle 写进上游 `EdgeApp.bndrun`，或直接改 `cnf/build.bnd`——这会触发 EPL 的开源义务。
- 不要在未确认时提交或推送。
- 不要为了"跑通"而放宽 Checkstyle、ts-strict、`strictTemplates` 或删测试。
- 不要凭记忆臆造 OSGi 注解、bnd 指令或 OpenEMS API——以仓库内现有代码为准。

---

## 11. 关键文件索引

| 用途 | 路径 |
|-|-|
| 根构建脚本 / 汇总任务 | `build.gradle.kts` |
| 上游基线 | tag `2026.11.0` / commit `3eb006a`（当前 `base-pro`） |
| 协议原文 | `LICENSE-EPL-2.0`（适用于本仓库全部 Java 代码）、`LICENSE-AGPL-3.0`（仅历史存档，仓库已无 AGPL 代码） |
| Java 版本与插件版本 | `gradle.properties` |
| bnd 工作区全局配置 | `cnf/build.bnd` |
| Checkstyle 规则 | `cnf/checkstyle.xml` |
| Eclipse 格式化配置 | `cnf/formatter.properties` |
| 依赖清单（SBOM） | `cnf/pom.xml` |
| Edge / Backend / BackendEdge 运行时装配 | `io.openems.edge.application/EdgeApp.bndrun` 等 |
| 提交前整理脚本 | `tools/prepare-commit.sh` |
| Java 格式技能 | `.github/skills/oe-java-format/SKILL.md` |
| Java 测试技能 | `.github/skills/oe-junit/SKILL.md` |
| 代码评审技能 | `.github/skills/oe-review/SKILL.md`、`JAVA.md`、`TYPESCRIPT.md`、`CLEAN_CODE.md` |
| Debian 打包（仅 Edge） | `tools/build-debian-package.sh`、`tools/debian/` |
| 贡献指南 | `.github/CONTRIBUTING.md` |
| 中文架构与业务文档（含 46 张 Mermaid 图） | `docs/zh/README.md`、`docs/zh/index.html` |
| 开源协议与二开合规分析 | `docs/zh/08-license-and-commercial.md` |
| 商用落地：闭源边界 / JDK / 基线选择 | `docs/zh/09-commercial-baseline.md` |
| Docker 与集成测试 | `tools/docker/`、`tools/integration_tests/` |
