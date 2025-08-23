# -*- coding: utf-8 -*-
"""
웹소설 생성기 FastAPI 서버
"""
import os
os.environ["GOOGLE_API_KEY"] = "AIzaSyCOQzHauiYe5GXI8IuctAVxSxGTQHMWq2Q"

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from starlette.requests import Request
from starlette.responses import Response
import uvicorn
import asyncio
from typing import Dict, List, Optional
import json
import time
from datetime import datetime, timedelta
import uuid
from pathlib import Path
from config.settings import (
    SERVER_HOST, 
    SERVER_PORT, 
    ALLOWED_ORIGINS,
    MODEL_OPTIONS,
    DEFAULT_MODEL,  # 추가
    STEP_TITLES,
    BASE_ESTIMATED_TIMES,
    MODEL_TIME_MULTIPLIER,
    TEMPERATURE_SETTINGS
)
from core.ai_client import get_ai_client
from core.pipeline import ChapterPipeline
from core.batch_pipeline import BatchPipeline
from core.corpus_analyzer import analyze_corpus_with_meta
from config import settings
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

# 세션(런) 메타 저장소
RUNS_DB_DIR = Path('data')
RUNS_DB_PATH = RUNS_DB_DIR / 'runs.json'
runs_store: Dict[str, dict] = {}

def _load_runs_store():
    global runs_store
    try:
        RUNS_DB_DIR.mkdir(parents=True, exist_ok=True)
        if RUNS_DB_PATH.exists():
            runs_store = json.loads(RUNS_DB_PATH.read_text(encoding='utf-8'))
        else:
            runs_store = {}
    except Exception as e:
        print(f"[WARN] runs_store 로드 실패: {e}")
        runs_store = {}

def _save_runs_store():
    try:
        RUNS_DB_DIR.mkdir(parents=True, exist_ok=True)
        RUNS_DB_PATH.write_text(json.dumps(runs_store, ensure_ascii=False, indent=2), encoding='utf-8')
    except Exception as e:
        print(f"[WARN] runs_store 저장 실패: {e}")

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
background_tasks: Dict[str, dict] = {}  # 백그라운드 작업 추적

# 개발 편의를 위한 정적 자원 캐시 비활성화 (304 혼동 방지)
@app.middleware("http")
async def disable_static_cache(request: Request, call_next):
    response: Response = await call_next(request)
    if request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response

# 오래된 세션 정리 함수
async def cleanup_old_sessions():
    """1시간마다 오래된 세션 정리"""
    while True:
        try:
            current_time = time.time()
            expired_clients = []
            
            # 2시간 이상 된 세션 찾기
            for client_id, session in generation_sessions.items():
                if current_time - session.get('start_time', current_time) > 7200:  # 2시간
                    expired_clients.append(client_id)
            
            # 정리
            for client_id in expired_clients:
                if client_id in generation_sessions:
                    del generation_sessions[client_id]
                if client_id in background_tasks:
                    del background_tasks[client_id]
                print(f"🧹 오래된 세션 정리: {client_id}")
            
            await asyncio.sleep(3600)  # 1시간마다 실행
        except Exception as e:
            print(f"세션 정리 중 오류: {e}")
            await asyncio.sleep(3600)

# 앱 시작 시 백그라운드 태스크 추가
@app.on_event("startup")
async def startup_event():
    _load_runs_store()
    asyncio.create_task(cleanup_old_sessions())

# WebSocket 안전 전송 함수
async def safe_websocket_send(client_id: str, message: dict):
    """WebSocket 연결이 끊어져도 오류가 발생하지 않는 안전한 메시지 전송"""
    try:
        if client_id in active_connections:
            websocket = active_connections[client_id]
            # 메시지 타입 로그 추가
            print(f"📤 WebSocket 전송: {message.get('type')} -> {client_id}")
            await websocket.send_json(message)
            return True
        else:
            print(f"❌ WebSocket 연결 없음: {client_id}")
    except Exception as e:
        print(f"[WARNING] WebSocket 전송 실패 (클라이언트: {client_id}): {str(e)}")
        # 연결이 끊어진 클라이언트 정리
        if client_id in active_connections:
            del active_connections[client_id]
        return False
    return False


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

@app.get("/api/temperatures")
async def get_temperatures():
    """단계별 기본 temperature 반환 (싱글 소스)"""
    return {"defaults": TEMPERATURE_SETTINGS}

