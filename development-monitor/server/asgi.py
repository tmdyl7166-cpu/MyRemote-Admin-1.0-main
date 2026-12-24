"""uvicorn 入口：`uvicorn server.asgi:app --host 127.0.0.1 --port 8787`"""

from .main import create_app

app = create_app()
