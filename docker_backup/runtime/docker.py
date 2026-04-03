"""Docker Runtime 实现"""

import subprocess
from typing import List, Optional

from docker_backup.runtime.base import BaseRuntime, ContainerInfo, VolumeInfo


class DockerRuntime(BaseRuntime):
    """Docker 容器运行时"""

    @property
    def name(self) -> str:
        return "docker"

    def is_available(self) -> bool:
        """检查 Docker 是否可用"""
        try:
            result = subprocess.run(
                ["docker", "version", "--format", "{{.Server.Version}}"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            return result.returncode == 0
        except (subprocess.SubprocessError, FileNotFoundError):
            return False

    def list_volumes(self) -> List[VolumeInfo]:
        """列出所有 Docker 卷"""
        try:
            result = subprocess.run(
                ["docker", "volume", "ls", "--format", "{{.Name}}|{{.Driver}}|{{.Scope}}"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.returncode != 0:
                return []

            volumes = []
            for line in result.stdout.strip().split("\n"):
                if not line:
                    continue
                parts = line.split("|")
                if len(parts) >= 3:
                    volumes.append(VolumeInfo(
                        name=parts[0],
                        driver=parts[1],
                        mountpoint="",  # 需要单独查询
                        scope=parts[2],
                    ))
            return volumes
        except (subprocess.SubprocessError, FileNotFoundError):
            return []

    def list_containers(self) -> List[ContainerInfo]:
        """列出所有容器"""
        try:
            result = subprocess.run(
                ["docker", "ps", "-a", "--format", "{{.ID}}|{{.Names}}|{{.Image}}|{{.Status}}"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.returncode != 0:
                return []

            containers = []
            for line in result.stdout.strip().split("\n"):
                if not line:
                    continue
                parts = line.split("|")
                if len(parts) >= 4:
                    containers.append(ContainerInfo(
                        id=parts[0],
                        name=parts[1],
                        image=parts[2],
                        status=parts[3],
                    ))
            return containers
        except (subprocess.SubprocessError, FileNotFoundError):
            return []

    def get_volume(self, name: str) -> Optional[VolumeInfo]:
        """获取指定卷信息"""
        try:
            result = subprocess.run(
                ["docker", "volume", "inspect", name],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.returncode != 0:
                return None

            # 简单解析 JSON 输出
            import json
            data = json.loads(result.stdout)
            if not data:
                return None

            vol = data[0]
            return VolumeInfo(
                name=vol.get("Name", ""),
                driver=vol.get("Driver", "local"),
                mountpoint=vol.get("Mountpoint", ""),
                scope=vol.get("Scope", "local"),
            )
        except (subprocess.SubprocessError, FileNotFoundError, json.JSONDecodeError):
            return None

    def backup_volume(self, volume_name: str, output_path: str) -> str:
        """备份卷到指定路径"""
        # 使用 docker run 创建一个临时容器来备份卷
        cmd = [
            "docker", "run", "--rm",
            "-v", f"{volume_name}:/volume",
            "-v", f"{output_path}:/backup",
            "alpine",
            "tar", "czf", f"/backup/{volume_name}.tar.gz", "-C", "/volume", "."
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if result.returncode != 0:
            raise RuntimeError(f"备份失败: {result.stderr}")
        return f"{output_path}/{volume_name}.tar.gz"

    def restore_volume(self, backup_path: str, volume_name: str) -> bool:
        """从备份恢复卷"""
        # 先创建卷（如果不存在）
        subprocess.run(
            ["docker", "volume", "create", volume_name],
            capture_output=True,
            timeout=30,
        )

        # 使用临时容器恢复
        cmd = [
            "docker", "run", "--rm",
            "-v", f"{volume_name}:/volume",
            "-v", f"{backup_path}:/backup",
            "alpine",
            "tar", "xzf", "/backup", "-C", "/volume"
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        return result.returncode == 0