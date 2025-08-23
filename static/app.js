// 전역 상태 관리
const state = {
    ws: null,
    clientId: null,
    isGenerating: false,
    chapters: new Map(),
    currentChapter: null,
    selectedModel: 'anthropic:claude-opus-4-1-20250805',
    generationStartTime: null,
    currentStep: null,
    totalSteps: 17,
    completedChapters: 0,
    totalChapters: 0,
    ui: { dense: false, query: '', sort: 'number_asc' },
    startChapter: null,
    endChapter: null,
    currentRunId: null
};

// DOM 요소
const elements = {};

// 초기화
document.addEventListener('DOMContentLoaded', () => {
    cacheElements();
    initializeApp();
});

// DOM 요소 캐싱
function cacheElements() {
    // 연결 상태
    elements.connectionStatus = document.getElementById('connection-status');
    
    // 회차 목록
    elements.chapterList = document.getElementById('chapter-list');
    if (!elements.chapterList) {
        console.error('❌ chapter-list 요소를 찾을 수 없습니다!');
    } else {
        console.log('✅ chapter-list 요소 찾음:', elements.chapterList);
    }
    
    elements.runSelect = document.getElementById('run-select');
    elements.chapterSearch = document.getElementById('chapter-search');
    elements.runCreateBtn = document.getElementById('run-create-btn');
    elements.chapterSort = document.getElementById('chapter-sort');
    elements.chapterSort = document.getElementById('chapter-sort');
    elements.densityToggle = document.getElementById('density-toggle');
    elements.downloadAllBtn = document.getElementById('download-all-btn');
    elements.clearAllBtn = document.getElementById('clear-all-btn');
    
    // 뷰어
    elements.viewerTitle = document.getElementById('viewer-title');
    elements.viewerActions = document.getElementById('viewer-actions');
    elements.chapterContent = document.getElementById('chapter-content');
    elements.editor = document.getElementById('editor');
    elements.saveBtn = document.getElementById('save-btn');
    elements.charCount = document.getElementById('char-count');
    elements.commentsPanel = document.getElementById('comments-panel');
    elements.commentsList = document.getElementById('comments-list');
    
    // 생성 컨트롤
    elements.conceptInput = document.getElementById('concept-input');
    elements.startChapter = document.getElementById('start-chapter');
    elements.endChapter = document.getElementById('end-chapter');
    elements.selectedModel = document.getElementById('selected-model');
    elements.generateBtn = document.getElementById('generate-btn');
    elements.stopBtn = document.getElementById('stop-btn');
    // temperature UI
    elements.tempToggle = document.getElementById('temp-toggle');
    elements.tempToggleIcon = document.getElementById('temp-toggle-icon');
    elements.tempPanel = document.getElementById('temp-panel');
    elements.tempSliders = document.getElementById('temp-sliders');
    elements.tempResetBtn = document.getElementById('temp-reset-btn');
    
    // 진행 상황
    elements.generationProgress = document.getElementById('generation-progress');
    elements.overallStatus = document.getElementById('overall-status');
    elements.overallPercent = document.getElementById('overall-percent');
    elements.overallProgressBar = document.getElementById('overall-progress-bar');
    elements.currentStep = document.getElementById('current-step');
    elements.stepPercent = document.getElementById('step-percent');
    elements.stepProgressBar = document.getElementById('step-progress-bar');
    elements.generationLog = document.getElementById('generation-log');
    
    // 단계 결과 패널
    elements.stagePanel = document.getElementById('stage-panel');
    elements.stageList = document.getElementById('stage-list');
    elements.stageFilter = document.getElementById('stage-filter');
    elements.stageSort = document.getElementById('stage-sort');
    
    // 작품 정보
    elements.novelInfo = document.getElementById('novel-info');
    elements.novelTitle = document.getElementById('novel-title');
    elements.novelSummary = document.getElementById('novel-summary');
    // 메타 전용 패널
    elements.metaPanel = document.getElementById('meta-panel');
    elements.metaTitle = document.getElementById('meta-title');
    elements.metaDesc = document.getElementById('meta-desc');
    elements.metaRetry = document.getElementById('meta-retry-btn');

    elements.narrationOptions = document.getElementById('narration-options');
    elements.promptModeOptions = document.getElementById('prompt-mode-options');
}

// 앱 초기화
async function initializeApp() {
    state.clientId = generateClientId();
    connectWebSocket();
    loadSavedChapters();
    loadRunsAndPopulateSelect();
    setupEventListeners();
    updateModelSelect();
    setupEditor();
    setupStagePanel();
    // 서버 기본 temperature 먼저 로드 후 UI 구성
    await fetchDefaultTemperatures();
    buildTemperatureUI();
    // 초기 세션의 서술시점/프롬프트 모드 UI 반영
    setNarrationMode(getNarrationMode());
    setPromptMode(getPromptMode());
}

// 서버 기본 temperature(Single Source) - 런타임에 API로 채움
let DEFAULT_TEMPS = {};
let currentTemps = {};

// 서버에서 기본 temperature 불러오기
async function fetchDefaultTemperatures() {
    try {
        const res = await fetch('/api/temperatures');
        if (!res.ok) throw new Error('failed');
        const data = await res.json();
        // main.py는 {defaults: TEMPERATURE_SETTINGS}
        const defaults = data && (data.defaults || data.temperatures) || {};
        DEFAULT_TEMPS = { ...defaults };
        // 현재 선택된 세션의 저장값이 없다면 서버 기본값으로 초기화
        if (!state.currentRunId) {
            currentTemps = { ...DEFAULT_TEMPS };
        }
        console.log('✅ 서버 기본 temperature 로드:', DEFAULT_TEMPS);
    } catch (e) {
        console.warn('⚠️ 기본 temperature 로드 실패. UI는 임시값으로 표시됩니다.');
        // 실패 시에도 UI가 렌더되도록 currentTemps 미니멀 초기화 유지
        if (!currentTemps || Object.keys(currentTemps).length === 0) {
            currentTemps = { ...DEFAULT_TEMPS };
        }
    }
}

function buildTemperatureUI() {
    if (!elements.tempSliders) return;
    const order = [
        ['concept_refiner','컨셉 정리'],
        ['world_builder','세계관 설계'],
        ['character_designer','캐릭터 설계'],
        ['long_plot_planner','장기 플롯'],
        ['episode_planner','에피소드 계획'],
        ['scene_designer','장면 설계'],
        ['pacing_controller','템포 조절'],
        ['chapter_writer','회차 작성'],
        ['continuity_checker','연결성 검사'],
        ['setting_guard','설정 검사'],
        ['format_checker','포맷 검사'],
        ['foreshadowing_manager','복선 관리'],
        ['orchestrator','통합 검토'],
        ['chapter_summarizer','회차 요약']
    ];
    // 메타데이터(제목/소개) 전용 슬라이더 키 추가
    const extendedOrder = [...order, ['metadata_generator','제목/소개 생성']];
    elements.tempSliders.innerHTML = extendedOrder.map(([key,label]) => {
        const val = (currentTemps[key] ?? 0.5);
        return `
        <div>
            <div class="flex justify-between text-xs mb-1">
                <span>${label}</span>
                <span id="temp-val-${key}">${val.toFixed(2)}</span>
            </div>
            <input type="range" min="0" max="1" step="0.05" value="${val}" data-temp-key="${key}" class="w-full">
        </div>`;
    }).join('');

    // 토글 이벤트
    if (elements.tempToggle) elements.tempToggle.addEventListener('click', () => {
        const hidden = elements.tempPanel.classList.contains('hidden');
        if (hidden) {
            elements.tempPanel.classList.remove('hidden');
            if (elements.tempToggleIcon) elements.tempToggleIcon.textContent = '▼';
        } else {
            elements.tempPanel.classList.add('hidden');
            if (elements.tempToggleIcon) elements.tempToggleIcon.textContent = '▶';
        }
    });

    // 슬라이더 바인딩
    elements.tempSliders.querySelectorAll('input[type="range"]').forEach(input => {
        input.addEventListener('input', (e) => {
            const key = e.target.dataset.tempKey;
            const v = parseFloat(e.target.value);
            currentTemps[key] = v;
            const label = document.getElementById(`temp-val-${key}`);
            if (label) label.textContent = v.toFixed(2);
            // 런 단위 저장
            saveRunTemperatures(state.currentRunId);
        });
    });

    // 기본값 초기화 버튼
    if (elements.tempResetBtn) {
        elements.tempResetBtn.onclick = () => {
            currentTemps = { ...DEFAULT_TEMPS };
            applyCurrentTempsToUI();
            saveRunTemperatures(state.currentRunId);
            showToast('temperature가 기본값으로 초기화되었습니다', 'info');
        };
    }
}

