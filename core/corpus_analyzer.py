"""
코퍼스 분석 모듈
400개의 웹소설 작품을 분석하여 패턴을 추출합니다.
"""
import os
import json
import asyncio
from typing import Dict, List, Any, Tuple, Optional
from collections import Counter
import pandas as pd
from config import settings


def load_metadata(xlsx_path: str) -> pd.DataFrame:
    """메타데이터 엑셀 파일 로드"""
    try:
        return pd.read_excel(xlsx_path)
    except Exception as e:
        print(f"메타데이터 로드 실패: {e}")
        return pd.DataFrame()


def list_txt_files(dir_path: str) -> Dict[str, str]:
    """TXT 파일 목록 생성 (파일명: 절대경로)"""
    files = {}
    if os.path.exists(dir_path):
        for f in os.listdir(dir_path):
            if f.endswith('.txt'):
                files[f] = os.path.join(dir_path, f)
    return files


def match_files_by_metadata(metadata_df: pd.DataFrame, txt_files: Dict[str, str]) -> List[Dict[str, Any]]:
    """메타데이터와 실제 파일 매칭"""
    matched = []
    for _, row in metadata_df.iterrows():
        filename = row.get('filename', '')
        if filename in txt_files:
            matched.append({
                'path': txt_files[filename],
                'title': row.get('title', ''),
                'metadata': row.to_dict()
            })
    return matched


def find_chapter_spans_with_title(text: str, title: str) -> List[Tuple[int, int, int]]:
    """제목 기반 챕터 구분 (title-N화 형식)"""
    import re
    
    if not title:
        return []
    
    patterns = [
        rf'^\s*{re.escape(title)}\s*[-–—]\s*(\d+)\s*화\s*$',           # 제목-1화
        rf'^\s*{re.escape(title)}\s*[-–—]?\s*제?\s*(\d+)\s*화\s*$',    # 제목 제1화 / 제목1화
        rf'^\s*{re.escape(title)}\s*[:：]\s*(\d+)\s*화\s*$',          # 제목: 1화
    ]
    
    marks = []
    for pattern in patterns:
        for match in re.finditer(pattern, text, flags=re.MULTILINE):
            try:
                chapter_num = int(match.group(1))
                marks.append((chapter_num, match.start()))
            except:
                pass
    
    if not marks:
        return []
    
    # 위치순 정렬
    marks.sort(key=lambda x: x[1])
    
    # 구간 생성
    spans = []
    for i, (ch_num, start) in enumerate(marks):
        end = marks[i+1][1] if i+1 < len(marks) else len(text)
        spans.append((ch_num, start, end))
    
    return spans


def match_files_by_metadata(metadata_df: pd.DataFrame, txt_files: Dict[str, str]) -> List[Dict[str, Any]]:
    """메타데이터와 실제 파일 매칭 (장르 필터링 포함)"""
    matched = []
    for _, row in metadata_df.iterrows():
        filename = row.get('filename', '')
        genre = row.get('genre', '')
        
        # 대상 장르인지 확인
        if hasattr(settings, 'CORPUS_TARGET_GENRES') and settings.CORPUS_TARGET_GENRES:
            if genre not in settings.CORPUS_TARGET_GENRES:
                continue
                
        if filename in txt_files:
            matched.append({
                'path': txt_files[filename],
                'title': row.get('title', ''),
                'metadata': row.to_dict()
            })
    return matched


def find_chapter_spans_fallback(text: str) -> List[Tuple[int, int, int]]:
    """일반적인 챕터 마커로 구분 (fallback)"""
    import re
    patterns = [
        r'^\s*제?\s*(\d+)\s*화[\s:：]',
        r'^\s*Chapter\s*(\d+)',
        r'^\s*\d+\.\s+[^\n]+',
        r'^={3,}.*?제?\s*(\d+)\s*화.*?={3,}',
    ]
    
    marks = []
    for pattern in patterns:
        for match in re.finditer(pattern, text, flags=re.MULTILINE):
            try:
                if match.lastindex:
                    ch_num = int(match.group(1))
                else:
                    ch_num = int(match.group(0).split('.')[0])
                marks.append((ch_num, match.start()))
            except:
                pass
    
    if not marks:
        return []
    
    marks.sort(key=lambda x: x[1])
    
    spans = []
    for i, (ch_num, start) in enumerate(marks):
        end = marks[i+1][1] if i+1 < len(marks) else len(text)
        spans.append((ch_num, start, end))
    
    return spans


