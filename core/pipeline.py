# -*- coding: utf-8 -*-
"""
웹소설 생성 파이프라인
"""
import asyncio
import time
import re
from typing import AsyncGenerator, Dict, List, Optional
import uuid
from datetime import datetime

from models.schemas import PipelineStatus, StepStatus
from config.settings import (
    STEP_TITLES,
    BASE_ESTIMATED_TIMES,
    MODEL_TIME_MULTIPLIER
)


class ChapterPipeline:
    def __init__(self, ai_client, model: str, temperatures: Optional[dict] = None):
        self.ai_client = ai_client
        self.model = model
        self.temperatures = temperatures or {}
        self.steps: List[str] = [""] * 16
        self.step_times: List[float] = []
        self.start_time = 0
        self.chapter_summaries: Dict[int, str] = {}  # 회차별 요약 저장
        
    async def generate(
        self, 
        concept: str, 
        chapter_num: int,
        prev_summary: str = "",
        feedback: str = "",
        session_id: str = "",
        generation_sessions: dict = None,
        macro_context: dict = None
    ) -> AsyncGenerator[PipelineStatus, None]:
        """
        회차 생성 파이프라인 실행
        
        각 단계별로 진행 상황을 yield
        """
        self.start_time = time.time()
        session_id = str(uuid.uuid4())
        
        # 재생성 모드 확인
        is_regeneration = bool(feedback)
        
        # 예상 시간 계산
        multiplier = MODEL_TIME_MULTIPLIER.get(self.model, 1.0)
        estimated_times = [t * multiplier for t in BASE_ESTIMATED_TIMES]
        
        # 상태 초기화
        step_statuses = [
            StepStatus(
                step_num=i,
                step_name=STEP_TITLES[i][0],
                status="pending",
                result=None
            ) for i in range(16)
        ]
        
        chapter_txt = ""
        comments_txt = ""
        
        # 각 단계 실행
        for idx in range(16):
            # 중지 요청 확인
            if generation_sessions:
                # 세션에서 클라이언트 ID 찾기
                client_id = None
                for cid, session in generation_sessions.items():
                    if session.get("session_id") == session_id:
                        client_id = cid
                        break
                
                if client_id and generation_sessions.get(client_id, {}).get("status") == "stopped":
                    yield self._create_status(
                        session_id, idx, step_statuses,
                        chapter_txt, comments_txt, estimated_times,
                        status_message="생성이 중지되었습니다."
                    )
                    return
            
            # 재생성 모드에서는 7단계부터 시작
            if is_regeneration and idx < 7:
                step_statuses[idx].status = "skipped"
                step_statuses[idx].result = "재생성 모드 - 이전 결과 유지"
                continue
            
            # 단계 시작
            step_start = time.time()
            step_statuses[idx].status = "running"
            
            # 진행 상황 전송
            yield self._create_status(
                session_id, idx, step_statuses, 
                chapter_txt, comments_txt, estimated_times
            )
            
            try:
                # 각 단계별 처리
                if idx == 0:  # 컨셉 정리
                    self.steps[0] = await self.ai_client.chat("concept_refiner", concept, self.model, temperatures=self.temperatures)
                    step_statuses[0].result = self.steps[0]
                    
                elif idx == 1:  # 세계관 설계
                    self.steps[1] = await self.ai_client.chat("world_builder", self.steps[0], self.model, temperatures=self.temperatures)
                    step_statuses[1].result = self.steps[1]
                    
                elif idx == 2:  # 캐릭터 설계
                    character_prompt = f"{self.steps[0]}\n\n{self.steps[1]}"
                    self.steps[2] = await self.ai_client.chat("character_designer", character_prompt, self.model, temperatures=self.temperatures)
                    step_statuses[2].result = self.steps[2]
                    
                elif idx == 3:  # 장기 플롯
                    plot_prompt = f"{self.steps[1]}\n\n{self.steps[2]}"
                    self.steps[3] = await self.ai_client.chat("long_plot_planner", plot_prompt, self.model, temperatures=self.temperatures)
                    step_statuses[3].result = self.steps[3]
                    
                elif idx == 4:  # 에피소드 계획
                    # 자동으로 이전 회차들의 요약 가져오기
                    auto_summaries = self.get_previous_summaries(chapter_num)
                    if not auto_summaries and prev_summary:
                        # 자동 요약이 없고 사용자가 입력한 요약이 있으면 사용
                        auto_summaries = f"[이전 요약]\n{prev_summary}"
                    
                    ep_prompt = self.steps[3]
                    if auto_summaries:
                        ep_prompt += f"\n\n[이전 회차 요약]\n{auto_summaries}"
                    ep_prompt += f"\n\n제{chapter_num}화의 에피소드를 계획해주세요."
                    self.steps[4] = await self.ai_client.chat("episode_planner", ep_prompt, self.model, temperatures=self.temperatures)
                    step_statuses[4].result = self.steps[4]
                    
                elif idx == 5:  # 장면 설계
                    scene_prompt = f"{self.steps[4]}\n\n제{chapter_num}화의 상세한 장면 구성을 설계해주세요."
                    self.steps[5] = await self.ai_client.chat("scene_designer", scene_prompt, self.model, temperatures=self.temperatures)
                    step_statuses[5].result = self.steps[5]
                    
                elif idx == 6:  # 템포 조절
                    pacing_prompt = f"{self.steps[5]}\n\n제{chapter_num}화의 템포와 리듬을 최적화해주세요."
                    self.steps[6] = await self.ai_client.chat("pacing_controller", pacing_prompt, self.model, temperatures=self.temperatures)
                    step_statuses[6].result = self.steps[6]
                    
                elif idx == 7:  # 회차 작성
                    if is_regeneration:
                        chapter_prompt = f"""[원본 컨셉]
{concept}

[이전 생성된 회차]
{self.steps[7] if self.steps[7] else '이전 회차 내용'}

[사용자 피드백]
{feedback}

위 피드백을 반영하여 회차를 다시 작성해주세요.
**필수 분량: 5,500자~6,500자** (절대 범위 초과 금지!)

⚠️ 중요: 회차 번호를 본문에 직접 쓰지 마세요! 본문 내용만 작성하세요.
"""
                    else:
                        chapter_prompt = f"""{self.steps[6]}

【작성 지시사항】
1. 제{chapter_num}화를 작성하세요.
2. **필수 분량: 5,500자~6,500자** (절대 범위 초과 금지!)
3. **주인공은 반드시 남자로 작성하세요**
4. **위의 장면 설계와 템포 조절을 반드시 따라주세요**
5. 구성: 강렬한 도입부, 갈등 심화, 긴장감 최고조, 클리프행어
6. 이전 회차와의 자연스러운 연결
7. 독자를 사로잡는 몰입감 있는 서술

⚠️ 중요: 회차 번호를 본문에 직접 쓰지 마세요! 본문 내용만 작성하세요."""
                    
                    chapter_txt = await self.ai_client.chat("chapter_writer", chapter_prompt, self.model, temperatures=self.temperatures)
                    
                    # 회차 번호 제거 (혹시 AI가 추가했을 경우)
                    chapter_txt = re.sub(r'^\s*\[?제?\d+화\]?\s*[:：\-]?\s*[^\n]*?\n', '', chapter_txt, count=1)
                    chapter_txt = re.sub(r'^\s*\[?제?\d+화\]?\s*$', '', chapter_txt, flags=re.MULTILINE)
                    chapter_txt = chapter_txt.strip()
                    
                    # 회차 번호 추가
                    chapter_txt = f"[제{chapter_num}화]\n\n{chapter_txt}"
                    # 백엔드 후처리로 서식 강제 교정
                    chapter_txt = self._postprocess_text(chapter_txt)
                    self.steps[7] = chapter_txt  # 전체 텍스트 저장
                    step_statuses[7].result = f"📄 {chapter_num}화 생성 완료 ({len(chapter_txt):,}자)"
                    
                elif idx == 8:  # 연결성 검사
                    self.steps[8] = await self.ai_client.chat("continuity_checker", chapter_txt, self.model, temperatures=self.temperatures)
                    step_statuses[8].result = self.steps[8]
                    
                elif idx == 9:  # 설정 검사
                    self.steps[9] = await self.ai_client.chat("setting_guard", chapter_txt, self.model, temperatures=self.temperatures)
                    step_statuses[9].result = self.steps[9]
                    
                elif idx == 10:  # 포맷 검사
                    self.steps[10] = await self.ai_client.chat("format_checker", chapter_txt, self.model, temperatures=self.temperatures)
                    step_statuses[10].result = self.steps[10]
                    
                elif idx == 11:  # 복선 관리
                    self.steps[11] = await self.ai_client.chat("foreshadowing_manager", chapter_txt, self.model, temperatures=self.temperatures)
                    step_statuses[11].result = self.steps[11]
                    
                elif idx == 12:  # 댓글 수집 (건너뛰기)
                    # 댓글 기능 비활성화
                    self.steps[12] = "댓글 수집 건너뛰기"
                    step_statuses[12].result = "댓글 수집 건너뛰기"
                    
                elif idx == 13:  # 댓글 분석 (건너뛰기)
                    # 댓글 기능 비활성화
                    self.steps[13] = "댓글 분석 건너뛰기"
                    step_statuses[13].result = "댓글 분석 건너뛰기"
                    
                elif idx == 14:  # 댓글 선정 (건너뛰기)
                    # 댓글 기능 비활성화
                    comments_txt = ""
                    self.steps[14] = []
                    step_statuses[14].result = "댓글 선정 건너뛰기"
                    
                elif idx == 15:  # 통합 검토
                    orch_input = "\n\n".join([f"### {t[0]}\n{c}" for t, c in zip(STEP_TITLES[:15], self.steps[:15]) if isinstance(c, str)])
                    final_review = await self.ai_client.chat("orchestrator", orch_input, self.model, temperatures=self.temperatures)
                    self.steps[15] = final_review
                    step_statuses[15].result = final_review
                
                # 단계 완료 (7단계 이전은 이미 설정했으므로 건너뜀)
                step_statuses[idx].status = "completed"
                if idx >= 7 and not hasattr(step_statuses[idx], 'result'):
                    step_statuses[idx].result = self.steps[idx] if isinstance(self.steps[idx], str) else str(self.steps[idx])
                step_statuses[idx].elapsed_time = time.time() - step_start
                
            except Exception as e:
                step_statuses[idx].status = "error"
                step_statuses[idx].error = str(e)
                raise e
        
        # 회차 생성 완료 후 자동 요약 생성
        if chapter_txt:
            chapter_summary = await self.generate_chapter_summary(chapter_num, chapter_txt)
            # 요약을 상태에 포함하여 클라이언트에 전달
            final_status = self._create_status(
                session_id, 16, step_statuses,
                chapter_txt, comments_txt, estimated_times
            )
            # 요약 추가 (커스텀 필드로)
            final_status.chapter_summary = chapter_summary
        else:
            final_status = self._create_status(
                session_id, 16, step_statuses,
                chapter_txt, comments_txt, estimated_times
            )
        
        # 최종 상태 전송
        yield final_status

    def _postprocess_text(self, text: str) -> str:
        """서식 후처리: 따옴표 내부 개행 제거, 공백 정규화, 문단 간 빈 줄 강제"""
        import re

        if not text:
            return text

        # 1) 따옴표 내부 개행/연속 공백 정리 (더 강력하게)
        def _collapse_within_quotes(pattern: str, s: str) -> str:
            def repl(m):
                inner = m.group(1)
                # 모든 개행과 탭을 공백으로
                inner = re.sub(r"[\r\n\t]+", " ", inner)
                # 연속된 공백을 하나로
                inner = re.sub(r"\s+", " ", inner).strip()
                return f"{m.group(0)[0]}{inner}{m.group(0)[-1]}"
            return re.sub(pattern, repl, s, flags=re.DOTALL)

        # 큰따옴표와 작은따옴표 내부 정리
        text = _collapse_within_quotes(r'"(.*?)"', text)
        text = _collapse_within_quotes(r"'(.*?)'", text)

        # 2) 따옴표 경계 공백 정리
        text = re.sub(r'\s+"', ' "', text)
        text = re.sub(r'"\s+', '" ', text)
        text = re.sub(r"\s+'", " '", text)
        text = re.sub(r"'\s+", "' ", text)

        # 3) 대사/지문 사이 빈 줄 강제 (더 정확하게)
        # "대사" 다음에 바로 지문이 오는 경우
        text = re.sub(r'(".*?")\s*([^"\n\s\'])', r'\1\n\n\2', text, flags=re.DOTALL)
        # 지문 다음에 바로 "대사"가 오는 경우
        text = re.sub(r"([.!?])\s*(\")", r"\1\n\n\2", text)
        # '생각' 처리
        text = re.sub(r"('.*?')\s*([^'\n\s\"])", r"\1\n\n\2", text, flags=re.DOTALL)
        text = re.sub(r"([.!?])\s*(')", r"\1\n\n\2", text)

        # 4) 일반 문장 사이 빈 줄 확보
        text = re.sub(r'([.!?])(?![\'\"]\s*$)\s+([가-힣A-Za-z])', r'\1\n\n\2', text)

        # 5) 3줄 이상 공백을 2줄로 축소
        text = re.sub(r'\n{3,}', '\n\n', text)

        # 6) 추가: 따옴표 끝 공백 제거
        text = re.sub(r'"\s+', '"', text)
        text = re.sub(r'\s+"', '"', text)
        text = re.sub(r"'\s+", "'", text)
        text = re.sub(r"\s+'", "'", text)

        return text.strip()
    
    
    async def _collect_reviews(self, chapter_txt: str) -> Dict[str, str]:
        """리뷰어 평가 수집 - 통합 호출 방식"""
        # 1번의 API 호출로 10개 댓글 모두 생성
        all_comments = await self.ai_client.chat("comment_collector_integrated", chapter_txt, self.model)
        
        # 응답 파싱
        reviews = self._parse_integrated_comments(all_comments)
        
        return reviews
    
    def _parse_integrated_comments(self, response: str) -> Dict[str, str]:
        """통합 댓글 응답 파싱"""
        reviews = {
            'cold': '',
            'generous': '', 
            'backseat': '',
            'writing': '',
            'character': '',
            'setting': '',
            'emotional': '',
            'pace': '',
            'cliche': '',
            'simple': ''
        }
        
        # 응답을 줄 단위로 파싱
        lines = response.split('\n')
        
        tag_map = {
            '[까칠한]:': 'cold',
            '[호의적]:': 'generous',
            '[훈수]:': 'backseat',
            '[문체]:': 'writing',
            '[캐릭터]:': 'character',
            '[설정]:': 'setting',
            '[감성]:': 'emotional',
            '[속도]:': 'pace',
            '[클리셰]:': 'cliche',
            '[단순]:': 'simple'
        }
        
        for line in lines:
            line = line.strip()
            for tag, key in tag_map.items():
                if line.startswith(tag):
                    reviews[key] = line.replace(tag, '').strip()
                    break
        
        return reviews
    
    def _analyze_quality(self, check_results: List[str]) -> int:
        """품질 점수 분석"""
        quality_score = 0
        for result in check_results:
            if "OK" in result:
                quality_score += 1
        if "5,500" in check_results[2] or "6,000" in check_results[2]:
            quality_score += 1
        return quality_score
    
    def _categorize_reviews(self, reviews: Dict[str, str], quality_score: int):
        """리뷰 분류"""
        if quality_score >= 3:
            # 긍정 위주
            positive_reviews = [
                reviews['generous'], reviews['emotional'], reviews['writing'],
                reviews['character'], reviews['simple'], reviews['setting'], reviews['pace']
            ]
            negative_reviews = [reviews['cold'], reviews['cliche'], reviews['backseat']]
            comment_type = "👍 긍정적 반응이 많음"
        elif quality_score >= 2:
            # 균형
            positive_reviews = [
                reviews['generous'], reviews['writing'], reviews['character'],
                reviews['emotional'], reviews['simple']
            ]
            negative_reviews = [
                reviews['cold'], reviews['cliche'], reviews['pace'],
                reviews['backseat'], reviews['setting']
            ]
            comment_type = "😐 긍정/부정 반응이 엇갈림"
        else:
            # 부정 위주
            positive_reviews = [reviews['generous'], reviews['writing'], reviews['emotional']]
            negative_reviews = [
                reviews['cold'], reviews['cliche'], reviews['pace'],
                reviews['backseat'], reviews['setting'], reviews['character'], reviews['simple']
            ]
            comment_type = "👎 부정적 반응이 많음"
        
        return comment_type, positive_reviews, negative_reviews
    
    def _create_status(
        self,
        session_id: str,
        current_step: int,
        step_statuses: List[StepStatus],
        chapter_text: str,
        comments: str,
        estimated_times: List[float],
        status_message: str = None
    ) -> PipelineStatus:
        """현재 상태 객체 생성"""
        elapsed = time.time() - self.start_time
        
        # 진행률 계산
        if status_message:
            # 명시적으로 전달된 상태 메시지 사용
            progress_percent = int((current_step / 16) * 100)
            estimated_remaining = 0
        elif current_step >= 16:
            progress_percent = 100
            estimated_remaining = 0
            status_message = "✅ 모든 단계 완료!"
        else:
            progress_percent = int((current_step / 16) * 100)
            estimated_remaining = sum(estimated_times[current_step:])
            emoji = ["📝", "🌍", "👥", "📊", "📅", "🎬", "⏱️", "✍️", 
                    "🔍", "🛡️", "📏", "🔮", "❄️", "☀️", "💡", "🎭"][current_step]
            status_message = f"{emoji} 진행 중: {STEP_TITLES[current_step][0]}"
        
        return PipelineStatus(
            session_id=session_id,
            current_step=current_step,
            total_steps=16,
            progress_percent=progress_percent,
            elapsed_time=elapsed,
            estimated_remaining=estimated_remaining,
            status_message=status_message,
            steps=step_statuses,
            chapter_text=chapter_text if chapter_text else None,
            comments=comments if comments else None
        )
    
    async def generate_chapter_summary(self, chapter_num: int, chapter_text: str) -> str:
        """회차 자동 요약 생성"""
        summary = await self.ai_client.chat(
            role="chapter_summarizer",
            user_content=chapter_text,
            model=self.model,
            temperatures=self.temperatures
        )
        self.chapter_summaries[chapter_num] = summary
        return summary
    
    def get_previous_summaries(self, current_chapter_num: int) -> str:
        """이전 회차들의 요약 가져오기"""
        if current_chapter_num <= 1:
            return ""
        
        summaries = []
        for i in range(1, current_chapter_num):
            if i in self.chapter_summaries:
                summaries.append(f"[제{i}화 요약]\n{self.chapter_summaries[i]}")
        
        if summaries:
            return "\n\n".join(summaries)
        return ""
    
    def set_chapter_summary(self, chapter_num: int, summary: str):
        """회차 요약 직접 설정 (연속 생성 시 사용)"""
        self.chapter_summaries[chapter_num] = summary