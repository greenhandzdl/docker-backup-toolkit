"""定时任务调度器模块"""

import json
import os
import threading
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, List, Dict, Any
from croniter import croniter

DEFAULT_SCHEDULE_DIR = "~/.config/container-backup-toolkit"
SCHEDULE_FILE = "schedule.json"


@dataclass
class ScheduleTask:
    """定时任务配置"""

    # 任务名称
    name: str = ""

    # 备份目标
    target: str = ""

    # 备份类型 (volume/container/image)
    backup_type: str = "volume"

    # 运行时 (docker/podman)
    runtime: str = "docker"

    # 存储后端
    storage: str = "local"

    # 存储路径
    path: str = ""

    # 调度类型: "cron" 或 "interval"
    schedule_type: str = "cron"

    # Cron 表达式 (当 schedule_type 为 cron 时使用)
    cron: str = "0 2 * * *"

    # 间隔秒数 (当 schedule_type 为 interval 时使用)
    interval_seconds: int = 3600

    # 是否启用
    enabled: bool = True

    # 上次执行时间
    last_run: Optional[str] = None

    # 下次执行时间
    next_run: Optional[str] = None


@dataclass
class SchedulerState:
    """调度器状态"""

    tasks: List[ScheduleTask] = field(default_factory=list)


class Scheduler:
    """定时任务调度器"""

    def __init__(self, schedule_dir: str = DEFAULT_SCHEDULE_DIR):
        self.schedule_dir = Path(schedule_dir).expanduser()
        self.schedule_file = self.schedule_dir / SCHEDULE_FILE
        self.state = self._load_state()
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def _load_state(self) -> SchedulerState:
        """从文件加载状态"""
        if not self.schedule_file.exists():
            return SchedulerState()

        try:
            with open(self.schedule_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                tasks = [
                    ScheduleTask(
                        name=t.get("name", ""),
                        target=t.get("target", ""),
                        backup_type=t.get("backup_type", "volume"),
                        runtime=t.get("runtime", "docker"),
                        storage=t.get("storage", "local"),
                        path=t.get("path", ""),
                        schedule_type=t.get("schedule_type", "cron"),
                        cron=t.get("cron", "0 2 * * *"),
                        interval_seconds=t.get("interval_seconds", 3600),
                        enabled=t.get("enabled", True),
                        last_run=t.get("last_run"),
                        next_run=t.get("next_run"),
                    )
                    for t in data.get("tasks", [])
                ]
                return SchedulerState(tasks=tasks)
        except (json.JSONDecodeError, KeyError) as e:
            return SchedulerState()

    def _save_state(self) -> None:
        """保存状态到文件"""
        self.schedule_dir.mkdir(parents=True, exist_ok=True)

        data = {
            "tasks": [
                {
                    "name": t.name,
                    "target": t.target,
                    "backup_type": t.backup_type,
                    "runtime": t.runtime,
                    "storage": t.storage,
                    "path": t.path,
                    "schedule_type": t.schedule_type,
                    "cron": t.cron,
                    "interval_seconds": t.interval_seconds,
                    "enabled": t.enabled,
                    "last_run": t.last_run,
                    "next_run": t.next_run,
                }
                for t in self.state.tasks
            ]
        }

        with open(self.schedule_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def add_task(self, task: ScheduleTask) -> bool:
        """添加定时任务"""
        # 检查名称是否已存在
        for existing in self.state.tasks:
            if existing.name == task.name:
                return False

        # 计算下次执行时间
        task.next_run = self._calculate_next_run(task)

        self.state.tasks.append(task)
        self._save_state()
        return True

    def remove_task(self, name: str) -> bool:
        """删除定时任务"""
        for i, task in enumerate(self.state.tasks):
            if task.name == name:
                self.state.tasks.pop(i)
                self._save_state()
                return True
        return False

    def enable_task(self, name: str) -> bool:
        """启用定时任务"""
        for task in self.state.tasks:
            if task.name == name:
                task.enabled = True
                task.next_run = self._calculate_next_run(task)
                self._save_state()
                return True
        return False

    def disable_task(self, name: str) -> bool:
        """禁用定时任务"""
        for task in self.state.tasks:
            if task.name == name:
                task.enabled = False
                task.next_run = None
                self._save_state()
                return True
        return False

    def get_task(self, name: str) -> Optional[ScheduleTask]:
        """获取定时任务"""
        for task in self.state.tasks:
            if task.name == name:
                return task
        return None

    def list_tasks(self) -> List[ScheduleTask]:
        """列出所有定时任务"""
        # 更新下次执行时间
        for task in self.state.tasks:
            if task.enabled and task.next_run is None:
                task.next_run = self._calculate_next_run(task)
        return self.state.tasks

    def _calculate_next_run(self, task: ScheduleTask) -> Optional[str]:
        """计算下次执行时间"""
        if not task.enabled:
            return None

        now = datetime.now()

        if task.schedule_type == "cron":
            try:
                cron = croniter(task.cron, now)
                next_time = cron.get_next(datetime)
                return next_time.isoformat()
            except Exception:
                return None
        elif task.schedule_type == "interval":
            next_time = now + timedelta(seconds=task.interval_seconds)
            return next_time.isoformat()

        return None

    def _should_run(self, task: ScheduleTask) -> bool:
        """检查任务是否应该执行"""
        if not task.enabled or task.next_run is None:
            return False

        try:
            next_run = datetime.fromisoformat(task.next_run)
            return datetime.now() >= next_run
        except Exception:
            return False

    def run_task(self, task: ScheduleTask) -> bool:
        """执行定时任务"""
        import subprocess

        cmd = [
            "python", "-m", "container_backup",
            "backup",
            task.target,
            "--type", task.backup_type,
            "--runtime", task.runtime,
            "--storage", task.storage,
        ]

        if task.path:
            cmd.extend(["--path", task.path])

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=3600,  # 1小时超时
            )
            # 更新任务状态
            task.last_run = datetime.now().isoformat()
            task.next_run = self._calculate_next_run(task)
            self._save_state()
            return result.returncode == 0
        except Exception as e:
            print(f"执行任务失败: {e}")
            task.last_run = datetime.now().isoformat()
            task.next_run = self._calculate_next_run(task)
            self._save_state()
            return False

    def start(self, daemon: bool = True) -> None:
        """启动调度器"""
        if self._running:
            return

        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=daemon)
        self._thread.start()

    def stop(self) -> None:
        """停止调度器"""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)

    def _run_loop(self) -> None:
        """调度器主循环"""
        while self._running:
            for task in self.state.tasks:
                if self._should_run(task):
                    print(f"执行定时任务: {task.name}")
                    self.run_task(task)

            # 每分钟检查一次
            time.sleep(60)


# 全局调度器实例
_scheduler: Optional[Scheduler] = None


def get_scheduler() -> Scheduler:
    """获取全局调度器实例"""
    global _scheduler
    if _scheduler is None:
        _scheduler = Scheduler()
    return _scheduler


def reload_scheduler() -> Scheduler:
    """重新加载调度器"""
    global _scheduler
    _scheduler = Scheduler()
    return _scheduler