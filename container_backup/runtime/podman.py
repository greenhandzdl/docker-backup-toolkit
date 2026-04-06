"""Podman Runtime 实现 (预留)"""

from typing import List, Optional

from container_backup.runtime.base import BaseRuntime, ContainerInfo, VolumeInfo


class PodmanRuntime(BaseRuntime):
    """Podman 容器运行时 (预留实现)"""

    @property
    def name(self) -> str:
        return "podman"

    def is_available(self) -> bool:
        """检查 Podman 是否可用"""
        # TODO: 实现 Podman 可用性检查
        return False

    def list_volumes(self) -> List[VolumeInfo]:
        """列出所有 Podman 卷"""
        # TODO: 实现 Podman 卷列表
        return []

    def list_containers(self) -> List[ContainerInfo]:
        """列出所有 Podman 容器"""
        # TODO: 实现 Podman 容器列表
        return []

    def get_volume(self, name: str) -> Optional[VolumeInfo]:
        """获取指定卷信息"""
        # TODO: 实现 Podman 卷信息获取
        return None

    def backup_volume(self, volume_name: str, output_path: str) -> str:
        """备份卷到指定路径"""
        # TODO: 实现 Podman 卷备份
        raise NotImplementedError("Podman 备份功能尚未实现")

    def restore_volume(self, backup_path: str, volume_name: str) -> bool:
        """从备份恢复卷"""
        # TODO: 实现 Podman 卷恢复
        raise NotImplementedError("Podman 恢复功能尚未实现")