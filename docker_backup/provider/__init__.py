"""Provider 模块 - 备份类型抽象层"""

from docker_backup.provider.base import BackupMetadata, BaseProvider
from docker_backup.provider.registry import (
    get_provider,
    list_providers,
    register_provider,
)
from docker_backup.provider.volume import VolumeProvider

# 导入以触发注册
import docker_backup.provider.volume  # noqa: F401
import docker_backup.provider.container  # noqa: F401
import docker_backup.provider.image  # noqa: F401

__all__ = [
    "BaseProvider",
    "BackupMetadata",
    "register_provider",
    "get_provider",
    "list_providers",
    "VolumeProvider",
]