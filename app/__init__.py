import os
from pathlib import Path

from flask import Flask

from app.config import Config
from app.models import init_db


def create_app(config_class=Config) -> Flask:
    """Flask Application Factory"""
    app = Flask(
        __name__,
        template_folder=str(Path(__file__).parent.parent / "templates"),
        static_folder=str(Path(__file__).parent.parent / "static"),
    )
    app.config.from_object(config_class)

    # 데이터베이스 초기화
    init_db()

    # 블루프린트 등록
    from app.routes.main import main_bp
    app.register_blueprint(main_bp)

    return app