def sample_chapter_numbers(total_chapters: int) -> List[int]:
    """분석할 챕터 번호 선택"""
    if total_chapters <= 0:
        return []
    
    samples = []
    
    # 초반부 (0-3화)
    for i in range(0, min(4, total_chapters + 1)):
        samples.append(i)
    
    # 중요 지점
    key_points = [10, int(total_chapters * 0.25), int(total_chapters * 0.5), 
                  int(total_chapters * 0.75), total_chapters - 1, total_chapters]
    
    for point in key_points:
        if 0 < point <= total_chapters and point not in samples:
            samples.append(point)
    
    return sorted(set(samples))


def extract_samples(text: str, spans: List[Tuple[int, int, int]], max_chars: int = 20000) -> str:
    """챕터 샘플 추출"""
    if not spans:
        # 챕터 구분이 없으면 시작/중간/끝 샘플링
        chunk_size = max_chars // 3
        samples = [
            text[:chunk_size],
            text[len(text)//2 - chunk_size//2:len(text)//2 + chunk_size//2],
            text[-chunk_size:]
        ]
        return "\n\n[...]\n\n".join(s for s in samples if s)
    
    # 챕터별 샘플링
    chapter_dict = {ch: (s, e) for ch, s, e in spans}
    total_chapters = max(ch for ch, _, _ in spans)
    sample_chapters = sample_chapter_numbers(total_chapters)
    
    samples = []
    chars_per_chapter = max_chars // len(sample_chapters) if sample_chapters else max_chars
    
    for ch_num in sample_chapters:
        if ch_num in chapter_dict:
            start, end = chapter_dict[ch_num]
            content = text[start:end][:chars_per_chapter]
            samples.append(f"=== {ch_num}화 ===\n{content}")
    
    return "\n\n[...]\n\n".join(samples)


async def _analyze_one_file(ai_client, model: str, path: str, title: str = None) -> Dict[str, Any]:
    """단일 파일 분석"""
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            full_text = f.read()
        
        # 챕터 구분 시도
        spans = find_chapter_spans_with_title(full_text, title) if title else []
        if not spans:
            spans = find_chapter_spans_fallback(full_text)
        
        # 전체 분석용 샘플
        snippet = extract_samples(full_text, spans, max_chars=settings.CORPUS_CHUNK_CHARS)
        
        # 전체 분석: 프롬프트는 prompt_기존작품분석.md에 정의된 내용을 그대로 사용
        raw_global = await ai_client.chat("existing_works_analyzer", snippet, model)
        try:
            global_analysis = json.loads(raw_global)
        except Exception:
            # 재시도 1회 (혹시 마크다운/설명 섞이면 JSON만 추출)
            import re
            m = re.search(r"\{[\s\S]*\}$", raw_global.strip())
            global_analysis = json.loads(m.group(0)) if m else {}
        
        # 1-25화 구간별 분석
        chapter_buckets_analysis = {}
        max_chapters = getattr(settings, 'CORPUS_MAX_CHAPTERS', 25)
        if spans:
            for ch_num in range(1, max_chapters + 1):
                chapter_span = next(((c, s, e) for c, s, e in spans if c == ch_num), None)
                if chapter_span:
                    ch_text = full_text[chapter_span[1]:chapter_span[2]]
                    # 글자수 제한 없음으로 설정
                    ch_snippet = ch_text  # 5000자 제한 제거
                    try:
                        # 챕터 분석: 프롬프트 원문을 그대로 사용
                        raw_ch = await ai_client.chat("existing_works_chapter_analyzer", ch_snippet, model)
                        chapter_buckets_analysis[str(ch_num)] = json.loads(raw_ch)
                    except Exception as e:
                        print(f"챕터 {ch_num} 분석 오류: {e}")
        
        global_analysis["chapter_buckets_analysis"] = chapter_buckets_analysis
        return global_analysis
        
    except Exception as e:
        print(f"파일 분석 오류 ({path}): {e}")
        return {}


def merge_results(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """분석 결과 병합"""
    from collections import Counter
    
    def top(counter, k):
        return [x for x, _ in counter.most_common(k)]
    
    # 전체 집계
    genre = Counter()
    tropes = Counter()
    avoid = Counter()
    cliff = Counter()
    arch = Counter()
    
    # 1-25화 구간별 집계
    buckets_1_5 = Counter()
    buckets_6_10 = Counter()
    buckets_11_15 = Counter()
    buckets_16_20 = Counter()
    buckets_21_25 = Counter()
    
    for item in items:
        if not item:
            continue
            
        # 전체 데이터 집계
        for g in item.get("genre_top", []):
            genre[g] += 1
        for t in item.get("tropes_top", []):
            tropes[t] += 1
        for a in item.get("avoid_list", []):
            avoid[a] += 1
        for c in item.get("cliffhook_patterns", []):
            cliff[c] += 1
        for ar in item.get("arc_archetypes", []):
            arch[ar] += 1
        
        # 챕터별 데이터 집계
        ch_buckets = item.get("chapter_buckets_analysis", {})
        for ch_num_str, ch_data in ch_buckets.items():
            ch_num = int(ch_num_str)
            
            # 각 구간별로 집계
            if 1 <= ch_num <= 5:
                buckets_1_5.update(ch_data.get("key_beats", []))
                buckets_1_5.update(ch_data.get("tropes_used", []))
            elif 6 <= ch_num <= 10:
                buckets_6_10.update(ch_data.get("key_beats", []))
                buckets_6_10.update(ch_data.get("tropes_used", []))
            elif 11 <= ch_num <= 15:
                buckets_11_15.update(ch_data.get("key_beats", []))
                buckets_11_15.update(ch_data.get("tropes_used", []))
            elif 16 <= ch_num <= 20:
                buckets_16_20.update(ch_data.get("key_beats", []))
                buckets_16_20.update(ch_data.get("tropes_used", []))
            elif 21 <= ch_num <= 25:
                buckets_21_25.update(ch_data.get("key_beats", []))
                buckets_21_25.update(ch_data.get("tropes_used", []))
    
    return {
        "top_genres": top(genre, 15),
        "top_tropes": top(tropes, 50),
        "avoid_list": top(avoid, 50),
        "cliffhook_patterns": top(cliff, 30),
        "arc_archetypes": top(arch, 20),
        "buckets_1_25": {
            "1-5": {
                "story_phase": "도입부",
                "key_beats": top(buckets_1_5, 5),
                "tropes_used": top(buckets_1_5, 5),
                "pacing_intensity": "보통"
            },
            "6-10": {
                "story_phase": "전개부_1",
                "key_beats": top(buckets_6_10, 5),
                "tropes_used": top(buckets_6_10, 5),
                "pacing_intensity": "빠름"
            },
            "11-15": {
                "story_phase": "전개부_2",
                "key_beats": top(buckets_11_15, 5),
                "tropes_used": top(buckets_11_15, 5),
                "pacing_intensity": "빠름"
            },
            "16-20": {
                "story_phase": "절정부_준비",
                "key_beats": top(buckets_16_20, 5),
                "tropes_used": top(buckets_16_20, 5),
                "pacing_intensity": "매우빠름"
            },
            "21-25": {
                "story_phase": "절정부",
                "key_beats": top(buckets_21_25, 5),
                "tropes_used": top(buckets_21_25, 5),
                "pacing_intensity": "매우빠름"
            }
        }
    }


async def analyze_corpus_with_meta(ai_client, model: str) -> Dict[str, Any]:
    """메타데이터 기반 코퍼스 분석"""
    print("📚 코퍼스 분석 시작...")
    
    # 메타데이터 로드
    metadata_df = load_metadata(settings.METADATA_XLSX)
    if metadata_df.empty:
        print("메타데이터를 찾을 수 없습니다.")
        return {}
    
    # TXT 파일 목록
    txt_files = list_txt_files(settings.CORPUS_DIR)
    if not txt_files:
        print("TXT 파일을 찾을 수 없습니다.")
        return {}
    
    # 매칭
    matched_files = match_files_by_metadata(metadata_df, txt_files)
    matched_files = matched_files[:settings.CORPUS_MAX_FILES]
    
    print(f"분석 대상: {len(matched_files)}개 작품")
    
    # 동시 처리 제한
    semaphore = asyncio.Semaphore(5)
    
    async def analyze_with_limit(file_info):
        async with semaphore:
            return await _analyze_one_file(
                ai_client, 
                model, 
                file_info['path'], 
                file_info['title']
            )
    
    # 병렬 분석
    tasks = [analyze_with_limit(f) for f in matched_files]
    results = await asyncio.gather(*tasks)
    
    # 결과 병합
    merged = merge_results(results)
    
    # 저장
    os.makedirs(os.path.dirname(settings.CORPUS_ANALYSIS_PATH), exist_ok=True)
    with open(settings.CORPUS_ANALYSIS_PATH, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)
    
    print(f"✅ 코퍼스 분석 완료. 결과 저장: {settings.CORPUS_ANALYSIS_PATH}")
    return merged

