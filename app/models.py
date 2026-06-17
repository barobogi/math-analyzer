"""데이터베이스 모델 및 쿼리 함수"""
import sqlite3
from pathlib import Path

from app.config import Config


def get_connection() -> sqlite3.Connection:
    """데이터베이스 연결 생성"""
    conn = sqlite3.connect(str(Config.DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """SQLite3 데이터베이스 초기화 및 시드 데이터 삽입"""
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS knowledge (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            hint TEXT,
            solution TEXT,
            similar_problems TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)
    # 기본 수학 단서 시드
    seed_data = [
        ("이차방정식", "ax² + bx + c = 0 꼴에서 근의 공식 x = (-b ± √(b²-4ac)) / 2a 활용",
         "판별식 D = b² - 4ac의 부호에 따라 근의 개수가 결정된다.",
         "문제1: x² - 5x + 6 = 0 → x=2,3 | 문제2: x² + 2x - 3 = 0 → x=1,-3 | 문제3: 2x² - 4x + 2 = 0 → x=1(중근)"),
        ("삼각함수", "sin²θ + cos²θ = 1, 덧셈정리 sin(α±β) = sinα cosβ ± cosα sinβ",
         "cos²θ = 1 - sin²θ, sin2θ = 2 sinθ cosθ 로 변형 가능",
         "문제1: sin30° + cos60° = 1 | 문제2: sin²45° + cos²45° = 1 | 문제3: sin60° cos30° + cos60° sin30° = 1"),
        ("미분계수", "f'(a) = lim_{h→0} (f(a+h)-f(a))/h, 접선의 방정식 y - f(a) = f'(a)(x - a)",
         "도함수의 공식: (xⁿ)' = nxⁿ⁻¹, (sin x)' = cos x, (cos x)' = -sin x",
         "문제1: f(x)=x³+2x, f'(1)=5 | 문제2: f(x)=sin2x, f'(π/4)=0 | 문제3: f(x)=eˣ+x², f'(0)=1"),
    ]
    c.executemany(
        "INSERT OR IGNORE INTO knowledge (topic, hint, solution, similar_problems) VALUES (?, ?, ?, ?)",
        seed_data
    )
    conn.commit()
    conn.close()


def search_knowledge(query: str) -> list:
    """SQLite3 LIKE 기반 검색"""
    conn = get_connection()
    c = conn.cursor()
    rows = c.execute(
        "SELECT topic, hint, solution, similar_problems FROM knowledge "
        "WHERE topic LIKE ? OR hint LIKE ? OR solution LIKE ? LIMIT 3",
        (f"%{query}%", f"%{query}%", f"%{query}%")
    ).fetchall()
    conn.close()
    return [{"topic": r["topic"], "hint": r["hint"],
             "solution": r["solution"],
             "similar_problems": r["similar_problems"]} for r in rows]