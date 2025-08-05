// WebSocket 연결 및 상태 관리
let ws = null;
let clientId = null;
let isGenerating = false;
let chapterList = [];

// 연속 생성 관련 상태
let batchGenerationMode = false;
let batchChapters = [];
let currentBatchIndex = 0;
let batchSize = 1;

// 중지 요청 플래그
let stopRequested = false;

// 회차 요약 저장
let chapterSummaries = {};

// 로컬 스토리지 키
const STORAGE_KEY = 'webnovel_chapters';
const SUMMARIES_STORAGE_KEY = 'webnovel_summaries';

// DOM 요소들
const elements = {
    connectionStatus: document.getElementById('connection-status'),
    modelSelect: document.getElementById('model-select'),
    providerRadios: document.querySelectorAll('input[name="ai-provider"]'),
    conceptInput: document.getElementById('concept-input'),
    prevSummary: document.getElementById('prev-summary'),
    // chapterNum: document.getElementById('chapter-num'), // 제거됨
    generateBtn: document.getElementById('generate-btn'),
    regenerateBtn: document.getElementById('regenerate-btn'),
    feedbackInput: document.getElementById('feedback-input'),
    chapterContent: document.getElementById('chapter-content'),
    commentsSection: document.getElementById('comments-section'),
    chapterListDiv: document.getElementById('chapter-list'),
    chapterListText: document.getElementById('chapter-list-text'),
    chapterSelect: document.getElementById('chapter-select'),
    chapterCount: document.getElementById('chapter-count'),
    downloadChapterBtn: document.getElementById('download-chapter-btn'),
    clearListBtn: document.getElementById('clear-list-btn'),
    exportAllBtn: document.getElementById('export-all-btn'),
    copyBtn: document.getElementById('copy-btn'),
    downloadCurrentBtn: document.getElementById('download-current-btn'),
    progressBar: document.getElementById('progress-bar'),
    progressPercent: document.getElementById('progress-percent'),
    statusMessage: document.getElementById('status-message'),
    elapsedTime: document.getElementById('elapsed-time'),
    remainingTime: document.getElementById('remaining-time'),
    stepsStatus: document.getElementById('steps-status'),
    debugLog: document.getElementById('debug-log'),
    // 연속 생성 관련 요소
    startChapterNum: document.getElementById('start-chapter-num'),
    customBatchSize: document.getElementById('custom-batch-size'),
    customBatchInput: document.getElementById('custom-batch-input'),
    batchInfo: document.getElementById('batch-info'),
    timeEstimate: document.getElementById('time-estimate'),
    batchGenerationStatus: document.getElementById('batch-generation-status'),
    singleGenerationStatus: document.getElementById('single-generation-status'),
    batchChaptersGrid: document.getElementById('batch-chapters-grid'),
    // 중지 버튼들
    stopBtn: document.getElementById('stop-btn'),
    stopRegenBtn: document.getElementById('stop-regen-btn')
};

// 초기화
document.addEventListener('DOMContentLoaded', async () => {
    clientId = generateClientId();
    await loadModels();
    connectWebSocket();
    setupEventListeners();
    loadChaptersFromStorage();
    loadSummariesFromStorage();
    
    // 초기 배치 정보 설정
    updateBatchInfo();
    // 첫 번째 버튼 활성화
    const firstBtn = document.querySelector('.batch-size-btn[data-count="1"]');
    if (firstBtn) {
        firstBtn.click();
    }
    
    log('시스템 초기화 완료');
});

// 클라이언트 ID 생성
function generateClientId() {
    return 'client_' + Math.random().toString(36).substr(2, 9);
}

// 모델 목록 로드
async function loadModels() {
    try {
        const response = await fetch('/api/models');
        const data = await response.json();
        
        // 전체 모델 데이터 저장
        window.modelData = data;
        
        // 기본으로 Anthropic 모델 로드
        updateModelSelect('anthropic');
        
        log('모델 목록 로드 완룼');
    } catch (error) {
        log('모델 로드 실패: ' + error.message, 'error');
    }
}

// 프로바이더에 따른 모델 선택 업데이트
function updateModelSelect(provider) {
    if (!window.modelData || !window.modelData.providers) {
        return;
    }
    
    const providerModels = window.modelData.providers[provider] || {};
    
    elements.modelSelect.innerHTML = '';
    Object.entries(providerModels).forEach(([name, modelId]) => {
        const option = document.createElement('option');
        option.value = `${provider}:${modelId}`;
        option.textContent = name;
        elements.modelSelect.appendChild(option);
    });
    
    // 기본값 설정
    if (elements.modelSelect.options.length > 0) {
        elements.modelSelect.selectedIndex = 0;
    }
    
    log(`${provider} 모델 로드 완료`);
}

