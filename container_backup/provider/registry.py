"""Provider 注册机制"""

from typing import Dict, Optional

from container_backup.provider.base import BaseProvider

# 全局 Provider 注册表
PROVIDERS: Dict[str, BaseProvider] = {}


def get_provider(backup_type: str) -> Optional[BaseProvider]:
    """获取指定类型的 Provider"""
    return PROVIDERS.get(backup_type)


def list_providers() -> Dict[str, BaseProvider]:
    """列出所有已注册的 Provider"""
    return PROVIDERS.copy()


def register_provider(provider: BaseProvider):
    """注册 Provider"""
    PROVIDERS[provider.backup_type] = provider