# --- 세션(런) 메타 API ---
@app.post("/api/runs")
async def upsert_run(run: Dict):
    """세션(런) 메타데이터 저장/업데이트 (upsert)"""
    try:
        run_id = run.get('id')
        if not run_id:
            return {"ok": False, "error": "run.id is required"}
        stored = runs_store.get(run_id, {})
        stored.update({
            "id": run_id,
            "name": run.get('name') or stored.get('name') or run_id,
            "temperatures": run.get('temperatures') or stored.get('temperatures') or {},
            "createdAt": stored.get('createdAt') or datetime.now().isoformat(),
            "updatedAt": datetime.now().isoformat()
        })
        runs_store[run_id] = stored
        _save_runs_store()
        return {"ok": True, "run": stored}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.patch("/api/runs/{run_id}")
async def patch_run(run_id: str, payload: Dict):
    """세션(런) 메타데이터 일부 업데이트"""
    try:
        if run_id not in runs_store:
            runs_store[run_id] = {"id": run_id, "createdAt": datetime.now().isoformat()}
        stored = runs_store[run_id]
        if 'name' in payload and payload['name']:
            stored['name'] = payload['name']
        if 'temperatures' in payload and isinstance(payload['temperatures'], dict):
            stored['temperatures'] = payload['temperatures']
        stored['updatedAt'] = datetime.now().isoformat()
        runs_store[run_id] = stored
        _save_runs_store()
        return {"ok": True, "run": stored}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.get("/api/runs/{run_id}")
async def get_run(run_id: str):
    try:
        return {"ok": True, "run": runs_store.get(run_id)}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.post("/api/runs/{run_id}/chapters")
async def upsert_run_chapter(run_id: str, chapter: Dict):
    """세션에 회차 저장/업데이트"""
    try:
        if run_id not in runs_store:
            runs_store[run_id] = {"id": run_id, "createdAt": datetime.now().isoformat(), "chapters": {}}
        run = runs_store[run_id]
        if 'chapters' not in run or not isinstance(run['chapters'], dict):
            run['chapters'] = {}
        # 필수 필드
        num = chapter.get('number') or chapter.get('num')
        if not num:
            return {"ok": False, "error": "chapter.number is required"}
        # 정규화
        stored_ch = {
            "number": int(num),
            "title": chapter.get('title') or f"제{num}화",
            "content": chapter.get('content') or "",
            "metadata": chapter.get('metadata') or {},
            "createdAt": chapter.get('createdAt') or datetime.now().isoformat(),
            "updatedAt": datetime.now().isoformat()
        }
        run['chapters'][str(num)] = stored_ch
        run['updatedAt'] = datetime.now().isoformat()
        runs_store[run_id] = run
        _save_runs_store()
        return {"ok": True, "chapter": stored_ch}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.delete("/api/runs/{run_id}/chapters/{chapter_num}")
async def delete_run_chapter(run_id: str, chapter_num: str):
    try:
        run = runs_store.get(run_id)
        if not run or 'chapters' not in run:
            return {"ok": True}
        run['chapters'].pop(str(chapter_num), None)
        run['updatedAt'] = datetime.now().isoformat()
        _save_runs_store()
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}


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
                await handle_generation(client_id, data)
            
            elif data["type"] == "regenerate":
                # 재생성 요청 처리
                await handle_regeneration(client_id, data)
            
            elif data["type"] == "batch_generate":
                # 연속 생성 요청 처리
                await handle_batch_generation(client_id, data)
            
            elif data["type"] == "stop":
                # 중지 요청 처리
                await handle_stop(client_id, websocket)
            
            elif data["type"] == "ping":
                # 연결 유지용 핑
                await websocket.send_json({"type": "pong"})
    
    except WebSocketDisconnect:
        print(f"Client {client_id} disconnected")
    finally:
        # 연결 종료 시 정리
        if client_id in active_connections:
            del active_connections[client_id]
        if client_id in generation_sessions:
            del generation_sessions[client_id]
        if client_id in background_tasks:
            del background_tasks[client_id]