// WebSocket 연결
function connectWebSocket() {
    const wsUrl = `ws://${window.location.host}/ws/${clientId}`;
    ws = new WebSocket(wsUrl);
    
    ws.onopen = () => {
        updateConnectionStatus(true);
        log('WebSocket 연결 성공');
        
        // 주기적 핑 전송
        setInterval(() => {
            if (ws.readyState === WebSocket.OPEN) {
                ws.send(JSON.stringify({ type: 'ping' }));
            }
        }, 30000);
    };
    
    ws.onmessage = (event) => {
        const message = JSON.parse(event.data);
        handleWebSocketMessage(message);
    };
    
    ws.onclose = () => {
        updateConnectionStatus(false);
        log('WebSocket 연결 종료', 'error');
        
        // 재연결 시도
        setTimeout(connectWebSocket, 3000);
    };
    
    ws.onerror = (error) => {
        log('WebSocket 오류: ' + error, 'error');
    };
}

// WebSocket 메시지 처리
function handleWebSocketMessage(message) {
    switch (message.type) {
        case 'progress':
            updateProgress(message.payload);
            break;
        case 'complete':
            handleComplete(message.payload);
            break;
        case 'error':
            handleError(message.payload);
            break;
        case 'pong':
            // 핑 응답 (무시)
            break;
        case 'stopped':
            handleStopped(message.payload);
            break;
    }
}

// 진행 상황 업데이트
function updateProgress(status) {
    // 진행률 업데이트
    elements.progressBar.style.width = status.progress_percent + '%';
    elements.progressPercent.textContent = status.progress_percent + '%';
    elements.statusMessage.textContent = status.status_message;
    
    // 시간 정보 업데이트
    elements.elapsedTime.textContent = formatTime(status.elapsed_time);
    elements.remainingTime.textContent = formatTime(status.estimated_remaining);
    
    // 단계별 상태 업데이트
    updateStepsStatus(status.steps);
    
    // 생성 중인 텍스트가 있으면 표시
    if (status.chapter_text) {
        elements.chapterContent.innerHTML = formatChapterText(status.chapter_text);
    }
}

// 단계별 상태 업데이트
function updateStepsStatus(steps) {
    elements.stepsStatus.innerHTML = '';
    
    steps.forEach((step, idx) => {
        const stepDiv = document.createElement('div');
        stepDiv.className = 'flex items-center justify-between p-2 rounded text-sm';
        
        // 상태에 따른 스타일
        if (step.status === 'completed') {
            stepDiv.className += ' bg-green-50';
        } else if (step.status === 'running') {
            stepDiv.className += ' bg-blue-50';
        } else if (step.status === 'error') {
            stepDiv.className += ' bg-red-50';
        } else {
            stepDiv.className += ' bg-gray-50';
        }
        
        // 아이콘 선택
        let icon = '⏳';
        if (step.status === 'completed') icon = '✅';
        else if (step.status === 'running') icon = '🔄';
        else if (step.status === 'error') icon = '❌';
        else if (step.status === 'skipped') icon = '⏭️';
        
        stepDiv.innerHTML = `
            <span class="flex items-center">
                <span class="mr-2">${icon}</span>
                <span>${step.step_name}</span>
            </span>
            <span class="text-xs text-gray-500">${step.elapsed_time ? formatTime(step.elapsed_time) : '-'}</span>
        `;
        
        elements.stepsStatus.appendChild(stepDiv);
    });
}

