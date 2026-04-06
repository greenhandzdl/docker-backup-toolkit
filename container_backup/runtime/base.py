"""Runtime 基类定义"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class VolumeInfo:
    """卷信息"""
    name: str
    driver: str
    mountpoint: str
    scope: str = "local"


@dataclass
class ContainerInfo:
    """容器信息"""
    id: str
    name: str
    image: str
    status: str


@dataclass
class ImageInfo:
    """镜像信息"""
    id: str
    repository: str
    tag: str
    size: str = ""
    created: str = ""


class BaseRuntime(ABC):
    """容器运行时抽象基类"""

    @property
    @abstractmethod
    def name(self) -> str:
        """运行时名称"""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """检查运行时是否可用"""
        pass

    @abstractmethod
    def list_volumes(self) -> List[VolumeInfo]:
        """列出所有卷"""
        pass

    @abstractmethod
    def list_containers(self) -> List[ContainerInfo]:
        """列出所有容器"""
        pass

    @abstractmethod
    def get_volume(self, name: str) -> Optional[VolumeInfo]:
        """获取指定卷信息"""
        pass

    @abstractmethod
    def backup_volume(self, volume_name: str, output_path: str) -> str:
        """备份卷到指定路径"""
        pass

    @abstractmethod
    def restore_volume(self, backup_path: str, volume_name: str) -> bool:
        """从备份恢复卷"""
        pass

    @abstractmethod
    def list_images(self) -> List[ImageInfo]:
        """列出所有镜像"""
        pass

    @abstractmethod
    def get_image(self, image_name: str) -> Optional[ImageInfo]:
        """获取指定镜像信息"""
        pass

    @abstractmethod
    def backup_container(self, container_name: str, output_path: str) -> str:
        """备份容器到指定路径"""
        pass

    @abstractmethod
    def restore_container(self, backup_path: str, container_name: str) -> bool:
        """从备份恢复容器"""
        pass

    @abstractmethod
    def backup_image(self, image_name: str, output_path: str) -> str:
        """备份镜像到指定路径"""
        pass

    @abstractmethod
    def restore_image(self, backup_path: str) -> bool:
        """从备份恢复镜像"""
        pass