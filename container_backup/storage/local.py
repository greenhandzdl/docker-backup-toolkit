"""本地存储后端实现"""

from pathlib import Path
from typing import List, Optional

from container_backup.storage.base import BaseStorage
from container_backup.storage.registry import register_storage


@register_storage("local")
class LocalStorage(BaseStorage):
    """本地文件系统存储后端"""

    def __init__(self, base_path: str, auth: Optional[dict] = None):
        super().__init__(base_path, auth)

    @property
    def name(self) -> str:
        return "local"

    @property
    def backend_type(self) -> str:
        return "local"

    def save(self, data: bytes, filename: str) -> str:
        """保存数据到本地文件系统"""
        filepath = self.base_path / filename
        filepath.write_bytes(data)
        return str(filepath)

    def load(self, filename: str) -> Optional[bytes]:
        """从本地文件系统加载数据"""
        filepath = self.base_path / filename
        if not filepath.exists():
            return None
        return filepath.read_bytes()

    def delete(self, filename: str) -> bool:
        """从本地文件系统删除数据"""
        filepath = self.base_path / filename
        if not filepath.exists():
            return False
        filepath.unlink()
        return True

    def list(self) -> List[str]:
        """列出所有备份文件"""
        if not self.base_path.exists():
            return []
        return [f.name for f in self.base_path.iterdir() if f.is_file()]