async def handle_generation(client_id: str, data: dict):
    """회차 생성 요청 처리 (백그라운드 작업 시작)"""
    try:
        # type 필드 제외하고 요청 데이터 파싱
        request_data = {k: v for k, v in data.items() if k not in ("type", "narration", "prompt_mode")}
        
        # start_chapter를 chapter_num으로 변환 (단일 생성의 경우)
        if "start_chapter" in request_data and "chapter_num" not in request_data:
            request_data["chapter_num"] = request_data.pop("start_chapter")
            
        request = GenerateRequest(**request_data)
        
        # 세션 정보 저장
        session_id = str(uuid.uuid4())
        generation_sessions[client_id] = {
            "session_id": session_id,
            "request": request,
            "start_time": time.time(),
            "status": "running",
            "narration": data.get("narration"),
            "prompt_mode": data.get("prompt_mode") or "comprehensive"
        }
        
        # 백그라운드 작업 정보 저장
        background_tasks[client_id] = {
            "task_id": session_id,
            "type": "single_generation",
            "start_time": time.time(),
            "status": "running"
        }
        
        print(f"🎭 단일 회차 생성 시작 (백그라운드): 제{request.chapter_num}화 (클라이언트: {client_id})")
        
        # 백그라운드에서 실제 생성 작업 실행
        asyncio.create_task(run_single_generation_background(
            client_id, request, session_id,
            narration=data.get("narration"),
            prompt_mode=data.get("prompt_mode") or "comprehensive"
        ))
        
    except Exception as e:
        await safe_websocket_send(client_id, {
            "type": "error", 
            "payload": {
                "message": f"생성 요청 처리 오류: {str(e)}",
                "details": str(e)
            }
        })


async def run_single_generation_background(client_id: str, request: GenerateRequest, session_id: str, narration: Optional[str] = None, prompt_mode: Optional[str] = None):
    """백그라운드에서 실행되는 단일 회차 생성 작업"""
    try:
        # 파이프라인 생성
        pipeline = ChapterPipeline(
            ai_client=get_ai_client(),
            model=request.model,
            temperatures=request.temperatures
        )
        
        print(f"📝 백그라운드 단일 생성 시작: 제{request.chapter_num}화")
        
        # 진행 상황 스트리밍
        # prompt_mode는 macro_context로 전달하여 PromptComposer에서 분기
        async for status in pipeline.generate(
            concept=request.concept,
            prev_summary=request.prev_summary,
            chapter_num=request.chapter_num,
            feedback=request.feedback,
            session_id=session_id,
            generation_sessions=generation_sessions,
            macro_context={"narration": narration, "prompt_mode": prompt_mode}
        ):
            # 중지 요청 확인
            if generation_sessions.get(client_id, {}).get("status") == "stopped":
                break
                
            # WebSocket으로 상태 전송 (안전한 전송)
            # 진행률 메시지 형식 변환
            step_name = "준비중"
            if status.current_step > 0 and status.current_step <= len(STEP_TITLES):
                step_name = STEP_TITLES[status.current_step - 1][0]
            
            progress_data = {
                "type": "progress",
                "step_progress": (status.current_step / len(STEP_TITLES)) * 100,
                "step_name": step_name,
                "overall_progress": status.progress_percent,
                "message": f"단계 {status.current_step}/{len(STEP_TITLES)} 진행중",
                "current_chapter": request.chapter_num,
                "queue_index": 1,
                "start_chapter": request.chapter_num,
                "total_chapters": 1
            }
            
            # 단계 완료 시 결과도 전송 (중복 방지)
            sent_steps = generation_sessions.get(client_id, {}).setdefault("sent_steps", {}).setdefault(request.chapter_num, [])
            latest_result_payload = None
            if hasattr(status, 'steps') and status.steps:
                for st in status.steps:
                    if getattr(st, 'status', '') == 'completed' and getattr(st, 'result', None):
                        st_name = getattr(st, 'step_name', '')
                        if st_name and st_name not in sent_steps:
                            latest_result_payload = {
                                "type": "step_complete",
                                "step_name": st_name,
                                "result": (st.result[:500] + "...") if isinstance(st.result, str) and len(st.result) > 500 else st.result,
                                "current_chapter": request.chapter_num,
                                "queue_index": 1,
                                "start_chapter": request.chapter_num,
                                "total_chapters": 1
                            }
                            sent_steps.append(st_name)
                            break
            
            # 먼저 진행상황 전송
            await safe_websocket_send(client_id, progress_data)
            # 이어서 최신 단계결과 전송
            if latest_result_payload:
                await safe_websocket_send(client_id, latest_result_payload)
            
            # 완료 확인
            if status.current_step >= len(STEP_TITLES):
                # 생성 완료
                if client_id in generation_sessions:
                    generation_sessions[client_id]["status"] = "completed"
                    generation_sessions[client_id]["result"] = status.chapter_text
                
                # 완료 메시지 전송 (배치와 동일한 형식)
                await safe_websocket_send(client_id, {
                    "type": "chapter_complete",
                    "chapter_number": request.chapter_num,
                    "title": f"제{request.chapter_num}화",
                    "content": status.chapter_text,
                    "comments": [],  # 댓글 기능 비활성화
                    "metadata": {
                        "summary": getattr(status, 'chapter_summary', ''),
                        "id": str(uuid.uuid4()),
                        "length": len(status.chapter_text),
                        "created_at": datetime.now().isoformat()
                    }
                })
                
                # 단일 생성도 완료 메시지 추가
                await safe_websocket_send(client_id, {
                    "type": "batch_complete",
                    "total_chapters": 1,
                    "completed_chapters": 1,
                    "message": "생성 완료!"
                })
                break
                
    except Exception as e:
        # 오류 처리
        print(f"[ERROR] 백그라운드 단일 생성 오류 (클라이언트: {client_id}): {str(e)}")
        
        await safe_websocket_send(client_id, {
            "type": "error",
            "payload": {
                "message": str(e),
                "details": f"생성 중 오류 발생: {str(e)}"
            }
        })
        
        if client_id in generation_sessions:
            generation_sessions[client_id]["status"] = "error"
            generation_sessions[client_id]["error"] = str(e)
    
    finally:
        # 백그라운드 작업 정리
        if client_id in background_tasks:
            background_tasks[client_id]["status"] = "completed"
            print(f"✅ 백그라운드 작업 완료: {client_id}")


