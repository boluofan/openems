#!/usr/bin/env python3
"""把 docs/zh/*.md 打包成一个自包含的离线 HTML 阅读页（含 Mermaid 渲染）。

用法：
    python build.py
产物：
    index.html（与 md 同目录，Mermaid 运行库内联，无需联网）
"""

from __future__ import annotations

import html
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))

DOCS = [
    ("README.md", "总览与阅读路线"),
    ("00-技术名词说明.md", "00 技术名词说明"),
    ("01-architecture-overview.md", "01 系统架构总览"),
    ("02-edge-runtime.md", "02 Edge 运行时"),
    ("03-device-and-control.md", "03 设备接入与控制"),
    ("04-energy-scheduling.md", "04 能源调度与电价"),
    ("05-backend.md", "05 Backend 与云端"),
    ("06-ui-and-scenarios.md", "06 UI 与端到端场景"),
    ("07-code-reading-map.md", "07 代码阅读地图"),
    ("08-license-and-commercial.md", "08 开源协议与商用合规"),
    ("09-commercial-baseline.md", "09 商用落地与基线选择"),
    ("10-custom-ui-and-auth.md", "10 自研前端与登录授权"),
    ("11-development-plan.md", "11 项目开发计划"),
    ("12-integration-contract.md", "12 三方对接契约"),
    ("13-closed-source-deployment.md", "13 闭源商用与部署形态"),
]


def esc(text: str) -> str:
    return html.escape(text, quote=False)


def inline(text: str) -> str:
    """处理行内语法：代码、加粗、链接。"""
    parts: list[str] = []
    pattern = re.compile(r"(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\))")
    pos = 0
    for m in pattern.finditer(text):
        if m.start() > pos:
            parts.append(esc(text[pos:m.start()]))
        token = m.group(0)
        if token.startswith("`"):
            parts.append("<code>%s</code>" % esc(token[1:-1]))
        elif token.startswith("**"):
            parts.append("<strong>%s</strong>" % esc(token[2:-2]))
        else:
            label, url = re.match(r"\[([^\]]+)\]\(([^)]+)\)", token).groups()
            if ".md#" in url:
                # 跨文档锚点跳转：./00-技术名词说明.md#ESS -> #doc-ESS
                anchor = url.split("#", 1)[1]
                url = "#doc-" + re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff]+", "-", anchor)[:40]
            elif url.endswith(".md"):
                url = "#" + os.path.basename(url)[:-3]
            parts.append('<a href="%s">%s</a>' % (esc(url), esc(label)))
        pos = m.end()
    if pos < len(text):
        parts.append(esc(text[pos:]))
    return "".join(parts)


def convert(md_path: str) -> str:
    with open(md_path, encoding="utf-8") as fh:
        lines = fh.read().split("\n")

    out: list[str] = []
    i = 0
    para: list[str] = []

    def flush_para() -> None:
        if para:
            out.append("<p>%s</p>" % inline(" ".join(para)))
            para.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # 代码块
        if stripped.startswith("```"):
            flush_para()
            lang = stripped[3:].strip()
            i += 1
            buf: list[str] = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1  # 跳过收尾 ```
            code = "\n".join(buf)
            if lang == "mermaid":
                out.append('<div class="diagram"><pre class="mermaid">%s</pre></div>' % esc(code))
            else:
                out.append('<pre class="code"><code>%s</code></pre>' % esc(code))
            continue

        # 表格
        if stripped.startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            flush_para()
            header = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows: list[list[str]] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            out.append('<div class="table-wrap"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (
                "".join("<th>%s</th>" % inline(c) for c in header),
                "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % inline(c) for c in r) for r in rows),
            ))
            continue

        # 标题
        m = re.match(r"^(#{1,4})\s+(.*)$", line)
        if m:
            flush_para()
            level = len(m.group(1))
            text = m.group(2).strip()
            anchor = "doc-" + re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff]+", "-", text)[:40]
            out.append('<h%d id="%s">%s</h%d>' % (level, anchor, inline(text), level))
            i += 1
            continue

        # 分隔线
        if re.match(r"^-{3,}$", stripped):
            flush_para()
            out.append("<hr/>")
            i += 1
            continue

        # 引用：按原 markdown 的每一行列成独立段落，避免多行挤成一段
        if stripped.startswith(">"):
            flush_para()
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append("<blockquote>%s</blockquote>" % "".join(
                "<p>%s</p>" % inline(line) for line in buf if line
            ))
            continue

        # 列表
        if re.match(r"^\s*([-*]|\d+\.)\s+", line):
            flush_para()
            ordered = bool(re.match(r"^\s*\d+\.\s+", line))
            tag = "ol" if ordered else "ul"
            items: list[tuple[int, str]] = []
            while i < len(lines):
                lm = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", lines[i])
                if not lm:
                    if lines[i].strip() == "":
                        # 允许列表项间空行
                        if i + 1 < len(lines) and re.match(r"^\s*([-*]|\d+\.)\s+", lines[i + 1]):
                            i += 1
                            continue
                    break
                items.append((len(lm.group(1)), lm.group(3)))
                i += 1
            out.append("<%s>%s</%s>" % (
                tag,
                "".join("<li>%s</li>" % inline(t) for _, t in items),
                tag,
            ))
            continue

        # 空行
        if stripped == "":
            flush_para()
            i += 1
            continue

        para.append(stripped)
        i += 1

    flush_para()
    return "\n".join(out)


