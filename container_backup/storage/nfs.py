"""NFS 存储后端实现"""

import os
import subprocess
from pathlib import Path
from typing import List, Optional

from container_backup.storage.base import BaseStorage
from container_backup.storage.registry import register_storage


@register_storage("nfs")
class NFSStorage(BaseStorage):
    """NFS 网络存储后端"""

    def __init__(self, base_path: str):
        """
        初始化 NFS 存储

        base_path 格式: nfs://server:/path/to/share
        或者: /mnt/nfs (已挂载的 NFS 目录)

        环境变量:
        - NFS_MOUNT_OPTIONS: NFS 挂载选项 (可选)
        """
        # 解析 NFS 路径
        if base_path.startswith("nfs://"):
            # 需要自动挂载
            self.nfs_path = base_path[6:]  # 移除 nfs://
            self.auto_mount = True
            self.mount_point = None
            self._mount_nfs()
        else:
            # 使用已挂载的目录
            self.nfs_path = None
            self.auto_mount = False
            super().__init__(base_path)
            self._ensure_directory()

    def _mount_nfs(self):
        """挂载 NFS 共享"""
        import tempfile

        # 创建挂载点
        self.mount_point = Path(tempfile.mkdtemp(prefix="nfs_backup_"))

        # 获取挂载选项
        mount_options = os.environ.get("NFS_MOUNT_OPTIONS", "rw,hard,intr")

        # 挂载 NFS
        try:
            subprocess.run(
                ["mount", "-t", "nfs", "-o", mount_options, self.nfs_path, str(self.mount_point)],
                check=True,
                capture_output=True,
                timeout=30,
            )
            self.base_path = self.mount_point
        except subprocess.CalledProcessError as e:
            # 清理临时目录
            if self.mount_point:
                self.mount_point.rmdir()
            raise RuntimeError(f"挂载 NFS 失败: {e.stderr.decode()}")
        except FileNotFoundError:
            raise RuntimeError("mount 命令不可用")

    def __del__(self):
        """析构函数：卸载 NFS"""
        if self.auto_mount and self.mount_point:
            try:
                subprocess.run(
                    ["umount", str(self.mount_point)],
                    capture_output=True,
                    timeout=10,
                )
                self.mount_point.rmdir()
            except Exception:
                pass  # 忽略清理错误

    @property
    def name(self) -> str:
        return "nfs"

    @property
    def backend_type(self) -> str:
        return "nfs"

    def save(self, data: bytes, filename: str) -> str:
        """保存数据到 NFS"""
        filepath = self.base_path / filename
        filepath.write_bytes(data)
        return str(filepath)

    def load(self, filename: str) -> Optional[bytes]:
        """从 NFS 加载数据"""
        filepath = self.base_path / filename
        if not filepath.exists():
            return None
        return filepath.read_bytes()

    def delete(self, filename: str) -> bool:
        """从 NFS 删除数据"""
        filepath = self.base_path / filename
        if not filepath.exists():
            return False
        filepath.unlink()
        return True

    def list(self) -> List[str]:
        """列出 NFS 中的所有备份文件"""
        if not self.base_path.exists():
            return []
        return [f.name for f in self.base_path.iterdir() if f.is_file()]