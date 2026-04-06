"""存储后端基类定义"""

import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import List, Optional


class BaseStorage(ABC):
    """存储后端抽象基类"""

    def __init__(self, base_path: str, auth: Optional[dict] = None):
        # 展开路径中的 ~ 和环境变量
        expanded_path = os.path.expanduser(os.path.expandvars(base_path))
        self.base_path = Path(expanded_path)
        self.base_path.mkdir(parents=True, exist_ok=True)
        self.auth = auth or {}

    @property
    @abstractmethod
    def name(self) -> str:
        """存储后端名称"""
        pass

    @property
    @abstractmethod
    def backend_type(self) -> str:
        """存储后端类型标识 (local/s3/nfs)"""
        pass

    @abstractmethod
    def save(self, data: bytes, filename: str) -> str:
        """保存数据，返回存储路径"""
        pass

    @abstractmethod
    def load(self, filename: str) -> Optional[bytes]:
        """加载数据"""
        pass

    @abstractmethod
    def delete(self, filename: str) -> bool:
        """删除数据"""
        pass

    @abstractmethod
    def list(self) -> List[str]:
        """列出所有备份文件"""
        pass

    def exists(self, filename: str) -> bool:
        """检查文件是否存在"""
        return (self.base_path / filename).exists()

    def get_path(self, filename: str) -> Path:
        """获取完整路径"""
        return self.base_path / filename