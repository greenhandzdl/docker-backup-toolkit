"""WebDAV 存储后端实现"""

import os
import re
from typing import List, Optional
from urllib.parse import urlparse, quote

import requests
from requests.auth import HTTPBasicAuth

from container_backup.storage.base import BaseStorage
from container_backup.storage.registry import register_storage


def _parse_webdav_url(base_path: str) -> tuple:
    """
    解析 WebDAV URL
    返回: (hostname, port, username, password, remote_path, use_ssl)
    """
    # 移除 webdav:// 前缀并添加一个标准的 scheme 以便 urlparse 正确解析
    if base_path.startswith("webdav://"):
        # webdav:// 是 9 个字符
        path_without_scheme = base_path[9:]
        # 添加临时 scheme 以便解析
        full_url = "http://" + path_without_scheme
        use_ssl = False  # webdav:// 默认使用 HTTP
    else:
        full_url = base_path
        use_ssl = urlparse(base_path).scheme == "https"

    parsed = urlparse(full_url)

    hostname = parsed.hostname
    port = parsed.port
    username = parsed.username
    password = parsed.password
    remote_path = parsed.path or "/"

    # 从环境变量覆盖
    if not hostname:
        webdav_url = os.environ.get("WEBDAV_URL", "")
        if webdav_url:
            parsed = urlparse(webdav_url)
            hostname = parsed.hostname or ""
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            username = username or parsed.username
            password = password or parsed.password
            remote_path = parsed.path or remote_path
            use_ssl = parsed.scheme == "https"

    return hostname, port, username, password, remote_path, use_ssl


@register_storage("webdav")
class WebdavStorage(BaseStorage):
    """WebDAV 存储后端 (使用 HTTP/WebDAV 协议)"""

    def __init__(self, base_path: str, auth: Optional[dict] = None):
        """
        初始化 WebDAV 存储

        base_path 格式:
        - webdav://username:password@host:port/path
        - webdav://host:port/path (无认证)
        - webdav://host/path

        认证方式 (按优先级):
        1. auth 参数 (来自配置文件)
        2. URL 中的用户名密码
        3. 环境变量:
           - WEBDAV_URL: WebDAV 服务器 URL
           - WEBDAV_USERNAME: 用户名
           - WEBDAV_PASSWORD: 密码
        """
        super().__init__(base_path, auth)

        # 解析 URL
        self.host, self.port, url_username, url_password, self.remote_path, self.use_ssl = _parse_webdav_url(
            base_path
        )

        # 优先级: auth > URL > 环境变量
        if self.auth and self.auth.get("username"):
            self.username = self.auth.get("username", "")
            self.password = self.auth.get("password", "")
        else:
            self.username = url_username or os.environ.get("WEBDAV_USERNAME", "")
            self.password = url_password or os.environ.get("WEBDAV_PASSWORD", "")

        # 默认端口
        if not self.port:
            self.port = 443 if self.use_ssl else 80

        # 构建基础 URL
        protocol = "https" if self.use_ssl else "http"
        if self.username and self.password:
            self.base_url = f"{protocol}://{self.host}:{self.port}"
            self.auth = HTTPBasicAuth(self.username, self.password)
        else:
            self.base_url = f"{protocol}://{self.host}:{self.port}"
            self.auth = None

    @property
    def name(self) -> str:
        return "webdav"

    @property
    def backend_type(self) -> str:
        return "webdav"

    def _get_remote_url(self, filename: str) -> str:
        """获取远程文件的完整 URL"""
        remote_path = f"{self.remote_path}/{filename}".replace("//", "/")
        # URL 编码路径
        encoded_path = "/".join(quote(part) for part in remote_path.split("/"))
        return f"{self.base_url}{encoded_path}"

    def save(self, data: bytes, filename: str) -> str:
        """保存数据到 WebDAV (PUT 方法)"""
        url = self._get_remote_url(filename)

        response = requests.put(
            url,
            data=data,
            auth=self.auth,
            headers={"Content-Type": "application/octet-stream"},
        )
        response.raise_for_status()

        return url

    def load(self, filename: str) -> Optional[bytes]:
        """从 WebDAV 加载数据 (GET 方法)"""
        url = self._get_remote_url(filename)

        try:
            response = requests.get(url, auth=self.auth)
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return response.content
        except requests.RequestException:
            return None

    def delete(self, filename: str) -> bool:
        """从 WebDAV 删除数据 (DELETE 方法)"""
        url = self._get_remote_url(filename)

        try:
            response = requests.delete(url, auth=self.auth)
            return response.status_code in (200, 204)
        except requests.RequestException:
            return False

    def list(self) -> List[str]:
        """列出 WebDAV 目录中的所有备份文件 (PROPFIND 方法)"""
        files = []

        # 确保 remote_path 以 / 结尾
        dir_path = self.remote_path.rstrip("/") + "/"

        # 使用 PROPFIND 方法列出目录内容
        headers = {
            "Depth": "1",
            "Content-Type": "application/xml",
        }

        # PROPFIND 请求体
        propfind_body = """<?xml version="1.0" encoding="utf-8" ?>
<D:propfind xmlns:D="DAV:">
    <D:prop>
        <D:displayname/>
    </D:prop>
</D:propfind>"""

        url = f"{self.base_url}{quote(dir_path)}"

        try:
            response = requests.request(
                "PROPFIND",
                url,
                auth=self.auth,
                headers=headers,
                data=propfind_body.encode(),
            )

            if response.status_code not in (200, 207):
                return files

            # 解析 XML 响应提取文件名
            pattern = r"<(?:D:)?displayname>([^<]+)</(?:D:)?displayname>"
            matches = re.findall(pattern, response.text)

            for filename in matches:
                # 跳过目录本身
                if filename and filename != dir_path.rstrip("/").split("/")[-1]:
                    # 移除可能的前缀
                    name = filename.split("/")[-1]
                    if name and not name.startswith("."):
                        files.append(name)

        except requests.RequestException:
            pass

        return files