// --- 단계 결과 저장소 및 렌더링 ---
const STAGE_STORAGE_KEY = 'webnovel_stage_results';

function getStageStore() {
    const raw = localStorage.getItem(STAGE_STORAGE_KEY);
    return raw ? JSON.parse(raw) : {};
}

function saveStageStore(store) {
    localStorage.setItem(STAGE_STORAGE_KEY, JSON.stringify(store));
}

function pushStageEntry({ runId, chapter, step, title, content, timestamp }) {
    if (!runId) return;
    const store = getStageStore();
    if (!store[runId]) store[runId] = {};
    const chKey = String(chapter || 0);
    if (!store[runId][chKey]) store[runId][chKey] = [];
    store[runId][chKey].push({ step, title, content, timestamp: timestamp || Date.now() });
    saveStageStore(store);
}

function setupStagePanel() {
    // 이벤트
    if (elements.stageFilter) elements.stageFilter.addEventListener('change', renderStagePanel);
    if (elements.stageSort) elements.stageSort.addEventListener('change', renderStagePanel);
    renderStagePanel();
}

function renderStagePanel() {
    if (!elements.stageList) return;
    const store = getStageStore();
    const runId = state.currentRunId;
    const filter = elements.stageFilter ? elements.stageFilter.value : 'current';
    const sort = elements.stageSort ? elements.stageSort.value : 'recent';
    
    let entries = [];
    if (runId && store[runId]) {
        const byChapter = store[runId];
        const targetChapters = (filter === 'current' && state.currentChapter) ? [String(state.currentChapter)] : Object.keys(byChapter);
        targetChapters.forEach(chKey => {
            (byChapter[chKey] || []).forEach(item => {
                entries.push({ chapter: parseInt(chKey), ...item });
            });
        });
    }
    
    // 정렬
    entries.sort((a, b) => sort === 'recent' ? (b.timestamp - a.timestamp) : (a.timestamp - b.timestamp));
    
    // 렌더
    if (entries.length === 0) {
        elements.stageList.innerHTML = '<div class="text-center text-gray-400 py-8 text-sm">단계 결과가 없습니다</div>';
        return;
    }
    elements.stageList.innerHTML = entries.map(e => {
        const time = new Date(e.timestamp).toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
        return `
        <div class="stage-item">
            <div class="stage-item-header">
                <div class="stage-item-title">[제${e.chapter}화] ${escapeHtml(e.title || e.step || '')}</div>
                <div class="stage-item-meta">${time}</div>
            </div>
            <div class="stage-item-body">${escapeHtml((e.content || '').toString())}</div>
        </div>`;
    }).join('');
}

function escapeHtml(str) {
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;')
        .replace(/\n/g, '<br>');
}

// 클라이언트 ID 생성
function generateClientId() {
    return 'client_' + Math.random().toString(36).substr(2, 9);
}

