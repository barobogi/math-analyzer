"""유틸리티 함수 모음"""


def extract_topic_from_text(text: str) -> str:
    """질문에서 주제 키워드 추출 (규칙 기반)"""
    text_lower = text.lower()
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
            if kw in text_lower:
                return topic
    return "일반수학"