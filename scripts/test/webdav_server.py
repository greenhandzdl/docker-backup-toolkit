#!/usr/bin/env python3
"""
WebDAV 模拟服务器

使用方法:
python -m scripts.test.webdav_server [--port PORT] [--root ROOT_DIR]

默认端口: 8080
默认根目录: /tmp/webdav_test
"""

import argparse
import os
import hashlib
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
import xml.etree.ElementTree as ET


class WebDAVHandler(BaseHTTPRequestHandler):
    """WebDAV 协议请求处理"""

    # 共享的根目录（类变量）
    root_dir = "/tmp/webdav_test"

    def log_message(self, format, *args):
        print(f"[WebDAV] {args[0]}")

    def _get_local_path(self, url_path: str) -> str:
        """将 URL 路径转换为本地文件路径"""
        # 移除前导 /
        path = url_path.lstrip("/")
        # 防止路径遍历攻击
        if ".." in path:
            return None
        return os.path.join(self.root_dir, path)

    def do_GET(self):
        """处理 GET 请求 - 读取文件"""
        path = urlparse(self.path).path
        local_path = self._get_local_path(path)

        if local_path is None:
            self.send_error(403, "Forbidden")
            return

        if os.path.isfile(local_path):
            with open(local_path, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        elif os.path.isdir(local_path):
            self._send_propfind_response(path)
        else:
            self.send_error(404, "Not Found")

    def do_PUT(self):
        """处理 PUT 请求 - 创建/更新文件"""
        path = urlparse(self.path).path
        local_path = self._get_local_path(path)

        if local_path is None:
            self.send_error(403, "Forbidden")
            return

        content_length = int(self.headers.get("Content-Length", 0))
        data = self.rfile.read(content_length) if content_length > 0 else b""

        # 确保目录存在
        os.makedirs(os.path.dirname(local_path), exist_ok=True)

        with open(local_path, "wb") as f:
            f.write(data)

        self.send_response(201 if content_length > 0 else 200)
        self.end_headers()
        print(f"[WebDAV] Uploaded: {path} ({len(data)} bytes)")

    def do_DELETE(self):
        """处理 DELETE 请求 - 删除文件"""
        path = urlparse(self.path).path
        local_path = self._get_local_path(path)

        if local_path is None:
            self.send_error(403, "Forbidden")
            return

        if os.path.exists(local_path):
            if os.path.isfile(local_path):
                os.remove(local_path)
                self.send_response(204)
                self.end_headers()
                print(f"[WebDAV] Deleted: {path}")
            else:
                # 简单起见，不支持删除目录
                self.send_error(403, "Cannot delete directory")
        else:
            self.send_error(404, "Not Found")

    def do_PROPFIND(self):
        """处理 PROPFIND 请求 - 列出目录内容"""
        path = urlparse(self.path).path

        # 确保路径以 / 结尾
        if not path.endswith("/"):
            path += "/"

        local_path = self._get_local_path(path)

        if local_path is None:
            self.send_error(403, "Forbidden")
            return

        self._send_propfind_response(path, local_path)

    def _send_propfind_response(self, url_path: str, local_path: str = None):
        """生成 PROPFIND 响应"""
        if local_path is None:
            local_path = self._get_local_path(url_path)

        if not os.path.exists(local_path):
            self.send_error(404, "Not Found")
            return

        # 确保路径以 / 结尾
        url_path = url_path.rstrip("/") + "/"

        self.send_response(207)
        self.send_header("Content-Type", "application/xml")
        self.end_headers()

        # 构建多状态响应 XML
        xml = '<?xml version="1.0" encoding="utf-8"?>\n'
        xml += '<D:multistatus xmlns:D="DAV:">\n'

        if os.path.isdir(local_path):
            try:
                entries = os.listdir(local_path)
            except PermissionError:
                entries = []

            for entry in entries:
                entry_path = os.path.join(local_path, entry)
                entry_url = url_path + entry

                if os.path.isfile(entry_path):
                    size = os.path.getsize(entry_path)
                    xml += f'  <D:response>\n'
                    xml += f'    <D:href>{entry_url}</D:href>\n'
                    xml += f'    <D:propstat>\n'
                    xml += f'      <D:prop>\n'
                    xml += f'        <D:displayname>{entry}</D:displayname>\n'
                    xml += f'        <D:getcontentlength>{size}</D:getcontentlength>\n'
                    xml += f'        <D:getcontenttype>application/octet-stream</D:getcontenttype>\n'
                    xml += f'      </D:prop>\n'
                    xml += f'      <D:status>HTTP/1.1 200 OK</D:status>\n'
                    xml += f'    </D:propstat>\n'
                    xml += f'  </D:response>\n'
                elif os.path.isdir(entry_path):
                    xml += f'  <D:response>\n'
                    xml += f'    <D:href>{entry_url}/</D:href>\n'
                    xml += f'    <D:propstat>\n'
                    xml += f'      <D:prop>\n'
                    xml += f'        <D:displayname>{entry}</D:displayname>\n'
                    xml += f'        <D:resourcetype><D:collection/></D:resourcetype>\n'
                    xml += f'      </D:prop>\n'
                    xml += f'      <D:status>HTTP/1.1 200 OK</D:status>\n'
                    xml += f'    </D:propstat>\n'
                    xml += f'  </D:response>\n'

        xml += '</D:multistatus>'

        self.wfile.write(xml.encode())


def run_server(port: int, root_dir: str):
    """启动 WebDAV 模拟服务器"""
    # 确保根目录存在
    os.makedirs(root_dir, exist_ok=True)

    WebDAVHandler.root_dir = root_dir

    server_address = ("", port)
    httpd = HTTPServer(server_address, WebDAVHandler)

    print(f"[WebDAV] WebDAV 模拟服务器启动于 http://localhost:{port}")
    print(f"[WebDAV] 根目录: {root_dir}")
    print(f"[WebDAV] 使用 WEBDAV_URL=http://localhost:{port} 连接")

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[WebDAV] 服务器已停止")
        httpd.server_close()


def main():
    parser = argparse.ArgumentParser(description="WebDAV 模拟服务器")
    parser.add_argument("--port", type=int, default=8080, help="服务器端口 (默认: 8080)")
    parser.add_argument(
        "--root", type=str, default="/tmp/webdav_test", help="根目录 (默认: /tmp/webdav_test)"
    )
    args = parser.parse_args()

    run_server(args.port, args.root)


if __name__ == "__main__":
    main()