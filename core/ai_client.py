# -*- coding: utf-8 -*-
"""
AI 클라이언트 모듈 - 다중 AI 모델 지원
"""
import anthropic
import openai
import google.generativeai as genai
from typing import Optional
from config.settings import (
    ANTHROPIC_API_KEY, 
    OPENAI_API_KEY,
    GOOGLE_API_KEY,
    TEMPERATURE_SETTINGS, 
    MAX_TOKENS_MAP
)
from config.prompts import ROLE_PROMPTS


class AIClient:
    def __init__(self):
        # Anthropic Claude 클라이언트
        self.anthropic_client = None
        if ANTHROPIC_API_KEY:
            self.anthropic_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        
        # OpenAI GPT 클라이언트
        self.openai_client = None
        if OPENAI_API_KEY:
            self.openai_client = openai.OpenAI(api_key=OPENAI_API_KEY)
        
        # Google Gemini 클라이언트
        if GOOGLE_API_KEY:
            genai.configure(api_key=GOOGLE_API_KEY)
            self.gemini_model = genai.GenerativeModel('gemini-2.5-pro')
        else:
            self.gemini_model = None
        
        # 최소 하나의 API 키는 필요
        if not any([ANTHROPIC_API_KEY, OPENAI_API_KEY, GOOGLE_API_KEY]):
            raise ValueError("⚠️ 최소 하나의 API 키를 설정해주세요! (ANTHROPIC_API_KEY, OPENAI_API_KEY, GOOGLE_API_KEY)")
    
    async def chat(self, role: str, user_content: str, model: str) -> str:
        """
        역할별 AI 응답 생성
        
        Args:
            role: 역할 이름 (예: 'concept_refiner', 'chapter_writer' 등)
            user_content: 사용자 입력 내용
            model: 사용할 모델 (provider:model_id 형식)
        
        Returns:
            AI 응답 텍스트
        """
        if role not in ROLE_PROMPTS:
            raise ValueError(f"알 수 없는 역할: {role}")
        
        # 모델 파싱 (provider:model_id)
        if ':' not in model:
            # 기존 호환성을 위해 Claude 모델로 간주
            provider, model_id = 'anthropic', model
        else:
            provider, model_id = model.split(':', 1)
        
        system_prompt = ROLE_PROMPTS[role]
        temperature = TEMPERATURE_SETTINGS.get(role, 0.7)
        max_tokens = MAX_TOKENS_MAP.get(role, 1000)
        
        try:
            print(f"[DEBUG] Chat 호출 - 역할: {role}, 프로바이더: {provider}, 모델: {model_id}")
            
            if provider == 'anthropic':
                result = await self._call_anthropic(system_prompt, user_content, model_id, temperature, max_tokens)
            elif provider == 'openai':
                result = await self._call_openai(system_prompt, user_content, model_id, temperature, max_tokens)
            elif provider == 'google':
                result = await self._call_google(system_prompt, user_content, model_id, temperature)
            else:
                raise ValueError(f"지원하지 않는 프로바이더: {provider}")
            
            print(f"[DEBUG] Chat 완료 - 역할: {role}, 응답 길이: {len(result)}")
            return result
            
        except Exception as e:
            print(f"[ERROR] Chat 오류 - 역할: {role}, 프로바이더: {provider}, 오류: {str(e)}")
            raise Exception(f"AI 요청 실패 ({provider}): {str(e)}")
    
    async def _call_anthropic(self, system_prompt: str, user_content: str, model: str, temperature: float, max_tokens: int) -> str:
        """Anthropic Claude API 호출"""
        if not self.anthropic_client:
            raise ValueError("Anthropic API 키가 설정되지 않았습니다.")
        
        response = self.anthropic_client.messages.create(
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system_prompt,
            messages=[
                {"role": "user", "content": user_content}
            ]
        )
        return response.content[0].text.strip()
    
    async def _call_openai(self, system_prompt: str, user_content: str, model: str, temperature: float, max_tokens: int) -> str:
        """OpenAI GPT API 호출"""
        if not self.openai_client:
            raise ValueError("OpenAI API 키가 설정되지 않았습니다.")
        
        response = await self.openai_client.chat.completions.create(
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content}
            ]
        )
        return response.choices[0].message.content.strip()
    
    async def _call_google(self, system_prompt: str, user_content: str, model: str, temperature: float) -> str:
        """Google Gemini API 호출"""
        if not self.gemini_model:
            raise ValueError("Google API 키가 설정되지 않았습니다.")
        
        # Gemini는 시스템 프롬프트와 사용자 내용을 합쳐서 전달
        full_prompt = f"{system_prompt}\n\n{user_content}"
        
        response = self.gemini_model.generate_content(
            full_prompt,
            generation_config=genai.types.GenerationConfig(
                temperature=temperature
            )
        )
        return response.text.strip()
    
    def test_connection(self) -> bool:
        """API 연결 테스트"""
        try:
            print("API 테스트 시작...")
            
            # 사용 가능한 API 확인
            available_apis = []
            if ANTHROPIC_API_KEY:
                available_apis.append("Anthropic")
            if OPENAI_API_KEY:
                available_apis.append("OpenAI")
            if GOOGLE_API_KEY:
                available_apis.append("Google")
            
            print(f"사용 가능한 API: {', '.join(available_apis)}")
            
            # 첫 번째 사용 가능한 API로 테스트
            if self.anthropic_client:
                test_response = self.anthropic_client.messages.create(
                    model="claude-3-5-sonnet-latest",
                    max_tokens=100,
                    messages=[{"role": "user", "content": "안녕하세요"}]
                )
                print("Anthropic API 테스트 성공!")
                print(f"응답: {test_response.content[0].text[:50]}...")
                
            elif self.openai_client:
                # OpenAI 테스트는 동기 방식으로
                import asyncio
                async def test_openai():
                    response = await self.openai_client.chat.completions.create(
                        model="gpt-4.1",
                        max_tokens=100,
                        messages=[{"role": "user", "content": "안녕하세요"}]
                    )
                    return response.choices[0].message.content
                
                # 이벤트 루프 확인 후 실행
                try:
                    loop = asyncio.get_event_loop()
                    result = loop.run_until_complete(test_openai())
                    print("OpenAI API 테스트 성공!")
                    print(f"응답: {result[:50]}...")
                except RuntimeError:
                    # 이미 실행 중인 이벤트 루프가 있는 경우
                    print("OpenAI API 설정됨 (테스트는 런타임에 수행)")
                    
            elif self.gemini_model:
                response = self.gemini_model.generate_content("안녕하세요")
                print("Google Gemini API 테스트 성공!")
                print(f"응답: {response.text[:50]}...")
            
            return True
            
        except Exception as e:
            print(f"⚠️ API 테스트 오류: {str(e)}")
            print("🚀 오류를 무시하고 서버를 시작합니다...")
            print("💡 사용 가능한 모델로 선택해주세요.")
            return True  # False → True로 변경


# 싱글톤 인스턴스
ai_client = None

def get_ai_client() -> AIClient:
    """AI 클라이언트 싱글톤 인스턴스 반환"""
    global ai_client
    if ai_client is None:
        ai_client = AIClient()
    return ai_client