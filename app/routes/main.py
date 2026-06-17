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
        text_query = request.form.get("query", "").strip()
        image_file = request.files.get("image")
        sections = request.form.get("sections", "all")
        difficulty = request.form.get("difficulty", "고2")

        has_image = bool(image_file and image_file.filename)
        print(f"[POST /api/solve] query='{text_query[:50] if text_query else ''}' image={'Y' if has_image else 'N'} sections={sections} difficulty={difficulty}")

        image_bytes = None
        if has_image:
            image_bytes = image_file.read()
            print(f"   image bytes: {len(image_bytes)}, filename: {image_file.filename}")

        search_query = text_query if text_query else "수학"
        context = search_knowledge(search_query)
        print(f"   context hits: {len(context)}")

        debug_info = {}
        if image_bytes:
            print("   -> Gemini Vision API")
            gemini_response, debug_info = call_gemini_with_image(image_bytes, text_query, sections=sections, difficulty=difficulty)
        elif text_query:
            print("   -> Gemini Text API")
            result = call_gemini_with_text(text_query, context, sections=sections, difficulty=difficulty)
            gemini_response = result["text"]
            debug_info = result.get("debug", {})
        else:
            return jsonify({"error": "질문 또는 이미지를 입력해 주세요."}), 400

        print(f"   response length: {len(gemini_response)}")

        return jsonify({
            "answer": gemini_response,
            "context_used": context,
            "debug": debug_info,
            "timestamp": datetime.now().isoformat()
        })

    except requests.exceptions.Timeout as e:
        error_msg = "Gemini API 응답 시간 초과. 잠시 후 다시 시도해 주세요."
        print(f"[ERROR] timeout: {error_msg} | {str(e)}")
        return jsonify({"error": error_msg}), 504
    except requests.exceptions.RequestException as e:
        error_msg = f"API 호출 오류: {str(e)}"
        print(f"[ERROR] request: {error_msg}")
        return jsonify({"error": error_msg}), 502
    except Exception as e:
        error_msg = f"서버 내부 오류: {str(e)}"
        print(f"[ERROR] internal: {error_msg}")
        traceback.print_exc()
        return jsonify({"error": error_msg}), 500