// WebSocket 연결
function connectWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws/${state.clientId}`;
    
    state.ws = new WebSocket(wsUrl);
    
    state.ws.onopen = () => {
        console.log('WebSocket 연결됨');
        updateConnectionStatus('연결됨', 'online');
        checkPendingTasks();
    };
    
    state.ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        console.log('🌐 WebSocket 메시지 수신:', data.type, data);  // 디버그용
        handleWebSocketMessage(data);
    };
    
    state.ws.onclose = () => {
        console.log('WebSocket 연결 끊김');
        updateConnectionStatus('연결 끊김', 'offline');
        
        // 생성 중이었다면 백그라운드 작업 상태 확인
        if (state.isGenerating) {
            setTimeout(checkPendingTasks, 2000);
        }
        
        // 재연결 시도
        setTimeout(connectWebSocket, 3000);
    };
    
    state.ws.onerror = (error) => {
        console.error('WebSocket 오류:', error);
        updateConnectionStatus('연결 오류', 'offline');
    };
}

// 연결 상태 업데이트
function updateConnectionStatus(text, status) {
    const statusEl = elements.connectionStatus;
    const indicator = statusEl.querySelector('span');
    
    statusEl.lastChild.textContent = text;
    indicator.className = `inline-block w-2 h-2 rounded-full mr-1 connection-${status}`;
}

// WebSocket 메시지 처리
function handleWebSocketMessage(data) {
    console.log('🔄 WebSocket 메시지 처리:', data.type);  // 디버그용
    switch (data.type) {
        case 'progress':
            updateProgress(data);
            break;
            
        case 'step_complete':
            updateStepComplete(data);
            break;
            
        case 'chapter_complete':
            handleChapterComplete(data);
            break;
        
        case 'chapter_draft':
            handleChapterDraft(data);
            break;
            
        case 'batch_complete':
            handleBatchComplete(data);
            break;
        case 'metadata_generated':
            handleMetadataGenerated(data.payload);
            break;
            
        case 'error':
            handleError(data);
            break;
            
        case 'stopped':
            handleStopped();
            break;
    }
}

// 이벤트 리스너 설정
function setupEventListeners() {
    // AI 모델 선택
    document.querySelectorAll('input[name="ai-provider"]').forEach(radio => {
        radio.addEventListener('change', updateModelSelect);
    });
    
    // 생성 버튼
    elements.generateBtn.addEventListener('click', startGeneration);
    elements.stopBtn.addEventListener('click', stopGeneration);
    elements.saveBtn.addEventListener('click', saveEditorContent);
    if (elements.chapterSearch) elements.chapterSearch.addEventListener('input', filterAndRenderChapterList);
    if (elements.chapterSort) elements.chapterSort.addEventListener('change', filterAndRenderChapterList);
    if (elements.densityToggle) elements.densityToggle.addEventListener('click', toggleDensity);
    if (elements.runSelect) elements.runSelect.addEventListener('change', () => {
        const runId = elements.runSelect.value || null;
        switchRun(runId);
    });
    if (elements.runCreateBtn) elements.runCreateBtn.addEventListener('click', createRunManually);
    if (elements.metaRetry) elements.metaRetry.addEventListener('click', retryMetadataGeneration);
    
    // 회차 범위 입력
    elements.startChapter.addEventListener('change', validateChapterRange);
    elements.endChapter.addEventListener('change', validateChapterRange);

    // 서술 시점 선택
    if (elements.narrationOptions) {
        elements.narrationOptions.addEventListener('click', (e) => {
            const btn = e.target.closest('button[data-narration]');
            if (!btn) return;
            const mode = btn.dataset.narration;
            setNarrationMode(mode);
        });
    }
    // 프롬프트 모드 선택
    if (elements.promptModeOptions) {
        elements.promptModeOptions.addEventListener('click', (e) => {
            const btn = e.target.closest('button[data-prompt-mode]');
            if (!btn) return;
            const mode = btn.dataset.promptMode;
            setPromptMode(mode);
        });
    }
}

// 모델 선택 업데이트
function updateModelSelect() {
    const selectedProvider = document.querySelector('input[name="ai-provider"]:checked').value;
    
    // 각 제공자별 기본 모델
    const models = {
        'anthropic': 'anthropic:claude-opus-4-1-20250805',
        'openai': 'openai:gpt-4.1',
        'google': 'google:gemini-2.5-pro'
    };
    
    state.selectedModel = models[selectedProvider];
    elements.selectedModel.value = state.selectedModel;
}

// 회차 범위 설정
function setChapterRange(start, end) {
    elements.startChapter.value = start;
    elements.endChapter.value = end;
    validateChapterRange();
}

// 회차 범위 유효성 검사
function validateChapterRange() {
    const start = parseInt(elements.startChapter.value);
    const end = parseInt(elements.endChapter.value);
    
    if (start > end) {
        elements.endChapter.value = start;
    }
}

// 생성 시작
async function startGeneration() {
    const concept = elements.conceptInput.value.trim();
    if (!concept) {
        showToast('작품 컨셉을 입력해주세요', 'warning');
        return;
    }
    // 온도 설정이 아직 준비되지 않았다면 서버 기본값으로 보정
    if (!currentTemps || Object.keys(currentTemps).length === 0) {
        if (DEFAULT_TEMPS && Object.keys(DEFAULT_TEMPS).length > 0) {
            currentTemps = { ...DEFAULT_TEMPS };
        }
    }
    const startChapter = parseInt(elements.startChapter.value);
    const endChapter = parseInt(elements.endChapter.value);
    
    state.isGenerating = true;
    state.totalChapters = endChapter - startChapter + 1;
    state.completedChapters = 0;
    state.generationStartTime = Date.now();
    state.startChapter = startChapter;   // 추가
    state.endChapter = endChapter;       // 추가
    state.generationStartTime = Date.now();
    // 세션(run) 자동 생성/선택
    ensureRunSelected();
    // 현재 런에 온도 저장 (최신값 유지)
    saveRunTemperatures(state.currentRunId);
    
    // UI 업데이트
    elements.generateBtn.classList.add('hidden');
    elements.stopBtn.classList.remove('hidden');
    elements.generationProgress.classList.remove('hidden');
    
    // 진행률 초기화
    progressStartTime = null;  // 시간 추적 초기화
    lastStepTime = null;
    updateOverallProgress(0, `${startChapter}화부터 ${endChapter}화까지 생성 준비중...`);
    
    // 생성 로그 초기화
    elements.generationLog.innerHTML = '';
    addLog('생성 시작...');
    
    // WebSocket으로 생성 요청
    sendMessage({
        type: state.totalChapters === 1 ? 'generate' : 'batch_generate',
        concept: concept,
        model: state.selectedModel,
        start_chapter: startChapter,
        end_chapter: endChapter,
        run_id: state.currentRunId,
        temperatures: currentTemps,
        narration: getNarrationMode(),
        prompt_mode: getPromptMode()
    });
}

// 생성 중지
function stopGeneration() {
    if (!state.isGenerating) return;
    
    sendMessage({ type: 'stop' });
    addLog('생성 중지 요청...');
}

// 진행률 추적 개선
let progressStartTime = null;
let lastStepTime = null;

function ensurePlaceholder(chapterNum) {
    if (!chapterNum) return;
    if (!state.chapters.has(chapterNum)) {
        const placeholderChapter = {
            number: chapterNum,
            title: `제${chapterNum}화 (생성중…)`,
            content: '',
            placeholder: true,
            createdAt: new Date().toISOString()
        };
        state.chapters.set(chapterNum, placeholderChapter);
        // 세션에도 반영
        if (state.currentRunId) {
            const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
            const run = runs[state.currentRunId] || { id: state.currentRunId, createdAt: new Date().toISOString(), chapters: {} };
            if (!run.chapters[chapterNum]) {
                run.chapters[chapterNum] = placeholderChapter;
                runs[state.currentRunId] = run;
                localStorage.setItem('webnovel_runs', JSON.stringify(runs));
            }
        }
        renderRunTree();
    }
}

    // 진행률 업데이트
function updateProgress(data) {
    if (!progressStartTime) {
        progressStartTime = Date.now();
    }

    const currentTime = Date.now();
    const elapsed = (currentTime - progressStartTime) / 1000;

    // 진행 중 회차 플레이스홀더 보장
    if (data.current_chapter) {
        ensurePlaceholder(data.current_chapter);
        if (state.startChapter) {
            for (let n = state.startChapter; n <= data.current_chapter; n++) {
                ensurePlaceholder(n);
            }
        }
    }

    if (data.step_progress !== undefined) {
        updateStepProgress(data.step_progress, data.step_name);
    }

    if (data.overall_progress !== undefined) {
        updateOverallProgress(data.overall_progress, data.message);
        if (data.overall_progress > 0) {
            const estimatedTotal = (elapsed / data.overall_progress) * 100;
            const remaining = estimatedTotal - elapsed;
            if (remaining > 0) {
                const minutes = Math.floor(remaining / 60);
                const seconds = Math.floor(remaining % 60);
                addLog(`⏱️ 예상 남은 시간: ${minutes}분 ${seconds}초`);
            }
        }
    }

    lastStepTime = currentTime;

    // 단계 결과 패널: 진행 이벤트를 저장 (단계명 변경 스냅샷)
    try {
        if (state.currentRunId && data.step_name) {
            pushStageEntry({
                runId: state.currentRunId,
                chapter: data.current_chapter || state.currentChapter || 0,
                step: data.step_name,
                title: `진행: ${data.step_name}`,
                content: data.message || '',
                timestamp: Date.now()
            });
            renderStagePanel();
        }
    } catch (e) { /* noop */ }
}

// 단계 완료 처리
function updateStepComplete(data) {
    if (data.step_name && data.result) {
        addLog(`✅ ${data.step_name} 완료`);
    }

    // 단계 패널 업데이트: 단계 결과 저장 (본문은 result 우선)
    try {
        if (state.currentRunId && (data.step_name || data.result)) {
            pushStageEntry({
                runId: state.currentRunId,
                chapter: data.current_chapter || state.currentChapter || 0,
                step: data.step_name || 'step_complete',
                title: `${data.step_name || '단계'} 완료`,
                content: (typeof data.result === 'string' ? data.result : JSON.stringify(data.result || '')).slice(0, 4000),
                timestamp: Date.now()
            });
            renderStagePanel();
        }
    } catch (e) { /* noop */ }
}

function fixParagraphSpacing(text) {
    // 1단계: 대사/생각 내부의 모든 개행을 공백으로 변환
    // 큰따옴표 안의 개행 제거 (s 플래그로 줄바꿈도 매칭)
    text = text.replace(/"([^"]*?)"/gs, (match, content) => {
        return '"' + content.replace(/[\r\n]+/g, ' ').replace(/\s+/g, ' ').trim() + '"';
    });
    
    // 작은따옴표 안의 개행 제거 (s 플래그로 줄바꿈도 매칭)
    text = text.replace(/'([^']*?)'/gs, (match, content) => {
        return "'" + content.replace(/[\r\n]+/g, ' ').replace(/\s+/g, ' ').trim() + "'";
    });
    
    // 2단계: 문단 간 빈 줄 확인
    // "대사" 바로 다음에 지문이 오는 경우 (빈 줄이 없으면 추가)
    text = text.replace(/(".*?")\s*([^"\n\s])/g, '$1\n\n$2');
    
    // 지문 바로 다음에 "대사"가 오는 경우 (같은 줄에 있으면 분리)
    text = text.replace(/([.!?])\s*(")/g, '$1\n\n$2');
    
    // '생각' 전후 처리
    text = text.replace(/('.*?')\s*([^'\n\s])/g, '$1\n\n$2');
    text = text.replace(/([.!?])\s*(')/g, '$1\n\n$2');
    
    // 문장 끝나고 바로 다음 문장이 시작하는 경우 (대사/생각이 아닌 경우만)
    text = text.replace(/([.!?])(?!['"]\s*$)\s*([가-힣A-Z])/g, '$1\n\n$2');
    
    // 3단계: 3줄 이상 연속된 빈 줄을 2줄로 줄이기
    text = text.replace(/\n{3,}/g, '\n\n');
    
    // 4단계: 혹시 남아있을 수 있는 잘못된 패턴 추가 체크
    // 큰따옴표나 작은따옴표가 줄 끝에서 열린 채로 끝나는 경우
    const lines = text.split('\n');
    let inQuote = false;
    let quoteChar = '';
    let fixedLines = [];
    
    for (let i = 0; i < lines.length; i++) {
        let line = lines[i];
        
        if (inQuote) {
            // 이전 줄에서 따옴표가 열렸으면 이어붙이기
            if (fixedLines.length > 0) {
                fixedLines[fixedLines.length - 1] += ' ' + line.trim();
            }
            
            // 닫는 따옴표 찾기
            if (line.includes(quoteChar)) {
                inQuote = false;
                quoteChar = '';
            }
        } else {
            // 새로운 줄 처리
            fixedLines.push(line);
            
            // 열린 따옴표 확인
            const doubleCount = (line.match(/"/g) || []).length;
            const singleCount = (line.match(/'/g) || []).length;
            
            if (doubleCount % 2 === 1) {
                inQuote = true;
                quoteChar = '"';
            } else if (singleCount % 2 === 1) {
                inQuote = true;
                quoteChar = "'";
            }
        }
    }
    
    return fixedLines.join('\n').trim();
}



// 챕터 초안 처리 (실시간 미리보기)
function handleChapterDraft(data) {
    console.log('📝 회차 초안 도착:', data.chapter_number);
    
    // 초안 내용도 개행 수정 적용
    const fixedContent = fixParagraphSpacing(data.content);
    
    const draftChapter = {
        number: data.chapter_number,
        title: data.title || `제${data.chapter_number}화`,
        content: fixedContent,
        comments: [],
        metadata: { ...data.metadata, draft: true },
        createdAt: new Date().toISOString()
    };
    
    // 임시 저장 (draft 상태로)
    const savedChapters = loadSavedChapters();
    savedChapters[data.chapter_number] = draftChapter;
    saveSavedChapters(savedChapters);
    
    // 사이드바에서 "(초안)" 표시
    updateChapterInList(data.chapter_number, draftChapter.title, true);
    
    // 현재 보고 있는 챕터라면 즉시 표시
    if (!state.currentChapter || state.currentChapter === data.chapter_number) {
        displayChapter(data.chapter_number);
    }
}

// 회차 완료 처리
function handleChapterComplete(data) {
    console.log('📥 회차 완료 데이터:', data);  // 디버그용
    
    const chapter = {
        number: data.chapter_number,
        title: data.title || `제${data.chapter_number}화`,
        content: fixParagraphSpacing(data.content),  // 여기서 개행 수정
        comments: data.comments || [],
        metadata: data.metadata || {},
        createdAt: new Date().toISOString()
    };
    
    console.log('💾 저장할 챕터:', chapter);  // 디버그용
    
    // 즉시 저장 및 표시
    try {
        saveChapter(chapter);
        saveChapterToRun(chapter);
        addChapterToList(chapter);
    } catch (error) {
        console.error('❌ 회차 처리 중 오류:', error);
    }
    
    // 첫 번째 회차면 자동으로 표시
    if (!state.currentChapter) {
        displayChapter(chapter.number);
    }
    
    state.completedChapters++;
    const progress = (state.completedChapters / state.totalChapters) * 100;
    updateOverallProgress(progress, `${state.completedChapters}/${state.totalChapters}화 완료`);
    
    showToast(`${chapter.title} 생성 완료!`, 'success');

    // 저장 및 목록 반영 이후
    if (state.currentChapter === chapter.number) {
        displayChapter(chapter.number); // 현재 열람 중이면 즉시 새 내용으로 갱신
    }


}

// 배치 완료 처리
function handleBatchComplete(data) {
    state.isGenerating = false;
    elements.generateBtn.classList.remove('hidden');
    elements.stopBtn.classList.add('hidden');
    
    const duration = Date.now() - state.generationStartTime;
    const minutes = Math.floor(duration / 60000);
    const seconds = Math.floor((duration % 60000) / 1000);
    
    addLog(`✨ 모든 회차 생성 완료! (소요 시간: ${minutes}분 ${seconds}초)`);
    showToast('모든 회차 생성이 완료되었습니다!', 'success');
    
    // 작품 정보 생성 (선택적)
    if (data.metadata) {
        updateNovelInfo(data.metadata);
    }
}

// 메타데이터(제목/소개글) 수신 시 상단 정보 표시 및 세션에 저장
function handleMetadataGenerated(meta) {
    try {
        if (!meta) return;
        // 상단 별도 메타 패널 갱신
        if (elements.metaPanel) {
            elements.metaPanel.classList.remove('hidden');
            if (elements.metaTitle) elements.metaTitle.textContent = meta.title || '무제';
            if (elements.metaDesc) elements.metaDesc.textContent = meta.description || '';
        }
        const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
        const runId = state.currentRunId;
        if (runId) {
            const run = runs[runId] || { id: runId };
            run.title = meta.title || run.title;
            run.description = meta.description || run.description;
            runs[runId] = run;
            localStorage.setItem('webnovel_runs', JSON.stringify(runs));
            apiPatchRun(runId, { title: run.title, description: run.description });
        }
        addLog(`📝 메타데이터 생성: ${meta.title}`);
    } catch {}
}

// 메타데이터 재생성 요청 (언제든 호출 가능: 예/6화 시점 등)
function retryMetadataGeneration() {
    try {
        // 최근 1~5화 텍스트를 모아 서버 REST API 호출
        const sampleNumbers = [1,2,3,4,5];
        const texts = sampleNumbers
            .map(n => (state.chapters.get(n) || {}).content || '')
            .filter(Boolean);
        const sample = texts.join('\n\n');
        const payload = {
            concept: document.getElementById('concept-input')?.value || '',
            model: state.selectedModel,
            sample_text: sample,
            total_chapters: state.totalChapters || 1,
            temperatures: { ...currentTemps }
        };
        fetch('/api/generate-metadata', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        })
        .then(r => r.json())
        .then(meta => handleMetadataGenerated(meta))
        .catch(()=>{});
    } catch {}
}

// 오류 처리
function handleError(data) {
    const errorMessage = data.payload?.message || data.message || '알 수 없는 오류가 발생했습니다';
    const errorDetails = data.payload?.details || data.details || '';
    
    addLog(`❌ 오류: ${errorMessage}`, 'error');
    if (errorDetails) {
        addLog(`상세: ${errorDetails}`, 'error');
    }
    showToast(errorMessage, 'error');
    
    // 중요: 오류가 발생해도 기존 데이터는 보존됨
}

// 중지 처리
function handleStopped() {
    state.isGenerating = false;
    elements.generateBtn.classList.remove('hidden');
    elements.stopBtn.classList.add('hidden');
    
    addLog('⏹️ 생성이 중지되었습니다');
    showToast('생성이 중지되었습니다', 'info');
}

// 회차 저장
function saveChapter(chapter) {
    try {
        console.log('💾 챕터 저장 시작:', chapter.number);
        state.chapters.set(chapter.number, chapter);
        
        // 로컬 스토리지에 저장
        const savedChapters = JSON.parse(localStorage.getItem('webnovel_chapters') || '{}');
        savedChapters[chapter.number] = chapter;
        localStorage.setItem('webnovel_chapters', JSON.stringify(savedChapters));
        console.log('✅ 챕터 저장 완료');
    } catch (error) {
        console.error('❌ 챕터 저장 오류:', error);
        throw error;
    }
}

// --- 세션(run) 관리 ---
async function apiUpsertRun(run) {
	try {
		await fetch('/api/runs', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(run)
		});
	} catch (e) { /* 서버 저장 실패는 무시 (로컬 보존) */ }
}

async function apiPatchRun(runId, payload) {
	try {
		await fetch(`/api/runs/${encodeURIComponent(runId)}`, {
			method: 'PATCH',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(payload)
		});
	} catch (e) { /* 서버 저장 실패는 무시 */ }
}

function generateRunId() {
    const ts = new Date().toISOString().replace(/[-:.TZ]/g,'').slice(0,14);
    return `run_${ts}`;
}

function getNextUntitledName() {
    const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
    const names = new Set(Object.values(runs).map(r => (r && r.name) ? r.name : ''));
    let n = 1;
    while (names.has(`untitled${n}`)) n += 1;
    return `untitled${n}`;
}

// 현재 선택된 세션이 없으면 자동으로 생성/선택
function ensureRunSelected() {
    try {
        if (state.currentRunId) {
            const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
            if (runs[state.currentRunId]) return state.currentRunId;
        }

        const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
        // 이미 존재하는 세션이 있고 드롭다운에 선택되어 있으면 그걸 사용
        const dropdownValue = elements.runSelect ? elements.runSelect.value : '';
        if (dropdownValue && runs[dropdownValue]) {
            state.currentRunId = dropdownValue;
            return state.currentRunId;
        }

        // 새 세션 생성
        const runId = generateRunId();
        const name = getNextUntitledName();
        const run = { 
            id: runId, 
            name, 
            createdAt: new Date().toISOString(), 
            chapters: {}, 
            temperatures: { ...currentTemps },
            narration: 'third_person_limited', // 기본값 명시
            promptMode: 'comprehensive'       // 기본값 명시
        };
        runs[runId] = run;
        localStorage.setItem('webnovel_runs', JSON.stringify(runs));
        // 서버에도 업서트
        apiUpsertRun(run);
        // 상태/드롭다운 반영
        state.currentRunId = runId;
        if (elements.runSelect) {
            populateRunSelect();
            elements.runSelect.value = runId;
        }
        renderRunTree();
        // UI 즉시 반영
        setNarrationMode(getNarrationMode());
        setPromptMode(getPromptMode());
        return state.currentRunId;
    } catch (e) {
        console.error('ensureRunSelected 오류:', e);
        return null;
    }
}

function saveRunTemperatures(runId) {
    if (!runId) return;
    const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
    const run = runs[runId] || { id: runId, createdAt: new Date().toISOString(), chapters: {} };
    run.temperatures = { ...currentTemps };
    runs[runId] = run;
    localStorage.setItem('webnovel_runs', JSON.stringify(runs));
    apiPatchRun(runId, { temperatures: run.temperatures });
}

function loadRunTemperatures(runId) {
    const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
    const run = runs[runId];
    if (run && run.temperatures) {
        currentTemps = { ...DEFAULT_TEMPS, ...run.temperatures };
        applyCurrentTempsToUI();
    }
}

function applyCurrentTempsToUI() {
    if (!elements.tempSliders) return;
    elements.tempSliders.querySelectorAll('input[type="range"]').forEach(input => {
        const key = input.dataset.tempKey;
        if (!key) return;
        const v = currentTemps[key];
        if (typeof v === 'number') {
            input.value = String(v);
            const label = document.getElementById(`temp-val-${key}`);
            if (label) label.textContent = v.toFixed(2);
        }
    });
}

function createRunManually() {
    const desiredName = prompt('새 폴더(세션) 이름을 입력하세요', getNextUntitledName());
    const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
    if (desiredName === null) return; // 취소
    let name = (desiredName || '').trim();
    if (!name) name = getNextUntitledName();
    // 이름 고유성 보장
    const used = new Set(Object.values(runs).map(r => r.name));
    if (used.has(name)) {
        let i = 2;
        while (used.has(`${name} (${i})`)) i += 1;
        name = `${name} (${i})`;
    }
    const runId = generateRunId();
    runs[runId] = { 
        id: runId, 
        name, 
        createdAt: new Date().toISOString(), 
        chapters: {}, 
        temperatures: { ...currentTemps },
        narration: 'third_person_limited', // 기본값 명시
        promptMode: 'comprehensive'       // 기본값 명시
    };
    localStorage.setItem('webnovel_runs', JSON.stringify(runs));
    apiUpsertRun(runs[runId]);
    state.currentRunId = runId;
    populateRunSelect();
    if (elements.runSelect) elements.runSelect.value = runId;
    renderRunTree();
    // UI 즉시 반영
    setNarrationMode(getNarrationMode());
    setPromptMode(getPromptMode());
}

function saveChapterToRun(chapter) {
    if (!state.currentRunId) return;
    const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
    const run = runs[state.currentRunId] || { id: state.currentRunId, createdAt: new Date().toISOString(), chapters: {} };
    run.chapters[chapter.number] = chapter;
    runs[state.currentRunId] = run;
    localStorage.setItem('webnovel_runs', JSON.stringify(runs));
    // 서버 동기화
    fetch(`/api/runs/${encodeURIComponent(state.currentRunId)}/chapters`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(chapter)
    }).catch(()=>{});
}

function loadRunsAndPopulateSelect() {
    populateRunSelect();
}

function populateRunSelect() {
    if (!elements.runSelect) return;
    const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
    const options = ['<option value="">세션</option>'];
    Object.values(runs)
        .sort((a,b)=> {
            const at = new Date(a?.createdAt || 0).getTime();
            const bt = new Date(b?.createdAt || 0).getTime();
            return bt - at; // 최신순(내림차순)
        })
        .forEach(run => {
            const label = `${run.name || run.id}`;
            options.push(`<option value="${run.id}">${label}</option>`);
        });
    elements.runSelect.innerHTML = options.join('');
    if (state.currentRunId && runs[state.currentRunId]) {
        elements.runSelect.value = state.currentRunId;
    }
}

function switchRun(runId) {
    state.currentRunId = runId || null;
    if (!runId) {
        renderRunTree();
        return;
    }
    const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
    const run = runs[runId];
    if (!run) return;
    // 현재 뷰를 해당 세션의 챕터로 덮어쓰기 (state.chapters에는 현재 세션만 표시)
    state.chapters = new Map();
    Object.values(run.chapters || {}).forEach(ch => state.chapters.set(ch.number, ch));
    renderRunTree();
    // 온도 불러와 적용
    loadRunTemperatures(runId);
    // 서술 시점 버튼 상태 반영
    setNarrationMode(getNarrationMode());
    setPromptMode(getPromptMode());
}

// 트리 렌더링
function renderRunTree() {
    const container = document.getElementById('run-tree');
    if (!container) return;
    const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
    const runIds = Object.keys(runs);
    
    // 레거시 데이터 마이그레이션 체크
    const legacyChapters = JSON.parse(localStorage.getItem('webnovel_chapters') || '{}');
    if (Object.keys(legacyChapters).length > 0 && runIds.length === 0) {
        // 기본 세션 생성
        const defaultRunId = generateRunId();
        runs[defaultRunId] = {
            id: defaultRunId,
            name: getNextUntitledName(),
            createdAt: new Date().toISOString(),
            chapters: legacyChapters,
            temperatures: { ...currentTemps }
        };
        localStorage.setItem('webnovel_runs', JSON.stringify(runs));
        runIds.push(defaultRunId);
    }
    
    if (runIds.length === 0) {
        container.innerHTML = '<div class="text-center text-gray-400 py-8"><p class="text-sm">생성된 회차가 여기에 표시됩니다</p></div>';
        return;
    }
    
    const html = runIds.sort().reverse().map(runId => {
        const run = runs[runId];
        const chapters = Object.values(run.chapters || {}).sort((a,b)=>a.number-b.number);
        const chapterItems = chapters.map(ch => `
            <div class="tree-item group ml-6 flex items-center" data-run="${runId}" data-chapter="${ch.number}">
                <span class="tree-toggle w-4 inline-block"></span>
                <span class="tree-label flex-1">${ch.title}</span>
                <div class="tree-actions flex gap-1 opacity-0 group-hover:opacity-100 transition-opacity duration-150">
                    <button class="tree-action text-gray-400 hover:text-gray-700 px-1" data-action="edit" title="편집">✏️</button>
                    <button class="tree-action text-gray-400 hover:text-gray-700 px-1" data-action="delete" title="삭제">🗑️</button>
                </div>
            </div>
        `).join('');
        return `
        <div class="tree-node mb-2">
            <div class="tree-item group flex items-center" data-run="${runId}" data-node="run">
                <button class="tree-toggle w-4 text-center">▼</button>
                <span class="tree-label font-semibold flex-1">${(run && run.name) ? run.name : runId}</span>
                <div class="tree-actions flex gap-1 opacity-0 group-hover:opacity-100 transition-opacity duration-150">
                    <button class="tree-action text-gray-400 hover:text-gray-700 px-1" data-action="rename-run" title="이름 변경">✏️</button>
                    <button class="tree-action text-gray-400 hover:text-gray-700 px-1" data-action="download-run" title="다운로드">📦</button>
                    <button class="tree-action text-gray-400 hover:text-gray-700 px-1" data-action="delete-run" title="삭제">🗑️</button>
                </div>
            </div>
            <div class="tree-children">
                ${chapterItems || ''}
            </div>
        </div>`;
    }).join('');
    container.innerHTML = html;

    // 이벤트 바인딩
    container.querySelectorAll('.tree-item').forEach(item => {
        item.addEventListener('click', (e) => {
            const action = e.target?.dataset?.action;
            const runId = item.dataset.run;
            const chapterNum = parseInt(item.dataset.chapter || '0');
            const isRun = item.dataset.node === 'run';
            
            if (action === 'rename-run') { renameRun(runId); e.stopPropagation(); return; }
            if (action === 'delete-run') { deleteRun(runId); e.stopPropagation(); return; }
            if (action === 'download-run') { downloadRun(runId); e.stopPropagation(); return; }
            if (action === 'edit') { if (chapterNum) displayChapterFromRun(runId, chapterNum); e.stopPropagation(); return; }
            if (action === 'delete') { if (chapterNum) deleteChapterFromRun(runId, chapterNum); e.stopPropagation(); return; }
            
            // 폴더 토글
            if (isRun && e.target.classList.contains('tree-toggle')) {
                toggleFolder(runId, e.target);
                e.stopPropagation();
                return;
            }
            
            if (chapterNum) displayChapterFromRun(runId, chapterNum);
        });
    });
}

function toggleFolder(runId, toggleBtn) {
    const node = toggleBtn.closest('.tree-node');
    const children = node.querySelector('.tree-children');
    if (children.style.display === 'none') {
        children.style.display = 'block';
        toggleBtn.textContent = '▼';
    } else {
        children.style.display = 'none';
        toggleBtn.textContent = '▶';
    }
}

function displayChapterFromRun(runId, chapterNumber) {
    const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
    const run = runs[runId];
    if (!run) return;
    const chapter = run.chapters[chapterNumber];
    if (!chapter) return;
    
    state.currentRunId = runId;
    state.chapters.set(chapterNumber, chapter);
    displayChapter(chapterNumber);
}

function deleteRun(runId) {
    if (!confirm('이 세션을 삭제하시겠습니까? (하위 회차 포함)')) return;
    const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
    delete runs[runId];
    localStorage.setItem('webnovel_runs', JSON.stringify(runs));
    if (state.currentRunId === runId) state.currentRunId = null;
    populateRunSelect();
    renderRunTree();
}

function renameRun(runId) {
    const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
    const run = runs[runId];
    if (!run) return;
    const desired = prompt('새 세션 이름을 입력하세요', run.name || '');
    if (desired === null) return; // 취소
    let name = (desired || '').trim();
    if (!name) name = getNextUntitledName();
    const used = new Set(Object.values(runs).filter(r => r.id !== runId).map(r => r.name));
    if (used.has(name)) {
        let i = 2;
        while (used.has(`${name} (${i})`)) i += 1;
        name = `${name} (${i})`;
    }
    run.name = name;
    runs[runId] = run;
    localStorage.setItem('webnovel_runs', JSON.stringify(runs));
    apiPatchRun(runId, { name });
    populateRunSelect(); // 드롭다운 즉시 반영
    renderRunTree();
}

function downloadRun(runId) {
    const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
    const run = runs[runId];
    if (!run) return;
    const chapters = Object.values(run.chapters || {}).sort((a,b)=>a.number-b.number);
    let content = `# ${run.name || run.id}\n\n`;
    chapters.forEach(ch => {
        content += `## ${ch.title}\n\n${ch.content || ''}\n\n---\n\n`;
    });
    downloadText(content, `${(run.name || run.id)}.txt`);
}

