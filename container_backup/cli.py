"""CLI 入口模块"""

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING

import click

from container_backup.provider.base import BackupMetadata
from container_backup.provider.registry import get_provider, list_providers
from container_backup.runtime import get_runtime
from container_backup.storage.registry import get_storage_class

if TYPE_CHECKING:
    from container_backup.storage.base import BaseStorage


def get_default_backup_path() -> str:
    """获取默认备份目录"""
    default_path = os.path.expanduser("~/.container-backup-toolkit")
    Path(default_path).mkdir(parents=True, exist_ok=True)
    return default_path


@click.group()
@click.version_option(version="0.1.0")
def cli():
    """Container Backup Toolkit - 可扩展的容器数据备份工具"""
    pass


def _get_storage_for_channel(channel) -> "BaseStorage":
    """根据渠道获取存储实例"""
    from container_backup.storage.base import BaseStorage

    storage_class = get_storage_class(channel.type)
    if storage_class is None:
        raise ValueError(f"不支持的存储后端: {channel.type}")

    # 准备认证信息
    auth = None
    if channel.auth_type != "none" and channel.username:
        auth = {
            "type": channel.auth_type,
            "username": channel.username,
            "password": channel.password,
        }

    return storage_class(channel.path, auth=auth)


def _backup_to_channel(
    provider, runtime_instance, target, storage_instance, channel_name,
    compress=False, compress_level=3
) -> BackupMetadata:
    """执行备份到单个渠道"""
    return provider.backup(
        runtime_instance, target, storage_instance,
        compress=compress, compress_level=compress_level
    )


def _copy_backup_to_channel(
    metadata: "BackupMetadata", source_storage, target_storage
):
    """复制备份文件到另一个渠道"""
    import shutil

    # 备份文件
    backup_filename = f"{metadata.backup_id}.tar.gz"
    data = source_storage.load(backup_filename)
    if data:
        target_storage.save(data, backup_filename)

    # 元数据文件
    meta_filename = f"{metadata.backup_id}.meta.json"
    meta_data = source_storage.load(meta_filename)
    if meta_data:
        target_storage.save(meta_data, meta_filename)


