"""Gemini API 서비스 모듈"""
import json
import base64
import re
from datetime import datetime

import requests

from app.config import Config
from app.models import search_knowledge
from app.utils import extract_topic_from_text

SYSTEM_PROMPT = """You are a top-level math tutor. Always respond in Korean with exactly this 3-section structure. Never skip any section.

## Section 1: 3 Hints (3단 힌트)
1. First hint - key concept or formula
2. Second hint - strategic approach
3. Third hint - specific calculation direction

## Section 2: 2 Solution Methods (2가지 풀이법)
Method 1: [method name] with LaTeX
Method 2: [method name] with LaTeX

## Section 3: 3 Similar Problems (쌍둥이 문제)
Problem 1 with answer in LaTeX
Problem 2 with answer in LaTeX
Problem 3 with answer in LaTeX

Rules:
- Use LaTeX with \(...\) for inline and \[...\] for display math
- All 3 sections MUST be present and complete
- Write everything in Korean
- Similar problems must vary numbers/conditions only
"""


def _build_fallback_response(text: str, context: list = None) -> str:
    """Gemini API 할당량 초과(429) 시 로컬 DB 기반 fallback 응답 생성"""
    topic = extract_topic_from_text(text) if text else "일반수학"
    if not context:
        context = search_knowledge(topic)

    if context:
        entry = context[0]
        fallback = f"""### 📌 힌트
**{entry['topic']}** 관련 문제로 보입니다.

> {entry['hint']}

### 📝 풀이 참고
{entry['solution']}

### 🎯 유사 문제
{entry['similar_problems']}

---
⚠️ **Gemini API 무료 할당량이 초과되어 로컬 캐시 데이터로 응답합니다.**  
할당량은 매일 초기화됩니다. 잠시 후 다시 시도해 주세요.
"""
    else:
        fallback = f"""### 📌 힌트
죄송합니다. 현재 Gemini API의 일일 무료 할당량이 초과되었습니다.

### 📝 대처 방법
1. ⏱️ **시간을 두고 다시 시도** — 할당량은 24시간 주기로 초기화됩니다.
2. 🔑 **Google AI Studio에서 새 API 키 발급** (https://aistudio.google.com/app/apikey)
3. 💳 **Google Cloud Console에서 결제 활성화** — 유료 전환 시 할당량 제한이 해제됩니다.

---
**문의 주제:** {text if text else '(이미지 업로드)'}
"""
    return fallback


def _convert_latex_delimiters(text: str) -> str:
    """Gemini 응답에서 $ → \(, $$ → \[ 로 변환 (MathJax 호환)"""
    # $$...$$ (디스플레이 수식) → \[...\]
    text = re.sub(r'\$\$(.+?)\$\$', r'\\[\1\\]', text, flags=re.DOTALL)
    # $...$ (인라인 수식) → \(...\)
    text = re.sub(r'\$(.+?)\$', r'\\(\1\\)', text)
    return text


def call_gemini_with_text(text: str, context: list = None,
                          sections: str = "all", difficulty: str = "고2") -> dict:
    """텍스트 질문 → Gemini API 호출
    Returns: {"text": str, "debug": dict}
    """
    debug = {"type": "text", "status": "pending", "finish_reason": "", "length": 0, "is_fallback": False}

    # 섹션 구성
    section_map = {
        "hints": "### 📌 1단계: 3단 힌트 (Hints)\n1. **첫 번째 힌트**: ...\n2. **두 번째 힌트**: ...\n3. **세 번째 힌트**: ...",
        "solutions": "### 📝 2단계: 다중 풀이법 (2가지 방법)\n#### **방법 1**: ...\n#### **방법 2**: ...",
        "similar": "### 🎯 3단계: 쌍둥이 유형 문제 3개\n1. **문제 1**: ...\n2. **문제 2**: ...\n3. **문제 3**: ...",
    }
    if not sections or sections == "all":
        selected_sections = list(section_map.keys())
    else:
        selected_sections = [s.strip() for s in sections.split(",") if s.strip() in section_map]

    context_str = ""
    if context:
        context_str = "\n[참고 자료]\n" + json.dumps(context, ensure_ascii=False, indent=2)

    section_prompt = "\n\n".join([section_map[s] for s in selected_sections])

    prompt = f"""{SYSTEM_PROMPT}

[난이도 설정: {difficulty}]
- 힌트와 풀이는 {difficulty} 수준에 맞게 설명
- 유사 문제는 {difficulty} 교육과정/시험 난이도로 출제

[요청할 섹션]
{section_prompt}

[사용자 질문]
{text}
{context_str}"""

    payload = {
        "contents": [{
            "parts": [{"text": prompt}]
        }],
        "generationConfig": {
            "temperature": 0.4,
            "topP": 0.95,
            "maxOutputTokens": 8192
        }
    }

    try:
        url = Config.get_gemini_url()
        headers = Config.get_gemini_headers()
        print(f"   [DEBUG] Gemini API call start (sections: {selected_sections}, difficulty: {difficulty})")
        resp = requests.post(url, json=payload, headers=headers, timeout=60)
        if resp.status_code == 429:
            print("   [WARN] Gemini API 429 quota exceeded -> fallback")
            debug["status"] = "fallback_429"
            debug["is_fallback"] = True
            return {"text": _build_fallback_response(text, context), "debug": debug}
        if resp.status_code == 503:
            print("   [WARN] Gemini API 503 unavailable -> fallback")
            debug["status"] = "fallback_503"
            debug["is_fallback"] = True
            return {"text": _build_fallback_response(text, context), "debug": debug}
        resp.raise_for_status()
        data = resp.json()

        candidate = data["candidates"][0]
        finish_reason = candidate.get("finishReason", "UNKNOWN")
        raw = candidate["content"]["parts"][0]["text"]
        converted = _convert_latex_delimiters(raw)

        debug["status"] = "success"
        debug["finish_reason"] = finish_reason
        debug["length"] = len(raw)
        debug["converted_length"] = len(converted)

        # 변환 통계
        dollar_count = raw.count("$") // 2
        debug["dollar_pairs_converted"] = dollar_count

        print(f"   [DEBUG] finishReason={finish_reason}")
        print(f"   [DEBUG] response length: {len(raw)}")
        print(f"   [DEBUG] dollar pairs converted: {dollar_count}")
        print(f"   [DEBUG] sections: {selected_sections}")

        return {"text": converted, "debug": debug}

    except requests.exceptions.RequestException as e:
        if "429" in str(e) or "503" in str(e):
            print(f"   [WARN] Gemini API service error -> fallback")
            debug["status"] = "fallback_503"
            debug["is_fallback"] = True
            return {"text": _build_fallback_response(text, context), "debug": debug}
        debug["status"] = f"error: {str(e)}"
        raise
    except Exception as e:
        debug["status"] = f"error: {str(e)}"
        return {"text": f"서버 내부 오류: {str(e)}", "debug": debug}


