from typing import Dict

def parse_integrated_comments(response: str) -> Dict[str, str]:
    """통합 댓글 응답 파싱"""
    reviews = {
        'cold': '',
        'warm': '', 
        'back': '',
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
        '[호의적]:': 'warm',
        '[훈수]:': 'back',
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