@cli.command()
@click.argument("target", required=False)
@click.option("--type", "-t", "backup_type", default="volume", help="备份类型 (volume/container/image)")
@click.option("--runtime", "-r", default="docker", help="容器运行时 (docker/podman)")
@click.option("--storage", "-s", default="local", help="存储后端 (local)")
@click.option("--path", "-p", default=None, help="备份存储路径 (默认: ~/.container-backup-toolkit)")
@click.option(
    "--all-channels",
    is_flag=True,
    default=False,
    help="备份到所有已启用的存储渠道",
)
@click.option(
    "--channels",
    "-c",
    default=None,
    help="备份到指定渠道 (逗号分隔, 如: local,s3)",
)
@click.option(
    "--compress",
    is_flag=True,
    default=False,
    help="使用 Zstd 压缩 (生成 .tar.zst 文件)",
)
@click.option(
    "--compress-level",
    type=int,
    default=3,
    help="压缩级别 (1-19, 默认: 3)",
)
def backup(target, backup_type, runtime, storage, path, all_channels, channels, compress, compress_level):
    """备份指定目标"""
    # 验证备份类型
    provider = get_provider(backup_type)
    if provider is None:
        available = ", ".join(list_providers().keys())
        click.echo(f"错误: 不支持的备份类型 '{backup_type}'", err=True)
        click.echo(f"可用类型: {available}", err=True)
        raise click.Abort()

    # 初始化运行时
    try:
        runtime_instance = get_runtime(runtime)
    except ValueError as e:
        click.echo(f"错误: {e}", err=True)
        raise click.Abort()

    if not runtime_instance.is_available():
        click.echo(f"错误: 运行时 '{runtime}' 不可用", err=True)
        raise click.Abort()

    # 初始化存储后端
    # 如果指定了 --all-channels 或 --channels，从配置中获取第一个启用的渠道作为主存储
    storage_auth = None
    if all_channels or channels:
        from container_backup.config import get_config

        cfg = get_config()
        if all_channels:
            target_channels = [ch for ch in cfg.plugin.channels if ch.enabled]
        else:
            channel_names = [c.strip() for c in channels.split(",")]
            target_channels = [ch for ch in cfg.plugin.channels if ch.name in channel_names]

        # 使用第一个渠道的配置作为主存储
        if target_channels:
            primary_channel = target_channels[0]
            storage = primary_channel.type
            storage_path = path or primary_channel.path

            # 准备认证信息
            if primary_channel.auth_type != "none" and primary_channel.username:
             storage_auth = {
                 "type": primary_channel.auth_type,
                 "username": primary_channel.username,
                 "password": primary_channel.password,
             }
    else:
        storage_path = path or get_default_backup_path()

    storage_class = get_storage_class(storage)
    if storage_class is None:
        click.echo(f"错误: 不支持的存储后端 '{storage}'", err=True)
        raise click.Abort()

    storage_instance = storage_class(storage_path, auth=storage_auth)

    if target is None:
        click.echo(f"可用目标 ({backup_type}):")
        targets = provider.list(runtime_instance)
        for t in targets:
            if hasattr(t, "name"):
                click.echo(f" - {t.name}")
            else:
                click.echo(f" - {t}")
        return

    # 获取需要备份的渠道列表
    target_channels = []
    if all_channels or channels:
        from container_backup.config import get_config

        cfg = get_config()
        if all_channels:
            target_channels = [ch for ch in cfg.plugin.channels if ch.enabled]
        elif channels:
            channel_names = [c.strip() for c in channels.split(",")]
            for ch in cfg.plugin.channels:
                if ch.name in channel_names:
                    target_channels.append(ch)

        # 打印渠道信息
        if target_channels:
            channel_names_str = ", ".join([ch.name for ch in target_channels])
            click.echo(f" 渠道: {channel_names_str}")

    # 执行备份
    click.echo(f"开始备份: {target}")
    click.echo(f" 类型: {backup_type}")
    click.echo(f" 运行时: {runtime}")
    click.echo(f" 存储: {storage} ({storage_path})")

    try:
        metadata = provider.backup(
            runtime_instance, target, storage_instance,
            compress=compress, compress_level=compress_level
        )
        click.echo(f"备份成功!")
        click.echo(f" 备份ID: {metadata.backup_id}")
        click.echo(f" 大小: {metadata.size} bytes")
        click.echo(f" 校验和: {metadata.checksum[:16]}...")
        click.echo(f" 路径: {metadata.storage_path}")

        # 同步到其他渠道
        if target_channels:
            click.echo(f"\n同步到其他渠道...")
            for ch in target_channels:
                # 跳过主存储（已在上一步完成）
                if ch.type == storage and ch.path == storage_path:
                    continue
                try:
                    target_storage = _get_storage_for_channel(ch)
                    _copy_backup_to_channel(metadata, storage_instance, target_storage)
                    click.echo(f"  -> {ch.name}: 同步成功")
                except Exception as sync_err:
                    click.echo(f"  -> {ch.name}: 同步失败 - {sync_err}", err=True)
            click.echo("同步完成")

    except Exception as e:
        click.echo(f"备份失败: {e}", err=True)
        raise click.Abort()


