import os
import json
import sqlite3
import base64
import io
import re
from datetime import datetime
from pathlib import Path

from flask import Flask, request, jsonify, render_template
from dotenv import load_dotenv
import requests
from PIL import Image

load_dotenv()

app = Flask(__name__, template_folder=str(Path(__file__).parent.parent / "templates"))

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_VISION_URL = (
    f"https://generativelanguage.googleapis.com/v1beta/models/"
    f"gemini-1.5-flash:generateContent?key={GEMINI_API_KEY}"
)

# ──────────────────────────────────────────────
# SQLite3 로컬 저장소 (문제/풀이 캐시)
# ──────────────────────────────────────────────
DB_PATH = Path(__file__).parent / "math_knowledge.db"


def init_db():
    conn = sqlite3.connect(str(DB_PATH))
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
    """SQLite3 FTS-like 검색 (LIKE 기반)"""
    conn = sqlite3.connect(str(DB_PATH))
    c = conn.cursor()
    rows = c.execute(
        "SELECT topic, hint, solution, similar_problems FROM knowledge "
        "WHERE topic LIKE ? OR hint LIKE ? OR solution LIKE ? LIMIT 3",
        (f"%{query}%", f"%{query}%", f"%{query}%")
    ).fetchall()
    conn.close()
    return [{"topic": r[0], "hint": r[1], "solution": r[2], "similar_problems": r[3]} for r in rows]


# ──────────────────────────────────────────────
# 구글 Gemini API 호출
# ──────────────────────────────────────────────
SYSTEM_PROMPT = """당신은 Top-Level 수학 튜터입니다. 모든 답변은 아래 3단계 형식을 정확히 따라야 합니다.

[출력 형식 - 반드시 이 구조를 지킬 것]
---

### 📌 1단계: 3단 힌트 (Hints)

1. **첫 번째 힌트**: 문제의 핵심 개념이나 공식을 상기시킵니다.
2. **두 번째 힌트**: 문제에 적용할 전략적 접근법을 제시합니다.
3. **세 번째 힌트**: 구체적인 계산 또는 증명의 방향을 안내합니다.

### 📝 2단계: 다중 풀이법 (2가지 방법)

#### **방법 1: [방법 이름]**
\[
\text{풀이 과정을 LaTeX로 상세히 표기}
\]

#### **방법 2: [방법 이름]**
\[
\text{다른 접근법의 풀이 과정을 LaTeX로 상세히 표기}
\]

### 🎯 3단계: 쌍둥이 유형 문제 3개

1. **문제 1**: [문제 본문]  
   \[정답: \text{LaTeX 수식}\]
2. **문제 2**: [문제 본문]  
   \[정답: \text{LaTeX 수식}\]
3. **문제 3**: [문제 본문]  
   \[정답: \text{LaTeX 수식}\]

---

[중요 규칙]
- 모든 수학 기호는 반드시 표준 LaTeX를 사용하세요. (인라인: \\(...\\), 디스플레이: \\[...\\])
- 한글과 수식이 섞일 때 가독성을 최우선으로 합니다.
- 풀이 과정을 논리적 단계로 나누어 상세히 설명하세요.
- 3단계의 쌍둥이 문제는 원본 문제와 유형은 같지만 숫자나 조건이 다른 변형 문제여야 합니다.
"""


def call_gemini_with_text(text: str, context: list = None) -> str:
    """텍스트 질문 → Gemini API 호출"""
    context_str = ""
    if context:
        context_str = "\n[참고 자료]\n" + json.dumps(context, ensure_ascii=False, indent=2)
    
    payload = {
        "contents": [{
            "parts": [{
                "text": f"{SYSTEM_PROMPT}\n\n[사용자 질문]\n{text}\n{context_str}"
            }]
        }],
        "generationConfig": {
            "temperature": 0.4,
            "topP": 0.95,
            "maxOutputTokens": 4096
        }
    }
    
    resp = requests.post(GEMINI_VISION_URL, json=payload, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    
    try:
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError):
        return f"Gemini API 오류: {json.dumps(data, ensure_ascii=False, indent=2)}"


