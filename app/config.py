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
        """Gemini API 호출에 필요한 헤더 반환
        - Gemini API는 API 키를 x-goog-api-key 헤더로 전달 (AIza, AQ 모두 동일)
        - Authorization: Bearer는 OAuth2 토큰용이므로 사용 불가
        """
        api_key = os.getenv("GEMINI_API_KEY", "")
        headers = {"Content-Type": "application/json"}
        headers["x-goog-api-key"] = api_key
        return headers

    # Database: /tmp is the only writable path on Vercel serverless
    DB_PATH = Path(os.getenv("DB_PATH", str(Path(__file__).parent.parent / "src" / "math_knowledge.db")))