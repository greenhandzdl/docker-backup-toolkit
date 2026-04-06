"""存储后端注册机制"""

from typing import Dict, Optional

from container_backup.storage.base import BaseStorage

# 全局存储后端注册表
STORAGES: Dict[str, type[BaseStorage]] = {}


def get_storage_class(backend_type: str) -> Optional[type[BaseStorage]]:
    """获取指定类型的存储后端类"""
    return STORAGES.get(backend_type)


def list_storages() -> Dict[str, type[BaseStorage]]:
    """列出所有已注册的存储后端"""
    return STORAGES.copy()


def register_storage(backend_type: str):
    """注册存储后端 (装饰器)"""

    def decorator(cls: type[BaseStorage]):
        STORAGES[backend_type] = cls
        return cls

    return decorator