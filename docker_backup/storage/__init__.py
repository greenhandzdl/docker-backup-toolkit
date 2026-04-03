"""Storage 模块 - 存储后端抽象层"""

from docker_backup.storage.base import BaseStorage
from docker_backup.storage.local import LocalStorage
from docker_backup.storage.registry import (
    get_storage_class,
    list_storages,
    register_storage,
)

__all__ = [
    "BaseStorage",
    "LocalStorage",
    "register_storage",
    "get_storage_class",
    "list_storages",
]