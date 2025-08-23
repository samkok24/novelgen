"""
프롬프트 조합기
역할, 챕터, 컨텍스트에 따라 동적으로 프롬프트를 구성합니다.
"""
from typing import Dict, Any, Optional, List
from config.prompts import MASTER_PROMPT_RAW
from config.prompt_policies import (
    P0_ABSOLUTE_RULES,
    P1_STYLE_POLICIES,
    P2_SUPPORT_GUIDES,
    ROLE_POLICY_MAP,
    EDITOR_SUGGESTION_FORMAT
)


class PromptComposer:
    """동적 프롬프트 조합기"""
    
    def __init__(self, base_prompts: Dict[str, str]):
        self.base_prompts = base_prompts
        
    def compose(self, 
                role: str, 
                chapter_num: Optional[int] = None,
                corpus_insights: Optional[Dict[str, Any]] = None,
                context: Optional[Dict[str, Any]] = None) -> str:
        """
        역할별 최적화된 프롬프트 생성
        
        Args:
            role: AI 에이전트 역할
            chapter_num: 현재 챕터 번호
            corpus_insights: 코퍼스 분석 결과
            context: 추가 컨텍스트 정보
        """
        # 기본 프롬프트
        base_prompt = self.base_prompts.get(role, "")
        
        # 절대 규칙 (모든 역할에 적용)
        absolute_rules = self._format_absolute_rules()
        
        # 역할별 정책
        role_policies = self._format_role_policies(role)
        
        # 코퍼스 인사이트
        corpus_guide = self._format_corpus_insights(corpus_insights, chapter_num, role)
        
        # 퇴고 역할 특별 처리
        if role == "editor" or (role == "quality_checker" and context and context.get("edit_mode")):
            return self._compose_editor_prompt(base_prompt, corpus_guide)
        
        # 일반 역할 프롬프트 조합
        sections = []
        
        # 0. 프롬프트 모드에 따라 총괄/퇴고 포함 여부 분기
        prompt_mode = (context or {}).get("macro_context", {}).get("prompt_mode") if context else None
        if prompt_mode == "master_plus_edit":
            if MASTER_PROMPT_RAW:
                sections.append(MASTER_PROMPT_RAW)
            # 퇴고 md까지 통삽입
            try:
                with open('config/prompt_퇴고.md', 'r', encoding='utf-8') as _e:
                    sections.append(_e.read())
            except Exception:
                pass
        else:
            # 종합 모드: 총괄 원문 + 역할/정책/인사이트 모두
            if MASTER_PROMPT_RAW:
                sections.append(MASTER_PROMPT_RAW)

        # 1. 기본 역할 정의 (원문 뒤에 역할 특화 내용 추가)
        if base_prompt:
            sections.append(base_prompt)
        
        # 2. 절대 규칙
        if absolute_rules and role in ["chapter_writer", "format_checker", "quality_checker"]:
            sections.append("\n=== 절대 준수 규칙 ===")
            sections.append(absolute_rules)
        
        # 3. 역할별 정책
        if role_policies:
            sections.append("\n=== 스타일 가이드 ===")
            sections.append(role_policies)
        
        # 4. 코퍼스 인사이트
        if corpus_guide:
            sections.append("\n=== 참고 데이터 ===")
            sections.append(corpus_guide)
        
        return "\n\n".join(sections)
    
    def _format_absolute_rules(self) -> str:
        """절대 규칙 포맷팅"""
        rules = []
        for key, content in P0_ABSOLUTE_RULES.items():
            rules.append(f"【{key}】\n{content}")
        return "\n\n".join(rules)
    
    def _format_role_policies(self, role: str) -> str:
        """역할별 정책 포맷팅"""
        if role not in ROLE_POLICY_MAP:
            return ""
        
        role_config = ROLE_POLICY_MAP[role]
        sections = []
        
        # 스타일 정책
        for policy_key in role_config.get("policies", []):
            if policy_key in P1_STYLE_POLICIES:
                policy = P1_STYLE_POLICIES[policy_key]
                sections.append(f"◆ {policy_key}\n{policy['content']}")
        
        # 보조 가이드
        for guide_key in role_config.get("guides", []):
            if guide_key in P2_SUPPORT_GUIDES:
                sections.append(f"◇ {guide_key}\n{P2_SUPPORT_GUIDES[guide_key]}")
        
        # 우선순위 명시
        if role_config.get("priority"):
            sections.append(f"\n★ 핵심 포커스: {role_config['priority']}")
        
        return "\n\n".join(sections)
    
    def _format_corpus_insights(self, 
                               corpus_insights: Optional[Dict[str, Any]], 
                               chapter_num: Optional[int],
                               role: str) -> str:
        """코퍼스 인사이트 포맷팅"""
        if not corpus_insights:
            return ""
        
        lines = []
        
        # 전역 인사이트 (주요 역할에만)
        if role in ["episode_planner", "chapter_writer", "scene_designer"]:
            if corpus_insights.get("top_tropes"):
                lines.append(f"◎ 인기 트로프: {', '.join(corpus_insights['top_tropes'][:10])}")
            
            if corpus_insights.get("avoid_list"):
                lines.append(f"◎ 피해야 할 패턴: {', '.join(corpus_insights['avoid_list'][:5])}")
            
            if corpus_insights.get("cliffhook_patterns"):
                lines.append(f"◎ 효과적인 클리프행어: {', '.join(corpus_insights['cliffhook_patterns'][:5])}")
        
        # 챕터별 특화 인사이트 (1-25화)
        if chapter_num and 1 <= chapter_num <= 25 and corpus_insights.get("buckets_1_25"):
            bucket_key = self._get_bucket_key(chapter_num)
            if bucket_key and corpus_insights["buckets_1_25"].get(bucket_key):
                bucket_data = corpus_insights["buckets_1_25"][bucket_key]
                
                lines.append(f"\n【{bucket_key}화 구간 레퍼런스】")
                lines.append(f"- 스토리 단계: {bucket_data.get('story_phase', 'N/A')}")
                
                if bucket_data.get("key_beats"):
                    lines.append(f"- 핵심 전개: {', '.join(bucket_data['key_beats'])}")
                
                if bucket_data.get("tropes_used"):
                    lines.append(f"- 활용 트로프: {', '.join(bucket_data['tropes_used'])}")
                
                lines.append(f"- 권장 페이싱: {bucket_data.get('pacing_intensity', '보통')}")
        
        return "\n".join(lines) if lines else ""
    
    def _get_bucket_key(self, chapter_num: int) -> str:
        """챕터 번호에 해당하는 버킷 키 반환"""
        if 1 <= chapter_num <= 5:
            return "1-5"
        elif 6 <= chapter_num <= 10:
            return "6-10"
        elif 11 <= chapter_num <= 15:
            return "11-15"
        elif 16 <= chapter_num <= 20:
            return "16-20"
        elif 21 <= chapter_num <= 25:
            return "21-25"
        return ""
    
    def _compose_editor_prompt(self, base_prompt: str, corpus_guide: str) -> str:
        """퇴고/편집 전용 프롬프트"""
        return f"""{base_prompt}

=== 편집 지침 ===
텍스트를 직접 수정하지 말고, 다음 JSON 형식으로 개선 제안만 제공하세요:

{EDITOR_SUGGESTION_FORMAT}

=== 평가 기준 ===
1. 몰입도: 독자가 계속 읽고 싶어하는가?
2. 일관성: 설정과 캐릭터가 일관되는가?
3. 페이싱: 전개 속도가 적절한가?
4. 대사: 자연스럽고 캐릭터다운가?

{corpus_guide}

편집 제안은 반드시 위 JSON 형식으로만 제공하세요."""


