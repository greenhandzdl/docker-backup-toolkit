# Container Backup Toolkit

可扩展的容器数据备份工具，支持 Docker、Podman 等多种容器运行时。

## 安装

```bash
uv sync
```

## 使用

```bash
# 查看帮助
uv run python -m container_backup --help
```

## 开发

```bash
# 安装开发依赖
uv sync --group dev

# 运行测试
pytest
```

## 许可证

MIT