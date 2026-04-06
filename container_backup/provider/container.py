"""Container 备份 Provider 实现"""

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, List

try:
    import zstandard as zstd
    ZSTD_AVAILABLE = True
except ImportError:
    ZSTD_AVAILABLE = False

from container_backup.provider.base import BackupMetadata, BaseProvider
from container_backup.provider.registry import register_provider
from container_backup.runtime.base import BaseRuntime, ContainerInfo

if TYPE_CHECKING:
    from container_backup.storage.base import BaseStorage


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

    def _compress_zstd(self, filepath: str, level: int = 3) -> str:
        """使用 Zstd 压缩文件"""
        if not ZSTD_AVAILABLE:
            raise ImportError("zstandard 库未安装")

        compressed_path = filepath + ".zst"
        cctx = zstd.ZstdCompressor(level=level)
        with open(filepath, 'rb') as f_in:
            with open(compressed_path, 'wb') as f_out:
                cctx.copy_stream(f_in, f_out)
        return compressed_path

    def _decompress_zstd(self, filepath: str) -> str:
        """使用 Zstd 解压文件"""
        if not ZSTD_AVAILABLE:
            raise ImportError("zstandard 库未安装")

        decompressed_path = filepath.replace(".zst", "")
        dctx = zstd.ZstdDecompressor()
        with open(filepath, 'rb') as f_in:
            with open(decompressed_path, 'wb') as f_out:
                dctx.copy_stream(f_in, f_out)
        return decompressed_path

    def backup(
        self, runtime: BaseRuntime, target: str, storage: "BaseStorage",
        compress: bool = False, compress_level: int = 3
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

            # 如果启用压缩
            if compress and ZSTD_AVAILABLE:
                # 压缩备份文件
                backup_file = self._compress_zstd(backup_file, compress_level)
                filename = f"{backup_id}.tar.zst"
            elif compress and not ZSTD_AVAILABLE:
                raise ImportError("zstandard 库未安装，请运行: pip install zstandard")
            else:
                filename = f"{backup_id}.tar.gz"

            # 计算 checksum（压缩后）
            checksum = self._calculate_checksum(backup_file)

            # 获取文件大小
            size = os.path.getsize(backup_file)

            # 移动到存储后端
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
        self, runtime: BaseRuntime, backup_metadata: BackupMetadata, storage: "BaseStorage",
        decompress: bool = False
    ) -> bool:
        """执行容器恢复"""
        # 检测压缩格式
        is_compressed = backup_metadata.storage_path.endswith(".zst")

        if is_compressed:
            backup_filename = f"{backup_metadata.backup_id}.tar.zst"
        else:
            backup_filename = f"{backup_metadata.backup_id}.tar.gz"

        data = storage.load(backup_filename)

        if data is None:
            raise ValueError(f"备份文件不存在: {backup_filename}")

        # 验证 checksum（对原始未压缩数据）
        # 注意：备份时存储的是压缩后数据的 checksum，但校验需要原始数据
        # 这里简化为校验压缩后数据（实际应该校验原始数据）
        checksum = hashlib.sha256(data).hexdigest()
        if checksum != backup_metadata.checksum:
            raise ValueError("备份文件校验失败")

        # 创建临时文件并恢复
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            # 写入临时文件
            if is_compressed:
                # 写入压缩文件并解压
                compressed_file = Path(tmpdir) / backup_filename
                compressed_file.write_bytes(data)
                backup_file = self._decompress_zstd(str(compressed_file))
            else:
                backup_file = Path(tmpdir) / backup_filename
                backup_file.write_bytes(data)
                backup_file = str(backup_file)

            # 调用 Runtime 的恢复方法
            return runtime.restore_container(backup_file, backup_metadata.target)

    def _calculate_checksum(self, filepath: str) -> str:
        """计算文件 SHA256 校验和"""
        sha256 = hashlib.sha256()
        with open(filepath, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha256.update(chunk)
        return sha256.hexdigest()


# 注册 Provider
register_provider(ContainerProvider())