@cli.command()
@click.argument("backup-id")
@click.option("--type", "-t", "backup_type", default="volume", help="备份类型")
@click.option("--runtime", "-r", default="docker", help="容器运行时")
@click.option("--storage", "-s", default="local", help="存储后端")
@click.option("--path", "-p", default=None, help="备份存储路径")
@click.option("--channel", "-c", default=None, help="存储渠道 (从配置中读取)")
def restore(backup_id, backup_type, runtime, storage, path, channel):
    """恢复备份"""
    # 验证备份类型
    provider = get_provider(backup_type)
    if provider is None:
        available = ", ".join(list_providers().keys())
        click.echo(f"错误: 不支持的备份类型 '{backup_type}'", err=True)
        click.echo(f"可用类型: {available}", err=True)
        raise click.Abort()

    # 初始化运行时
    try:
        runtime_instance = get_runtime(runtime)
    except ValueError as e:
        click.echo(f"错误: {e}", err=True)
        raise click.Abort()

    if not runtime_instance.is_available():
        click.echo(f"错误: 运行时 '{runtime}' 不可用", err=True)
        raise click.Abort()

    # 初始化存储后端
    # 如果指定了 --channel，从配置中获取渠道信息
    if channel:
        from container_backup.config import get_config

        cfg = get_config()
        target_channel = cfg.get_channel(channel)
        if target_channel is None:
            click.echo(f"错误: 未找到渠道 '{channel}'", err=True)
            raise click.Abort()
        if not target_channel.enabled:
            click.echo(f"错误: 渠道 '{channel}' 已禁用", err=True)
            raise click.Abort()
        storage = target_channel.type
        storage_path = path or target_channel.path

        # 准备认证信息
        storage_auth = None
        if target_channel.auth_type != "none" and target_channel.username:
            storage_auth = {
                "type": target_channel.auth_type,
                "username": target_channel.username,
                "password": target_channel.password,
            }
    else:
        storage_path = path or get_default_backup_path()
        storage_auth = None

    storage_class = get_storage_class(storage)
    if storage_class is None:
        click.echo(f"错误: 不支持的存储后端 '{storage}'", err=True)
        raise click.Abort()

    storage_instance = storage_class(storage_path, auth=storage_auth)

    # 加载元数据
    metadata_filename = f"{backup_id}.meta.json"
    metadata_data = storage_instance.load(metadata_filename)

    if metadata_data is None:
        click.echo(f"错误: 备份元数据不存在: {metadata_filename}", err=True)
        raise click.Abort()

    from container_backup.provider.base import BackupMetadata

    try:
        metadata = BackupMetadata.from_dict(json.loads(metadata_data.decode()))
    except Exception as e:
        click.echo(f"错误: 无法解析元数据: {e}", err=True)
        raise click.Abort()

    # 执行恢复
    click.echo(f"开始恢复: {backup_id}")
    click.echo(f" 目标: {metadata.target}")
    click.echo(f" 类型: {backup_type}")
    click.echo(f" 运行时: {runtime}")

    try:
        success = provider.restore(runtime_instance, metadata, storage_instance)
        if success:
            click.echo("恢复成功!")
        else:
            click.echo("恢复失败!", err=True)
            raise click.Abort()
    except Exception as e:
        click.echo(f"恢复失败: {e}", err=True)
        raise click.Abort()


@cli.command("list")
@click.option("--type", "-t", "backup_type", default="volume", help="备份类型")
@click.option("--runtime", "-r", default="docker", help="容器运行时")
def list_cmd(backup_type, runtime):
    """列出可备份的目标"""
    # 验证备份类型
    provider = get_provider(backup_type)
    if provider is None:
        available = ", ".join(list_providers().keys())
        click.echo(f"错误: 不支持的备份类型 '{backup_type}'", err=True)
        click.echo(f"可用类型: {available}", err=True)
        raise click.Abort()

    # 初始化运行时
    try:
        runtime_instance = get_runtime(runtime)
    except ValueError as e:
        click.echo(f"错误: {e}", err=True)
        raise click.Abort()

    if not runtime_instance.is_available():
        click.echo(f"错误: 运行时 '{runtime}' 不可用", err=True)
        raise click.Abort()

    # 列出目标
    click.echo(f"运行时: {runtime}")
    click.echo(f"备份类型: {backup_type}")
    click.echo(f"可用目标:")

    targets = provider.list(runtime_instance)
    if not targets:
        click.echo(" (无)")
        return

    for t in targets:
        if hasattr(t, "name"):
            # VolumeInfo 或 ContainerInfo
            click.echo(f" - {t.name}")
            if hasattr(t, "driver") and t.driver:
                click.echo(f" Driver: {t.driver}")
        else:
            click.echo(f" - {t}")


