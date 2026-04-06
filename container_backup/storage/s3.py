"""S3 存储后端实现"""

import os
from typing import List, Optional

from container_backup.storage.base import BaseStorage
from container_backup.storage.registry import register_storage


@register_storage("s3")
class S3Storage(BaseStorage):
    """S3 兼容存储后端"""

    def __init__(self, base_path: str, auth: Optional[dict] = None):
        """
        初始化 S3 存储

        base_path 格式: s3://bucket-name/prefix

        认证方式 (按优先级):
        1. auth 参数 (来自配置文件)
        2. 环境变量:
           - S3_ENDPOINT: S3 端点 URL (可选，默认 AWS S3)
           - S3_ACCESS_KEY: Access Key
           - S3_SECRET_KEY: Secret Key
           - S3_REGION: 区域 (可选，默认 us-east-1)
        """
        super().__init__(base_path, auth)

        # 解析 bucket 和 prefix
        if base_path.startswith("s3://"):
            path = base_path[5:]
            parts = path.split("/", 1)
            self.bucket = parts[0]
            self.prefix = parts[1] if len(parts) > 1 else ""
        else:
            # 假设是 bucket_name/prefix 格式
            parts = base_path.split("/", 1)
            self.bucket = parts[0]
            self.prefix = parts[1] if len(parts) > 1 else ""

        # 从 auth 或环境变量读取配置
        # auth 优先于环境变量
        if self.auth and self.auth.get("username"):
            self.access_key = self.auth.get("username", "")
            self.secret_key = self.auth.get("password", "")
        else:
            self.access_key = os.environ.get("S3_ACCESS_KEY")
            self.secret_key = os.environ.get("S3_SECRET_KEY")

        self.endpoint_url = os.environ.get("S3_ENDPOINT")
        self.region = os.environ.get("S3_REGION", "us-east-1")

        # 初始化 boto3 客户端
        try:
            import boto3
            from botocore.config import Config

            client_kwargs = {
                "region_name": self.region,
            }
            if self.endpoint_url:
                client_kwargs["endpoint_url"] = self.endpoint_url

            self.s3 = boto3.client(
                "s3",
                aws_access_key_id=self.access_key or "test",
                aws_secret_access_key=self.secret_key or "test",
                config=Config(signature_version="s3v4"),
                **client_kwargs,
            )
        except ImportError:
            raise ImportError("请安装 boto3: pip install boto3")

    @property
    def name(self) -> str:
        return "s3"

    @property
    def backend_type(self) -> str:
        return "s3"

    def _get_s3_key(self, filename: str) -> str:
        """获取完整的 S3 key"""
        if self.prefix:
            return f"{self.prefix}/{filename}"
        return filename

    def save(self, data: bytes, filename: str) -> str:
        """保存数据到 S3"""
        key = self._get_s3_key(filename)
        self.s3.put_object(Bucket=self.bucket, Key=key, Body=data)
        return f"s3://{self.bucket}/{key}"

    def load(self, filename: str) -> Optional[bytes]:
        """从 S3 加载数据"""
        key = self._get_s3_key(filename)
        try:
            response = self.s3.get_object(Bucket=self.bucket, Key=key)
            return response["Body"].read()
        except self.s3.exceptions.NoSuchKey:
            return None

    def delete(self, filename: str) -> bool:
        """从 S3 删除数据"""
        key = self._get_s3_key(filename)
        try:
            self.s3.delete_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:
            return False

    def list(self) -> List[str]:
        """列出 S3 bucket 中的所有备份文件"""
        files = []
        prefix = self.prefix + "/" if self.prefix else ""

        try:
            paginator = self.s3.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
                for obj in page.get("Contents", []):
                    key = obj["Key"]
                    # 移除前缀，只保留文件名
                    if prefix:
                        filename = key[len(prefix) :]
                    else:
                        filename = key
                    if filename:  # 忽略目录本身
                        files.append(filename)
        except Exception:
            pass

        return files