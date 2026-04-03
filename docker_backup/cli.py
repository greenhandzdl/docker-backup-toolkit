"""CLI 入口模块"""

import json
import os
from pathlib import Path

import click

from docker_backup.provider.registry import get_provider, list_providers
from docker_backup.runtime import get_runtime
from docker_backup.storage.registry import get_storage_class


def get_default_backup_path() -> str:
    """获取默认备份目录"""
    default_path = os.path.expanduser("~/.docker-backup")
    Path(default_path).mkdir(parents=True, exist_ok=True)
    return default_path


@click.group()
@click.version_option(version="0.1.0")
def cli():
    """Container Backup Toolkit - 可扩展的容器数据备份工具"""
    pass


@cli.command()
@click.argument("target", required=False)
@click.option("--type", "-t", "backup_type", default="volume", help="备份类型 (volume/container/image)")
@click.option("--runtime", "-r", default="docker", help="容器运行时 (docker/podman)")
@click.option("--storage", "-s", default="local", help="存储后端 (local)")
@click.option("--path", "-p", default=None, help="备份存储路径 (默认: ~/.docker-backup)")
def backup(target, backup_type, runtime, storage, path):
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
    storage_path = path or get_default_backup_path()
    storage_class = get_storage_class(storage)
    if storage_class is None:
        click.echo(f"错误: 不支持的存储后端 '{storage}'", err=True)
        raise click.Abort()

    storage_instance = storage_class(storage_path)

    # 如果没有指定目标，列出可用的目标
    if target is None:
        click.echo(f"可用目标 ({backup_type}):")
        targets = provider.list(runtime_instance)
        for t in targets:
            if hasattr(t, "name"):
                click.echo(f"  - {t.name}")
            else:
                click.echo(f"  - {t}")
        return

    # 执行备份
    click.echo(f"开始备份: {target}")
    click.echo(f"  类型: {backup_type}")
    click.echo(f"  运行时: {runtime}")
    click.echo(f"  存储: {storage} ({storage_path})")

    try:
        metadata = provider.backup(runtime_instance, target, storage_instance)
        click.echo(f"备份成功!")
        click.echo(f"  备份ID: {metadata.backup_id}")
        click.echo(f"  大小: {metadata.size} bytes")
        click.echo(f"  校验和: {metadata.checksum[:16]}...")
        click.echo(f"  路径: {metadata.storage_path}")
    except Exception as e:
        click.echo(f"备份失败: {e}", err=True)
        raise click.Abort()


@cli.command()
@click.argument("backup-id")
@click.option("--type", "-t", "backup_type", default="volume", help="备份类型")
@click.option("--runtime", "-r", default="docker", help="容器运行时")
@click.option("--storage", "-s", default="local", help="存储后端")
@click.option("--path", "-p", default=None, help="备份存储路径")
def restore(backup_id, backup_type, runtime, storage, path):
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
    storage_path = path or get_default_backup_path()
    storage_class = get_storage_class(storage)
    if storage_class is None:
        click.echo(f"错误: 不支持的存储后端 '{storage}'", err=True)
        raise click.Abort()

    storage_instance = storage_class(storage_path)

    # 加载元数据
    metadata_filename = f"{backup_id}.meta.json"
    metadata_data = storage_instance.load(metadata_filename)

    if metadata_data is None:
        click.echo(f"错误: 备份元数据不存在: {metadata_filename}", err=True)
        raise click.Abort()

    from docker_backup.provider.base import BackupMetadata

    try:
        metadata = BackupMetadata.from_dict(json.loads(metadata_data.decode()))
    except Exception as e:
        click.echo(f"错误: 无法解析元数据: {e}", err=True)
        raise click.Abort()

    # 执行恢复
    click.echo(f"开始恢复: {backup_id}")
    click.echo(f"  目标: {metadata.target}")
    click.echo(f"  类型: {backup_type}")
    click.echo(f"  运行时: {runtime}")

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
        click.echo("  (无)")
        return

    for t in targets:
        if hasattr(t, "name"):
            # VolumeInfo 或 ContainerInfo
            click.echo(f"  - {t.name}")
            if hasattr(t, "driver") and t.driver:
                click.echo(f"    Driver: {t.driver}")
        else:
            click.echo(f"  - {t}")