@cli.command()
def info():
    """显示系统信息"""
    # 显示 Provider 信息
    providers = list_providers()
    click.echo("可用备份类型:")
    if providers:
        for bt, p in providers.items():
            click.echo(f" - {bt}: {p.name}")
    else:
        click.echo(" (无)")

    # 显示存储后端信息
    from container_backup.storage.registry import list_storages

    storages = list_storages()
    click.echo("可用存储后端:")
    if storages:
        for st, sc in storages.items():
            click.echo(f" - {st}: {sc.__name__}")
    else:
        click.echo(" (无)")

    # 显示默认备份路径
    click.echo(f"默认备份路径: {get_default_backup_path()}")

    # 显示当前插件配置
    from container_backup.config import get_config

    config = get_config()
    click.echo("插件配置:")
    click.echo(f" 镜像: {config.plugin.image}")
    reg = config.plugin.registry or "(默认)"
    click.echo(f" 仓库: {reg}")
    click.echo(f" 拉取策略: {config.plugin.pull_policy}")
    click.echo(f" 超时: {config.plugin.timeout}s")


@cli.group()
def config():
    """配置管理命令"""
    pass


@config.command("show")
def config_show():
    """显示当前配置"""
    from container_backup.config import get_config, DEFAULT_CONFIG_DIR

    cfg = get_config()
    click.echo(f"配置文件目录: {DEFAULT_CONFIG_DIR}")
    click.echo("")
    click.echo("插件配置:")
    click.echo(f" 镜像 (image): {cfg.plugin.image}")
    click.echo(f" 仓库 (registry): {cfg.plugin.registry or '(默认)'}")
    click.echo(f" 拉取策略 (pull_policy): {cfg.plugin.pull_policy}")
    click.echo(f" - always: 总是拉取镜像")
    click.echo(f" - missing: 本地缺失时拉取 (默认)")
    click.echo(f" - never: 从不拉取")
    click.echo(f" 超时 (timeout): {cfg.plugin.timeout}s")
    click.echo("")
    click.echo("存储渠道:")
    for ch in cfg.plugin.channels:
        status = "启用" if ch.enabled else "禁用"
        click.echo(f" [{status}] {ch.name}: {ch.type} -> {ch.path}")
    click.echo("")
    click.echo("运行时配置:")
    click.echo(f" 默认运行时: {cfg.runtime.default_runtime}")
    if cfg.runtime.editor:
        click.echo(f" 配置文件编辑器 (editor): {cfg.runtime.editor}")


@config.command("set-image")
@click.argument("image")
def config_set_image(image):
    """设置插件镜像"""
    from container_backup.config import get_config

    cfg = get_config()
    cfg.plugin.image = image
    config_file = cfg.save()
    click.echo(f"已设置插件镜像: {image}")
    click.echo(f"配置已保存到: {config_file}")


@config.command("set-pull-policy")
@click.argument("policy")
def config_set_pull_policy(policy):
    """设置镜像拉取策略 (always/missing/never)"""
    valid_policies = ["always", "missing", "never"]
    if policy not in valid_policies:
        click.echo(f"错误: 无效的策略 '{policy}'", err=True)
        click.echo(f"可用策略: {', '.join(valid_policies)}", err=True)
        raise click.Abort()

    from container_backup.config import get_config

    cfg = get_config()
    cfg.plugin.pull_policy = policy
    config_file = cfg.save()
    click.echo(f"已设置拉取策略: {policy}")
    click.echo(f"配置已保存到: {config_file}")


@config.command("set-registry")
@click.argument("registry")
def config_set_registry(registry):
    """设置镜像仓库地址（用于加速拉取）"""
    from container_backup.config import get_config

    cfg = get_config()
    cfg.plugin.registry = registry
    config_file = cfg.save()
    if registry:
        click.echo(f"已设置镜像仓库: {registry}")
    else:
        click.echo("已清除镜像仓库设置")
    click.echo(f"配置已保存到: {config_file}")