function deleteChapterFromRun(runId, chapterNumber) {
    const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
    const run = runs[runId];
    if (!run) return;
    const chapter = run.chapters[chapterNumber];
    if (!chapter) return;
    if (!confirm(`정말 삭제할까요? (${chapter.title})`)) return;
    delete run.chapters[chapterNumber];
    runs[runId] = run;
    localStorage.setItem('webnovel_runs', JSON.stringify(runs));
    if (state.currentChapter === chapterNumber) {
        state.currentChapter = null;
        elements.viewerTitle.textContent = '회차를 선택하세요';
        elements.viewerActions.classList.add('hidden');
        elements.editor.classList.add('hidden');
        elements.chapterContent.classList.remove('hidden');
    }
    renderRunTree();
    // 서버 동기화
    fetch(`/api/runs/${encodeURIComponent(runId)}/chapters/${encodeURIComponent(chapterNumber)}`, { method: 'DELETE' }).catch(()=>{});
}

// 회차 목록에 추가
function addChapterToList(chapter) {
    console.log('📋 회차 목록에 추가:', chapter.number);  // 디버그용
    
    // elements.chapterList 확인
    if (!elements.chapterList) {
        console.error('❌ addChapterToList: chapterList 요소가 없습니다!');
        return;
    }
    
    // 목록이 비어있으면 안내 문구 제거
    const emptyMessage = elements.chapterList.querySelector('.text-center');
    if (emptyMessage) {
        emptyMessage.remove();
    }
    
    // 트리 다시 그리기
    renderRunTree();
    
    // 버튼 표시
    if (state.chapters.size > 0) {
        elements.downloadAllBtn.classList.remove('hidden');
        elements.clearAllBtn.classList.remove('hidden');
    }
}