async def handle_regeneration(client_id: str, data: dict):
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
    
    # type 필드 제외하고 요청 데이터 구성
    request_data = {k: v for k, v in data.items() if k != "type"}
    
    # 피드백 추가하여 재생성
    request_data["concept"] = prev_session["request"].concept
    request_data["chapter_num"] = prev_session["request"].chapter_num
    request_data["is_regeneration"] = True
    
    # type 필드 추가하여 handle_generation 호출
    request_data["type"] = "generate"
    await handle_generation(client_id, request_data)


async def handle_batch_generation(client_id: str, data: dict):
    """연속 회차 생성 요청 처리 (백그라운드 작업 시작)"""
    # 연속 생성 파라미터 파싱
    concept = data.get("concept", "")
    model = data.get("model", "anthropic:claude-3-5-sonnet-latest")
    start_chapter = data.get("start_chapter", 1)
    end_chapter = data.get("end_chapter", start_chapter)
    total_chapters = end_chapter - start_chapter + 1
    prev_summary = data.get("prev_summary", "")
    temperatures = data.get("temperatures")
    narration = data.get("narration")
    prompt_mode = data.get("prompt_mode") or "comprehensive"
    
    if not concept:
        await safe_websocket_send(client_id, {
            "type": "error",
            "payload": {"message": "작품 컨셉이 필요합니다."}
        })
        return
    
    # 세션 정보 저장
    session_id = str(uuid.uuid4())
    generation_sessions[client_id] = {
        "session_id": session_id,
        "type": "batch",
        "start_time": time.time(),
        "status": "running",
        "total_chapters": total_chapters,
        "completed_chapters": 0
    }
    
    # 백그라운드 작업 정보 저장
    background_tasks[client_id] = {
        "task_id": session_id,
        "type": "batch_generation",
        "start_time": time.time(),
        "status": "running"
    }
    
    print(f"🚀 연속 생성 시작 (백그라운드): {start_chapter}화~{start_chapter + total_chapters - 1}화 (클라이언트: {client_id})")
    
    # 백그라운드에서 실제 생성 작업 실행
    asyncio.create_task(run_batch_generation_background(
        client_id, concept, model, start_chapter, total_chapters, prev_summary, session_id, temperatures, narration, prompt_mode
    ))