@config.command("set-timeout")
@click.argument("seconds", type=int)
def config_set_timeout(seconds):
    """设置操作超时时间（秒）"""
    if seconds <= 0:
        click.echo("错误: 超时时间必须大于 0", err=True)
        raise click.Abort()

    from container_backup.config import get_config

    cfg = get_config()
    cfg.plugin.timeout = seconds
    config_file = cfg.save()
    click.echo(f"已设置超时时间: {seconds}s")
    click.echo(f"配置已保存到: {config_file}")


@config.command("set-editor")
@click.argument("editor")
def config_set_editor(editor):
    """设置配置文件编辑器（优先于环境变量 EDITOR）"""
    from container_backup.config import get_config

    cfg = get_config()
    cfg.runtime.editor = editor
    config_file = cfg.save()
    if editor:
        click.echo(f"已设置编辑器: {editor}")
    else:
        click.echo("已清除编辑器设置，将使用环境变量 EDITOR")
    click.echo(f"配置已保存到: {config_file}")


@config.group("channel")
def channel():
    """存储渠道管理"""
    pass


@channel.command("list")
def channel_list():
    """列出所有存储渠道"""
    from container_backup.config import get_config

    cfg = get_config()
    click.echo("存储渠道列表:")
    click.echo("")
    for i, ch in enumerate(cfg.plugin.channels, 1):
        status = "✓" if ch.enabled else "✗"
        click.echo(f"{i}. [{status}] {ch.name}")
        click.echo(f" 类型: {ch.type}")
        click.echo(f" 路径: {ch.path}")
        click.echo("")


@channel.command("add")
@click.option("--name", prompt="渠道名称", help="渠道名称")
@click.option("--type", "type_", prompt="存储类型 (local/s3/nfs/webdav)", type=click.Choice(["local", "s3", "nfs", "webdav"]), help="存储类型")
@click.option("--path", prompt="存储路径", help="存储路径")
@click.option("--enabled/--disabled", default=True, help="是否启用")
def channel_add(name, type_, path, enabled):
    """添加存储渠道"""
    from container_backup.config import get_config, StorageChannel

    cfg = get_config()

    # 检查名称是否已存在
    if cfg.get_channel(name):
        click.echo(f"错误: 渠道 '{name}' 已存在", err=True)
        raise click.Abort()

    channel_obj = StorageChannel(
        name=name,
        type=type_,
        path=path,
        enabled=enabled,
    )
    cfg.add_channel(channel_obj)
    config_file = cfg.save()

    click.echo(f"已添加渠道: {name}")
    if enabled:
        click.echo("状态: 启用")
    else:
        click.echo("状态: 禁用")
    click.echo(f"配置已保存到: {config_file}")


@channel.command("remove")
@click.argument("name")
def channel_remove(name):
    """删除存储渠道"""
    from container_backup.config import get_config

    cfg = get_config()

    if not cfg.remove_channel(name):
        click.echo(f"错误: 渠道 '{name}' 不存在", err=True)
        raise click.Abort()

    config_file = cfg.save()
    click.echo(f"已删除渠道: {name}")
    click.echo(f"配置已保存到: {config_file}")


@channel.command("enable")
@click.argument("name")
def channel_enable(name):
    """启用存储渠道"""
    from container_backup.config import get_config

    cfg = get_config()

    if not cfg.enable_channel(name):
        click.echo(f"错误: 渠道 '{name}' 不存在", err=True)
        raise click.Abort()

    config_file = cfg.save()
    click.echo(f"已启用渠道: {name}")
    click.echo(f"配置已保存到: {config_file}")


@channel.command("disable")
@click.argument("name")
def channel_disable(name):
    """禁用存储渠道"""
    from container_backup.config import get_config

    cfg = get_config()

    if not cfg.disable_channel(name):
        click.echo(f"错误: 渠道 '{name}' 不存在", err=True)
        raise click.Abort()

    config_file = cfg.save()
    click.echo(f"已禁用渠道: {name}")
    click.echo(f"配置已保存到: {config_file}")