// 글자수 업데이트
function updateCharCount(text) {
    if (!elements.charCount) return;
    const count = text ? text.length : 0;
    const countSpan = elements.charCount.querySelector('span');
    if (countSpan) {
        countSpan.textContent = count.toLocaleString();
    }
}

// 회차 표시
function displayChapter(chapterNumber) {
    const chapter = state.chapters.get(chapterNumber);
    if (!chapter) return;
    
    state.currentChapter = chapterNumber;
    
    // 목록에서 활성화 표시
    document.querySelectorAll('.chapter-item').forEach(item => {
        item.classList.remove('active');
        if (parseInt(item.dataset.chapter) === chapterNumber) {
            item.classList.add('active');
        }
    });
    
    // 뷰어 업데이트
    elements.viewerTitle.textContent = chapter.title;
    elements.viewerActions.classList.remove('hidden');
    
    // 글자수 업데이트
    updateCharCount(chapter.content);
    
    // 내용 표시
    // 에디터와 뷰 전환: 에디터 표시, 기존 뷰 숨김
    elements.chapterContent.classList.add('hidden');
    elements.editor.classList.remove('hidden');
    ensureEditorReady().then(() => {
        if (window.monaco && window.monacoEditor) {
            window.monacoEditor.setValue(chapter.content || '');
            // 에디터 변경 시 실시간 글자수 업데이트
            window.monacoEditor.onDidChangeModelContent(() => {
                updateCharCount(window.monacoEditor.getValue());
            });
        }
    });
    
    // 댓글 표시 제거 (기능 비활성화)
    elements.commentsPanel.classList.add('hidden');
}