async def run_batch_generation_background(
    client_id: str, concept: str, model: str, start_chapter: int, 
    total_chapters: int, prev_summary: str, session_id: str, temperatures: Optional[dict] = None, narration: Optional[str] = None, prompt_mode: Optional[str] = None
):
    """백그라운드에서 실행되는 연속 생성 작업"""
    try:
        # BatchPipeline 생성
        batch_pipeline = BatchPipeline(
            ai_client=get_ai_client(),
            model=model,
            temperatures=temperatures
        )
        
        print(f"📚 백그라운드 연속 생성 시작: {start_chapter}화~{start_chapter + total_chapters - 1}화")
        
        # 연속 생성 실행
        metadata_sent = False
        async for batch_status in batch_pipeline.generate_batch(
            concept=concept,
            start_chapter=start_chapter,
            total_chapters=total_chapters,
            prev_summary=prev_summary,
            session_id=session_id,
            generation_sessions=generation_sessions
        ):
            # 중지 확인
            if generation_sessions.get(client_id, {}).get("status") == "stopped":
                break
            
            # 배치 상태에 따른 메시지 전송 (안전한 전송)
            if batch_status["type"] == "chapter_progress":
                # 진행률 메시지 형식 변환
                chapter_status = batch_status.get("chapter_status", {})
                current_chapter = batch_status.get("chapter_num", start_chapter)
                batch_info = batch_status.get("batch_info", {})
                
                # 개별 챕터의 단계 진행률
                step_progress = 0
                step_name = "준비중"
                if isinstance(chapter_status, dict) and "current_step" in chapter_status:
                    total_steps = chapter_status.get("total_steps", 16)
                    current_step = chapter_status.get("current_step", 0)
                    step_progress = (current_step / total_steps) * 100 if total_steps > 0 else 0
                    step_name = chapter_status.get("status_message", "진행중")
                
                # 전체 배치 진행률 (완료된 챕터 + 현재 챕터 진행률)
                completed_chapters = current_chapter - start_chapter
                chapter_progress = step_progress / 100  # 0-1 범위로 변환
                overall_progress = ((completed_chapters + chapter_progress) / total_chapters) * 100
                
                progress_payload = {
                    "type": "progress",
                    "step_progress": step_progress,
                    "step_name": step_name,
                    "overall_progress": overall_progress,
                    "message": f"{current_chapter}화 생성중 ({current_chapter - start_chapter + 1}/{total_chapters})",
                    "current_chapter": current_chapter,
                    "queue_index": current_chapter - start_chapter + 1,
                    "start_chapter": start_chapter,
                    "total_chapters": total_chapters
                }
                await safe_websocket_send(client_id, progress_payload)

                # 단계 완료 시 결과도 별도 전송 (중복 방지)
                try:
                    sent_steps = generation_sessions.get(client_id, {}).setdefault("sent_steps", {}).setdefault(current_chapter, [])
                    steps = chapter_status.get("steps", []) if isinstance(chapter_status, dict) else []
                    for st in steps:
                        # st는 dict 또는 객체일 수 있음
                        st_status = st.get("status") if isinstance(st, dict) else getattr(st, "status", "")
                        st_name = st.get("step_name") if isinstance(st, dict) else getattr(st, "step_name", "")
                        st_result = st.get("result") if isinstance(st, dict) else getattr(st, "result", None)
                        if st_status == "completed" and st_result and st_name and st_name not in sent_steps:
                            await safe_websocket_send(client_id, {
                                "type": "step_complete",
                                "step_name": st_name,
                                "result": (st_result[:500] + "...") if isinstance(st_result, str) and len(st_result) > 500 else st_result,
                                "current_chapter": current_chapter,
                                "queue_index": current_chapter - start_chapter + 1,
                                "start_chapter": start_chapter,
                                "total_chapters": total_chapters
                            })
                            sent_steps.append(st_name)
                            break
                except Exception as e:
                    print(f"[WARN] step_complete 전송 실패(배치): {e}")
                
            elif batch_status["type"] == "chapter_complete":
                # 개별 회차 완료
                if client_id in generation_sessions:
                    generation_sessions[client_id]["completed_chapters"] += 1
                
                # 회차 데이터 추출 및 형식 변환
                chapter_data = batch_status.get("chapter_data", {})
                
                await safe_websocket_send(client_id, {
                    "type": "chapter_complete",
                    "chapter_number": batch_status.get("chapter_num"),
                    "title": f"제{batch_status.get('chapter_num')}화",
                    "content": chapter_data.get("text", ""),
                    "comments": [],  # 댓글 기능 비활성화
                    "metadata": {
                        "summary": chapter_data.get("summary", ""),
                        "batch_info": batch_status.get("batch_info", {})
                    }
                })

                # ✅ 1~5화 완료 시점에 제목/소개글 생성 및 전송 (중간 체크포인트)
                try:
                    current_num = batch_status.get("chapter_num", start_chapter)
                    if (not metadata_sent) and (current_num >= start_chapter + 5 - 1):
                        # 1~5화 텍스트 모으기 (이미 batch_pipeline.chapter_data에 저장됨)
                        sample_numbers = list(range(start_chapter, start_chapter + min(5, total_chapters)))
                        sample_texts = [batch_pipeline.chapter_data.get(n, {}).get("text", "") for n in sample_numbers]
                        sample_text = "\n\n".join([t for t in sample_texts if t])
                        if sample_text and len(sample_text) > 200:
                            meta = await generate_metadata({
                                "concept": concept,
                                "model": model,
                                "sample_text": sample_text,
                                "total_chapters": total_chapters,
                                "temperatures": temperatures
                            })
                            await safe_websocket_send(client_id, {
                                "type": "metadata_generated",
                                "payload": meta
                            })
                            metadata_sent = True
                except Exception as e:
                    print(f"[WARN] 중간 메타데이터 생성 실패: {e}")
                
            elif batch_status["type"] == "batch_complete":
                # 전체 연속 생성 완료
                print(f"📌 배치 완료 메시지 수신: {batch_status}")
                if client_id in generation_sessions:
                    generation_sessions[client_id]["status"] = "completed"
                
                result = await safe_websocket_send(client_id, {
                    "type": "batch_complete",
                    "total_chapters": batch_status.get("total_chapters"),
                    "completed_chapters": batch_status.get("completed_chapters"),
                    "message": batch_status.get("message")
                })
                print(f"📌 배치 완료 메시지 전송 결과: {result}")
                # 배치 완료 시점에 아직 메타를 못 보냈다면 한 번 더 시도
                try:
                    if not metadata_sent:
                        sample_numbers = list(range(start_chapter, start_chapter + min(5, total_chapters)))
                        sample_texts = [batch_pipeline.chapter_data.get(n, {}).get("text", "") for n in sample_numbers]
                        sample_text = "\n\n".join([t for t in sample_texts if t])
                        if sample_text and len(sample_text) > 200:
                            meta = await generate_metadata({
                                "concept": concept,
                                "model": model,
                                "sample_text": sample_text,
                                "total_chapters": total_chapters,
                                "temperatures": temperatures
                            })
                            await safe_websocket_send(client_id, {
                                "type": "metadata_generated",
                                "payload": meta
                            })
                            metadata_sent = True
                except Exception as e:
                    print(f"[WARN] 완료 시점 메타데이터 생성 실패: {e}")
                
            elif batch_status["type"] == "batch_stopped":
                # 연속 생성 중지됨
                await safe_websocket_send(client_id, {
                    "type": "batch_stopped",
                    "payload": batch_status
                })
                break
    
    except Exception as e:
        # 오류 처리
        print(f"[ERROR] 백그라운드 연속 생성 오류 (클라이언트: {client_id}): {str(e)}")
        
        await safe_websocket_send(client_id, {
            "type": "error",
            "payload": {
                "message": f"연속 생성 중 오류 발생: {str(e)}",
                "details": str(e)
            }
        })
        
        if client_id in generation_sessions:
            generation_sessions[client_id]["status"] = "error"
            generation_sessions[client_id]["error"] = str(e)
    
    finally:
        # 백그라운드 작업 정리
        if client_id in background_tasks:
            background_tasks[client_id]["status"] = "completed"
            print(f"✅ 백그라운드 작업 완료: {client_id}")


