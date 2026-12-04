#!/usr/bin/env python3
"""监听 docs/zh/*.md 的变化，保存后自动生成 index.html。

用法：
    python watch.py

启动后保持运行；每次修改并保存任意 .md，约 1 秒后自动重建。
按 Ctrl+C 退出。
"""

from __future__ import annotations

import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def snapshot() -> dict[str, tuple[float, int]]:
    """返回每个 md 文件的 (修改时间, 大小) 快照。"""
    state: dict[str, tuple[float, int]] = {}
    for name in os.listdir(HERE):
        if name.lower().endswith(".md"):
            path = os.path.join(HERE, name)
            stat = os.stat(path)
            state[name] = (stat.st_mtime, stat.st_size)
    return state


def rebuild() -> None:
    print("[watch] 检测到改动，重新生成 index.html ...", flush=True)
    result = subprocess.run(
        [sys.executable, os.path.join(HERE, "build.py")],
        cwd=HERE,
        check=False,
    )
    if result.returncode == 0:
        print("[watch] 完成。\n", flush=True)
    else:
        print("[watch] 构建失败，请检查上面的报错。\n", flush=True)


def main() -> None:
    last = snapshot()
    print("[watch] 已启动，监听本目录 *.md 变化（Ctrl+C 退出）。", flush=True)
    try:
        while True:
            time.sleep(1.0)
            current = snapshot()
            if current != last:
                last = current
                rebuild()
    except KeyboardInterrupt:
        print("\n[watch] 已退出。", flush=True)


if __name__ == "__main__":
    main()
