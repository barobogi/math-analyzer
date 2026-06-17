"""Math Master - Application Entry Point

실행 방법:
    python run.py          # 개발 서버 실행
    gunicorn run:app       # 프로덕션 서버 실행
"""
import os

from app import create_app
from app.config import Config

app = create_app()

if __name__ == "__main__":
    port = Config.PORT
    debug = Config.DEBUG
    print(f"[START] Math Master 서버 시작 중... (http://0.0.0.0:{port})")
    app.run(host="0.0.0.0", port=port, debug=debug)