// 내용 포맷팅
function formatContent(content) {
    return content
        .split('\n')
        .map(line => line.trim())
        .filter(line => line)
        .map(line => `<p>${line}</p>`)
        .join('\n');
}

// Monaco Editor 초기화
function setupEditor() {
    if (!elements.editor) return;
    // AMD loader 로드 후 require 사용
    const waitLoader = () => new Promise(resolve => {
        const check = () => {
            if (window.require) return resolve();
            setTimeout(check, 100);
        };
        check();
    });
    waitLoader().then(() => {
        window.require(['vs/editor/editor.main'], function () {
            window.monacoEditor = monaco.editor.create(elements.editor, {
                value: '',
                language: 'markdown',
                theme: 'vs',
                wordWrap: 'on',
                minimap: { enabled: false },
                fontSize: 15,
                lineHeight: 24,
                automaticLayout: true,
                scrollbar: { verticalScrollbarSize: 12, horizontalScrollbarSize: 12 }
            });
        });
    });
}

function ensureEditorReady() {
    return new Promise(resolve => {
        const check = () => {
            if (window.monacoEditor) return resolve();
            setTimeout(check, 100);
        };
        check();
    });
}

// 에디터 내용 저장 -> state와 localStorage 반영
function saveEditorContent() {
    if (!state.currentChapter) {
        showToast('편집할 회차가 없습니다', 'warning');
        return;
    }
    ensureEditorReady().then(() => {
        const content = window.monacoEditor ? window.monacoEditor.getValue() : '';
        const chapter = state.chapters.get(state.currentChapter);
        if (!chapter) return;
        const updated = { ...chapter, content, updatedAt: new Date().toISOString() };
        state.chapters.set(state.currentChapter, updated);
        const savedChapters = JSON.parse(localStorage.getItem('webnovel_chapters') || '{}');
        savedChapters[state.currentChapter] = updated;
        localStorage.setItem('webnovel_chapters', JSON.stringify(savedChapters));
        addLog('변경사항 저장됨');
        showToast('저장 완료', 'success');
    });
}

