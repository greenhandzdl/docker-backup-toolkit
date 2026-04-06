# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 角色说明

- **用户 (User)**：项目的需求方，负责提出需求、确认计划
- **Agent (Claude)**：执行者，负责分析代码、实现功能、解决问题

## Project Workflow

在项目开始时，首先列出一份计划让用户确认。当开始或者继续项目时，应该阅读 `agents-todo.md` 查看有哪些未完成（该文件已加入 `.gitignore`）。

## Project Overview

**Container Backup Toolkit** - 一个可扩展的容器数据备份工具，支持 Docker、Podman 等多种容器运行时。

## Architecture

项目采用**插件化架构**以支持多种容器运行时和备份类型。具体目录结构会根据功能演进动态调整，无需硬编码。

新增备份类型时：
1. 在合适的模块目录下创建新的 provider 类
2. 使用项目中的注册机制进行注册（参考现有的 provider 实现）
3. CLI 会自动发现并支持该备份类型

如需了解当前项目结构，请运行 `find . -type f -name "*.py" | head -50` 或查看 README.md。

## Environment

- **包管理**：使用 [uv](https://github.com/astral-sh/uv) 管理 Python 依赖
- **发布**：通过 GitHub Actions 自动发布到 PyPI

## Commands

```bash
# 安装依赖（开发环境）
uv sync

# 运行项目
uv run python -m container_backup --help

# 发布到 PyPI（CI/CD 自动触发）
# 推送 tag 触发 GitHub Actions: git tag v0.1.0 && git push --tags
```

项目的其他常用命令请查看 README.md 或在根目录运行 `make help`（如果有 Makefile）。

## Extensibility Points

- **Runtime 抽象**：统一的容器运行时接口，支持 Docker、Podman 等多种运行时
- **Provider 接口**：每个备份类型实现统一的接口方法
- **配置系统**：支持 YAML/JSON 配置文件定义备份策略
- **存储后端**：可扩展支持 S3、NFS、本地存储等
- **多语言适配**：i18n 机制独立于业务逻辑，支持轻松扩展新语言

## Development Guidelines

- 开始任何实现工作前，先列出计划让用户确认
- 定期检查 `agents-todo.md` 追踪任务进度
- 新增功能时考虑可扩展性，避免硬编码
- **最小增量提交**：完成一个功能并充分测试后，进行最小增量提交，然后停止开发，等待用户确认后再继续