def main() -> None:
    sections: list[str] = []
    nav: list[str] = []

    for fname, title in DOCS:
        path = os.path.join(HERE, fname)
        if not os.path.exists(path):
            continue
        slug = fname[:-3]
        body = convert(path)
        sections.append('<section id="%s"><div class="doc-title">%s<span class="file">%s</span></div>%s</section>'
                        % (slug, esc(title), esc(fname), body))
        nav.append('<a href="#%s">%s</a>' % (slug, esc(title)))

    mermaid_path = os.path.join(HERE, "mermaid.min.js")
    if not os.path.exists(mermaid_path):
        # 本地没有就临时下载（构建产物 index.html 会把库内联进去，之后可离线阅读）
        try:
            import urllib.request

            url = "https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js"
            print("downloading mermaid runtime ...")
            with urllib.request.urlopen(url, timeout=60) as resp:
                data = resp.read()
            with open(mermaid_path, "wb") as fh:
                fh.write(data)
        except Exception as exc:  # noqa: BLE001
            print("download failed, fallback to CDN <script>:", exc)

    if os.path.exists(mermaid_path):
        with open(mermaid_path, encoding="utf-8") as fh:
            mermaid_js = fh.read()
        mermaid_script = "<script>%s</script>" % mermaid_js
    else:
        mermaid_script = ('<script src="https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js">'
                          '</script>')

    html_doc = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>OpenEMS 架构与业务文档</title>
