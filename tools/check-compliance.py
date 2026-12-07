#!/usr/bin/env python3
"""
合规边界检查：拦截会把闭源方案变成 EPL "Modified Work" 的三类动作。

自研 bundle 与上游 bundle 同为仓库根目录的一级目录，靠包名前缀区分：
  io.openems.*  上游 EPL bundle
  com.sl.*      自研闭源 bundle（CI 检查对象）

检查项：
  namespace   自研 bundle 不得声明 io.openems 包（只允许 import / extends / implements）
  clones      自研代码不得复制上游 io.openems 包内的方法体实现
  upstream    不得修改上游文件；确需改动必须落在允许清单并登记到 SOURCE-OFFER
  sdk         自研 bundle 不得内嵌第三方二进制库；高风险依赖只做告警

用法：
  python3 tools/check-compliance.py                 # 全部检查
  python3 tools/check-compliance.py --only namespace,clones
  python3 tools/check-compliance.py --strict        # 告警也视为失败
  python3 tools/check-compliance.py --no-fetch      # 不自动 fetch 基线 tag

退出码：0 = 通过；1 = 存在失败项（--strict 下告警也算失败）。
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

# ---------------------------------------------------------------------------
# 配置（自研 bundle 与上游 bundle 同为根目录一级目录，靠包名前缀区分）
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parent.parent
VENDOR_PREFIX = "com.sl."       # 自研 bundle 包名前缀，bnd workspace 据此纳入构建
UPSTREAM_PREFIX = "io.openems." # 上游 EPL bundle 包名前缀

# 上游基线：与 SOURCE-OFFER / 文档记录保持一致
BASELINE_TAG = "2026.11.0"
BASELINE_COMMIT = "3eb006a1534d6bec562008e8f35083303baa98c2"

# 方法体克隆检测阈值
MIN_METHOD_TOKENS = 25      # 短于此值的方法（getter / 样板代码）不参与比对
SHINGLE_SIZE = 5            # 连续 token 窗口大小
CLONE_THRESHOLD = 0.65      # Jaccard 相似度 >= 此值判定为复制
INDEX_SHINGLE_MOD = 3       # 只把 hash%3==0 的 shingle 放进倒排索引，控制内存

# 已知高风险许可证依赖坐标（片段匹配，大小写不敏感）。
# 由使用者按实际引入的厂商 SDK 填写，命中只告警不阻断——
# 许可证判定必须由人工/法务确认，CI 无法可靠判断。
KNOWN_RESTRICTIVE_DEPS = (
    # "vendor-sdk-name",   # 示例：确认过含 LGPL/GPL 义务的依赖坐标
)

# 允许删除的上游 bundle（整体移除，必须是 D 状态）
ALLOWED_DELETED_BUNDLES = ("io.openems.edge.meter.eastron/",)

# 允许修改的上游装配文件：只允许删除含这些关键字的行，不允许新增行
ALLOWED_ASSEMBLY_FILES = {
    "io.openems.edge.application/EdgeApp.bndrun": (
        "eastron",
        "katek.edcom",
        "kaco.blueplanet.hybrid10",
    ),
}

BINARY_SUFFIXES = (".jar", ".so", ".dll", ".dylib", ".a", ".o", ".class")

# ---------------------------------------------------------------------------
# 结果收集
# ---------------------------------------------------------------------------


@dataclass
class Report:
    failures: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def fail(self, msg: str) -> None:
        self.failures.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)

    def note(self, msg: str) -> None:
        self.notes.append(msg)


def vendor_bundles() -> list[Path]:
    """收集根目录下所有自研 bundle（以 VENDOR_PREFIX 开头的一级目录）。

    必须与上游 bundle 同级：bnd workspace 只把根目录一级目录识别为 Gradle 项目，
    嵌套在子目录下的 bundle 不会被构建，也不该被检查。
    """
    return sorted(
        entry
        for entry in ROOT.iterdir()
        if entry.is_dir() and entry.name.startswith(VENDOR_PREFIX)
    )


# bnd/Gradle 构建产物目录，属于 gitignore 内容，不是随包交付的源码或资源
BUILD_DIRS = frozenset({"bin", "bin_test", "generated", "build"})


def vendor_files(suffix: str) -> list[Path]:
    """收集所有自研 bundle 内的指定后缀文件，排除构建产物目录。"""
    found: list[Path] = []
    for base in vendor_bundles():
        for path in base.rglob("*" + suffix):
            if not path.is_file():
                continue
            if any(part in BUILD_DIRS for part in path.relative_to(base).parts[:-1]):
                continue
            found.append(path)
    return sorted(found)


def upstream_java_files() -> list[Path]:
    """收集上游 EPL 侧的全部 Java 源文件。"""
    result: list[Path] = []
    for entry in ROOT.iterdir():
        if not entry.is_dir() or not entry.name.startswith(UPSTREAM_PREFIX):
            continue
        src = entry / "src"
        if src.is_dir():
            result.extend(p for p in src.rglob("*.java") if p.is_file())
    return sorted(result)


def rel(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


# ---------------------------------------------------------------------------
# 检查 1：命名空间隔离
# ---------------------------------------------------------------------------


def check_namespace(report: Report) -> None:
    """自研代码不得落在 io.openems 包或其源码路径下；import / extends 不受限。"""
    files = vendor_files(".java")
    if not files:
        report.note(f"namespace: 未发现 {VENDOR_PREFIX}* 自研 bundle，跳过")
        return

    violations = 0
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"^\s*package\s+([\w.]+)\s*;", text, re.M)
        if m and m.group(1).startswith("io.openems"):
            report.fail(
                f"namespace: {rel(path)} 声明了 io.openems 包（{m.group(1)}）；"
                "自研 bundle 必须使用自有包名，只允许 import"
            )
            violations += 1
        if "/io/openems/" in path.as_posix().replace("\\", "/"):
            report.fail(
                f"namespace: {rel(path)} 位于 io/openems 源码路径下；"
                "这会让自研代码看起来像上游源码的副本"
            )
            violations += 1

    if violations == 0:
        report.note(f"namespace: {len(files)} 个 Java 文件包名合规")


# ---------------------------------------------------------------------------
# 检查 2：方法体复制检测
# ---------------------------------------------------------------------------

METHOD_DECL_RE = re.compile(
    r"^[ \t]*(?:(?:public|protected|private|static|final|synchronized|abstract|"
    r"native|default|strictfp)\s+)*(?:<[^>]*>\s*)?"
    r"[A-Za-z_$][\w$<>\[\],.?\s]*?\s+(\w+)\s*\([^;{}]*\)\s*"
    r"(?:throws\s+[\w\s,.]*)?\s*\{",
    re.M,
)
COMMENT_RE = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)
STRING_RE = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
TOKEN_RE = re.compile(r"[A-Za-z_$][\w$]*|\d+|[^\w\s]")


@dataclass
class Method:
    path: str
    name: str
    line: int
    tokens: tuple[str, ...]
    shingle_hashes: tuple[int, ...]


def tokenize(code: str) -> tuple[str, ...]:
    code = COMMENT_RE.sub(" ", code)
    code = STRING_RE.sub('""', code)
    return tuple(TOKEN_RE.findall(code))


# 只匹配会影响括号配对的结构（字符串、注释、花括号），跳读以提升速度
BRACE_TOKENS_RE = re.compile(
    r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//[^\n]*|/\*.*?\*/|[{}]',
    re.S,
)


def extract_methods(path: Path) -> list[Method]:
    """用括号配对提取方法体，避免引入 AST 依赖。"""
    text = path.read_text(encoding="utf-8", errors="replace")
    methods: list[Method] = []
    for match in METHOD_DECL_RE.finditer(text):
        name = match.group(1)
        if name in ("if", "for", "while", "switch", "catch", "synchronized", "try"):
            continue
        start = match.end() - 1  # 指向 '{'
        depth = 0
        end = -1
        for token in BRACE_TOKENS_RE.finditer(text, start):
            value = token.group()
            if value == "{":
                depth += 1
            elif value == "}":
                depth -= 1
                if depth == 0:
                    end = token.start()
                    break
        if end < 0:
            continue
        tokens = tokenize(text[start + 1 : end])
        if len(tokens) < MIN_METHOD_TOKENS:
            continue
        shingles = tuple(
            zlib.crc32("\x1f".join(tokens[i : i + SHINGLE_SIZE]).encode("utf-8"))
            for i in range(len(tokens) - SHINGLE_SIZE + 1)
        )
        methods.append(
            Method(
                path=rel(path),
                name=name,
                line=text.count("\n", 0, match.start()) + 1,
                tokens=tokens,
                shingle_hashes=shingles,
            )
        )
    return methods


def check_clones(report: Report) -> None:
    """检测自研方法体是否与上游实现高度相似。"""
    own_files = vendor_files(".java")
    if not own_files:
        report.note(f"clones: 未发现 {VENDOR_PREFIX}* 自研 bundle，跳过")
        return

    upstream_files = upstream_java_files()
    report.note(f"clones: 正在索引 {len(upstream_files)} 个上游 Java 文件…")

    # 倒排索引：只放入部分 shingle，控制内存；命中后再用完整集合算 Jaccard
    inverted: dict[int, list[int]] = {}
    upstream_methods: list[Method] = []
    for path in upstream_files:
        for method in extract_methods(path):
            idx = len(upstream_methods)
            upstream_methods.append(method)
            for h in set(method.shingle_hashes):
                if h % INDEX_SHINGLE_MOD == 0:
                    inverted.setdefault(h, []).append(idx)

    report.note(f"clones: 上游索引 {len(upstream_methods)} 个方法体")

    hits = 0
    for path in own_files:
        for method in extract_methods(path):
            # 倒排索引只用于快速筛选候选；相似度必须用全量 shingle 精确计算
            candidates: set[int] = set()
            for h in set(method.shingle_hashes):
                candidates.update(inverted.get(h, ()))
            own_shingles = set(method.shingle_hashes)
            for idx in candidates:
                candidate = upstream_methods[idx]
                cand_shingles = set(candidate.shingle_hashes)
                overlap = len(own_shingles & cand_shingles)
                union = len(own_shingles | cand_shingles)
                if union == 0:
                    continue
                similarity = overlap / union
                if similarity >= CLONE_THRESHOLD:
                    report.fail(
                        f"clones: {method.path}:{method.line} 的 {method.name}() "
                        f"与上游 {candidate.path}:{candidate.line} 的 {candidate.name}() "
                        f"相似度 {similarity:.0%}，疑似复制实现；"
                        "请改为仅 import / extends 上游接口并自研逻辑"
                    )
                    hits += 1
                    break  # 同一方法只报一次

    if hits == 0:
        report.note("clones: 未发现上游实现代码复制")


# ---------------------------------------------------------------------------
# 检查 3：上游文件改动白名单
# ---------------------------------------------------------------------------


def git_output(args: list[str]) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"git {' '.join(args)} 失败")
    return proc.stdout


def ensure_baseline(no_fetch: bool) -> bool:
    """确认基线 commit 可用，必要时从 origin 拉取指定 tag。"""
    try:
        git_output(["rev-parse", "--verify", f"{BASELINE_COMMIT}^{{commit}}"])
        return True
    except RuntimeError:
        pass
    if no_fetch:
        return False
    try:
        git_output(["fetch", "--depth=1", "origin", f"refs/tags/{BASELINE_TAG}:refs/tags/{BASELINE_TAG}"])
        git_output(["rev-parse", "--verify", f"{BASELINE_COMMIT}^{{commit}}"])
        return True
    except RuntimeError:
        return False


def check_upstream(report: Report, no_fetch: bool) -> None:
    """上游文件只允许白名单内的装配调整与整体删除。"""
    if not ensure_baseline(no_fetch):
        report.warn(
            f"upstream: 本地与 CI 均无法获取基线 {BASELINE_TAG}（{BASELINE_COMMIT[:7]}），"
            "跳过上游改动检查；CI 请确认 checkout 已配置完整历史或可访问 origin"
        )
        return

    # 不写 ..HEAD：让已提交与未提交（工作区/staged）的改动都纳入检查
    diff = git_output(
        ["diff", "--name-status", BASELINE_COMMIT, "--", "io.openems.*"]
    )
    changes = [line.split("\t", 1) for line in diff.splitlines() if "\t" in line]
    if not changes:
        report.note("upstream: 相对基线无上游文件改动")
        return

    allowed_deletions = 0
    for status, path in changes:
        if status.startswith("D") and any(
            path.startswith(prefix) for prefix in ALLOWED_DELETED_BUNDLES
        ):
            allowed_deletions += 1
            continue

        if path in ALLOWED_ASSEMBLY_FILES:
            keywords = ALLOWED_ASSEMBLY_FILES[path]
            patch = git_output(
                ["diff", "--unified=0", BASELINE_COMMIT, "--", path]
            )
            bad = False
            for line in patch.splitlines():
                if line.startswith(("---", "+++", "@@", "diff ", "index ")):
                    continue
                if line.startswith("+"):
                    report.fail(
                        f"upstream: {path} 存在新增行（{line[:80]}）；"
                        "装配文件改动必须走自建 application + 自己的 bndrun"
                    )
                    bad = True
                elif line.startswith("-") and not any(k in line for k in keywords):
                    report.fail(
                        f"upstream: {path} 删除了非白名单行（{line[:80]}）"
                    )
                    bad = True
            if not bad:
                report.note(f"upstream: 允许的装配调整 {path}")
            continue

        report.fail(
            f"upstream: 上游文件 {path} 相对基线被 {status} 修改；"
            "改动上游文件即构成 Modified Work，须开源并登记到 SOURCE-OFFER"
        )

    if allowed_deletions:
        report.note(
            f"upstream: 允许的整体删除 {allowed_deletions} 个文件"
            f"（{', '.join(ALLOWED_DELETED_BUNDLES)}）"
        )


# ---------------------------------------------------------------------------
# 检查 4：第三方 SDK 粗筛
# ---------------------------------------------------------------------------


def check_sdk(report: Report) -> None:
    """拦截嵌入式二进制与已知高风险依赖；许可证与链接方式仍需人工判断。"""
    files = vendor_files("")
    if not files:
        report.note(f"sdk: 未发现 {VENDOR_PREFIX}* 自研 bundle，跳过")
        return

    for path in files:
        if path.suffix.lower() in BINARY_SUFFIXES:
            report.fail(
                f"sdk: {rel(path)} 是自研目录内的第三方二进制；"
                "静态嵌入会把依赖的许可证义务带进 bundle，应改为动态加载或独立进程"
            )

    for path in vendor_files(".bnd"):
        text = path.read_text(encoding="utf-8", errors="replace")
        if re.search(r"-includeresource\s*:.*\.jar", text, re.I):
            report.fail(
                f"sdk: {rel(path)} 使用 -includeresource 嵌入 jar；"
                "请改为 OSGi 依赖声明，避免静态链接"
            )
        for dep in KNOWN_RESTRICTIVE_DEPS:
            if dep.lower() in text.lower():
                report.warn(
                    f"sdk: {rel(path)} 引用了需人工确认许可证的依赖 '{dep}'；"
                    "确认前不得出货"
                )

    for path in vendor_files(".java"):
        text = path.read_text(encoding="utf-8", errors="replace")
        if re.search(r"\bSystem\.loadLibrary\s*\(|\bNative\.load\s*\(", text):
            report.warn(
                f"sdk: {rel(path)} 使用本地库动态加载；"
                "动态加载是可接受方案，但须确认 native 库许可证并记录在 SOURCE-OFFER"
            )

    report.note("sdk: 粗筛完成（许可证合规结论仍需人工/法务确认）")


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------


CHECKS = {
    "namespace": check_namespace,
    "clones": check_clones,
    "upstream": check_upstream,
    "sdk": check_sdk,
}


def main() -> int:
    parser = argparse.ArgumentParser(description="OpenEMS 二开合规边界检查")
    parser.add_argument(
        "--only",
        help="只运行指定检查项，逗号分隔：" + ",".join(CHECKS),
    )
    parser.add_argument("--strict", action="store_true", help="告警也视为失败")
    parser.add_argument("--no-fetch", action="store_true", help="不自动拉取基线 tag")
    args = parser.parse_args()

    if args.only:
        selected = [x.strip() for x in args.only.split(",") if x.strip()]
        unknown = [x for x in selected if x not in CHECKS]
        if unknown:
            parser.error(f"未知检查项：{', '.join(unknown)}")
    else:
        selected = list(CHECKS)

    report = Report()
    for name in selected:
        print(f"\n=== {name} ===")
        n0 = (len(report.notes), len(report.failures), len(report.warnings))
        if name == "upstream":
            check_upstream(report, args.no_fetch)
        else:
            CHECKS[name](report)
        for i, msg in enumerate(report.notes[n0[0] :], n0[0]):
            print("  ·", msg)
        for i, msg in enumerate(report.failures[n0[1] :], n0[1]):
            print("  ✗", msg)
        for i, msg in enumerate(report.warnings[n0[2] :], n0[2]):
            print("  !", msg)

    print("\n=== 汇总 ===")
    print(f"失败 {len(report.failures)} 项，告警 {len(report.warnings)} 项")
    for msg in report.failures:
        print("  ✗", msg)
    for msg in report.warnings:
        print("  !", msg)

    if report.failures or (args.strict and report.warnings):
        print("\n合规边界检查未通过。", file=sys.stderr)
        return 1
    print("\n合规边界检查通过。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"检查脚本自身出错：{exc}", file=sys.stderr)
        sys.exit(2)
