"""
코퍼스 분석 실행 스크립트
한 번만 실행하면 data/corpus_analysis.json이 생성됩니다.
"""
import asyncio
import os
from core.ai_client import get_ai_client
from core.corpus_analyzer import analyze_corpus_with_meta
from config.settings import DEFAULT_MODEL

async def main():
    print("🚀 코퍼스 분석 시작...")
    # 변수에 먼저 저장
    default_corpus_dir = r'C:\Users\Hongsan\Downloads\noveltext\txt'
    default_metadata_path = r'C:\Users\Hongsan\Downloads\사신기\metadataset_v2.xlsx'
    print(f"📁 TXT 파일 경로: {os.environ.get('CORPUS_DIR', default_corpus_dir)}")
    print(f"📊 메타데이터 경로: {os.environ.get('METADATA_XLSX', default_metadata_path)}")
    
    try:
        # AI 클라이언트 생성
        ai_client = get_ai_client()  # await와 DEFAULT_MODEL 제거
        
        # 코퍼스 분석 실행
        insights = await analyze_corpus_with_meta(ai_client, DEFAULT_MODEL)
        
        if insights:
            print(f"\n✅ 분석 완료!")
            print(f"- 발견된 장르: {len(insights.get('top_genres', []))}개")
            print(f"- 발견된 트로프: {len(insights.get('top_tropes', []))}개")
            print(f"- 피해야 할 패턴: {len(insights.get('avoid_list', []))}개")
            print(f"- 클리프행어 패턴: {len(insights.get('cliffhook_patterns', []))}개")
            print(f"\n💾 결과가 data/corpus_analysis.json에 저장되었습니다.")
        else:
            print("❌ 분석 결과가 비어있습니다.")
            
    except Exception as e:
        print(f"❌ 오류 발생: {e}")

if __name__ == "__main__":
    asyncio.run(main())