def _detect_mime_type(image_bytes: bytes) -> str:
    """이미지 바이트에서 MIME 타입 감지"""
    if image_bytes[:4] == b'\x89PNG':
        return "image/png"
    elif image_bytes[:2] == b'\xFF\xD8':
        return "image/jpeg"
    elif image_bytes[:4] == b'RIFF' and image_bytes[8:12] == b'WEBP':
        return "image/webp"
    elif image_bytes[:4] == b'GIF8':
        return "image/gif"
    elif image_bytes[:4] == b'\x89\x50\x4E\x47':
        return "image/png"
    elif image_bytes[:2] == b'BM':
        return "image/bmp"
    else:
        # 기본값: JPEG
        return "image/jpeg"


def call_gemini_with_image(image_bytes: bytes, text: str = "") -> str:
    """이미지(사진 속 수식) → Gemini Vision API (503 fallback 포함)"""
    debug = {"type": "image", "status": "pending", "is_fallback": False}
    encoded = base64.b64encode(image_bytes).decode("utf-8")
    mime_type = _detect_mime_type(image_bytes)

    prompt_text = (
        f"{SYSTEM_PROMPT}\n\n[사용자 요청]\n"
        f"{text if text else '이 이미지 속의 수학 문제를 읽고 풀이해 주세요.'}"
    )

    payload = {
        "contents": [{
            "parts": [
                {"text": prompt_text},
                {
                    "inline_data": {
                        "mime_type": mime_type,
                        "data": encoded
                    }
                }
            ]
        }],
        "generationConfig": {
            "temperature": 0.4,
            "topP": 0.95,
            "maxOutputTokens": 8192
        }
    }

    try:
        url = Config.get_gemini_url()
        headers = Config.get_gemini_headers()
        resp = requests.post(url, json=payload, headers=headers, timeout=60)
        if resp.status_code == 429:
            print("   [WARN] Gemini Vision API 429 quota exceeded -> fallback")
            debug["status"] = "fallback_429"
            debug["is_fallback"] = True
            return _build_fallback_response(text), debug
        if resp.status_code == 503:
            print("   [WARN] Gemini Vision API 503 unavailable -> fallback")
            debug["status"] = "fallback_503"
            debug["is_fallback"] = True
            return _build_fallback_response(text), debug
        resp.raise_for_status()
        data = resp.json()

        try:
            raw = data["candidates"][0]["content"]["parts"][0]["text"]
            converted = _convert_latex_delimiters(raw)
            debug["status"] = "success"
            debug["length"] = len(raw)
            return converted, debug
        except (KeyError, IndexError):
            debug["status"] = "error"
            return f"Gemini Vision API 오류: {json.dumps(data, ensure_ascii=False, indent=2)}", debug
    except requests.exceptions.RequestException as e:
        if "429" in str(e) or "503" in str(e):
            print("   [WARN] Gemini Vision API service error -> fallback")
            debug["status"] = "fallback_503"
            debug["is_fallback"] = True
            return _build_fallback_response(text), debug
        debug["status"] = f"error: {str(e)}"
        raise
    except Exception as e:
        debug["status"] = f"error: {str(e)}"
        return f"서버 내부 오류: {str(e)}", debug