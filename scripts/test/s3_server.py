#!/usr/bin/env python3
"""
S3 模拟服务器

使用方法:
python -m scripts.test.s3_server [--port PORT] [--bucket BUCKET]

默认端口: 4566
默认 bucket: mybucket
"""

import argparse
from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.parse


class S3RequestHandler(BaseHTTPRequestHandler):
    """S3 REST API 请求处理"""

    buckets = {}

    def log_message(self, format, *args):
        print(f"[S3] {args[0]}")

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        path = path.rstrip("/")

        # 列出所有 buckets
        if path == "" or path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "application/xml")
            self.end_headers()
            response = '<?xml version="1.0" encoding="utf-8"?><ListAllMyBucketsResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><Buckets></Buckets></ListAllMyBucketsResult>'
            self.wfile.write(response.encode())
            return

        # 列出 bucket 内容
        parts = path.strip("/").split("/", 1)
        bucket = parts[0]
        prefix = parts[1] if len(parts) > 1 else ""

        if bucket in self.buckets:
            self.send_response(200)
            self.send_header("Content-Type", "application/xml")
            self.end_headers()
            # 过滤匹配前缀的文件
            files = []
            for key, value in self.buckets[bucket].items():
                if key.startswith(prefix):
                    files.append({"key": key, "size": value["size"]})
            xml = f'<?xml version="1.0" encoding="utf-8"?><ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><Name>{bucket}</Name><Contents>'
            for f in files:
                xml += f'<Key>{f["key"]}</Key><Size>{f["size"]}</Size>'
            xml += '</Contents></ListBucketResult>'
            self.wfile.write(xml.encode())
        else:
            self.send_response(404)
            self.end_headers()

    def do_PUT(self):
        path = urllib.parse.urlparse(self.path).path
        path = path.rstrip("/")
        parts = path.strip("/").split("/", 1)

        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length) if content_length > 0 else b""

        # 创建 bucket
        if len(parts) == 1:
            bucket = parts[0]
            self.buckets[bucket] = {}
            self.send_response(200)
            self.send_header("Location", f"/{bucket}")
            self.end_headers()
            print(f"[S3] Created bucket: {bucket}")
        # 上传对象
        elif len(parts) > 1:
            bucket = parts[0]
            key = parts[1]
            if bucket not in self.buckets:
                self.buckets[bucket] = {}
            self.buckets[bucket][key] = {"data": body, "size": len(body)}
            self.send_response(200)
            self.end_headers()
            print(f"[S3] Uploaded: {bucket}/{key} ({len(body)} bytes)")

    def do_DELETE(self):
        path = urllib.parse.urlparse(self.path).path
        parts = path.strip("/").split("/", 1)

        if len(parts) == 1:
            # 删除 bucket
            bucket = parts[0]
            if bucket in self.buckets:
                del self.buckets[bucket]
                self.send_response(204)
                self.end_headers()
                print(f"[S3] Deleted bucket: {bucket}")
            else:
                self.send_response(404)
                self.end_headers()
        elif len(parts) > 1:
            # 删除对象
            bucket = parts[0]
            key = parts[1]
            if bucket in self.buckets and key in self.buckets[bucket]:
                del self.buckets[bucket][key]
                self.send_response(204)
                self.end_headers()
                print(f"[S3] Deleted: {bucket}/{key}")
            else:
                self.send_response(404)
                self.end_headers()


def create_default_buckets(handler_class, bucket_name):
    """创建默认的 bucket"""
    if bucket_name:
        handler_class.buckets[bucket_name] = {}
        print(f"[S3] Created default bucket: {bucket_name}")


def run_server(port: int, bucket: str):
    """启动 S3 模拟服务器"""
    server_address = ("", port)
    httpd = HTTPServer(server_address, S3RequestHandler)

    # 创建默认 bucket
    create_default_buckets(S3RequestHandler, bucket)

    print(f"[S3] S3 模拟服务器启动于 http://localhost:{port}")
    print(f"[S3] 使用 S3_ENDPOINT=http://localhost:{port} 连接")
    if bucket:
        print(f"[S3] 默认 bucket: {bucket}")

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[S3] 服务器已停止")
        httpd.server_close()


def main():
    parser = argparse.ArgumentParser(description="S3 模拟服务器")
    parser.add_argument("--port", type=int, default=4566, help="服务器端口 (默认: 4566)")
    parser.add_argument("--bucket", type=str, default="mybucket", help="默认 bucket 名称")
    args = parser.parse_args()

    run_server(args.port, args.bucket)


if __name__ == "__main__":
    main()