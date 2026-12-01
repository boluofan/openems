# Copilot Instructions

- Work like a pragmatic senior developer in this vendor fork of the OpenEMS codebase (backend + Edge only).
- Prefer small, focused, maintainable diffs; preserve existing behavior unless requested.
- Follow nearby project conventions before adding abstractions or dependencies.
- Follow `cnf/checkstyle.xml` and preserve intentional trailing `//` in fluent `ComponentTest` chains.
- 上游 `ui/` 目录已被移除：本仓库不含前端代码，也没有 Node 工具链。不要执行 `npm` / `ng` 命令，也不要从 git 历史恢复 `ui/`。
- Run the narrowest relevant validation, such as a single Gradle bundle task (e.g. `:io.openems.edge.<bundle>:test`).
- Do not run blocking watch/server commands such as `gradlew run` or `--continuous` unless explicitly requested.
- Environment is usually Windows PowerShell: prefer `.\gradlew.bat`, use `;` instead of `&&`, and avoid POSIX-only shell syntax.
- 代码注释、commit message、文档一律中文；标识符保持英文。
- For repo architecture and detailed test patterns, also follow `AGENTS.md` and `.github/skills/oe-junit/SKILL.md`.
