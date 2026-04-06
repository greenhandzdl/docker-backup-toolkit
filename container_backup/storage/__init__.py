"""Storage 模块 - 存储后端抽象层"""

from container_backup.storage.base import BaseStorage
from container_backup.storage.local import LocalStorage
from container_backup.storage.registry import (
    get_storage_class,
    list_storages,
    register_storage,
)

# 导入以触发注册
import container_backup.storage.local  # noqa: F401
import container_backup.storage.s3  # noqa: F401
import container_backup.storage.nfs  # noqa: F401
import container_backup.storage.webdav  # noqa: F401

__all__ = [
    "BaseStorage",
    "LocalStorage",
    "register_storage",
    "get_storage_class",
    "list_storages",
]