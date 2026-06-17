"""Gemini API 서비스 모듈"""
import json
import base64
import re

import requests

from app.config import Config
from app.models import search_knowledge
from app.utils import extract_topic_from_text


def _build_system_prompt(selected_sections: list, difficulty: str) -> str:
    """선택된 섹션과 난이도에 맞는 시스템 프롬프트 동적 생성
    - 기존 static SYSTEM_PROMPT + section_map 충돌 문제 해결
    - Gemini가 요청된 섹션만 정확히 생성하도록 명시
    """
    section_parts = []

    if "hints" in selected_sections:
        section_parts.append(
            "## 섹션 1: 3단 힌트\n"
            "1. 첫 번째 힌트 - 핵심 개념/공식 (가장 쉬운 힌트)\n"
            "2. 두 번째 힌트 - 풀이 전략 및 접근 방향\n"
            "3. 세 번째 힌트 - 구체적인 계산 방향 (가장 구체적인 힌트)"
        )

    if "solutions" in selected_sections:
        section_parts.append(
            "## 섹션 2: 2가지 풀이법\n"
            "방법 1: [풀이법 이름] - 단계별 풀이 (LaTeX 수식 포함)\n"
            "방법 2: [다른 풀이법] - 단계별 풀이 (LaTeX 수식 포함)"
        )

    if "similar" in selected_sections:
        section_parts.append(
            "## 섹션 3: 쌍둥이 유형 문제 3개\n"
            "1. 문제: (숫자/조건만 변형한 유사 문제) / 정답: \\(...\\)\n"
            "2. 문제: (숫자/조건만 변형한 유사 문제) / 정답: \\(...\\)\n"
            "3. 문제: (숫자/조건만 변형한 유사 문제) / 정답: \\(...\\)"
        )

    sections_text = "\n\n".join(section_parts)

    return (
        f"당신은 최고 수준의 수학 선생님입니다. 반드시 한국어로만 답변하세요.\n\n"
        f"[난이도: {difficulty}]\n"
        f"- 모든 설명과 풀이는 {difficulty} 수준에 맞게 작성하세요.\n"
        f"- 유사 문제는 {difficulty} 교육과정/시험 난이도로 출제하세요.\n\n"
        f"[응답 형식 - 아래 섹션만 작성, 다른 섹션 절대 추가 금지]\n\n"
        f"{sections_text}\n\n"
        f"[LaTeX 규칙 - 반드시 준수]\n"
        f"- 인라인 수식: \\(...\\) 사용 (예: \\(x^2 + 1\\))\n"
        f"- 디스플레이 수식: \\[...\\] 사용 (예: \\[x = \\frac{{-b \\pm \\sqrt{{b^2-4ac}}}}{{2a}}\\])\n"
        f"- $ 또는 $$ 기호 절대 사용 금지\n"
    )


def _build_fallback_response(text: str, context: list = None) -> str:
    """Gemini API 할당량 초과(429) 시 로컬 DB 기반 fallback 응답 생성"""
    topic = extract_topic_from_text(text) if text else "일반수학"
    if not context:
        context = search_knowledge(topic)

    if context:
        entry = context[0]
        return (
            f"### 힌트\n**{entry['topic']}** 관련 문제로 보입니다.\n\n"
            f"> {entry['hint']}\n\n"
            f"### 풀이 참고\n{entry['solution']}\n\n"
            f"### 유사 문제\n{entry['similar_problems']}\n\n"
            f"---\n"
            f"⚠️ **Gemini API 무료 할당량이 초과되어 로컬 캐시 데이터로 응답합니다.**  \n"
            f"할당량은 매일 초기화됩니다. 잠시 후 다시 시도해 주세요."
        )
    else:
        return (
            f"### 힌트\n죄송합니다. 현재 Gemini API의 일일 무료 할당량이 초과되었습니다.\n\n"
            f"### 대처 방법\n"
            f"1. **시간을 두고 다시 시도** — 할당량은 24시간 주기로 초기화됩니다.\n"
            f"2. **Google AI Studio에서 새 API 키 발급**\n"
            f"3. **Google Cloud Console에서 결제 활성화** — 유료 전환 시 할당량 제한 해제\n\n"
            f"---\n**문의 주제:** {text if text else '(이미지 업로드)'}"
        )


def _convert_latex_delimiters(text: str) -> str:
    """Gemini 응답에서 $ → \\(, $$ → \\[ 로 변환 (MathJax 호환, 안전망)
    프롬프트에서 $ 사용 금지를 명시했지만, 모델이 무시할 경우 대비
    """
    text = re.sub(r'\$\$(.+?)\$\$', r'\\[\1\\]', text, flags=re.DOTALL)
    text = re.sub(r'\$(.+?)\$', r'\\(\1\\)', text)
    return text


