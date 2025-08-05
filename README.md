# AI 웹소설 생성기 v2.0

16단계 협업 AI 시스템으로 고품질 웹소설을 생성하는 웹 애플리케이션입니다.

## 🚀 주요 변경사항

### v1.0 (Gradio) → v2.0 (FastAPI + Web)

- **백엔드**: Gradio → FastAPI + WebSocket
- **프론트엔드**: Gradio UI → 모던 웹 UI (HTML/CSS/JS)
- **실시간 통신**: HTTP 폴링 → WebSocket
- **모듈화**: 단일 파일 → 체계적인 모듈 구조
- **성능**: 병렬 처리 최적화 가능

## 📋 기능

- 회차별 생성 (1~200화)
- **연속 회차 생성 기능 (신규)**
  - 1개, 5개, 10개 또는 커스텀 개수 선택
  - AI 이미지 생성 서비스처럼 직관적인 UI
  - 각 회차별 상태 카드 표시 (대기중, 생성중, 완료, 오류)
  - 이전 회차 내용을 자동으로 다음 회차에 반영
- 실시간 진행 상황 모니터링
- 피드백 기반 재생성
- 예상 독자 댓글 시뮬레이션
- 회차 목록 관리 (그라디오 스타일)
  - 생성된 회차 목록 표시
  - 드롭다운으로 회차 선택 및 불러오기
  - 개별 회차 다운로드
  - 전체 회차 일괄 다운로드
  - 목록 초기화
  - 로컬 스토리지 자동 저장 (브라우저 새로고침 후에도 유지)

## 🛠️ 설치 방법

### 1. 환경 설정

```bash
# 가상환경 생성 (권장)
python -m venv venv

# Windows
venv\Scripts\activate

# Mac/Linux
source venv/bin/activate
```

### 2. 의존성 설치

```bash
cd webnovel_generator
pip install -r requirements.txt
```

### 3. API 키 설정

```bash
# Windows (PowerShell)
$env:ANTHROPIC_API_KEY = "your-api-key-here"

# Mac/Linux
export ANTHROPIC_API_KEY="your-api-key-here"
```

## 🏃 실행 방법

```bash
python main.py
```

브라우저에서 http://localhost:8000 접속

## 📁 프로젝트 구조

```
webnovel_generator/
├── config/           # 설정 파일
│   ├── settings.py   # 앱 설정
│   └── prompts.py    # AI 프롬프트
├── core/             # 핵심 로직
│   ├── ai_client.py  # Claude API 클라이언트
│   └── pipeline.py   # 생성 파이프라인
├── models/           # 데이터 모델
│   └── schemas.py    # Pydantic 스키마
├── static/           # 프론트엔드
│   ├── index.html    # 메인 페이지
│   ├── app.js        # JavaScript
│   └── style.css     # 스타일
├── main.py           # FastAPI 서버
└── requirements.txt  # 의존성
```

## 🔧 개발자 가이드

### API 엔드포인트

- `GET /` - 메인 페이지
- `GET /api/models` - 사용 가능한 모델 목록
- `GET /api/steps` - 단계 정보
- `GET /api/health` - 서버 상태 확인
- `WS /ws/{client_id}` - WebSocket 연결

### WebSocket 메시지 형식

```javascript
// 생성 요청
{
    "type": "generate",
    "payload": {
        "concept": "작품 컨셉",
        "model": "모델명",
        "chapter_num": 1,
        "prev_summary": "이전 요약",
        "feedback": null
    }
}

// 진행 상황 응답
{
    "type": "progress",
    "payload": {
        "current_step": 5,
        "progress_percent": 31,
        "status_message": "장면 설계 중...",
        // ...
    }
}
```

## 🐛 문제 해결

### API 연결 실패
- ANTHROPIC_API_KEY 환경변수 확인
- 인터넷 연결 상태 확인
- API 키 유효성 확인

### WebSocket 연결 끊김
- 브라우저 개발자 도구에서 네트워크 탭 확인
- 서버 로그 확인
- 방화벽 설정 확인

## 📝 라이선스

이 프로젝트는 개인 사용 목적으로 제작되었습니다.