// 생성 완료 처리
function handleComplete(payload) {
    if (batchGenerationMode) {
        // 연속 생성 모드일 때
        const chapter = batchChapters[currentBatchIndex];
        chapter.status = 'completed';
        chapter.text = payload.chapter_text;
        chapter.endTime = Date.now();
        
        // 회차 목록에 추가
        chapterList.push(payload.chapter_info);
        updateChapterList();
        saveChaptersToStorage();
        
        // 자동 요약 저장
        if (payload.chapter_summary) {
            chapterSummaries[chapter.num] = payload.chapter_summary;
            saveSummariesToStorage();
        }
        
        // 진행 상황 업데이트
        updateBatchProgress();
        
        // 현재 회차 표시
        elements.chapterContent.innerHTML = formatChapterText(payload.chapter_text);
        displayComments(payload.comments);
        
        log(`제${chapter.num}화 생성 완료 (${currentBatchIndex + 1}/${batchSize})`);
        
        // 다음 회차로 이동
        currentBatchIndex++;
        
        // 중지 요청 확인
        if (stopRequested) {
            completeBatchGeneration();
            return;
        }
        
        // 2초 후 다음 회차 생성
        setTimeout(() => {
            generateNextChapter();
        }, 2000);
        
    } else {
        // 단일 생성 모드
        isGenerating = false;
        updateButtons();
        
        // 회차 표시
        elements.chapterContent.innerHTML = formatChapterText(payload.chapter_text);
        
        // 댓글 표시
        displayComments(payload.comments);
        
        // 회차 목록에 추가
        chapterList.push(payload.chapter_info);
        updateChapterList();
        saveChaptersToStorage();
        
        // 자동 요약 저장
        if (payload.chapter_summary) {
            chapterSummaries[payload.chapter_info.num] = payload.chapter_summary;
            saveSummariesToStorage();
        }
        
        log('회차 생성 완료!', 'success');
        
        // 완료 알림
        showNotification('회차 생성이 완료되었습니다!', 'success');
    }
}

// 오류 처리
function handleError(error) {
    if (batchGenerationMode) {
        // 연속 생성 모드일 때
        const chapter = batchChapters[currentBatchIndex];
        chapter.status = 'error';
        chapter.endTime = Date.now();
        
        // 진행 상황 업데이트
        updateBatchProgress();
        
        log(`제${chapter.num}화 생성 실패: ${error.message}`, 'error');
        
        // 다음 회차로 이동
        currentBatchIndex++;
        
        // 중지 요청 확인
        if (stopRequested) {
            completeBatchGeneration();
            return;
        }
        
        // 3초 후 다음 회차 생성 시도
        setTimeout(() => {
            generateNextChapter();
        }, 3000);
        
    } else {
        // 단일 생성 모드
        isGenerating = false;
        updateButtons();
        
        log('오류 발생: ' + error.message, 'error');
        showNotification('오류가 발생했습니다: ' + error.message, 'error');
    }
}