def _parse_sections(sections: str) -> list:
    """sections 파라미터 → 유효한 섹션 리스트로 변환"""
    valid = {"hints", "solutions", "similar"}
    if not sections or sections == "all":
        return ["hints", "solutions", "similar"]
    parsed = [s.strip() for s in sections.split(",") if s.strip() in valid]
    return parsed if parsed else ["hints", "solutions", "similar"]


def call_gemini_with_text(text: str, context: list = None,
                          sections: str = "all", difficulty: str = "고2") -> dict:
    """텍스트 질문 → Gemini API 호출
    Returns: {"text": str, "debug": dict}
    """
    debug = {"type": "text", "status": "pending", "finish_reason": "", "length": 0, "is_fallback": False}

    selected_sections = _parse_sections(sections)
    system_prompt = _build_system_prompt(selected_sections, difficulty)

    context_str = ""
    if context:
        context_str = "\n\n[참고 자료]\n" + json.dumps(context, ensure_ascii=False, indent=2)

    prompt = f"{system_prompt}\n\n[사용자 질문]\n{text}{context_str}"

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.3,
            "topP": 0.95,
            "maxOutputTokens": 8192
        }
    }

    try:
        url = Config.get_gemini_url()
        headers = Config.get_gemini_headers()
        print(f"   [DEBUG] Gemini API call (sections={selected_sections}, difficulty={difficulty})")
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
        raw = raw.replace('﻿', '')  # BOM 제거 - latin-1 인코딩 에러 방지
        converted = _convert_latex_delimiters(raw)

        debug["status"] = "success"
        debug["finish_reason"] = finish_reason
        debug["length"] = len(raw)
        debug["converted_length"] = len(converted)
        debug["dollar_pairs_converted"] = raw.count("$") // 2

        print(f"   [DEBUG] finishReason={finish_reason}, length={len(raw)}")

        return {"text": converted, "debug": debug}

    except requests.exceptions.RequestException as e:
        if "429" in str(e) or "503" in str(e):
            print("   [WARN] Gemini API service error -> fallback")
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
    if image_bytes[:4] == b'\x89PNG' or image_bytes[:4] == b'\x89\x50\x4E\x47':
        return "image/png"
    elif image_bytes[:2] == b'\xFF\xD8':
        return "image/jpeg"
    elif image_bytes[:4] == b'RIFF' and image_bytes[8:12] == b'WEBP':
        return "image/webp"
    elif image_bytes[:4] == b'GIF8':
        return "image/gif"
    elif image_bytes[:2] == b'BM':
        return "image/bmp"
    else:
        return "image/jpeg"


def call_gemini_with_image(image_bytes: bytes, text: str = "",
                           sections: str = "all", difficulty: str = "고2") -> tuple:
    """이미지(사진 속 수식) → Gemini Vision API (sections/difficulty 지원)"""
    debug = {"type": "image", "status": "pending", "is_fallback": False}

    selected_sections = _parse_sections(sections)
    system_prompt = _build_system_prompt(selected_sections, difficulty)

    encoded = base64.b64encode(image_bytes).decode("utf-8")
    mime_type = _detect_mime_type(image_bytes)

    prompt_text = (
        f"{system_prompt}\n\n[사용자 요청]\n"
        f"{text if text else '이 이미지 속의 수학 문제를 읽고 풀이해 주세요.'}"
    )

    payload = {
        "contents": [{
            "parts": [
                {"text": prompt_text},
                {"inline_data": {"mime_type": mime_type, "data": encoded}}
            ]
        }],
        "generationConfig": {
            "temperature": 0.3,
            "topP": 0.95,
            "maxOutputTokens": 8192
        }
    }

    try:
        url = Config.get_gemini_url()
        headers = Config.get_gemini_headers()
        print(f"   [DEBUG] Gemini Vision API call (sections={selected_sections}, difficulty={difficulty})")
        resp = requests.post(url, json=payload, headers=headers, timeout=60)
        if resp.status_code == 429:
            print("   [WARN] Gemini Vision API 429 -> fallback")
            debug["status"] = "fallback_429"
            debug["is_fallback"] = True
            return _build_fallback_response(text), debug
        if resp.status_code == 503:
            print("   [WARN] Gemini Vision API 503 -> fallback")
            debug["status"] = "fallback_503"
            debug["is_fallback"] = True
            return _build_fallback_response(text), debug
        resp.raise_for_status()
        data = resp.json()

        try:
            raw = data["candidates"][0]["content"]["parts"][0]["text"]
            raw = raw.replace('﻿', '')  # BOM 제거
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
