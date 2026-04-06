"""配置管理模块"""

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional, Dict, Any, List

DEFAULT_CONFIG_DIR = "~/.config/container-backup-toolkit"
DEFAULT_CONFIG_FILE = "config.json"


@dataclass
class StorageChannel:
    """存储渠道配置"""

    # 渠道名称（用于标识）
    name: str = ""

    # 存储类型: "local", "s3", "nfs", "webdav"
    type: str = "local"

    # 存储路径
    path: str = "~/.backup/container-backup-toolkit"

    # 是否启用
    enabled: bool = True

    # 认证类型: "none", "basic" (用户名密码), "access_key" (AWS 风格)
    auth_type: str = "none"

    # 用户名 (用于 basic auth 或 access key ID)
    username: str = ""

    # 密码 (用于 basic auth 或 secret key)
    password: str = ""


@dataclass
class PluginConfig:
    """插件镜像配置"""

    # 备份/恢复操作使用的镜像
    image: str = "alpine:3.19"

    # 镜像仓库地址（用于加速拉取，可选）
    # 例如: "byheiydybuzv.ap-northeast-1.clawcloudrun.com"
    registry: str = ""

    # 镜像拉取策略: "always"(总是拉取), "missing"(本地缺失时拉取), "never"(从不拉取)
    pull_policy: str = "missing"

    # 超时时间（秒）
    timeout: int = 300

    # 存储渠道列表
    channels: List[StorageChannel] = field(default_factory=lambda: [StorageChannel(
        name="local",
        type="local",
        path="~/.backup/container-backup-toolkit",
        enabled=True,
    )])


@dataclass
class RuntimeConfig:
    """运行时配置"""

    # 默认运行时
    default_runtime: str = "docker"

    # 配置文件编辑器（可选，优先于外部 EDITOR 环境变量）
    editor: str = ""


@dataclass
class Config:
    """主配置类"""

    plugin: PluginConfig = field(default_factory=PluginConfig)
    runtime: RuntimeConfig = field(default_factory=RuntimeConfig)

    @classmethod
    def load(cls, config_dir: str = DEFAULT_CONFIG_DIR) -> "Config":
        """从文件加载配置"""
        config_path = Path(config_dir).expanduser() / DEFAULT_CONFIG_FILE

        if not config_path.exists():
            # 返回默认配置
            return cls()

        try:
            with open(config_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            plugin_data = data.get("plugin", {})
            channels_data = plugin_data.get("channels", [])

            # 如果没有 channels，创建默认的本地渠道
            if channels_data:
                channels = [
                    StorageChannel(
                        name=c.get("name", ""),
                        type=c.get("type", "local"),
                        path=c.get("path", "~/.backup/container-backup-toolkit"),
                    auth_type=c.get("auth_type", "none"),
                    username=c.get("username", ""),
                    password=c.get("password", ""),
                        enabled=c.get("enabled", True),
                    )
                    for c in channels_data
                ]
            else:
                # 兼容旧配置：检查是否有 default_storage
                default_storage = plugin_data.get("default_storage", "local")
                default_storage_path = plugin_data.get("default_storage_path", "~/.backup/container-backup-toolkit")
                channels = [StorageChannel(
                    name="local",
                    type=default_storage,
                    path=default_storage_path,
                    enabled=True,
                )]

            plugin = PluginConfig(
                image=plugin_data.get("image", "alpine:3.19"),
                registry=plugin_data.get("registry", ""),
                pull_policy=plugin_data.get("pull_policy", "missing"),
                timeout=plugin_data.get("timeout", 300),
                channels=channels,
            )

            runtime_data = data.get("runtime", {})
            runtime = RuntimeConfig(
                default_runtime=runtime_data.get("default_runtime", "docker"),
                editor=runtime_data.get("editor", ""),
            )

            return cls(plugin=plugin, runtime=runtime)
        except (json.JSONDecodeError, KeyError) as e:
            # 配置解析失败，返回默认配置
            return cls()

    def save(self, config_dir: str = DEFAULT_CONFIG_DIR) -> str:
        """保存配置到文件"""
        config_path = Path(config_dir).expanduser()
        config_path.mkdir(parents=True, exist_ok=True)

        config_file = config_path / DEFAULT_CONFIG_FILE

        data = {
            "plugin": {
                "image": self.plugin.image,
                "registry": self.plugin.registry,
                "pull_policy": self.plugin.pull_policy,
                "timeout": self.plugin.timeout,
                "channels": [
                    {
                        "name": c.name,
                        "type": c.type,
                        "path": c.path,
                        "enabled": c.enabled,
                    "auth_type": c.auth_type,
                    "username": c.username,
                    "password": c.password,
                    }
                    for c in self.plugin.channels
                ],
            },
            "runtime": {
                "default_runtime": self.runtime.default_runtime,
                "editor": self.runtime.editor,
            },
        }

        with open(config_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        return str(config_file)

    def get_enabled_channels(self) -> List[StorageChannel]:
        """获取所有启用的存储渠道"""
        return [c for c in self.plugin.channels if c.enabled]

    def get_channel(self, name: str) -> Optional[StorageChannel]:
        """根据名称获取渠道"""
        for c in self.plugin.channels:
            if c.name == name:
                return c
        return None

    def add_channel(self, channel: StorageChannel) -> None:
        """添加存储渠道"""
        # 检查是否已存在
        existing = self.get_channel(channel.name)
        if existing:
            # 更新现有渠道
            existing.type = channel.type
            existing.path = channel.path
            existing.enabled = channel.enabled
        else:
            self.plugin.channels.append(channel)

    def remove_channel(self, name: str) -> bool:
        """删除存储渠道"""
        for i, c in enumerate(self.plugin.channels):
            if c.name == name:
                self.plugin.channels.pop(i)
                return True
        return False

    def enable_channel(self, name: str) -> bool:
        """启用存储渠道"""
        channel = self.get_channel(name)
        if channel:
            channel.enabled = True
            return True
        return False

    def disable_channel(self, name: str) -> bool:
        """禁用存储渠道"""
        channel = self.get_channel(name)
        if channel:
            channel.enabled = False
            return True
        return False


# 全局配置实例
_config: Optional[Config] = None


def get_config() -> Config:
    """获取全局配置实例"""
    global _config
    if _config is None:
        _config = Config.load()
    return _config


def get_config_path() -> str:
    """获取配置文件路径"""
    config_path = Path(DEFAULT_CONFIG_DIR).expanduser() / DEFAULT_CONFIG_FILE
    return str(config_path)


def reload_config() -> Config:
    """重新加载配置"""
    global _config
    _config = Config.load()
    return _config


def set_config(config: Config) -> None:
    """设置全局配置实例"""
    global _config
    _config = config