// 이벤트 리스너 설정
function setupEventListeners() {
    // AI 프로바이더 라디오 버튼
    elements.providerRadios.forEach(radio => {
        radio.addEventListener('change', (e) => {
            if (e.target.checked) {
                // 프로바이더별 기본 모델 설정
                const defaultModels = {
                    'anthropic': 'anthropic:claude-3-7-sonnet-latest',
                    'openai': 'openai:gpt-4.1',
                    'google': 'google:gemini-2.5-pro'
                };
                
                // 숨겨진 input에 모델 값 설정
                document.getElementById('selected-model').value = defaultModels[e.target.value];
                log(`AI 변경: ${e.target.value}`);
            }
        });
    });
    
    // 생성 버튼
    elements.generateBtn.addEventListener('click', () => {
        if (!isGenerating) {
            startGeneration();
        }
    });
    
    // 중지 버튼들
    elements.stopBtn.addEventListener('click', () => {
        stopGeneration();
    });
    
    elements.stopRegenBtn.addEventListener('click', () => {
        stopGeneration();
    });
    
    // 재생성 버튼
    elements.regenerateBtn.addEventListener('click', () => {
        if (!isGenerating && elements.feedbackInput.value.trim()) {
            startRegeneration();
        }
    });
    
    // 복사 버튼
    elements.copyBtn.addEventListener('click', () => {
        const text = elements.chapterContent.innerText;
        navigator.clipboard.writeText(text).then(() => {
            showNotification('클립보드에 복사되었습니다!', 'success');
        });
    });
    
    // 회차 선택 드롭다운
    elements.chapterSelect.addEventListener('change', (e) => {
        const idx = e.target.value;
        if (idx !== '' && chapterList[idx]) {
            const chapter = chapterList[idx];
            elements.chapterContent.innerHTML = formatChapterText(chapter.text);
            showNotification(`제${chapter.num}화를 불러왔습니다.`, 'info');
        }
    });
    
    // 선택한 회차 다운로드
    elements.downloadChapterBtn.addEventListener('click', () => {
        const idx = elements.chapterSelect.value;
        if (idx !== '' && chapterList[idx]) {
            downloadChapter(chapterList[idx]);
        } else {
            showNotification('다운로드할 회차를 선택해주세요.', 'error');
        }
    });
    
    // 목록 초기화
    elements.clearListBtn.addEventListener('click', () => {
        if (confirm('정말로 모든 회차를 삭제하시겠습니까?\n이 작업은 되돌릴 수 없습니다.')) {
            chapterList = [];
            updateChapterList();
            saveChaptersToStorage();
            showNotification('회차 목록이 초기화되었습니다.', 'info');
        }
    });
    
    // 전체 다운로드
    elements.exportAllBtn.addEventListener('click', () => {
        if (chapterList.length > 0) {
            downloadAllChapters();
        } else {
            showNotification('다운로드할 회차가 없습니다.', 'error');
        }
    });
    
    // 현재 회차 다운로드
    elements.downloadCurrentBtn.addEventListener('click', () => {
        const text = elements.chapterContent.innerText;
        if (text && text !== '회차가 여기에 표시됩니다...') {
            // 현재 표시된 회차 찾기
            const currentChapter = chapterList.find(ch => ch.text === text);
            if (currentChapter) {
                downloadChapter(currentChapter);
            } else {
                // 회차 정보가 없으면 간단한 형식으로 다운로드
                const filename = `회차_${new Date().toISOString().slice(0, 10)}.txt`;
                downloadFile(filename, text);
                showNotification('회차가 다운로드되었습니다.', 'success');
            }
        } else {
            showNotification('다운로드할 회차가 없습니다.', 'error');
        }
    });
    
    // 배치 크기 버튼들
    document.querySelectorAll('.batch-size-btn').forEach(btn => {
        btn.addEventListener('click', (e) => {
            // 모든 버튼 비활성화
            document.querySelectorAll('.batch-size-btn').forEach(b => {
                b.classList.remove('bg-blue-600', 'text-white');
                b.classList.add('border-gray-300');
            });
            
            // 클릭된 버튼 활성화
            btn.classList.remove('border-gray-300');
            btn.classList.add('bg-blue-600', 'text-white');
            
            const count = btn.dataset.count;
            
            if (count === 'custom') {
                elements.customBatchInput.classList.remove('hidden');
                batchSize = parseInt(elements.customBatchSize.value) || 20;
            } else {
                elements.customBatchInput.classList.add('hidden');
                batchSize = parseInt(count);
            }
            
            updateBatchInfo();
        });
    });
    
    // 커스텀 배치 크기 입력
    if (elements.customBatchSize) {
        elements.customBatchSize.addEventListener('input', (e) => {
            batchSize = parseInt(e.target.value) || 1;
            updateBatchInfo();
        });
    }
    
    // 시작 회차 번호 변경
    if (elements.startChapterNum) {
        elements.startChapterNum.addEventListener('input', () => {
            updateBatchInfo();
        });
    }
}

// 배치 정보 업데이트
function updateBatchInfo() {
    const startNum = parseInt(elements.startChapterNum.value) || 1;
    const endNum = startNum + batchSize - 1;
    
    if (batchSize === 1) {
        elements.batchInfo.textContent = `제${startNum}화`;
        elements.timeEstimate.textContent = '예상 시간: 약 2-3분';
    } else {
        elements.batchInfo.textContent = `제${startNum}화~제${endNum}화 (${batchSize}개)`;
        const estimatedMinutes = batchSize * 2.5;
        elements.timeEstimate.textContent = `예상 시간: 약 ${Math.round(estimatedMinutes)}분`;
    }
}

// 생성 시작
function startGeneration() {
    const concept = elements.conceptInput.value.trim();
    if (!concept) {
        showNotification('작품 컨셉을 입력해주세요!', 'error');
        return;
    }
    
    isGenerating = true;
    stopRequested = false;
    batchGenerationMode = batchSize > 1;
    
    if (batchGenerationMode) {
        // 연속 생성 모드
        startBatchGeneration();
    } else {
        // 단일 생성 모드
        updateButtons();
        resetProgress();
        
        const payload = {
            concept: concept,
            model: elements.modelSelect.value,
            chapter_num: parseInt(elements.startChapterNum.value),
            prev_summary: elements.prevSummary.value.trim() || null,
            feedback: null
        };
        
        ws.send(JSON.stringify({
            type: 'generate',
            payload: payload
        }));
        
        log('생성 시작: 제' + payload.chapter_num + '화');
    }
}

