"""启动独立监控服务（默认仅本机 127.0.0.1:8787）。"""

import argparse
import sys
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parent))

from server import config  # noqa: E402
from server.main import create_app  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Live Development Monitor 服务")
    parser.add_argument("--host", default=config.HOST)
    parser.add_argument("--port", type=int, default=config.PORT)
    parser.add_argument("--reload", action="store_true", help="开发模式热重载")
    args = parser.parse_args()

    if args.host not in config.LOOPBACK_HOSTS:
        print(
            f"[monitor] 拒绝启动：host={args.host} 不是本机回环地址。\n"
            "本版本只允许 127.0.0.1 / localhost / ::1。需要局域网访问请先实现认证与访问控制。"
        )
        return 2

    app = create_app() if not args.reload else "server.asgi:app"
    print(f"[monitor] {config.PROJECT_NAME} Live Development Monitor -> http://{args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
