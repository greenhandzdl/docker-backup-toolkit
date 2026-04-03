"""Container 备份 Provider 实现"""

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, List

from docker_backup.provider.base import BackupMetadata, BaseProvider
from docker_backup.provider.registry import register_provider
from docker_backup.runtime.base import BaseRuntime, ContainerInfo

if TYPE_CHECKING:
    from docker_backup.storage.base import BaseStorage


class ContainerProvider(BaseProvider):
    """容器备份 Provider"""

    def __init__(self):
        self._name = "container"
        self._backup_type = "container"

    @property
    def name(self) -> str:
        return self._name

    @property
    def backup_type(self) -> str:
        return self._backup_type

    def list(self, runtime: BaseRuntime) -> List[ContainerInfo]:
        """列出所有可备份的容器"""
        return runtime.list_containers()

    def backup(
        self, runtime: BaseRuntime, target: str, storage: "BaseStorage"
    ) -> BackupMetadata:
        """执行容器备份"""
        # 验证目标容器是否存在
        containers = runtime.list_containers()
        container = next((c for c in containers if c.name == target or c.id == target), None)
        if container is None:
            raise ValueError(f"容器不存在: {target}")

        # 生成备份 ID
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_id = f"container_{target}_{timestamp}"

        # 创建临时备份文件
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            # 调用 Runtime 的备份方法
            backup_file = runtime.backup_container(target, tmpdir)

            # 计算 checksum
            checksum = self._calculate_checksum(backup_file)

            # 获取文件大小
            size = os.path.getsize(backup_file)

            # 移动到存储后端
            filename = f"{backup_id}.tar.gz"
            with open(backup_file, "rb") as f:
                data = f.read()
            storage_path = storage.save(data, filename)

            # 保存元数据
            metadata = BackupMetadata(
                backup_id=backup_id,
                backup_type=self._backup_type,
                target=target,
                storage_path=storage_path,
                size=size,
                checksum=checksum,
                created_at=datetime.now().isoformat(),
            )

            # 保存元数据文件
            metadata_filename = f"{backup_id}.meta.json"
            storage.save(json.dumps(metadata.to_dict()).encode(), metadata_filename)

            return metadata

    def restore(
        self, runtime: BaseRuntime, backup_metadata: BackupMetadata, storage: "BaseStorage"
    ) -> bool:
        """执行容器恢复"""
        # 加载备份数据
        backup_filename = f"{backup_metadata.backup_id}.tar.gz"
        data = storage.load(backup_filename)

        if data is None:
            raise ValueError(f"备份文件不存在: {backup_filename}")

        # 验证 checksum
        checksum = hashlib.sha256(data).hexdigest()
        if checksum != backup_metadata.checksum:
            raise ValueError("备份文件校验失败")

        # 创建临时文件并恢复
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            # 写入临时文件
            backup_file = Path(tmpdir) / backup_filename
            backup_file.write_bytes(data)

            # 调用 Runtime 的恢复方法
            return runtime.restore_container(str(backup_file), backup_metadata.target)

    def _calculate_checksum(self, filepath: str) -> str:
        """计算文件 SHA256 校验和"""
        sha256 = hashlib.sha256()
        with open(filepath, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha256.update(chunk)
        return sha256.hexdigest()


# 注册 Provider
register_provider(ContainerProvider())