// 재생성 시작
function startRegeneration() {
    const feedback = elements.feedbackInput.value.trim();
    if (!feedback) {
        showNotification('피드백을 입력해주세요!', 'error');
        return;
    }
    
    isGenerating = true;
    stopRequested = false;
    updateButtons();
    resetProgress();
    
    const payload = {
        feedback: feedback
    };
    
    ws.send(JSON.stringify({
        type: 'regenerate',
        payload: payload
    }));
    
    log('재생성 시작 (피드백 반영)');
}

// 진행 상황 초기화
function resetProgress() {
    elements.progressBar.style.width = '0%';
    elements.progressPercent.textContent = '0%';
    elements.statusMessage.textContent = '준비 중...';
    elements.elapsedTime.textContent = '0초';
    elements.remainingTime.textContent = '-';
    elements.stepsStatus.innerHTML = '';
}

// 버튼 상태 업데이트
function updateButtons() {
    elements.generateBtn.disabled = isGenerating;
    elements.regenerateBtn.disabled = isGenerating;
    
    if (isGenerating) {
        // 생성 중일 때 중지 버튼 표시
        elements.generateBtn.classList.add('hidden');
        elements.stopBtn.classList.remove('hidden');
        elements.regenerateBtn.classList.add('hidden');
        elements.stopRegenBtn.classList.remove('hidden');
        
        elements.generateBtn.textContent = '⏳ 생성 중...';
        elements.regenerateBtn.textContent = '⏳ 생성 중...';
    } else {
        // 생성 완료 시 원래 버튼 표시
        elements.generateBtn.classList.remove('hidden');
        elements.stopBtn.classList.add('hidden');
        elements.regenerateBtn.classList.remove('hidden');
        elements.stopRegenBtn.classList.add('hidden');
        
        elements.generateBtn.textContent = '🚀 생성 시작';
        elements.regenerateBtn.textContent = '🔄 재생성';
    }
}

// 연결 상태 업데이트
function updateConnectionStatus(connected) {
    const statusHtml = connected 
        ? '<span class="inline-block w-2 h-2 bg-green-400 rounded-full mr-1"></span>연결됨'
        : '<span class="inline-block w-2 h-2 bg-red-400 rounded-full mr-1"></span>연결 끊김';
    
    elements.connectionStatus.innerHTML = statusHtml;
}

// 회차 목록 업데이트
function updateChapterList() {
    // 회차 개수 업데이트
    elements.chapterCount.textContent = `${chapterList.length}개`;
    
    if (chapterList.length === 0) {
        elements.chapterListText.innerHTML = '<p class="text-gray-500 text-sm">아직 생성된 회차가 없습니다.</p>';
        elements.chapterSelect.innerHTML = '<option value="">회차를 선택하세요</option>';
        elements.chapterSelect.disabled = true;
        elements.downloadChapterBtn.disabled = true;
        elements.clearListBtn.disabled = true;
        elements.exportAllBtn.disabled = true;
        return;
    }
    
    // 버튼들 활성화
    elements.chapterSelect.disabled = false;
    elements.downloadChapterBtn.disabled = false;
    elements.clearListBtn.disabled = false;
    elements.exportAllBtn.disabled = false;
    
    // 텍스트 목록 업데이트 (그라디오 스타일)
    let listText = '';
    chapterList.forEach((chapter, idx) => {
        const date = new Date(chapter.created_at);
        const dateStr = date.toLocaleString('ko-KR', { 
            month: '2-digit', 
            day: '2-digit', 
            hour: '2-digit', 
            minute: '2-digit' 
        });
        listText += `[${idx + 1}] 제${chapter.num}화 - ${chapter.length.toLocaleString()}자 (${dateStr})\n`;
    });
    elements.chapterListText.innerHTML = `<pre class="text-xs whitespace-pre-wrap">${listText}</pre>`;
    
    // 드롭다운 업데이트
    elements.chapterSelect.innerHTML = '<option value="">회차를 선택하세요</option>';
    chapterList.forEach((chapter, idx) => {
        const option = document.createElement('option');
        option.value = idx;
        option.textContent = `제${chapter.num}화 - ${chapter.length.toLocaleString()}자`;
        elements.chapterSelect.appendChild(option);
    });
    
    // 이전에 있던 chapterListDiv는 제거 (더 이상 사용하지 않음)
    if (elements.chapterListDiv) {
        elements.chapterListDiv.style.display = 'none';
    }
}

