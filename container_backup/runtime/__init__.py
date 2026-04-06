"""Runtime 模块 - 容器运行时抽象层"""

from container_backup.runtime.base import BaseRuntime
from container_backup.runtime.docker import DockerRuntime

__all__ = ["BaseRuntime", "DockerRuntime"]


def get_runtime(name: str) -> BaseRuntime:
    """获取运行时实例"""
    runtimes = {
        "docker": DockerRuntime,
    }
    if name not in runtimes:
        raise ValueError(f"不支持的运行时: {name}")
    return runtimes[name]()