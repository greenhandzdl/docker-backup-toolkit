"""CLI 入口模块"""

import click


@click.group()
@click.version_option(version="0.1.0")
def cli():
    """Container Backup Toolkit - 可扩展的容器数据备份工具"""
    pass


@cli.command()
@click.argument("target", required=False)
@click.option("--runtime", "-r", default="docker", help="容器运行时 (docker/podman)")
def backup(target, runtime):
    """备份指定目标"""
    click.echo(f"备份目标: {target or 'all'}")
    click.echo(f"运行时: {runtime}")


@cli.command()
@click.argument("backup-id")
@click.option("--runtime", "-r", default="docker", help="容器运行时")
def restore(backup_id, runtime):
    """恢复备份"""
    click.echo(f"恢复备份: {backup_id}")
    click.echo(f"运行时: {runtime}")


@cli.command()
@click.option("--runtime", "-r", default="docker", help="容器运行时")
def list_cmd(runtime):
    """列出可备份的目标"""
    click.echo(f"运行时: {runtime}")
    click.echo("可用卷:")
    click.echo("  - myvolume1")
    click.echo("  - myvolume2")


def main():
    cli()


if __name__ == "__main__":
    main()