@channel.command("show")
@click.argument("name")
def channel_show(name):
    """显示渠道详情"""
    from container_backup.config import get_config

    cfg = get_config()
    ch = cfg.get_channel(name)

    if not ch:
        click.echo(f"错误: 渠道 '{name}' 不存在", err=True)
        raise click.Abort()

    click.echo(f"渠道名称: {ch.name}")
    click.echo(f"存储类型: {ch.type}")
    click.echo(f"存储路径: {ch.path}")
    click.echo(f"状态: {'启用' if ch.enabled else '禁用'}")


@config.command("init")
def config_init():
    """初始化配置文件（使用默认值）"""
    from container_backup.config import get_config

    cfg = get_config()
    config_file = cfg.save()
    click.echo(f"配置文件已创建: {config_file}")
    click.echo(f"镜像: {cfg.plugin.image}")
    click.echo(f"拉取策略: {cfg.plugin.pull_policy}")


@config.command("edit")
def config_edit():
    """使用默认编辑器打开配置文件"""
    import os
    import subprocess
    import sys

    from container_backup.config import get_config_path, get_config

    config_file = get_config_path()

    # 确保配置文件存在
    cfg = get_config()
    cfg.save()

    click.echo(f"打开配置文件: {config_file}")

    # 优先使用配置文件中的 editor，其次使用环境变量
    editor = cfg.runtime.editor if cfg.runtime.editor else os.environ.get("EDITOR")

    # 根据系统选择打开方式
    if sys.platform == "win32":
        subprocess.run(["start", "", config_file], shell=True)
    elif sys.platform == "darwin":
        # macOS
        if editor:
            subprocess.run([editor, config_file])
        else:
            subprocess.run(["open", config_file])
    else:
        # Linux
        if editor:
            subprocess.run([editor, config_file])
        else:
            # 尝试使用 xdg-open
            try:
                subprocess.run(["xdg-open", config_file], check=True)
            except subprocess.CalledProcessError:
                # 尝试常见的编辑器
                for ed in ["nano", "vim", "vi", "code"]:
                    try:
                        subprocess.run([ed, config_file], check=True)
                        break
                    except (subprocess.CalledProcessError, FileNotFoundError):
                        continue
                else:
                    click.echo(f"请手动打开配置文件: {config_file}")


# ========== 定时任务命令 ==========


@cli.group("schedule")
def schedule():
    """定时任务管理"""
    pass


@schedule.command("list")
def schedule_list():
    """列出所有定时任务"""
    from container_backup.scheduler import get_scheduler

    scheduler = get_scheduler()
    tasks = scheduler.list_tasks()

    if not tasks:
        click.echo("暂无定时任务")
        return

    for task in tasks:
        status = "✓" if task.enabled else "✗"
        click.echo(f"\n[{status}] {task.name}")
        click.echo(f" 目标: {task.target}")
        click.echo(f" 类型: {task.backup_type}")
        click.echo(f" 运行时: {task.runtime}")
        click.echo(f" 存储: {task.storage} ({task.path})")

        if task.schedule_type == "cron":
            click.echo(f" 调度: Cron - {task.cron}")
        else:
            interval_hours = task.interval_seconds / 3600
            click.echo(f" 调度: 间隔 - {interval_hours:.1f} 小时")

        if task.last_run:
            click.echo(f" 上次: {task.last_run}")
        if task.next_run:
            click.echo(f" 下次: {task.next_run}")