@cli.command()
def info():
    """显示系统信息"""
    # 显示 Provider 信息
    providers = list_providers()
    click.echo("可用备份类型:")
    if providers:
        for bt, p in providers.items():
            click.echo(f"  - {bt}: {p.name}")
    else:
        click.echo("  (无)")

    # 显示存储后端信息
    from docker_backup.storage.registry import list_storages

    storages = list_storages()
    click.echo("可用存储后端:")
    if storages:
        for st, sc in storages.items():
            click.echo(f"  - {st}: {sc.__name__}")
    else:
        click.echo("  (无)")

    # 显示默认备份路径
    click.echo(f"默认备份路径: {get_default_backup_path()}")

    # 显示当前插件配置
    from docker_backup.config import get_config

    config = get_config()
    click.echo("插件配置:")
    click.echo(f"  镜像: {config.plugin.image}")
    reg = config.plugin.registry or "(默认)"
    click.echo(f" 仓库: {reg}")
    click.echo(f"  拉取策略: {config.plugin.pull_policy}")
    click.echo(f"  超时: {config.plugin.timeout}s")


@cli.group()
def config():
    """配置管理命令"""
    pass


@config.command("show")
def config_show():
    """显示当前配置"""
    from docker_backup.config import get_config, DEFAULT_CONFIG_DIR

    cfg = get_config()
    click.echo(f"配置文件目录: {DEFAULT_CONFIG_DIR}")
    click.echo("")
    click.echo("插件配置:")
    click.echo(f" 镜像 (image): {cfg.plugin.image}")
    click.echo(f" 仓库 (registry): {cfg.plugin.registry or "(默认)"}")
    click.echo(f" 拉取策略 (pull_policy): {cfg.plugin.pull_policy}")
    click.echo(f" - always: 总是拉取镜像")
    click.echo(f" - missing: 本地缺失时拉取 (默认)")
    click.echo(f" - never: 从不拉取")
    click.echo(f" 超时 (timeout): {cfg.plugin.timeout}s")
    click.echo("")
    click.echo("存储渠道:")
    for ch in cfg.plugin.channels:
        status = "启用" if ch.enabled else "禁用"
        click.echo(f"  [{status}] {ch.name}: {ch.type} -> {ch.path}")
    click.echo("")
    click.echo("运行时配置:")
    click.echo(f" 默认运行时: {cfg.runtime.default_runtime}")
    if cfg.runtime.editor:
        click.echo(f" 配置文件编辑器 (editor): {cfg.runtime.editor}")


@config.command("set-image")
@click.argument("image")
def config_set_image(image):
    """设置插件镜像"""
    from docker_backup.config import get_config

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

    from docker_backup.config import get_config

    cfg = get_config()
    cfg.plugin.pull_policy = policy
    config_file = cfg.save()
    click.echo(f"已设置拉取策略: {policy}")
    click.echo(f"配置已保存到: {config_file}")


@config.command("set-registry")
@click.argument("registry")
def config_set_registry(registry):
    """设置镜像仓库地址（用于加速拉取）"""
    from docker_backup.config import get_config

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

    from docker_backup.config import get_config

    cfg = get_config()
    cfg.plugin.timeout = seconds
    config_file = cfg.save()
    click.echo(f"已设置超时时间: {seconds}s")
    click.echo(f"配置已保存到: {config_file}")



@config.command("set-editor")
@click.argument("editor")
def config_set_editor(editor):
    """设置配置文件编辑器（优先于环境变量 EDITOR）"""
    from docker_backup.config import get_config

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
    from docker_backup.config import get_config

    cfg = get_config()
    click.echo("存储渠道列表:")
    click.echo("")
    for i, ch in enumerate(cfg.plugin.channels, 1):
        status = "✓" if ch.enabled else "✗"
        click.echo(f"{i}. [{status}] {ch.name}")
        click.echo(f"   类型: {ch.type}")
        click.echo(f"   路径: {ch.path}")
        click.echo("")


@channel.command("add")
@click.option("--name", prompt="渠道名称", help="渠道名称")
@click.option("--type", "type_", prompt="存储类型 (local/s3/nfs)", type=click.Choice(["local", "s3", "nfs"]), help="存储类型")
@click.option("--path", prompt="存储路径", help="存储路径")
@click.option("--enabled/--disabled", default=True, help="是否启用")
def channel_add(name, type_, path, enabled):
    """添加存储渠道"""
    from docker_backup.config import get_config, StorageChannel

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
    from docker_backup.config import get_config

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
    from docker_backup.config import get_config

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
    from docker_backup.config import get_config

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
    from docker_backup.config import get_config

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
    from docker_backup.config import get_config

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

    from docker_backup.config import get_config_path, get_config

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


def main():
    cli()


if __name__ == "__main__":
    main()