async def handle_stop(client_id: str, websocket: WebSocket):
    """생성 중지 요청 처리"""
    if client_id in generation_sessions:
        generation_sessions[client_id]["status"] = "stopped"
        
        # 백그라운드 태스크도 중지
        if client_id in background_tasks:
            background_tasks[client_id]["status"] = "stopped"
        
        await websocket.send_json({
            "type": "stopped",
            "payload": {"message": "생성이 중지되었습니다."}
        })
        
        print(f"⛔ 생성 중지: {client_id}")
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
        "active_sessions": len([s for s in generation_sessions.values() if s["status"] == "running"]),
        "background_tasks": len([t for t in background_tasks.values() if t["status"] == "running"])
    }


@app.get("/api/tasks/{client_id}")
async def get_task_status(client_id: str):
    """클라이언트의 백그라운드 작업 상태 확인"""
    if client_id in background_tasks:
        task_info = background_tasks[client_id].copy()
        if client_id in generation_sessions:
            task_info["generation_status"] = generation_sessions[client_id]["status"]
            task_info["progress"] = generation_sessions[client_id].get("completed_chapters", 0)
        return task_info
    else:
        return {"status": "no_task", "message": "진행 중인 작업이 없습니다."}


@app.post("/api/analyze-corpus")
async def analyze_corpus_endpoint():
    """코퍼스 분석 실행"""
    try:
        # AI 클라이언트 생성
        ai_client = await get_ai_client(DEFAULT_MODEL)
        
        # 코퍼스 분석 실행
        insights = await analyze_corpus_with_meta(ai_client, DEFAULT_MODEL)
        
        return {
            "ok": True,
            "insights": insights,
            "message": f"분석 완료: {len(insights.get('top_tropes', []))}개 트로프 발견"
        }
    except Exception as e:
        return {
            "ok": False,
            "error": str(e)
        }