// 댓글 표시 (기능 비활성화)
function displayComments(comments) {
    // 댓글 기능이 비활성화되었습니다
}

// 저장된 회차 불러오기
function loadSavedChapters() {
    console.log('💿 로컬스토리지에서 챕터 로드 시작');  // 디버그용
    const savedChapters = localStorage.getItem('webnovel_chapters');
    if (!savedChapters) {
        console.log('❌ 저장된 챕터 없음');
        return;
    }
    
    try {
        const chapters = JSON.parse(savedChapters);
        console.log('📂 로드된 챕터 객체:', chapters);  // 디버그용
        
        Object.values(chapters).forEach(chapter => {
            state.chapters.set(chapter.number, chapter);
        });
        
        console.log('✅ 챕터 로드 완료, 총 개수:', state.chapters.size);  // 디버그용
        renderRunTree();
    } catch (error) {
        console.error('저장된 회차 로드 실패:', error);
    }
}

// 전체 다운로드
function downloadAllChapters() {
    if (state.chapters.size === 0) {
        showToast('다운로드할 회차가 없습니다', 'warning');
        return;
    }
    
    const sortedChapters = Array.from(state.chapters.values())
        .sort((a, b) => a.number - b.number);
    
    let content = '# AI 생성 웹소설\n\n';
    
    sortedChapters.forEach(chapter => {
        content += `## ${chapter.title}\n\n`;
        content += chapter.content + '\n\n';
        content += '---\n\n';
    });
    
    downloadText(content, 'webnovel_all_chapters.txt');
    showToast('전체 회차 다운로드 완료', 'success');
}

// 검색/정렬/밀집 뷰 토글
function toggleDensity() {
    state.ui.dense = !state.ui.dense;
    elements.densityToggle.textContent = state.ui.dense ? '넓게' : '밀집';
    if (state.ui.dense) {
        elements.chapterList.classList.add('chapter-list-dense');
    } else {
        elements.chapterList.classList.remove('chapter-list-dense');
    }
}

function filterAndRenderChapterList() {
    console.log('🔄 회차 목록 렌더링, 총 챕터 수:', state.chapters.size);  // 디버그용

    // elements.chapterList 확인
    if (!elements.chapterList) {
        console.error('❌ chapterList 요소가 없습니다!');
        return;
    }
    
    const q = (elements.chapterSearch?.value || '').trim().toLowerCase();
    const sort = elements.chapterSort?.value || 'number_asc';
    state.ui.query = q;
    state.ui.sort = sort;
    
    const chapters = Array.from(state.chapters.values());
    console.log('📚 렌더링할 챕터들:', chapters);  // 디버그용
    const filtered = q
        ? chapters.filter(ch => `${ch.title} ${ch.content}`.toLowerCase().includes(q))
        : chapters;
    
    const sorted = filtered.sort((a, b) => {
        switch (sort) {
            case 'number_desc': return b.number - a.number;
            case 'updated_desc': return (new Date(b.updatedAt || b.createdAt || 0)) - (new Date(a.updatedAt || a.createdAt || 0));
            case 'title_asc': return (a.title || '').localeCompare(b.title || '');
            case 'number_asc':
            default: return a.number - b.number;
        }
    });
    
    // 렌더
    elements.chapterList.innerHTML = '';
    if (sorted.length === 0) {
        elements.chapterList.innerHTML = `
            <div class="text-center text-gray-400 py-8">
                <p class="text-sm">검색 결과가 없습니다</p>
            </div>
        `;
        return;
    }
    sorted.forEach(addChapterItemElement);
}

function addChapterItemElement(chapter) {
    const item = document.createElement('div');
    item.className = 'chapter-item completed group flex items-center justify-between';
    item.dataset.chapter = chapter.number;
    item.setAttribute('tabindex', '0');
    item.innerHTML = `
        <div class="chapter-item-header">
            <div class="chapter-item-title">${chapter.title}</div>
        </div>
        <div class="chapter-item-actions">
            <button class="chapter-action" title="편집" data-action="edit">✏️</button>
            <button class="chapter-action" title="삭제" data-action="delete">🗑️</button>
        </div>
    `;
    item.addEventListener('click', (e) => {
        // 액션 버튼 클릭은 목록 선택으로 처리하지 않음
        const action = e.target?.dataset?.action;
        if (action === 'edit') {
            displayChapter(chapter.number);
            return;
        }
        if (action === 'delete') {
            confirmAndDeleteChapter(chapter.number);
            e.stopPropagation();
            return;
        }
        displayChapter(chapter.number);
    });
    item.addEventListener('keydown', (e) => { if (e.key === 'Enter') displayChapter(chapter.number); });
    elements.chapterList.appendChild(item);
}

// 회차 삭제 확인 모달 없이 브라우저 confirm 사용
function confirmAndDeleteChapter(chapterNumber) {
    const chapter = state.chapters.get(chapterNumber);
    if (!chapter) return;
    if (!confirm(`정말 삭제할까요? (${chapter.title})\n이 작업은 되돌릴 수 없습니다.`)) return;
    // 상태/스토리지에서 삭제
    state.chapters.delete(chapterNumber);
    const savedChapters = JSON.parse(localStorage.getItem('webnovel_chapters') || '{}');
    delete savedChapters[chapterNumber];
    localStorage.setItem('webnovel_chapters', JSON.stringify(savedChapters));
    // UI 갱신
    renderRunTree();
    if (state.currentChapter === chapterNumber) {
        state.currentChapter = null;
        elements.viewerTitle.textContent = '회차를 선택하세요';
        elements.viewerActions.classList.add('hidden');
        elements.editor.classList.add('hidden');
        elements.chapterContent.classList.remove('hidden');
    }
    showToast('회차가 삭제되었습니다', 'success');
}

