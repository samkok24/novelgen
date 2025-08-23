# -*- coding: utf-8 -*-
"""
데이터 모델 정의 (Pydantic)
"""
from pydantic import BaseModel, Field
from typing import List, Optional, Dict
from datetime import datetime


class GenerateRequest(BaseModel):
    """회차 생성 요청"""
    concept: str = Field(..., description="작품 컨셉")
    model: str = Field(..., description="사용할 AI 모델")
    chapter_num: int = Field(..., ge=1, le=200, description="회차 번호 (1-200)")
    prev_summary: Optional[str] = Field(None, description="이전 회차 요약")
    feedback: Optional[str] = Field(None, description="재생성 시 피드백")
    is_regeneration: bool = Field(False, description="재생성 모드 여부")
    temperatures: Optional[Dict[str, float]] = Field(None, description="단계별 temperature 오버라이드")


class ChapterInfo(BaseModel):
    """생성된 회차 정보"""
    id: str
    num: int
    text: str
    length: int
    created_at: datetime


class StepStatus(BaseModel):
    """각 단계별 상태"""
    step_num: int
    step_name: str
    status: str  # "pending", "running", "completed", "error"
    result: Optional[str] = None
    error: Optional[str] = None
    elapsed_time: Optional[float] = None


class PipelineStatus(BaseModel):
    """파이프라인 전체 상태"""
    session_id: str
    current_step: int
    total_steps: int
    progress_percent: int
    elapsed_time: float
    estimated_remaining: float
    status_message: str
    steps: List[StepStatus]
    chapter_text: Optional[str] = None
    comments: Optional[str] = None
    chapter_summary: Optional[str] = None
    error: Optional[str] = None


class Comment(BaseModel):
    """독자 댓글"""
    reviewer_type: str
    content: str
    sentiment: str  # "positive", "negative", "neutral"


class WebSocketMessage(BaseModel):
    """WebSocket 메시지 형식"""
    type: str  # "generate", "progress", "complete", "error", "ping", "pong"
    payload: Dict