@app.post("/api/generate-metadata")
async def generate_metadata(request: Dict):
    """작품 제목과 소개글 생성"""
    try:
        concept = request.get("concept", "")
        model = request.get("model", DEFAULT_MODEL)
        sample_text = request.get("sample_text", "")
        total_chapters = request.get("total_chapters", 1)
        temperatures = request.get("temperatures", None)
        
        ai_client = get_ai_client()
        
        # 1~2화 80%, 3~5화 20% 가중 반영을 위한 프롬프트 지시 추가
        prompt = f"""다음 웹소설의 처음 1~5화를 요약 반영하여 작품의 제목과 소개글을 작성하세요.

가중 반영 규칙:
- 1~2화 내용 반영 비중 80%
- 3~5화 내용 반영 비중 20%
위 비중을 고려하여 핵심 갈등과 톤, 장르감을 반영하세요.

작품 컨셉: {concept}
총 회차 수: {total_chapters}화

샘플 텍스트(1~5화):
{sample_text}

작성 형식:
제목: (매력적이고 기억에 남는 제목. 장르와 분위기 반영)
장르: (판타지/로맨스/무협/현대물 등 주 장르)
소개글: (200자 내외. 주인공 특성/핵심 갈등/독특한 설정 중심)"""

        # AI 응답 받기
        # 메타데이터 생성은 전용 temperature 키(metadata_generator)를 우선 사용
        meta_temps = None
        if isinstance(temperatures, dict):
            meta_temps = { **temperatures }
            if "metadata_generator" not in meta_temps:
                meta_temps["metadata_generator"] = meta_temps.get("orchestrator") or 0.2

        response = await ai_client.chat(
            role="metadata_generator",  # 전용 역할 키 사용
            user_content=prompt,
            model=model,
            temperatures=meta_temps
        )
        
        # 응답 파싱
        title = ""
        genre = ""
        description = ""
        
        lines = response.split('\n')
        for line in lines:
            if line.startswith("제목:"):
                title = line.replace("제목:", "").strip()
            elif line.startswith("장르:"):
                genre = line.replace("장르:", "").strip()
            elif line.startswith("소개글:"):
                description = line.replace("소개글:", "").strip()
                # 소개글은 여러 줄일 수 있으므로 나머지 라인도 포함
                idx = lines.index(line)
                if idx + 1 < len(lines):
                    description = '\n'.join(lines[idx:]).replace("소개글:", "").strip()
                break
        
        return {
            "title": title or "무제",
            "genre": genre or "웹소설",
            "description": description or "흥미진진한 이야기가 펼쳐집니다."
        }
        
    except Exception as e:
        print(f"[ERROR] 메타데이터 생성 오류: {str(e)}")
        return {
            "title": "무제",
            "genre": "웹소설",
            "description": "흥미진진한 이야기가 펼쳐집니다."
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