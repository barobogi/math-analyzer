import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


class Config:
    """애플리케이션 설정"""
    SECRET_KEY = os.getenv("SECRET_KEY", "math-master-secret-key-change-in-production")
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    PORT = int(os.getenv("PORT", 10000))
    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    @staticmethod
    def get_gemini_url() -> str:
        """Gemini API 엔드포인트 URL 반환 (쿼리 파라미터 없이)"""
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        return (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent"
        )

    @staticmethod
    def get_gemini_headers() -> dict:
        api_key = os.getenv("GEMINI_API_KEY", "")
        if not api_key:
            raise ValueError("GEMINI_API_KEY 환경 변수가 설정되지 않았습니다.")
        return {"Content-Type": "application/json", "x-goog-api-key": api_key}

    # Database: /tmp is the only writable path on Vercel serverless
    DB_PATH = Path(os.getenv("DB_PATH", str(Path(__file__).parent.parent / "src" / "math_knowledge.db")))