<style>
  :root {
    --bg: #f7f8fa; --panel: #ffffff; --text: #1f2328; --muted: #656d76;
    --line: #dfe3e8; --accent: #2f6fed; --code-bg: #f2f4f7;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--bg); color: var(--text);
    font-family: -apple-system, "Segoe UI", "Microsoft YaHei", "PingFang SC", Roboto, sans-serif;
    font-size: 15px; line-height: 1.75;
  }
  .layout { display: flex; min-height: 100vh; }
  aside {
    width: 250px; flex: 0 0 250px; padding: 20px 14px; position: sticky; top: 0;
    height: 100vh; overflow-y: auto; background: var(--panel); border-right: 1px solid var(--line);
  }
  aside .brand { font-weight: 700; font-size: 15px; margin-bottom: 4px; }
  aside .sub { color: var(--muted); font-size: 12px; margin-bottom: 16px; }
  aside a {
    display: block; padding: 6px 10px; margin-bottom: 2px; border-radius: 6px;
    color: var(--text); text-decoration: none; font-size: 13.5px;
  }
  aside a:hover { background: #eef2fb; color: var(--accent); }
  main { flex: 1; padding: 32px 44px 80px; max-width: 1080px; }
  section { margin-bottom: 56px; }
  .doc-title {
    font-size: 13px; color: var(--muted); letter-spacing: .5px; text-transform: uppercase;
    border-bottom: 1px solid var(--line); padding-bottom: 8px; margin-bottom: 20px;
  }
  .doc-title .file { float: right; font-family: ui-monospace, Consolas, monospace; text-transform: none; }
  h1 { font-size: 26px; margin: 18px 0 12px; }
  h2 { font-size: 21px; margin: 30px 0 12px; padding-bottom: 6px; border-bottom: 1px solid var(--line); }
  h3 { font-size: 17px; margin: 22px 0 10px; }
  h4 { font-size: 15px; margin: 18px 0 8px; }
  p { margin: 10px 0; }
  a { color: var(--accent); }
  code {
    font-family: ui-monospace, Consolas, "Courier New", monospace; font-size: 13px;
    background: var(--code-bg); padding: 1px 5px; border-radius: 4px;
  }
  pre.code {
    background: #1f2430; color: #e6edf3; padding: 14px 16px; border-radius: 8px;
    overflow-x: auto; font-size: 13px; line-height: 1.6;
  }
  pre.code code { background: none; color: inherit; padding: 0; font-size: 13px; }
  .table-wrap { overflow-x: auto; margin: 14px 0; }
  table { border-collapse: collapse; width: 100%; font-size: 13.5px; background: var(--panel); }
  th, td { border: 1px solid var(--line); padding: 7px 10px; text-align: left; vertical-align: top; }
  th { background: #f0f3f8; font-weight: 600; }
  tr:nth-child(even) td { background: #fbfcfd; }
  blockquote {
    margin: 14px 0; padding: 10px 16px; border-left: 3px solid var(--accent);
    background: #eef3fd; color: #33415c; border-radius: 0 6px 6px 0;
  }
  hr { border: none; border-top: 1px solid var(--line); margin: 26px 0; }
  .diagram {
    background: var(--panel); border: 1px solid var(--line); border-radius: 8px;
    padding: 16px; margin: 16px 0; overflow-x: auto; text-align: center;
  }
  .diagram pre.mermaid { margin: 0; background: none; text-align: center; }
  .diagram pre.mermaid[data-failed] {
    text-align: left; font-size: 12.5px; color: #6b7280; white-space: pre-wrap;
  }
  @media (max-width: 820px) {
    aside { display: none; }
    main { padding: 20px 16px 60px; }
  }
</style>
</head>
<body>
<div class="layout">
  <aside>
    <div class="brand">OpenEMS 架构与业务</div>
    <div class="sub">中文导读 · 43 张流程图</div>
    __NAV__
  </aside>
  <main>
    __BODY__
  </main>
</div>
__MERMAID__
<script>
(function () {
  if (typeof mermaid === "undefined") {
    document.querySelectorAll(".mermaid").forEach(function (el) {
      el.setAttribute("data-failed", "1");
      el.textContent = "（Mermaid 运行库未加载，以下为图源码；联网后刷新或执行 build.py 可重新内联）\\n\\n" + el.textContent;
    });
    return;
  }
  mermaid.initialize({
    startOnLoad: false,
    securityLevel: "loose",
    theme: "base",
    themeVariables: {
      fontFamily: '-apple-system, "Segoe UI", "Microsoft YaHei", sans-serif',
      fontSize: "13px",
      primaryColor: "#eef3fd",
      primaryBorderColor: "#2f6fed",
      primaryTextColor: "#1f2328",
      lineColor: "#8a94a6",
      secondaryColor: "#f7f8fa",
      tertiaryColor: "#ffffff"
    },
    flowchart: { htmlLabels: true, curve: "basis" },
    sequence: { useMaxWidth: true, mirrorActors: false },
  });
  mermaid.run({ querySelector: ".mermaid" }).catch(function (e) {
    console.warn("mermaid render failed", e);
  });
})();
</script>
</body>
</html>
"""

    html_doc = html_doc.replace("__NAV__", "\n".join(nav)).replace("__BODY__", "\n".join(sections))
    html_doc = html_doc.replace("__MERMAID__", mermaid_script)

    out_path = os.path.join(HERE, "index.html")
    # newline="\n" keeps the output LF-only, as required by .gitattributes
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(html_doc)
    print("written:", out_path, os.path.getsize(out_path), "bytes")


if __name__ == "__main__":
    main()