def call_gemini_with_image(image_bytes: bytes, text: str = "") -> str:
    """이미지(사진 속 수식) → Gemini Vision API"""
    encoded = base64.b64encode(image_bytes).decode("utf-8")
    
    prompt_text = f"{SYSTEM_PROMPT}\n\n[사용자 요청]\n{text if text else '이 이미지 속의 수학 문제를 읽고 풀이해 주세요.'}"
    
    payload = {
        "contents": [{
            "parts": [
                {"text": prompt_text},
                {
                    "inline_data": {
                        "mime_type": "image/jpeg",
                        "data": encoded
                    }
                }
            ]
        }],
        "generationConfig": {
            "temperature": 0.4,
            "topP": 0.95,
            "maxOutputTokens": 4096
        }
    }
    
    resp = requests.post(GEMINI_VISION_URL, json=payload, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    
    try:
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError):
        return f"Gemini Vision API 오류: {json.dumps(data, ensure_ascii=False, indent=2)}"


def extract_topic_from_text(text: str) -> str:
    """질문에서 주제 키워드 추출 (간단한 규칙 기반)"""
    keywords = {
        "이차방정식": ["이차방정식", "2차방정식", "quadratic"],
        "삼각함수": ["삼각함수", "sin", "cos", "tan", "cosθ", "sinθ"],
        "미분": ["미분", "도함수", "derivative", "접선"],
        "적분": ["적분", "integral", "∫", "부정적분", "정적분"],
        "행렬": ["행렬", "matrix", "determinant"],
        "확률": ["확률", "probability", "경우의 수", "순열", "조합"],
        "통계": ["통계", "statistics", "평균", "분산", "표준편차"],
        "로그": ["로그", "log", "ln", "지수"],
        "극한": ["극한", "limit", "lim"],
        "벡터": ["벡터", "vector", "내적", "외적"],
    }
    
    for topic, kws in keywords.items():
        for kw in kws:
            if kw in text.lower():
                return topic
    return "일반수학"


# ──────────────────────────────────────────────
# Flask 라우트
# ──────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/solve", methods=["POST"])
def solve():
    try:
        text_query = request.form.get("query", "").strip()
        image_file = request.files.get("image")
        
        # 1) 이미지 처리
        image_bytes = None
        if image_file and image_file.filename:
            image_bytes = image_file.read()
        
        # 2) SQLite3 컨텍스트 검색
        search_query = text_query if text_query else "수학"
        context = search_knowledge(search_query)
        
        # 3) Gemini 호출
        if image_bytes:
            # 이미지 우선 처리 (Vision)
            gemini_response = call_gemini_with_image(image_bytes, text_query)
        elif text_query:
            gemini_response = call_gemini_with_text(text_query, context)
        else:
            return jsonify({"error": "질문 또는 이미지를 입력해 주세요."}), 400
        
        return jsonify({
            "answer": gemini_response,
            "context_used": context,
            "timestamp": datetime.now().isoformat()
        })
    
    except requests.exceptions.Timeout:
        return jsonify({"error": "Gemini API 응답 시간 초과. 잠시 후 다시 시도해 주세요."}), 504
    except requests.exceptions.RequestException as e:
        return jsonify({"error": f"API 호출 오류: {str(e)}"}), 502
    except Exception as e:
        return jsonify({"error": f"서버 내부 오류: {str(e)}"}), 500


# ──────────────────────────────────────────────
# 진입점
# ──────────────────────────────────────────────
if __name__ != "__main__":
    # Gunicorn 등 WSGI 서버용 - 앱 로딩 시 DB 초기화
    init_db()

if __name__ == "__main__":
    init_db()
    port = int(os.getenv("PORT", 10000))
    app.run(host="0.0.0.0", port=port, debug=True)