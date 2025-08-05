# -*- coding: utf-8 -*-
"""
웹소설 생성기 FastAPI 서버
"""
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import uvicorn
import asyncio
from typing import Dict, List, Optional
import json
import time
from datetime import datetime
import uuid
from config.settings import (
    SERVER_HOST, 
    SERVER_PORT, 
    ALLOWED_ORIGINS,
    MODEL_OPTIONS,
    DEFAULT_MODEL,  # 추가
    STEP_TITLES,
    BASE_ESTIMATED_TIMES,
    MODEL_TIME_MULTIPLIER
)
from core.ai_client import get_ai_client
from core.pipeline import ChapterPipeline
from models.schemas import (
    GenerateRequest,
    ChapterInfo,
    StepStatus,
    PipelineStatus
)

# Static 디렉토리 생성 (없으면)
import os
if not os.path.exists('static'):
    os.makedirs('static')

# FastAPI 앱 생성
app = FastAPI(
    title="AI 웹소설 생성기",
    description="16단계 협업 AI 시스템으로 고품질 웹소설 생성",
    version="2.0.0"
)

# CORS 설정
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 정적 파일 서빙 (프론트엔드)
app.mount("/static", StaticFiles(directory="static"), name="static")

# 전역 상태 관리
active_connections: Dict[str, WebSocket] = {}
generation_sessions: Dict[str, dict] = {}


@app.get("/")
async def root():
    """메인 페이지 반환"""
    return FileResponse('static/index.html')


@app.get("/api/models")
async def get_models():
    """사용 가능한 모델 목록 반환"""
    from config.settings import MODEL_PROVIDERS
    return {
        "providers": MODEL_PROVIDERS,
        "models": MODEL_OPTIONS,
        "default_model": DEFAULT_MODEL
    }


@app.get("/api/steps")
async def get_steps():
    """단계 정보 반환"""
    return {"steps": STEP_TITLES}


@app.websocket("/ws/{client_id}")
async def websocket_endpoint(websocket: WebSocket, client_id: str):
    """WebSocket 연결 처리"""
    await websocket.accept()
    active_connections[client_id] = websocket
    
    try:
        while True:
            # 클라이언트로부터 메시지 수신
            data = await websocket.receive_json()
            
            if data["type"] == "generate":
                # 생성 요청 처리
                await handle_generation(client_id, data["payload"])
            
            elif data["type"] == "regenerate":
                # 재생성 요청 처리
                await handle_regeneration(client_id, data["payload"])
            
            elif data["type"] == "stop":
                # 중지 요청 처리
                await handle_stop(client_id, websocket)
            
            elif data["type"] == "ping":
                # 연결 유지용 핑
                await websocket.send_json({"type": "pong"})
    
    except WebSocketDisconnect:
        active_connections.pop(client_id, None)
        generation_sessions.pop(client_id, None)
        print(f"Client {client_id} disconnected")


async def handle_generation(client_id: str, request_data: dict):
    """회차 생성 요청 처리"""
    websocket = active_connections.get(client_id)
    if not websocket:
        return
    
    try:
        # 요청 데이터 파싱
        request = GenerateRequest(**request_data)
        
        # 파이프라인 생성
        pipeline = ChapterPipeline(
            ai_client=get_ai_client(),
            model=request.model
        )
        
        # 세션 정보 저장
        session_id = str(uuid.uuid4())
        generation_sessions[client_id] = {
            "session_id": session_id,
            "request": request,
            "start_time": time.time(),
            "status": "running"
        }
        
        # 진행 상황 스트리밍
        async for status in pipeline.generate(
            concept=request.concept,
            prev_summary=request.prev_summary,
            chapter_num=request.chapter_num,
            feedback=request.feedback,
            session_id=session_id,  # 세션 ID 전달
            generation_sessions=generation_sessions  # 세션 딕셔너리 전달
        ):
            # 중지 요청 확인
            if generation_sessions.get(client_id, {}).get("status") == "stopped":
                break
                
            # WebSocket으로 상태 전송
            await websocket.send_json({
                "type": "progress",
                "payload": status.dict()
            })
            
            # 완료 확인
            if status.current_step >= len(STEP_TITLES):
                # 생성 완료
                generation_sessions[client_id]["status"] = "completed"
                generation_sessions[client_id]["result"] = status.chapter_text
                
                # 완료 메시지 전송
                await websocket.send_json({
                    "type": "complete",
                    "payload": {
                        "chapter_text": status.chapter_text,
                        "comments": status.comments,
                        "chapter_summary": status.chapter_summary,
                        "chapter_info": {
                            "id": str(uuid.uuid4()),
                            "num": request.chapter_num,
                            "text": status.chapter_text,
                            "length": len(status.chapter_text),
                            "created_at": datetime.now().isoformat()
                        }
                    }
                })
    
    except Exception as e:
        # 오류 처리
        await websocket.send_json({
            "type": "error",
            "payload": {
                "message": str(e),
                "details": f"생성 중 오류 발생: {str(e)}"
            }
        })
        
        if client_id in generation_sessions:
            generation_sessions[client_id]["status"] = "error"
            generation_sessions[client_id]["error"] = str(e)


async def handle_regeneration(client_id: str, request_data: dict):
    """피드백 기반 재생성 요청 처리"""
    # 이전 세션 정보 가져오기
    prev_session = generation_sessions.get(client_id)
    if not prev_session:
        websocket = active_connections.get(client_id)
        if websocket:
            await websocket.send_json({
                "type": "error",
                "payload": {"message": "이전 생성 세션을 찾을 수 없습니다."}
            })
        return
    
    # 피드백 추가하여 재생성
    request_data["concept"] = prev_session["request"].concept
    request_data["chapter_num"] = prev_session["request"].chapter_num
    request_data["is_regeneration"] = True
    
    await handle_generation(client_id, request_data)


async def handle_stop(client_id: str, websocket: WebSocket):
    """생성 중지 요청 처리"""
    if client_id in generation_sessions:
        generation_sessions[client_id]["status"] = "stopped"
        
        await websocket.send_json({
            "type": "stopped",
            "payload": {"message": "생성이 중지되었습니다."}
        })
        
        print(f"Client {client_id} stopped generation")
    else:
        await websocket.send_json({
            "type": "error",
            "payload": {"message": "진행 중인 생성 작업이 없습니다."}
        })


@app.get("/api/health")
async def health_check():
    """서버 상태 확인"""
    ai_client = get_ai_client()
    ai_status = ai_client.test_connection()
    
    return {
        "status": "healthy" if ai_status else "unhealthy",
        "ai_connection": ai_status,
        "active_connections": len(active_connections),
        "active_sessions": len([s for s in generation_sessions.values() if s["status"] == "running"])
    }


if __name__ == "__main__":
    # API 연결 테스트
    print("🔍 API 연결 테스트 중...")
    ai_client = get_ai_client()
    if not ai_client.test_connection():
        print("❌ API 연결 실패! ANTHROPIC_API_KEY를 확인하세요.")
        exit(1)
    
    print("✅ API 연결 성공!")
    print(f"\n🚀 서버 시작: http://{SERVER_HOST}:{SERVER_PORT}")
    print("📖 API 문서: http://localhost:8000/docs")
    
    # 서버 실행
    uvicorn.run(
        "main:app",
        host=SERVER_HOST,
        port=SERVER_PORT,
        reload=True
    )