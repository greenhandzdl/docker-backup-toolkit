#!/usr/bin/env python3
"""清理测试产生的临时文件和目录"""

import os
import shutil
from pathlib import Path

# 需要清理的测试目录/文件
TEST_ARTIFACTS = [
    "s3:",
    "webdav:",
    "/tmp/webdav_test",
    "/tmp/s3_test",
]

def clean_test_artifacts():
    """清理测试产生的临时文件"""
    cleaned = []

    for path in TEST_ARTIFACTS:
        # 处理相对路径
        if not os.path.isabs(path):
            full_path = Path.cwd() / path
        else:
            full_path = Path(path)

        if full_path.exists():
            try:
                if full_path.is_dir():
                    shutil.rmtree(full_path)
                else:
                    full_path.unlink()
                cleaned.append(str(full_path))
                print(f"已清理: {full_path}")
            except Exception as e:
                print(f"清理失败 {full_path}: {e}")

    if not cleaned:
        print("没有需要清理的测试文件")
    else:
        print(f"\n共清理 {len(cleaned)} 个项目")

if __name__ == "__main__":
    clean_test_artifacts()