// 뷰어 상단 삭제 버튼 핸들러 바인딩
document.addEventListener('DOMContentLoaded', () => {
    const deleteBtn = document.getElementById('delete-btn');
    if (deleteBtn) {
        deleteBtn.addEventListener('click', () => {
            if (!state.currentChapter) {
                showToast('삭제할 회차가 없습니다', 'warning');
        return;
    }
            confirmAndDeleteChapter(state.currentChapter);
        });
    }
});

// 현재 회차 다운로드
function downloadCurrentChapter() {
    if (!state.currentChapter) return;
    
    const chapter = state.chapters.get(state.currentChapter);
    if (!chapter) return;
    
    const content = `${chapter.title}\n\n${chapter.content}`;
    downloadText(content, `webnovel_chapter_${chapter.number}.txt`);
    showToast(`${chapter.title} 다운로드 완료`, 'success');
}

// 현재 회차 복사
function copyCurrentChapter() {
    if (!state.currentChapter) return;
    
    const chapter = state.chapters.get(state.currentChapter);
    if (!chapter) return;
    
    const content = `${chapter.title}\n\n${chapter.content}`;
    navigator.clipboard.writeText(content).then(() => {
        showToast('클립보드에 복사되었습니다', 'success');
    }).catch(() => {
        showToast('복사 실패', 'error');
    });
}

// 전체 삭제
function clearAllChapters() {
    if (!confirm('모든 회차를 삭제하시겠습니까? 이 작업은 되돌릴 수 없습니다.')) {
        return;
    }
    
    state.chapters.clear();
    state.currentChapter = null;
    localStorage.removeItem('webnovel_chapters');
    
    // UI 초기화
    elements.chapterList.innerHTML = `
        <div class="text-center text-gray-400 py-8">
            <p class="text-sm">생성된 회차가 여기에 표시됩니다</p>
        </div>
    `;
    
    elements.viewerTitle.textContent = '회차를 선택하세요';
    elements.viewerActions.classList.add('hidden');
    elements.chapterContent.innerHTML = `
        <div class="text-gray-400 text-center py-20">
            <svg class="w-24 h-24 mx-auto mb-4 text-gray-300" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253"></path>
            </svg>
            <p class="text-lg">왼쪽 목록에서 회차를 선택하거나</p>
            <p class="text-lg">오른쪽에서 새 회차를 생성하세요</p>
        </div>
    `;
    
    elements.downloadAllBtn.classList.add('hidden');
    elements.clearAllBtn.classList.add('hidden');
    elements.commentsPanel.classList.add('hidden');
    
    showToast('모든 회차가 삭제되었습니다', 'info');
}

// 백그라운드 작업 확인
async function checkPendingTasks() {
    if (!state.clientId) return;
    
    try {
        const response = await fetch(`/api/tasks/${state.clientId}`);
        if (response.ok) {
            const data = await response.json();
            if (data.status === 'running') {
                // 백그라운드 작업이 진행 중
                state.isGenerating = true;
                updateConnectionStatus('백그라운드 작업 진행중...', 'connecting');
                
                // 주기적으로 상태 확인
                setTimeout(checkPendingTasks, 3000);
            }
        }
    } catch (error) {
        console.error('백그라운드 작업 확인 실패:', error);
    }
}

// 작품 정보 업데이트
function updateNovelInfo(metadata) {
    if (metadata.title) {
        elements.novelTitle.textContent = metadata.title;
    }
    if (metadata.summary) {
        elements.novelSummary.textContent = metadata.summary;
    }
    elements.novelInfo.classList.remove('hidden');
}

// 진행률 업데이트
function updateOverallProgress(percent, status) {
    elements.overallStatus.textContent = status;
    elements.overallPercent.textContent = `${Math.round(percent)}%`;
    elements.overallProgressBar.style.width = `${percent}%`;
}

function updateStepProgress(percent, stepName) {
    elements.currentStep.textContent = stepName || '준비중...';
    elements.stepPercent.textContent = `${Math.round(percent)}%`;
    elements.stepProgressBar.style.width = `${percent}%`;
}

// 로그 추가
function addLog(message, type = 'info') {
    const time = new Date().toLocaleTimeString('ko-KR', { 
        hour: '2-digit', 
        minute: '2-digit', 
        second: '2-digit' 
    });
    
    const entry = document.createElement('div');
    entry.className = `log-entry ${type}`;
    entry.innerHTML = `<span class="log-time">${time}</span><span class="log-message">${message}</span>`;
    
    elements.generationLog.appendChild(entry);
    elements.generationLog.scrollTop = elements.generationLog.scrollHeight;
}

// 토스트 알림
function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.innerHTML = `
        <div class="toast-header">
            <div class="toast-title">${getToastTitle(type)}</div>
            <div class="toast-close" onclick="this.parentElement.parentElement.remove()">×</div>
        </div>
        <div class="toast-message">${message}</div>
    `;
    
    container.appendChild(toast);
    
    // 5초 후 자동 제거
    setTimeout(() => {
        toast.style.opacity = '0';
        setTimeout(() => toast.remove(), 300);
    }, 5000);
}

function getToastTitle(type) {
    const titles = {
        'success': '성공',
        'error': '오류',
        'warning': '경고',
        'info': '알림'
    };
    return titles[type] || '알림';
}

// WebSocket 메시지 전송
function sendMessage(data) {
    if (state.ws && state.ws.readyState === WebSocket.OPEN) {
        state.ws.send(JSON.stringify(data));
    } else {
        showToast('서버와 연결이 끊어졌습니다. 재연결 중...', 'error');
    }
}

// 텍스트 다운로드
function downloadText(content, filename) {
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

// 서술 시점 관리
function setNarrationMode(mode) {
    const allowed = new Set(['first_person','third_person_limited']);
    if (!allowed.has(mode)) mode = 'third_person_limited'; // 기본값으로 보정
    const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
    if (state.currentRunId) {
        const run = runs[state.currentRunId] || { id: state.currentRunId };
        run.narration = mode;
        runs[state.currentRunId] = run;
        localStorage.setItem('webnovel_runs', JSON.stringify(runs));
        apiPatchRun(state.currentRunId, { narration: mode });
    }
    // 버튼 UI 상태
    if (elements.narrationOptions) {
        elements.narrationOptions.querySelectorAll('button[data-narration]').forEach(b => {
            const active = b.dataset.narration === mode;
            b.classList.toggle('bg-blue-600', active);
            b.classList.toggle('text-white', active);
            b.classList.toggle('border-blue-600', active);
            b.classList.toggle('bg-white', !active);
        });
    }
}

function getNarrationMode() {
    const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
    const run = state.currentRunId && runs[state.currentRunId];
    return (run && run.narration) || 'third_person_limited';
}

// 프롬프트 모드 관리
function setPromptMode(mode) {
    const allowed = new Set(['comprehensive','master_plus_edit']);
    if (!allowed.has(mode)) mode = 'comprehensive'; // 기본값으로 보정
    const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
    if (state.currentRunId) {
        const run = runs[state.currentRunId] || { id: state.currentRunId };
        run.promptMode = mode;
        runs[state.currentRunId] = run;
        localStorage.setItem('webnovel_runs', JSON.stringify(runs));
        apiPatchRun(state.currentRunId, { promptMode: mode });
    }
    if (elements.promptModeOptions) {
        elements.promptModeOptions.querySelectorAll('button[data-prompt-mode]').forEach(b => {
            const active = b.dataset.promptMode === mode;
            b.classList.toggle('bg-blue-600', active);
            b.classList.toggle('text-white', active);
            b.classList.toggle('border-blue-600', active);
            b.classList.toggle('bg-white', !active);
        });
    }
}

function getPromptMode() {
    const runs = JSON.parse(localStorage.getItem('webnovel_runs') || '{}');
    const run = state.currentRunId && runs[state.currentRunId];
    return (run && run.promptMode) || 'comprehensive';
}