@schedule.command("add")
@click.option("--name", prompt="任务名称", help="任务名称")
@click.option("--target", prompt="备份目标", help="备份目标（卷名/容器名/镜像名）")
@click.option("--type", "backup_type", default="volume", help="备份类型 (volume/container/image)")
@click.option("--runtime", default="docker", help="容器运行时 (docker/podman)")
@click.option("--storage", default="local", help="存储后端 (local/s3/nfs)")
@click.option("--path", default="", help="存储路径")
@click.option(
    "--schedule-type",
    "schedule_type",
    type=click.Choice(["cron", "interval"]),
    default="cron",
    help="调度类型",
)
@click.option("--cron", default="0 2 * * *", help="Cron 表达式 (当 schedule_type 为 cron 时)")
@click.option("--interval", "interval_seconds", type=int, default=3600, help="间隔秒数 (当 schedule_type 为 interval 时)")
def schedule_add(name, target, backup_type, runtime, storage, path, schedule_type, cron, interval_seconds):
    """添加定时任务"""
    from container_backup.scheduler import get_scheduler, ScheduleTask

    scheduler = get_scheduler()

    # 如果没有指定路径，使用默认路径
    if not path:
        path = get_default_backup_path()

    task = ScheduleTask(
        name=name,
        target=target,
        backup_type=backup_type,
        runtime=runtime,
        storage=storage,
        path=path,
        schedule_type=schedule_type,
        cron=cron if schedule_type == "cron" else "0 2 * * *",
        interval_seconds=interval_seconds if schedule_type == "interval" else 3600,
        enabled=True,
    )

    if scheduler.add_task(task):
        click.echo(f"已添加定时任务: {name}")
        if schedule_type == "cron":
            click.echo(f" 调度: 每天 {cron.split()[1]}:{cron.split()[0]} 执行")
        else:
            click.echo(f" 调度: 每 {interval_seconds} 秒执行")
    else:
        click.echo(f"错误: 任务 '{name}' 已存在", err=True)
        raise click.Abort()


@schedule.command("remove")
@click.argument("name")
def schedule_remove(name):
    """删除定时任务"""
    from container_backup.scheduler import get_scheduler

    scheduler = get_scheduler()

    if scheduler.remove_task(name):
        click.echo(f"已删除定时任务: {name}")
    else:
        click.echo(f"错误: 任务 '{name}' 不存在", err=True)
        raise click.Abort()


@schedule.command("enable")
@click.argument("name")
def schedule_enable(name):
    """启用定时任务"""
    from container_backup.scheduler import get_scheduler

    scheduler = get_scheduler()

    if scheduler.enable_task(name):
        click.echo(f"已启用定时任务: {name}")
    else:
        click.echo(f"错误: 任务 '{name}' 不存在", err=True)
        raise click.Abort()


@schedule.command("disable")
@click.argument("name")
def schedule_disable(name):
    """禁用定时任务"""
    from container_backup.scheduler import get_scheduler

    scheduler = get_scheduler()

    if scheduler.disable_task(name):
        click.echo(f"已禁用定时任务: {name}")
    else:
        click.echo(f"错误: 任务 '{name}' 不存在", err=True)
        raise click.Abort()


@schedule.command("run")
@click.argument("name")
def schedule_run(name):
    """立即执行定时任务"""
    from container_backup.scheduler import get_scheduler

    scheduler = get_scheduler()
    task = scheduler.get_task(name)

    if not task:
        click.echo(f"错误: 任务 '{name}' 不存在", err=True)
        raise click.Abort()

    click.echo(f"执行任务: {name}")
    success = scheduler.run_task(task)

    if success:
        click.echo("执行成功")
    else:
        click.echo("执行失败", err=True)
        raise click.Abort()


@schedule.command("start")
@click.option("--daemon", is_flag=True, default=False, help="作为守护进程运行")
def schedule_start(daemon):
    """启动定时任务调度器"""
    from container_backup.scheduler import get_scheduler

    scheduler = get_scheduler()

    if scheduler._running:
        click.echo("调度器已在运行中")
        return

    scheduler.start(daemon=daemon)
    click.echo("调度器已启动")

    if daemon:
        click.echo("运行在后台，按 Ctrl+C 停止")
        try:
            import time

            while scheduler._running:
                time.sleep(1)
        except KeyboardInterrupt:
            scheduler.stop()
            click.echo("调度器已停止")
    else:
        # 非守护模式，只运行检查一次
        for task in scheduler.list_tasks():
            if scheduler._should_run(task):
                click.echo(f"执行任务: {task.name}")
                scheduler.run_task(task)
        click.echo("检查完成")


@schedule.command("stop")
def schedule_stop():
    """停止定时任务调度器"""
    from container_backup.scheduler import get_scheduler

    scheduler = get_scheduler()
    scheduler.stop()
    click.echo("调度器已停止")


def main():
    cli()


if __name__ == "__main__":
    main()