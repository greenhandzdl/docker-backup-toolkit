"""Provider 基类定义"""

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any, Dict, List

from container_backup.runtime.base import BaseRuntime

if TYPE_CHECKING:
    from container_backup.storage.base import BaseStorage


class BackupMetadata:
    """备份元数据"""

    def __init__(
        self,
        backup_id: str,
        backup_type: str,
        target: str,
        storage_path: str,
        size: int = 0,
        checksum: str = "",
        created_at: str = "",
    ):
        self.backup_id = backup_id
        self.backup_type = backup_type
        self.target = target
        self.storage_path = storage_path
        self.size = size
        self.checksum = checksum
        self.created_at = created_at

    def to_dict(self) -> Dict[str, Any]:
        return {
            "backup_id": self.backup_id,
            "backup_type": self.backup_type,
            "target": self.target,
            "storage_path": self.storage_path,
            "size": self.size,
            "checksum": self.checksum,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BackupMetadata":
        return cls(
            backup_id=data["backup_id"],
            backup_type=data["backup_type"],
            target=data["target"],
            storage_path=data["storage_path"],
            size=data.get("size", 0),
            checksum=data.get("checksum", ""),
            created_at=data.get("created_at", ""),
        )


class BaseProvider(ABC):
    """备份 Provider 抽象基类"""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider 名称"""
        pass

    @property
    @abstractmethod
    def backup_type(self) -> str:
        """备份类型标识 (volume/container/image)"""
        pass

    @abstractmethod
    def list(self, runtime: BaseRuntime) -> List[Any]:
        """列出可备份的目标"""
        pass

    @abstractmethod
    def backup(
        self, runtime: BaseRuntime, target: str, storage: "BaseStorage",
        compress: bool = False, compress_level: int = 3
    ) -> BackupMetadata:
        """执行备份操作"""
        pass

    @abstractmethod
    def restore(
        self, runtime: BaseRuntime, backup_metadata: BackupMetadata, storage: "BaseStorage",
        decompress: bool = False
    ) -> bool:
        """执行恢复操作"""
        pass

    def validate_target(self, runtime: BaseRuntime, target: str) -> bool:
        """验证目标是否存在"""
        targets = self.list(runtime)
        return any(t.name == target for t in targets if hasattr(t, "name"))