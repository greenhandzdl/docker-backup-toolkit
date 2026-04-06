"""Docker Runtime 实现"""

import subprocess
from typing import List, Optional

from container_backup.config import get_config
from container_backup.runtime.base import BaseRuntime, ContainerInfo, ImageInfo, VolumeInfo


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

    def _get_plugin_image(self) -> str:
        """获取插件使用的镜像"""
        config = get_config()
        return config.plugin.image

    def _ensure_image(self) -> bool:
        """确保镜像可用，根据 pull_policy 决定是否拉取"""
        config = get_config()
        image = config.plugin.image
        pull_policy = config.plugin.pull_policy

        # 解析镜像名称（去掉 tag）
        image_name = image.split(":")[0] if ":" in image else image

        # 检查本地是否存在
        local_exists = self._image_exists_locally(image)

        if local_exists:
            # 本地已存在
            if pull_policy == "never":
                return True
            # missing 或 always 都可以使用本地镜像
            return True

        # 本地不存在，根据策略处理
        if pull_policy == "never":
            # 从不拉取，返回失败
            return False

        # 需要拉取镜像
        return self._pull_image(image)

    def _image_exists_locally(self, image: str) -> bool:
        """检查镜像是否存在于本地"""
        try:
            result = subprocess.run(
                ["docker", "image", "inspect", image],
                capture_output=True,
                timeout=30,
            )
            return result.returncode == 0
        except subprocess.SubprocessError:
            return False

    def _pull_image(self, image: str) -> bool:
        """拉取镜像"""
        try:
            config = get_config()

            # 如果配置了 registry，添加 registry 前缀
            full_image = image
            if config.plugin.registry:
                # 解析镜像名称（去掉 registry 如果已有的话）
                if "/" in image and not image.startswith("registry:"):
                    # 不是官方镜像，需要添加 registry
                    full_image = f"{config.plugin.registry}/{image}"

            result = subprocess.run(
                ["docker", "pull", full_image],
                capture_output=True,
                text=True,
                timeout=config.plugin.timeout,
            )
            return result.returncode == 0
        except subprocess.SubprocessError:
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
        # 确保镜像可用
        config = get_config()
        image = self._get_plugin_image()

        if not self._ensure_image():
            raise RuntimeError(
                f"镜像 '{image}' 不可用，请检查配置或手动拉取镜像。"
                f"当前 pull_policy: {config.plugin.pull_policy}"
            )

        # 使用 docker run 创建一个临时容器来备份卷
        cmd = [
            "docker", "run", "--rm",
            "-v", f"{volume_name}:/volume",
            "-v", f"{output_path}:/backup",
            image,
            "tar", "czf", f"/backup/{volume_name}.tar.gz", "-C", "/volume", "."
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=config.plugin.timeout)
        if result.returncode != 0:
            raise RuntimeError(f"备份失败: {result.stderr}")
        return f"{output_path}/{volume_name}.tar.gz"

    def restore_volume(self, backup_path: str, volume_name: str) -> bool:
        """从备份恢复卷"""
        # 确保镜像可用
        config = get_config()
        image = self._get_plugin_image()

        if not self._ensure_image():
            raise RuntimeError(
                f"镜像 '{image}' 不可用，请检查配置或手动拉取镜像。"
                f"当前 pull_policy: {config.plugin.pull_policy}"
            )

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
            image,
            "tar", "xzf", "/backup", "-C", "/volume"
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=config.plugin.timeout)
        return result.returncode == 0

    def list_images(self) -> List[ImageInfo]:
        """列出所有镜像"""
        try:
            result = subprocess.run(
                ["docker", "images", "--format", "{{.ID}}|{{.Repository}}|{{.Tag}}|{{.Size}}|{{.CreatedAt}}"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.returncode != 0:
                return []

            images = []
            for line in result.stdout.strip().split("\n"):
                if not line:
                    continue
                parts = line.split("|")
                if len(parts) >= 3:
                    images.append(ImageInfo(
                        id=parts[0],
                        repository=parts[1],
                        tag=parts[2],
                        size=parts[3] if len(parts) > 3 else "",
                        created=parts[4] if len(parts) > 4 else "",
                    ))
            return images
        except (subprocess.SubprocessError, FileNotFoundError):
            return []

    def get_image(self, image_name: str) -> Optional[ImageInfo]:
        """获取指定镜像信息"""
        try:
            result = subprocess.run(
                ["docker", "image", "inspect", image_name],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.returncode != 0:
                return None

            import json
            data = json.loads(result.stdout)
            if not data:
                return None

            img = data[0]
            # 解析 Repository 和 Tag
            repo_tags = img.get("RepoTags", [])
            if repo_tags:
                repo, tag = repo_tags[0].split(":", 1) if ":" in repo_tags[0] else (repo_tags[0], "latest")
            else:
                repo, tag = "<none>", "<none>"

            return ImageInfo(
                id=img.get("Id", "").replace("sha256:", "")[:12],
                repository=repo,
                tag=tag,
                size=str(img.get("Size", 0)),
                created=img.get("Created", ""),
            )
        except (subprocess.SubprocessError, FileNotFoundError, json.JSONDecodeError):
            return None

    def backup_container(self, container_name: str, output_path: str) -> str:
        """备份容器到指定路径"""
        import os
        config = get_config()

        # 检查容器是否存在
        result = subprocess.run(
            ["docker", "inspect", container_name],
            capture_output=True,
            timeout=30,
        )
        if result.returncode != 0:
            raise ValueError(f"容器不存在: {container_name}")

        # 使用 docker commit 将容器保存为镜像，然后 docker save 导出
        image_name = f"backup-{container_name}:{os.urandom(4).hex()}"

        # 1. 提交容器为镜像
        commit_cmd = ["docker", "commit", container_name, image_name]
        commit_result = subprocess.run(commit_cmd, capture_output=True, text=True, timeout=config.plugin.timeout)
        if commit_result.returncode != 0:
            raise RuntimeError(f"提交容器失败: {commit_result.stderr}")

        try:
            # 2. 导出镜像为 tar
            output_file = f"{output_path}/{container_name}.tar"
            save_cmd = ["docker", "save", "-o", output_file, image_name]
            save_result = subprocess.run(save_cmd, capture_output=True, text=True, timeout=config.plugin.timeout)
            if save_result.returncode != 0:
                raise RuntimeError(f"导出镜像失败: {save_result.stderr}")

            # 3. 压缩为 tar.gz
            import gzip
            gz_file = f"{output_path}/{container_name}.tar.gz"
            with open(output_file, 'rb') as f_in:
                with gzip.open(gz_file, 'wb') as f_out:
                    f_out.writelines(f_in)
            os.remove(output_file)

            # 4. 删除临时镜像
            subprocess.run(["docker", "rmi", image_name], capture_output=True, timeout=30)

            return gz_file
        except Exception as e:
            # 清理临时镜像
            subprocess.run(["docker", "rmi", image_name], capture_output=True, timeout=30)
            raise

    def restore_container(self, backup_path: str, container_name: str) -> bool:
        """从备份恢复容器"""
        import os
        import gzip
        import tempfile
        config = get_config()

        # 解压 tar.gz 到临时文件
        with tempfile.TemporaryDirectory() as tmpdir:
            tar_file = os.path.join(tmpdir, "restore.tar")

            # 解压
            try:
                with gzip.open(backup_path, 'rb') as f_in:
                    with open(tar_file, 'wb') as f_out:
                        f_out.writelines(f_in)
            except Exception:
                # 如果不是 gz 文件，直接复制
                import shutil
                shutil.copy(backup_path, tar_file)

            # 临时镜像名
            temp_image = f"restore-{os.urandom(4).hex()}:latest"

            # 1. 加载镜像
            load_cmd = ["docker", "load", "-i", tar_file]
            load_result = subprocess.run(load_cmd, capture_output=True, text=True, timeout=config.plugin.timeout)
            if load_result.returncode != 0:
                raise RuntimeError(f"加载镜像失败: {load_result.stderr}")

            # 2. 找到加载的镜像标签
            # docker load 输出格式: "Loaded image: repository:tag"
            loaded_image = None
            for line in load_result.stdout.split("\n"):
                if "Loaded image:" in line:
                    loaded_image = line.split("Loaded image:")[1].strip()
                    break

            if not loaded_image:
                raise RuntimeError("无法获取加载的镜像")

            # 3. 重命名为目标镜像名
            target_image = f"restored-{container_name}:latest"
            tag_cmd = ["docker", "tag", loaded_image, target_image]
            subprocess.run(tag_cmd, capture_output=True, timeout=30)

            # 4. 删除原始加载的镜像
            subprocess.run(["docker", "rmi", loaded_image], capture_output=True, timeout=30)

            # 5. 创建并启动容器 (使用默认配置)
            run_cmd = ["docker", "create", "--name", container_name, target_image]
            run_result = subprocess.run(run_cmd, capture_output=True, text=True, timeout=30)

            return run_result.returncode == 0

    def backup_image(self, image_name: str, output_path: str) -> str:
        """备份镜像到指定路径"""
        import os
        config = get_config()

        # 检查镜像是否存在
        result = subprocess.run(
            ["docker", "image", "inspect", image_name],
            capture_output=True,
            timeout=30,
        )
        if result.returncode != 0:
            raise ValueError(f"镜像不存在: {image_name}")

        # 使用 docker save 导出镜像
        safe_name = image_name.replace('/', '_').replace(':', '_')
        output_file = f"{output_path}/{safe_name}.tar"
        save_cmd = ["docker", "save", "-o", output_file, image_name]
        save_result = subprocess.run(save_cmd, capture_output=True, text=True, timeout=config.plugin.timeout)
        if save_result.returncode != 0:
            raise RuntimeError(f"导出镜像失败: {save_result.stderr}")

        # 压缩为 tar.gz
        import gzip
        gz_file = f"{output_path}/{safe_name}.tar.gz"
        with open(output_file, 'rb') as f_in:
            with gzip.open(gz_file, 'wb') as f_out:
                f_out.writelines(f_in)
        os.remove(output_file)

        return gz_file

    def restore_image(self, backup_path: str) -> bool:
        """从备份恢复镜像"""
        import os
        import gzip
        import tempfile
        config = get_config()

        # 解压或直接加载
        with tempfile.TemporaryDirectory() as tmpdir:
            tar_file = os.path.join(tmpdir, "restore.tar")

            # 检查是否是 gz 文件
            if backup_path.endswith('.gz'):
                with gzip.open(backup_path, 'rb') as f_in:
                    with open(tar_file, 'wb') as f_out:
                        f_out.writelines(f_in)
            else:
                import shutil
                shutil.copy(backup_path, tar_file)

            # 加载镜像
            load_cmd = ["docker", "load", "-i", tar_file]
            load_result = subprocess.run(load_cmd, capture_output=True, text=True, timeout=config.plugin.timeout)
            return load_result.returncode == 0