// 댓글 표시
function displayComments(commentsText) {
    if (!commentsText) {
        elements.commentsSection.innerHTML = '<p class="text-gray-500 text-sm">댓글이 없습니다.</p>';
        return;
    }
    
    // 댓글 텍스트를 파싱하여 표시
    const lines = commentsText.split('\n').filter(line => line.trim() && !line.startsWith('#') && !line.startsWith('---'));
    
    elements.commentsSection.innerHTML = '';
    lines.forEach(comment => {
        if (comment.trim()) {
            const commentDiv = document.createElement('div');
            commentDiv.className = 'p-3 bg-gray-50 rounded text-sm';
            commentDiv.textContent = comment;
            elements.commentsSection.appendChild(commentDiv);
        }
    });
}

// 회차 텍스트 포맷팅
function formatChapterText(text) {
    return text.replace(/\n/g, '<br>');
}

// 시간 포맷팅
function formatTime(seconds) {
    if (!seconds || seconds < 0) return '-';
    
    if (seconds < 60) {
        return Math.round(seconds) + '초';
    } else {
        const minutes = Math.floor(seconds / 60);
        const secs = Math.round(seconds % 60);
        return `${minutes}분 ${secs}초`;
    }
}

// 알림 표시
function showNotification(message, type = 'info') {
    // 간단한 알림 구현 (나중에 Toast 라이브러리로 교체 가능)
    const notification = document.createElement('div');
    notification.className = `fixed top-4 right-4 p-4 rounded-lg shadow-lg text-white z-50 transition-all transform translate-x-full`;
    
    if (type === 'success') {
        notification.className += ' bg-green-500';
    } else if (type === 'error') {
        notification.className += ' bg-red-500';
    } else {
        notification.className += ' bg-blue-500';
    }
    
    notification.textContent = message;
    document.body.appendChild(notification);
    
    // 애니메이션
    setTimeout(() => {
        notification.classList.remove('translate-x-full');
    }, 10);
    
    // 3초 후 제거
    setTimeout(() => {
        notification.classList.add('translate-x-full');
        setTimeout(() => {
            document.body.removeChild(notification);
        }, 300);
    }, 3000);
}

// 디버그 로그
function log(message, type = 'info') {
    const timestamp = new Date().toLocaleTimeString();
    const logEntry = document.createElement('div');
    
    if (type === 'error') {
        logEntry.className = 'text-red-400';
    } else if (type === 'success') {
        logEntry.className = 'text-green-400';
    }
    
    logEntry.textContent = `[${timestamp}] ${message}`;
    elements.debugLog.appendChild(logEntry);
    
    // 스크롤을 아래로
    elements.debugLog.scrollTop = elements.debugLog.scrollHeight;
    
    // 콘솔에도 출력
    console.log(`[${type.toUpperCase()}] ${message}`);
}

// 개별 회차 다운로드
function downloadChapter(chapter) {
    const filename = `제${chapter.num}화_${new Date().toISOString().slice(0, 10)}.txt`;
    const content = formatChapterForDownload(chapter);
    downloadFile(filename, content);
    showNotification(`제${chapter.num}화가 다운로드되었습니다.`, 'success');
}

// 전체 회차 다운로드
function downloadAllChapters() {
    const filename = `전체회차_${new Date().toISOString().slice(0, 10)}.txt`;
    let content = '=== AI 웹소설 생성기 - 전체 회차 ===\n\n';
    
    chapterList.forEach((chapter, idx) => {
        content += formatChapterForDownload(chapter);
        if (idx < chapterList.length - 1) {
            content += '\n\n' + '='.repeat(50) + '\n\n';
        }
    });
    
    downloadFile(filename, content);
    showNotification(`전체 ${chapterList.length}개 회차가 다운로드되었습니다.`, 'success');
}

// 다운로드용 회차 포맷
function formatChapterForDownload(chapter) {
    let content = '';
    content += `제${chapter.num}화\n`;
    content += `생성일시: ${new Date(chapter.created_at).toLocaleString('ko-KR')}\n`;
    content += `글자수: ${chapter.length.toLocaleString()}자\n`;
    content += '-'.repeat(50) + '\n\n';
    content += chapter.text;
    return content;
}

// 파일 다운로드 헬퍼
function downloadFile(filename, content) {
    const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
}

// 로컬 스토리지에 회차 저장
function saveChaptersToStorage() {
    try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(chapterList));
        log('회차 목록이 로컬에 저장되었습니다.');
    } catch (e) {
        log('로컬 스토리지 저장 실패: ' + e.message, 'error');
    }
}

