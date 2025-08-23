# -*- coding: utf-8 -*-
"""
연속 회차 생성을 위한 BatchPipeline
거시적 목표 인식과 상태 관리를 담당
"""
import asyncio
import time
import json
from typing import AsyncGenerator, Dict, List, Optional, Any
from datetime import datetime

from .pipeline import ChapterPipeline
from models.schemas import PipelineStatus, StepStatus
from config.settings import STEP_TITLES
from config import settings
from config import prompts
from core.prompt_composer import PromptComposer
import os


class BatchPipeline:
    """
    연속 회차 생성을 위한 파이프라인
    각 AI 에이전트가 전체 작업 목표를 인지하도록 거시적 맥락 제공
    """
    
    def __init__(self, ai_client, model: str, temperatures: Optional[dict] = None):
        self.ai_client = ai_client
        self.model = model
        self.temperatures = temperatures or {}
        
        # 전체 작업 정보
        self.total_chapters = 1
        self.current_chapter = 1
        self.start_chapter = 1
        
        # 작품 전체 설정 (1화에서 생성, 이후 재사용/보강)
        self.world_setting = None       # 세계관 설정
        self.character_profiles = {}    # 캐릭터 프로필들
        self.long_plot = None          # 장기 플롯
        self.concept = None            # 작품 컨셉
        
        # 회차별 데이터
        self.chapter_summaries = {}     # {회차: 요약}
        self.foreshadowing_log = []     # 복선 기록
        self.chapter_data = {}          # 각 회차의 상세 데이터
        
        # 개별 파이프라인 인스턴스
        self.single_pipeline = ChapterPipeline(ai_client, model, temperatures=self.temperatures)
        
        # 프롬프트 조합기 초기화
        self.prompt_composer = PromptComposer(prompts.ROLE_PROMPTS)
        
        # 코퍼스 인사이트 로드
        self.corpus_insights = None
        if os.path.exists(settings.CORPUS_ANALYSIS_PATH):
            try:
                with open(settings.CORPUS_ANALYSIS_PATH, "r", encoding="utf-8") as f:
                    self.corpus_insights = json.load(f)
                    print(f"✅ 코퍼스 인사이트 로드 완료: {len(self.corpus_insights.get('top_tropes', []))}개 트로프")
            except Exception as e:
                print(f"❌ 코퍼스 인사이트 로드 실패: {e}")
    
    def set_batch_info(self, start_chapter: int, total_chapters: int, concept: str):
        """연속 생성 정보 설정"""
        self.start_chapter = start_chapter
        self.total_chapters = total_chapters
        self.current_chapter = start_chapter
        self.concept = concept
        
        print(f"📚 연속 생성 설정: {start_chapter}화~{start_chapter + total_chapters - 1}화 (총 {total_chapters}개)")
    
    async def generate_batch(
        self, 
        concept: str,
        start_chapter: int,
        total_chapters: int,
        prev_summary: str = "",
        session_id: str = "",
        generation_sessions: dict = None
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        연속 회차 생성 메인 함수
        각 회차마다 거시적 맥락을 제공하여 생성
        """
        self.set_batch_info(start_chapter, total_chapters, concept)
        
        for chapter_num in range(start_chapter, start_chapter + total_chapters):
            self.current_chapter = chapter_num
            
            # 중지 요청 확인
            if generation_sessions:
                client_id = self._find_client_id(session_id, generation_sessions)
                if client_id and generation_sessions.get(client_id, {}).get("status") == "stopped":
                    yield {
                        "type": "batch_stopped",
                        "chapter_num": chapter_num,
                        "message": f"연속 생성이 중지되었습니다. (완료: {chapter_num - start_chapter}화)"
                    }
                    return
            
            print(f"\n🎭 제{chapter_num}화 생성 시작 ({chapter_num - start_chapter + 1}/{total_chapters})")
            
            # 1화인지 확인
            is_first_chapter = (chapter_num == start_chapter)
            
            # 거시적 맥락 생성
            macro_context = await self._create_macro_context(chapter_num, is_first_chapter)
            # 서술 시점이 세션 컨텍스트에 있다면 포함 (메인에서 전달되었을 경우 generation_sessions에 저장 가능)
            try:
                client_id = self._find_client_id(session_id, generation_sessions) if generation_sessions else None
                if client_id and generation_sessions.get(client_id, {}).get('narration'):
                    macro_context['narration'] = generation_sessions[client_id]['narration']
                if client_id and generation_sessions.get(client_id, {}).get('prompt_mode'):
                    macro_context['prompt_mode'] = generation_sessions[client_id]['prompt_mode']
            except Exception:
                pass
            
            # 이전 회차 요약 가져오기
            current_prev_summary = self._get_previous_summaries(chapter_num)
            if not current_prev_summary and prev_summary:
                current_prev_summary = prev_summary
            
            # 개별 회차 생성 (최적화된 파이프라인 사용)
            chapter_result = None
            async for status in self._generate_single_chapter_optimized(
                chapter_num=chapter_num,
                is_first_chapter=is_first_chapter,
                macro_context=macro_context,
                prev_summary=current_prev_summary,
                session_id=session_id,
                generation_sessions=generation_sessions
            ):
                # 진행 상황을 배치 정보와 함께 전달
                batch_status = {
                    "type": "chapter_progress",
                    "chapter_num": chapter_num,
                    "batch_info": {
                        "current": chapter_num - start_chapter + 1,
                        "total": total_chapters,
                        "progress_percent": ((chapter_num - start_chapter) / total_chapters) * 100
                    },
                    "chapter_status": status.dict() if hasattr(status, 'dict') else status
                }
                yield batch_status
                
                # 완료된 경우 결과 저장
                if isinstance(status, PipelineStatus) and status.current_step >= status.total_steps:
                    chapter_result = status
            
            # 회차 완료 처리
            if chapter_result:
                await self._process_completed_chapter(chapter_num, chapter_result, is_first_chapter)
                
                yield {
                    "type": "chapter_complete",
                    "chapter_num": chapter_num,
                    "chapter_data": {
                        "text": chapter_result.chapter_text,
                        "comments": chapter_result.comments,
                        "summary": getattr(chapter_result, 'chapter_summary', None)
                    },
                    "batch_info": {
                        "current": chapter_num - start_chapter + 1,
                        "total": total_chapters,
                        "completed": chapter_num - start_chapter + 1
                    }
                }
        
        # 전체 배치 완료
        print(f"🏁 배치 완료 메시지 생성 중... (총 {total_chapters}개 완료)")
        yield {
            "type": "batch_complete",
            "total_chapters": total_chapters,
            "completed_chapters": len(self.chapter_data),
            "message": f"연속 생성 완료! 총 {total_chapters}개 회차 생성됨"
        }
        print(f"🏁 배치 완료 메시지 전송됨!")
    
    async def _create_macro_context(self, chapter_num: int, is_first_chapter: bool) -> Dict[str, Any]:
        """거시적 맥락 정보 생성"""
        context = {
            "total_chapters": self.total_chapters,
            "current_chapter": chapter_num,
            "is_first_chapter": is_first_chapter,
            "chapter_position": {
                "current": chapter_num - self.start_chapter + 1,
                "total": self.total_chapters,
                "percentage": ((chapter_num - self.start_chapter + 1) / self.total_chapters) * 100
            },
            "story_phase": self._determine_story_phase(chapter_num),
            "cached_settings": {
                "world_setting": self.world_setting,
                "character_profiles": self.character_profiles,
                "long_plot": self.long_plot,
                "concept": self.concept
            },
            "previous_summaries": self._get_previous_summaries(chapter_num),
            "foreshadowing_log": self.foreshadowing_log.copy(),
            "corpus_insights": self.corpus_insights  # 코퍼스 인사이트 추가
        }
        
        return context
    
    def _determine_story_phase(self, chapter_num: int) -> str:
        """현재 회차가 전체 스토리에서 어느 단계인지 판단"""
        position = (chapter_num - self.start_chapter + 1) / self.total_chapters
        
        if position <= 0.25:
            return "도입부"  # 설정 소개, 갈등 제시
        elif position <= 0.5:
            return "전개부_1"  # 갈등 심화
        elif position <= 0.75:
            return "전개부_2"  # 위기 고조
        else:
            return "절정부"  # 클라이맥스 및 해결
    
    async def _generate_single_chapter_optimized(
        self,
        chapter_num: int,
        is_first_chapter: bool,
        macro_context: Dict[str, Any],
        prev_summary: str,
        session_id: str,
        generation_sessions: dict
    ) -> AsyncGenerator[PipelineStatus, None]:
        """
        최적화된 단일 회차 생성
        1화: 전체 파이프라인 실행
        2화 이후: 필수 단계만 실행
        """
        if is_first_chapter:
            # 1화: 전체 단계 실행 (15단계)
            print("🔧 1화 생성: 전체 파이프라인 실행")
            async for status in self.single_pipeline.generate(
                concept=self.concept,
                chapter_num=chapter_num,
                prev_summary=prev_summary,
                feedback="",
                session_id=session_id,
                generation_sessions=generation_sessions,
                macro_context=macro_context  # 거시적 맥락 추가
            ):
                yield status
        else:
            # 2화 이후: 최적화된 파이프라인 실행 (7-9단계)
            print(f"⚡ {chapter_num}화 생성: 최적화된 파이프라인 실행")
            async for status in self._generate_optimized_chapter(
                chapter_num=chapter_num,
                macro_context=macro_context,
                prev_summary=prev_summary,
                session_id=session_id,
                generation_sessions=generation_sessions
            ):
                yield status
    
    async def _generate_optimized_chapter(
        self,
        chapter_num: int,
        macro_context: Dict[str, Any],
        prev_summary: str,
        session_id: str,
        generation_sessions: dict
    ) -> AsyncGenerator[PipelineStatus, None]:
        """
        2화 이후를 위한 최적화된 생성 파이프라인
        필수 단계만 실행하여 API 호출 횟수 줄임
        """
        # 최적화된 단계 정의 (인덱스 기준)
        optimized_steps = [
            4,   # 에피소드 계획 (이전 요약 반영)
            5,   # 장면 설계
            6,   # 템포 조절
            7,   # 회차 작성
            8,   # 연결성 검사
            9,   # 설정 검사
            10,  # 포맷 검사
            11,  # 복선 관리
            12,  # 댓글 수집
            15   # 통합 검토
        ]
        
        start_time = time.time()
        step_statuses = [
            StepStatus(
                step_num=i,
                step_name=STEP_TITLES[i][0] if i < len(STEP_TITLES) else "완료",
                status="pending" if i in optimized_steps else "skipped",
                result=None
            ) for i in range(16)
        ]
        
        chapter_txt = ""
        comments_txt = ""
        current_step_idx = 0
        
        for step_idx in optimized_steps:
            # 중지 확인
            if generation_sessions:
                client_id = self._find_client_id(session_id, generation_sessions)
                if client_id and generation_sessions.get(client_id, {}).get("status") == "stopped":
                    return
            
            step_statuses[step_idx].status = "running"
            
            # 진행 상황 전송
            yield self._create_optimized_status(
                session_id, current_step_idx, len(optimized_steps),
                step_statuses, chapter_txt, comments_txt, start_time
            )
            
            try:
                # 거시적 맥락을 포함한 프롬프트 생성
                enhanced_prompt = self._create_enhanced_prompt(
                    step_idx, chapter_num, macro_context, prev_summary, chapter_txt
                )
                
                # API 호출
                if step_idx == 4:  # 에피소드 계획
                    result = await self.ai_client.chat("episode_planner", enhanced_prompt, self.model, temperatures=self.temperatures)
                elif step_idx == 5:  # 장면 설계
                    result = await self.ai_client.chat("scene_designer", enhanced_prompt, self.model, temperatures=self.temperatures)
                elif step_idx == 6:  # 템포 조절
                    result = await self.ai_client.chat("pacing_controller", enhanced_prompt, self.model, temperatures=self.temperatures)
                elif step_idx == 7:  # 회차 작성
                    chapter_txt = await self.ai_client.chat("chapter_writer", enhanced_prompt, self.model, temperatures=self.temperatures)
                    # 회차 번호 처리
                    import re
                    chapter_txt = re.sub(r'^\s*\[?제?\d+화\]?\s*[:：\-]?\s*[^\n]*?\n', '', chapter_txt, count=1)
                    chapter_txt = f"[제{chapter_num}화]\n\n{chapter_txt.strip()}"
                    chapter_txt = self._fix_paragraph_spacing(chapter_txt)
                    result = f"📄 {chapter_num}화 생성 완료"
                elif step_idx == 8:  # 연결성 검사
                    result = await self.ai_client.chat("continuity_checker", chapter_txt, self.model, temperatures=self.temperatures)
                elif step_idx == 9:  # 설정 검사
                    result = await self.ai_client.chat("setting_guard", chapter_txt, self.model, temperatures=self.temperatures)
                elif step_idx == 10:  # 포맷 검사
                    result = await self.ai_client.chat("format_checker", chapter_txt, self.model, temperatures=self.temperatures)
                elif step_idx == 11:  # 복선 관리
                    result = await self.ai_client.chat("foreshadowing_manager", chapter_txt, self.model, temperatures=self.temperatures)
                elif step_idx == 12:  # 댓글 수집 (건너뛰기)
                    comments_txt = ""
                    result = "댓글 수집 건너뛰기"
                elif step_idx == 15:  # 통합 검토
                    orchestrator_input = self._create_orchestrator_input(macro_context, chapter_txt)
                    result = await self.ai_client.chat("orchestrator", orchestrator_input, self.model, temperatures=self.temperatures)
                
                step_statuses[step_idx].status = "completed"
                step_statuses[step_idx].result = result
                step_statuses[step_idx].elapsed_time = time.time() - start_time
                
            except Exception as e:
                step_statuses[step_idx].status = "error"
                step_statuses[step_idx].error = str(e)
                raise e
            
            current_step_idx += 1
        
        # 회차 요약 생성
        if chapter_txt:
            chapter_summary = await self.ai_client.chat(
                role="chapter_summarizer",
                user_content=chapter_txt,
                model=self.model,
                temperatures=self.temperatures
            )
        else:
            chapter_summary = None
        
        # 최종 상태 생성
        final_status = self._create_optimized_status(
            session_id, len(optimized_steps), len(optimized_steps),
            step_statuses, chapter_txt, comments_txt, start_time
        )
        final_status.chapter_summary = chapter_summary
        
        yield final_status
    
    def _create_enhanced_prompt(
        self, 
        step_idx: int, 
        chapter_num: int, 
        macro_context: Dict[str, Any], 
        prev_summary: str,
        chapter_txt: str = ""
    ) -> str:
        """거시적 맥락을 포함한 강화된 프롬프트 생성"""
        
        # 스텝에서 역할 매핑
        role_map = {
            4: "episode_planner",
            5: "scene_designer", 
            6: "pacing_controller",
            7: "chapter_writer",
            8: "continuity_checker",
            9: "format_checker",
            10: "quality_checker",
            11: "foreshadowing_manager",
            12: "comment_collector_integrated",
            15: "orchestrator"
        }
        
        role = role_map.get(step_idx, "default")
        
        # 기본 맥락 정보
        context_info = f"""
【작업 맥락】
- 전체 작업: {macro_context['total_chapters']}화 연속 생성 중
- 현재 진행: {macro_context['current_chapter']}화 ({macro_context['chapter_position']['current']}/{macro_context['chapter_position']['total']})
- 스토리 단계: {macro_context['story_phase']}
- 진행률: {macro_context['chapter_position']['percentage']:.1f}%
{('- 서술 시점: ' + str(macro_context.get('narration'))) if macro_context.get('narration') else ''}

【작품 설정】
- 컨셉: {macro_context['cached_settings']['concept']}
- 세계관: {macro_context['cached_settings']['world_setting'] or '기본 설정'}
- 장기 플롯: {macro_context['cached_settings']['long_plot'] or '기본 플롯'}
"""
        
        if prev_summary:
            context_info += f"\n【이전 회차 요약】\n{prev_summary}\n"
        
        # PromptComposer를 사용한 프롬프트 생성
        enhanced_prompt = self.prompt_composer.compose(
            role=role,
            chapter_num=chapter_num,
            corpus_insights=self.corpus_insights,
            context={"macro_context": macro_context, "chapter_txt": chapter_txt}
        )
        
        # 단계별 특화 추가 지시사항
        additional_instructions = ""
        
        if step_idx == 4:  # 에피소드 계획
            additional_instructions = f"""
【에피소드 계획 지시사항】
위 맥락을 바탕으로 제{chapter_num}화의 에피소드를 계획해주세요.

특히 다음을 고려하세요:
1. 전체 {macro_context['total_chapters']}화 중 {macro_context['chapter_position']['current']}번째 위치임
2. 현재 {macro_context['story_phase']} 단계에 적합한 내용
3. 이전 회차들과의 자연스러운 연결
4. 다음 회차로의 자연스러운 전개 준비"""

        elif step_idx == 5:  # 장면 설계
            additional_instructions = f"""
제{chapter_num}화의 상세한 장면 구성을 설계해주세요.
전체 스토리의 {macro_context['story_phase']} 단계임을 고려하여 적절한 장면을 구성하세요."""

        elif step_idx == 6:  # 템포 조절
            additional_instructions = f"""
제{chapter_num}화의 템포와 리듬을 최적화해주세요.
{macro_context['story_phase']} 단계에 맞는 적절한 속도감을 유지하세요."""

        elif step_idx == 7:  # 회차 작성
            additional_instructions = f"""
【회차 작성 지시사항】
위 모든 맥락을 바탕으로 제{chapter_num}화를 작성하세요.

중요 고려사항:
1. 전체 {macro_context['total_chapters']}화 시리즈의 {macro_context['chapter_position']['current']}번째 회차
2. {macro_context['story_phase']} 단계에 적합한 내용과 분위기
3. 이전 회차들과의 연결성 유지
4. 다음 회차로의 자연스러운 연결점 마련
5. **필수 분량: 5,500자~6,500자**
6. **주인공은 반드시 남자로 작성**

⚠️ 회차 번호는 본문에 쓰지 마세요!"""

        elif step_idx == 8:  # 연결성 검사
            additional_instructions = f"""
다음 회차 텍스트의 연결성을 검사해주세요:

{chapter_txt}

특히 이전 회차들과의 일관성을 확인하세요."""

        elif step_idx == 12:  # 댓글 수집
            additional_instructions = f"""
다음 회차에 대한 독자 댓글을 예상해서 생성해주세요:

{chapter_txt}

전체 시리즈의 맥락을 고려하여 현실적인 독자 반응을 만들어주세요."""

        elif step_idx == 15:  # 통합 검토
            additional_instructions = f"""
【통합 검토 지시사항】
제{chapter_num}화가 전체 시리즈의 맥락에서 적절한지 검토해주세요.

검토 요소:
1. 전체 플롯과의 일치성
2. 캐릭터 일관성
3. 세계관 설정 준수
4. {macro_context['story_phase']} 단계에 적합한 내용인지
5. 다음 회차로의 연결 가능성

회차 내용:
{chapter_txt}"""
        
        # 최종 프롬프트 조합
        if additional_instructions:
            return f"{enhanced_prompt}\n\n{context_info}\n{additional_instructions}"
        else:
            return f"{enhanced_prompt}\n\n{context_info}"
    
    def _create_orchestrator_input(self, macro_context: Dict[str, Any], chapter_txt: str) -> str:
        """Orchestrator를 위한 종합적인 입력 생성"""
        # None 값 처리
        concept = macro_context.get('cached_settings', {}).get('concept', self.concept) or "미설정"
        world_setting = macro_context.get('cached_settings', {}).get('world_setting') or "미설정"
        long_plot = macro_context.get('cached_settings', {}).get('long_plot') or "미설정"
        
        # 텍스트 길이 제한 (너무 길면 AI가 처리 못할 수 있음)
        if len(world_setting) > 500:
            world_setting = world_setting[:500] + "..."
        if len(long_plot) > 500:
            long_plot = long_plot[:500] + "..."
        
        return f"""
【생성된 회차 검토】

현재 진행 상황:
- {macro_context['current_chapter']}화 / 총 {macro_context['total_chapters']}화
- 진행률: {macro_context['chapter_position']['percentage']:.1f}%

작품 컨셉: {concept[:200]}...

생성된 텍스트 일부:
{chapter_txt[:1000]}...

위 내용이 웹소설로서 적절한지 간단히 평가해주세요.
"""
    
    async def _process_completed_chapter(
        self, 
        chapter_num: int, 
        chapter_result: PipelineStatus, 
        is_first_chapter: bool
    ):
        """완료된 회차 후처리"""
        
        # 회차 데이터 저장
        self.chapter_data[chapter_num] = {
            "text": chapter_result.chapter_text,
            "comments": chapter_result.comments,
            "summary": getattr(chapter_result, 'chapter_summary', None),
            "created_at": datetime.now().isoformat()
        }
        
        # 요약 저장
        if hasattr(chapter_result, 'chapter_summary') and chapter_result.chapter_summary:
            self.chapter_summaries[chapter_num] = chapter_result.chapter_summary
        
        # 1화인 경우 기본 설정들을 캐싱
        if is_first_chapter:
            await self._cache_first_chapter_settings(chapter_result)
        
        # 복선 로그 업데이트 (추후 구현)
        # self._update_foreshadowing_log(chapter_result)
        
        print(f"✅ 제{chapter_num}화 처리 완료")
    
    async def _cache_first_chapter_settings(self, chapter_result: PipelineStatus):
        """1화 생성 결과에서 기본 설정들을 추출하여 캐싱"""
        # 파이프라인 결과에서 설정 정보 추출
        if hasattr(self.single_pipeline, 'steps'):
            steps = self.single_pipeline.steps
            if len(steps) > 3:
                self.world_setting = steps[1]      # 세계관 설계
                self.character_profiles = steps[2]  # 캐릭터 설계  
                self.long_plot = steps[3]          # 장기 플롯
                
                print("📋 1화 설정 캐싱 완료:")
                print(f"   - 세계관: {len(self.world_setting)}자")
                print(f"   - 캐릭터: {len(self.character_profiles)}자") 
                print(f"   - 장기플롯: {len(self.long_plot)}자")
    
    def _get_previous_summaries(self, current_chapter_num: int) -> str:
        """이전 회차들의 요약 가져오기"""
        if current_chapter_num <= self.start_chapter:
            return ""
        
        summaries = []
        for i in range(self.start_chapter, current_chapter_num):
            if i in self.chapter_summaries:
                summaries.append(f"[제{i}화 요약]\n{self.chapter_summaries[i]}")
        
        return "\n\n".join(summaries) if summaries else ""
    
    def _find_client_id(self, session_id: str, generation_sessions: dict) -> str:
        """세션 ID로 클라이언트 ID 찾기"""
        for client_id, session in generation_sessions.items():
            if session.get("session_id") == session_id:
                return client_id
        return None
    
    def _fix_paragraph_spacing(self, text: str) -> str:
        """대사와 지문 사이에 빈 줄 추가"""
        import re
        
        # 패턴 1: "대사" 바로 다음에 지문
        text = re.sub(r'([.!?]")\s*([^"\n])', r'\1\n\n\2', text)
        
        # 패턴 2: 지문 바로 다음에 "대사"
        text = re.sub(r'([.!?])\s*(")', r'\1\n\n\2', text)
        
        # 패턴 3: 작은따옴표 생각 전후
        text = re.sub(r"([.!?])\s*(')", r'\1\n\n\2', text)
        text = re.sub(r"(')\s*([^'\n])", r'\1\n\n\2', text)
        
        # 패턴 4: 문장이 끝나고 바로 다음 문장이 시작하는 경우
        text = re.sub(r'([.!?])\s+([가-힣A-Z])', r'\1\n\n\2', text)
        
        # 연속된 빈 줄을 하나로 줄이기
        text = re.sub(r'\n{3,}', '\n\n', text)
        
        return text


    def _create_optimized_status(
        self,
        session_id: str,
        current_step: int,
        total_steps: int,
        step_statuses: List[StepStatus],
        chapter_text: str,
        comments: str,
        start_time: float
    ) -> PipelineStatus:
        """최적화된 파이프라인용 상태 객체 생성"""
        elapsed = time.time() - start_time
        
        # 최적화된 파이프라인에서도 전체 16단계 기준으로 진행률 계산
        # 실행된 단계 수 계산
        completed_steps = sum(1 for s in step_statuses if s.status == "completed")
        running_steps = sum(1 for s in step_statuses if s.status == "running")
        total_planned_steps = sum(1 for s in step_statuses if s.status != "skipped")
        
        # 전체 16단계 기준 진행률
        progress_percent = int((completed_steps + running_steps * 0.5) / total_planned_steps * 100) if total_planned_steps > 0 else 100
        
        # 현재 실행 중인 단계 찾기
        current_step_name = "준비중"
        for i, s in enumerate(step_statuses):
            if s.status == "running":
                current_step_name = s.step_name
                break
        
        if current_step >= total_steps:
            status_message = "✅ 최적화된 생성 완료!"
            estimated_remaining = 0
        else:
            status_message = f"⚡ {current_step_name} ({current_step + 1}/{total_steps})"
            estimated_remaining = (total_steps - current_step) * 20  # 예상 시간
        
        return PipelineStatus(
            session_id=session_id,
            current_step=current_step,
            total_steps=total_steps,
            progress_percent=progress_percent,
            elapsed_time=elapsed,
            estimated_remaining=estimated_remaining,
            status_message=status_message,
            steps=step_statuses,
            chapter_text=chapter_text if chapter_text else None,
            comments=comments if comments else None
        )