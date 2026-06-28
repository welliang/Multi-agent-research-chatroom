import sys

from app import create_app
from app.config import is_loopback_host


app = create_app()


if __name__ == "__main__":
    host = app.config["BACKEND_HOST"]
    if not is_loopback_host(host) and not app.config.get("API_AUTH_TOKEN"):
        sys.exit(
            f"拒绝启动：BACKEND_HOST={host} 监听非本机地址，但未设置 API_AUTH_TOKEN。\n"
            "请先设置强随机的 API_AUTH_TOKEN 环境变量；前端请求需带 X-API-Token 头。"
        )
    app.run(
        host=host,
        port=app.config["BACKEND_PORT"],
        debug=app.config["APP_ENV"] == "development",
    )
