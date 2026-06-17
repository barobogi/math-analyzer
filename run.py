"""Math Master - Application Entry Point

실행 방법:
    python run.py          # 개발 서버 실행
    gunicorn run:app       # 프로덕션 서버 실행
"""
import os
import sys

# Windows cp949 터미널에서 한글/이모지 출력 오류 방지
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ('utf-8', 'utf8'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if sys.stderr.encoding and sys.stderr.encoding.lower() not in ('utf-8', 'utf8'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

from app import create_app
from app.config import Config

app = create_app()

if __name__ == "__main__":
    port = Config.PORT
    debug = Config.DEBUG
    print(f"[START] Math Master server starting... (http://0.0.0.0:{port})")
    app.run(host="0.0.0.0", port=port, debug=debug)
