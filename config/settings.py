# -*- coding: utf-8 -*-
"""
웹소설 생성기 설정 파일
"""
import os
from typing import Dict

# API 키 설정
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")

# 모델 설정 - 웹소설 전문 AI
MODEL_PROVIDERS = {
    "anthropic": {
        "Claude 최고성능 (창의적 글쓰기) 🎨": "claude-opus-4-1-20250805",
        "Claude 고성능 (논리적 글쓰기) ⚡": "claude-sonnet-4-20250514",
        "Claude 일반 (빠른 작성) 💨": "claude-3-7-sonnet-latest"
    },
    "openai": {
        "GPT-4.1 (구조적 웹소설) 🔥": "gpt-4.1"
    },
    "google": {
        "Gemini 2.5 Pro (실험적 스타일) 💎": "gemini-2.5-pro"
    }
}

# 통합 모델 옵션 (UI용)
MODEL_OPTIONS = {}
for provider, models in MODEL_PROVIDERS.items():
    for name, model_id in models.items():
        MODEL_OPTIONS[f"[{provider.upper()}] {name}"] = f"{provider}:{model_id}"

DEFAULT_MODEL = "anthropic:claude-opus-4-1-20250805"

# 시리즈 기본 총 회차 (장기 플롯 기준)
SERIES_TOTAL_CHAPTERS = 200

# 온도 설정
TEMPERATURE_SETTINGS: Dict[str, float] = {
    # Strict 프로파일 (md 프롬프트 준수 강화)
    "concept_refiner": 0.5,
    "world_builder": 0.5,
    "character_designer": 0.5,
    "long_plot_planner": 0.2,
    "episode_planner": 0.35,
    "scene_designer": 0.5,
    "pacing_controller": 0.4,
    "chapter_writer": 0.5,
    "continuity_checker": 0.2,
    "setting_guard": 0.1,
    "format_checker": 0.1,
    "foreshadowing_manager": 0.3,
    # 댓글 계열 (현재 비활성)
    "reader_reviewer_cold": 0.5,
    "reader_reviewer_generous": 0.7,
    "reader_reviewer_backseat": 0.5,
    "reader_reviewer_writing": 0.5,
    "reader_reviewer_character": 0.5,
    "reader_reviewer_setting": 0.5,
    "reader_reviewer_emotional": 0.6,
    "reader_reviewer_pace": 0.4,
    "reader_reviewer_cliche": 0.4,
    "reader_reviewer_simple": 0.5,
    "comment_collector_integrated": 0.6,
    "chapter_summarizer": 0.2,
    "orchestrator": 0.2,
    # 메타데이터(제목/소개) 전용
    "metadata_generator": 0.2,
}

# 단계 정보
STEP_TITLES = [
    ("컨셉 정리", "Concept Refiner"),
    ("세계관 설계", "World Builder"),
    ("캐릭터 설계", "Character Designer"),
    ("장기 플롯 구상", "Long-Plot Planner"),
    ("에피소드 계획", "Episode Planner"),
    ("장면 설계", "Scene Designer"),
    ("템포 조절", "Pacing Controller"),
    ("회차 작성", "Chapter Writer"),
    ("연결성 검사", "Continuity Checker"),
    ("설정 검사", "Setting Guard"),
    ("포맷 검사", "Format Checker"),
    ("복선 관리", "Foreshadowing Manager"),
    ("댓글 수집", "Comment Collection"),
    ("댓글 분석", "Comment Analysis"),
    ("댓글 선정", "Comment Selection"),
    ("통합 검토", "Orchestrator"),
]

# 예상 소요 시간 (초)
BASE_ESTIMATED_TIMES = [
    3,   # 0. 컨셉 정리
    3,   # 1. 세계관 설계
    5,   # 2. 캐릭터 설계
    5,   # 3. 장기 플롯
    4,   # 4. 에피소드 계획
    8,   # 5. 장면 설계
    5,   # 6. 템포 조절
    25,  # 7. 회차 작성 (가장 오래 걸림)
    2,   # 8. 연결성 검사
    2,   # 9. 설정 검사
    2,   # 10. 포맷 검사
    4,   # 11. 복선 관리
    15,  # 12. 댓글 수집 (10명의 리뷰어)
    3,   # 13. 댓글 분석
    2,   # 14. 댓글 선정
    3,   # 15. 통합 검토
]

# 모델별 시간 배수
MODEL_TIME_MULTIPLIER = {
    "claude-opus-4-1-20250805": 1.5,    # 최고성능 - 50% 더 느림
    "claude-3-7-sonnet-latest": 1.2,     # 고성능 - 20% 더 느림
    "claude-3-5-sonnet-latest": 1.0      # 일반 - 기준
}

# Max tokens 설정
MAX_TOKENS_MAP = {
    "chapter_writer": 8000,
    "scene_designer": 3000,
    "character_designer": 2500,
    "concept_refiner": 2000,
    "world_builder": 2000,
    "long_plot_planner": 3000,
    "episode_planner": 3000,
    "pacing_controller": 2000,
    "continuity_checker": 1000,
    "setting_guard": 1000,
    "format_checker": 1000,
    "foreshadowing_manager": 2000,
    "orchestrator": 2000,
    "comment_collector_integrated": 2000,
    "chapter_summarizer": 1000,
    "default": 1000
}

# 웹서버 설정
SERVER_HOST = "0.0.0.0"
SERVER_PORT = 8000

# CORS 설정
# CORS 설정
ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://localhost:8000",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:8000"
]

# 코퍼스 분석 설정
CORPUS_DIR = os.environ.get('CORPUS_DIR', r'C:\Users\Hongsan\Downloads\noveltext\txt')
METADATA_XLSX = os.environ.get('METADATA_XLSX', r'C:\Users\Hongsan\Downloads\사신기\metadataset_v2.xlsx')
CORPUS_MAX_FILES = 100  # 100작품 분석
CORPUS_CHUNK_CHARS = 20000  # 글자수 제한 없음 (실제로는 큰 값)
CORPUS_ANALYSIS_PATH = 'data/corpus_analysis.json'  # 분석 결과 저장 경로
CORPUS_TARGET_GENRES = ['판타지', '현대판타지', '현판']  # 분석 대상 장르
CORPUS_MAX_CHAPTERS = 25  # 1-25화까지 분석