// 로컬 스토리지에서 회차 로드
function loadChaptersFromStorage() {
    try {
        const stored = localStorage.getItem(STORAGE_KEY);
        if (stored) {
            chapterList = JSON.parse(stored);
            updateChapterList();
            log(`로컬 스토리지에서 ${chapterList.length}개의 회차를 불러왔습니다.`);
        }
    } catch (e) {
        log('로컬 스토리지 로드 실패: ' + e.message, 'error');
        chapterList = [];
    }
}

// 로컬 스토리지에 요약 저장
function saveSummariesToStorage() {
    try {
        localStorage.setItem(SUMMARIES_STORAGE_KEY, JSON.stringify(chapterSummaries));
        log('회차 요약이 로컬에 저장되었습니다.');
    } catch (e) {
        log('요약 저장 실패: ' + e.message, 'error');
    }
}

// 로컬 스토리지에서 요약 로드
function loadSummariesFromStorage() {
    try {
        const stored = localStorage.getItem(SUMMARIES_STORAGE_KEY);
        if (stored) {
            chapterSummaries = JSON.parse(stored);
            log(`로컬 스토리지에서 ${Object.keys(chapterSummaries).length}개의 요약을 불러왔습니다.`);
        }
    } catch (e) {
        log('요약 로드 실패: ' + e.message, 'error');
        chapterSummaries = {};
    }
}

// 이전 회차들의 요약 가져오기
function getPreviousSummaries(currentNum) {
    let summaries = [];
    for (let i = 1; i < currentNum; i++) {
        if (chapterSummaries[i]) {
            summaries.push(`[제${i}화 요약]\n${chapterSummaries[i]}`);
        }
    }
    return summaries.join('\n\n');
}

// 연속 생성 시작
function startBatchGeneration() {
    const startNum = parseInt(elements.startChapterNum.value) || 1;
    
    // 연속 생성을 위한 회차 목록 초기화
    batchChapters = [];
    for (let i = 0; i < batchSize; i++) {
        batchChapters.push({
            num: startNum + i,
            status: 'waiting', // waiting, generating, completed, error
            text: '',
            startTime: null,
            endTime: null
        });
    }
    
    currentBatchIndex = 0;
    stopRequested = false;
    
    // UI 업데이트
    updateButtons();
    showBatchUI();
    updateBatchProgress();
    
    // 첫 번째 회차 생성 시작
    generateNextChapter();
}

// 다음 회차 생성
function generateNextChapter() {
    // 중지 요청 확인
    if (stopRequested) {
        completeBatchGeneration();
        return;
    }
    
    if (currentBatchIndex >= batchChapters.length) {
        // 모든 회차 생성 완료
        completeBatchGeneration();
        return;
    }
    
    const chapter = batchChapters[currentBatchIndex];
    chapter.status = 'generating';
    chapter.startTime = Date.now();
    
    updateBatchProgress();
    
    // 자동 생성된 이전 회차들의 요약 사용
    let prevSummary = getPreviousSummaries(chapter.num);
    
    // 자동 요약이 없으면 사용자 입력 사용
    if (!prevSummary && elements.prevSummary.value.trim()) {
        prevSummary = elements.prevSummary.value.trim();
    }
    
    const payload = {
        concept: elements.conceptInput.value.trim(),
        model: elements.modelSelect.value,
        chapter_num: chapter.num,
        prev_summary: prevSummary,
        feedback: null
    };
    
    ws.send(JSON.stringify({
        type: 'generate',
        payload: payload
    }));
    
    log(`연속 생성: 제${chapter.num}화 시작 (${currentBatchIndex + 1}/${batchSize})`);
}

// 배치 UI 표시
function showBatchUI() {
    elements.batchGenerationStatus.classList.remove('hidden');
    elements.singleGenerationStatus.classList.add('hidden');
    
    // 회차 카드 생성
    elements.batchChaptersGrid.innerHTML = '';
    batchChapters.forEach((chapter, idx) => {
        const card = createChapterCard(chapter, idx);
        elements.batchChaptersGrid.appendChild(card);
    });
}

// 회차 카드 생성
function createChapterCard(chapter, idx) {
    const card = document.createElement('div');
    card.id = `batch-chapter-${idx}`;
    card.className = 'p-3 rounded-lg border-2 text-center transition-all';
    
    // 상태에 따른 스타일
    if (chapter.status === 'waiting') {
        card.className += ' border-gray-300 bg-gray-50';
    } else if (chapter.status === 'generating') {
        card.className += ' border-blue-500 bg-blue-50 animate-pulse';
    } else if (chapter.status === 'completed') {
        card.className += ' border-green-500 bg-green-50';
    } else if (chapter.status === 'error') {
        card.className += ' border-red-500 bg-red-50';
    }
    
    card.innerHTML = `
        <div class="font-semibold text-sm">제${chapter.num}화</div>
        <div class="text-xs mt-1">${getStatusText(chapter.status)}</div>
    `;
    
    return card;
}

