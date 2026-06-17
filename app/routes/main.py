"""메인 라우트 모듈"""
import traceback
from datetime import datetime

import requests
from flask import Blueprint, request, jsonify, render_template

from app.models import search_knowledge
from app.services.gemini import call_gemini_with_text, call_gemini_with_image

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    return render_template("index.html")


@main_bp.route("/api/solve", methods=["POST"])
def solve():
    try:
        # ── 요청 파라미터 수신 ──
        text_query = request.form.get("query", "").strip()
        image_file = request.files.get("image")
        sections = request.form.get("sections", "all")
        difficulty = request.form.get("difficulty", "고2")

        print(f"📥 [POST /api/solve] query='{text_query[:50] if text_query else ''}' image={'✓' if image_file and image_file.filename else '✗'} sections={sections} difficulty={difficulty}")

        # 1) 이미지 처리
        image_bytes = None
        if image_file and image_file.filename:
            image_bytes = image_file.read()
            print(f"   이미지 바이트 수: {len(image_bytes)} bytes")
            print(f"   이미지 파일명: {image_file.filename}")

        # 2) SQLite3 컨텍스트 검색
        search_query = text_query if text_query else "수학"
        context = search_knowledge(search_query)
        print(f"   컨텍스트 검색 결과: {len(context)}건")

        # 3) Gemini 호출
        debug_info = {}
        if image_bytes:
            print("   → Gemini Vision API 호출 (이미지 + 텍스트)")
            gemini_response, debug_info = call_gemini_with_image(image_bytes, text_query)
        elif text_query:
            print("   → Gemini Text API 호출 (텍스트 전용)")
            result = call_gemini_with_text(text_query, context, sections=sections, difficulty=difficulty)
            gemini_response = result["text"]
            debug_info = result.get("debug", {})
        else:
            print("   ⛔ 질문/이미지 없음 → 400 반환")
            return jsonify({"error": "질문 또는 이미지를 입력해 주세요."}), 400

        print(f"   ✅ Gemini 응답 수신 완료 (길이: {len(gemini_response)})")

        return jsonify({
            "answer": gemini_response,
            "context_used": context,
            "debug": debug_info,
            "timestamp": datetime.now().isoformat()
        })

    except requests.exceptions.Timeout as e:
        error_msg = "Gemini API 응답 시간 초과. 잠시 후 다시 시도해 주세요."
        print(f"🚨 백엔드 에러 발생: {error_msg} | {str(e)}")
        return jsonify({"error": error_msg}), 504
    except requests.exceptions.RequestException as e:
        error_msg = f"API 호출 오류: {str(e)}"
        print(f"🚨 백엔드 에러 발생: {error_msg}")
        return jsonify({"error": error_msg}), 502
    except Exception as e:
        error_msg = f"서버 내부 오류: {str(e)}"
        print(f"🚨 백엔드 에러 발생: {error_msg}")
        traceback.print_exc()
        return jsonify({"error": error_msg}), 500