// 상태 텍스트 반환
function getStatusText(status) {
    const statusMap = {
        'waiting': '대기 중',
        'generating': '생성 중...',
        'completed': '완료',
        'error': '오류'
    };
    return statusMap[status] || status;
}

// 배치 진행 상황 업데이트
function updateBatchProgress() {
    const completed = batchChapters.filter(ch => ch.status === 'completed').length;
    const progress = (completed / batchSize) * 100;
    
    elements.progressBar.style.width = progress + '%';
    elements.progressPercent.textContent = Math.round(progress) + '%';
    elements.statusMessage.textContent = `${completed}/${batchSize} 회차 완료`;
    
    // 각 카드 업데이트
    batchChapters.forEach((chapter, idx) => {
        const card = document.getElementById(`batch-chapter-${idx}`);
        if (card) {
            // 카드 내용 업데이트
            card.className = 'p-3 rounded-lg border-2 text-center transition-all';
            
            if (chapter.status === 'waiting') {
                card.className += ' border-gray-300 bg-gray-50';
            } else if (chapter.status === 'generating') {
                card.className += ' border-blue-500 bg-blue-50 animate-pulse';
            } else if (chapter.status === 'completed') {
                card.className += ' border-green-500 bg-green-50';
            } else if (chapter.status === 'error') {
                card.className += ' border-red-500 bg-red-50';
            }
            
            card.innerHTML = `
                <div class="font-semibold text-sm">제${chapter.num}화</div>
                <div class="text-xs mt-1">${getStatusText(chapter.status)}</div>
                ${chapter.status === 'completed' ? `<div class="text-xs text-gray-600">${chapter.text.length.toLocaleString()}자</div>` : ''}
            `;
        }
    });
}

// 회차 내용 요약
function summarizeChapter(text) {
    // 간단한 요약: 처음 500자 + 마지막 500자
    if (text.length <= 1000) {
        return text;
    }
    return text.substring(0, 500) + '...\n\n...' + text.substring(text.length - 500);
}

// 배치 생성 완료
function completeBatchGeneration() {
    isGenerating = false;
    batchGenerationMode = false;
    updateButtons();
    
    const successCount = batchChapters.filter(ch => ch.status === 'completed').length;
    showNotification(`연속 생성 완료! ${successCount}/${batchSize}개 회차 성공`, 'success');
    log(`연속 생성 완료: ${successCount}/${batchSize}개 성공`);
    
    // 단일 생성 UI로 복귀
    setTimeout(() => {
        elements.batchGenerationStatus.classList.add('hidden');
        elements.singleGenerationStatus.classList.remove('hidden');
    }, 3000);
}

// 생성 중지
function stopGeneration() {
    if (!isGenerating) return;
    
    stopRequested = true;
    
    // 서버에 중지 요청
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({
            type: 'stop',
            payload: { client_id: clientId }
        }));
    }
    
    log('생성 중지 요청됨', 'warning');
    showNotification('생성 중지를 요청했습니다...', 'warning');
}

// 중지 처리
function handleStopped(payload) {
    isGenerating = false;
    batchGenerationMode = false;
    stopRequested = false;
    
    // UI 초기화
    resetGenerationUI();
    
    log('생성이 중지되었습니다.', 'warning');
    showNotification('생성이 중지되었습니다.', 'warning');
}

// 생성 UI 초기화
function resetGenerationUI() {
    isGenerating = false;
    stopRequested = false;
    
    // 버튼 상태 복원
    updateButtons();
    
    // 진행률 초기화
    elements.progressBar.style.width = '0%';
    elements.progressPercent.textContent = '0%';
    elements.statusMessage.textContent = '중지됨';
    elements.elapsedTime.textContent = '0초';
    elements.remainingTime.textContent = '-';
    
    // 배치 생성 중이었다면 UI 복귀
    if (batchGenerationMode) {
        batchGenerationMode = false;
        setTimeout(() => {
            elements.batchGenerationStatus.classList.add('hidden');
            elements.singleGenerationStatus.classList.remove('hidden');
        }, 1000);
    }
}