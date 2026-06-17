// ──────────────────────────────────────────────
// Math Master - Frontend Application
// ──────────────────────────────────────────────

(function () {
    'use strict';

    // ── DOM Elements ──
    const form = document.getElementById('solveForm');
    const queryInput = document.getElementById('queryInput');
    const imageInput = document.getElementById('imageInput');
    const submitBtn = document.getElementById('submitBtn');
    const loadingIndicator = document.getElementById('loadingIndicator');
    const chatContainer = document.getElementById('chatContainer');
    const errorAlert = document.getElementById('errorAlert');
    const errorMessage = document.getElementById('errorMessage');
    const fileLabel = document.getElementById('fileLabel');
    const fileText = document.getElementById('fileText');
    const imagePreview = document.getElementById('imagePreview');
    const previewImg = document.getElementById('previewImg');
    const clearBtn = document.getElementById('clearBtn');
    const debugPanel = document.getElementById('debugPanel');
    const debugContent = document.getElementById('debugContent');

    // 체크박스 + 난이도
    const chkHints = document.getElementById('chkHints');
    const chkSolutions = document.getElementById('chkSolutions');
    const chkSimilar = document.getElementById('chkSimilar');
    const difficultySelect = document.getElementById('difficultySelect');

    let selectedFile = null;
    let debugMode = true; // 디버깅 항상 켜짐
    let lastQuery = '';       // 마지막 텍스트 질문
    let lastDifficulty = '고2'; // 마지막 난이도

    // ── Image Upload ──
    imageInput.addEventListener('change', function (e) {
        const file = e.target.files[0];
        if (file) {
            selectedFile = file;
            fileLabel.classList.add('has-file');
            fileText.textContent = file.name.length > 20 ? file.name.substring(0, 20) + '...' : file.name;
            const reader = new FileReader();
            reader.onload = function (ev) {
                previewImg.src = ev.target.result;
                imagePreview.classList.remove('hidden');
            };
            reader.readAsDataURL(file);
        }
    });

    window.removeImage = function () {
        selectedFile = null;
        imageInput.value = '';
        fileLabel.classList.remove('has-file');
        fileText.textContent = '문제집 사진 업로드';
        imagePreview.classList.add('hidden');
        previewImg.src = '';
    };

    // ── Clear Chat ──
    window.clearAll = function () {
        const msgs = chatContainer.querySelectorAll('.user-message, .answer-card:not(:first-child)');
        msgs.forEach(function (el) { el.remove(); });
        clearBtn.style.display = 'none';
        errorAlert.classList.add('hidden');
        debugPanel.classList.add('hidden');
        window.scrollTo({ top: 0, behavior: 'smooth' });
    };

    // ── Tab Switching ──
    document.querySelectorAll('.tab-btn').forEach(function (btn) {
        btn.addEventListener('click', function () {
            var tab = this.getAttribute('data-tab');
            if (tab === 'solver') {
                // 문제 풀이: 아무것도 안 함 (기본 화면)
                return;
            }
            // 모달 열기
            var modal = document.getElementById('tab' + tab.charAt(0).toUpperCase() + tab.slice(1));
            if (modal) {
                modal.classList.remove('hidden');
                setTimeout(function () {
                    if (window.MathJax && MathJax.typesetPromise) {
                        MathJax.typesetPromise().catch(function () {});
                    }
                }, 200);
            }
        });
    });

    window.closeTab = function (e) {
        document.querySelectorAll('[id^="tab"]').forEach(function (el) {
            if (el.id.startsWith('tab') && !el.id.startsWith('tab-')) {
                el.classList.add('hidden');
            }
        });
    };

    // ── Debug Panel ──
    function showDebug(debug) {
        if (!debugMode || !debug || Object.keys(debug).length === 0) return;
        var statusIcon = debug.status === 'success' ? '✅' :
                         debug.status === 'fallback_429' ? '⚠️' :
                         '❌';
        var statusText = debug.status === 'success' ? '성공' :
                         debug.status === 'fallback_429' ? '할당량 초과 (fallback)' :
                         debug.status || '알 수 없음';

        var html = '';
        html += '<div>📥 <span class="text-gray-300">상태:</span> ' + statusIcon + ' ' + statusText + '</div>';
        if (debug.finish_reason) {
            var reasonIcon = debug.finish_reason === 'STOP' ? '✅' : '⚠️';
            html += '<div>🏁 <span class="text-gray-300">finishReason:</span> ' + reasonIcon + ' ' + debug.finish_reason + '</div>';
        }
        if (debug.length) {
            html += '<div>📏 <span class="text-gray-300">응답 길이:</span> ' + debug.length + '자</div>';
        }
        if (debug.dollar_pairs_converted !== undefined) {
            html += '<div>💲 <span class="text-gray-300">$변환:</span> ' + debug.dollar_pairs_converted + '쌍 → \\(...\\)</div>';
        }
        if (debug.is_fallback) {
            html += '<div>⚠️ <span class="text-yellow-400">Fallback 응답 (로컬 DB)</span></div>';
        }

        debugContent.innerHTML = html;
        debugPanel.classList.remove('hidden');

        // 15초 후 자동 숨김
        clearTimeout(window._debugTimeout);
        window._debugTimeout = setTimeout(function () {
            debugPanel.classList.add('hidden');
        }, 15000);
    }

    // ── MathJax Re-render ──
    function reRenderMath() {
        if (window.MathJax && MathJax.typesetPromise) {
            MathJax.typesetPromise().catch(function (err) {
                console.warn('MathJax re-render error:', err);
            });
        }
    }

    // ── Format answer (markdown-like to HTML) ──
    function escapeHtml(str) {
        return str
            .replace(/\x26/g, '\x26amp;')
            .replace(/\x3C/g, '\x26lt;')
            .replace(/\x3E/g, '\x26gt;');
    }

    function formatAnswer(text) {
        // 1) 이미 서버에서 변환되었을 수 있지만, 혹시 남은 $ 처리
        var processed = text;
        // $$...$$ → \[...\]
        processed = processed.replace(/\$\$(.+?)\$\$/gs, '\\[$1\\]');
        // $...$ → \(...\)
        processed = processed.replace(/\$(.+?)\$/g, '\\($1\\)');

        // 2) HTML 이스케이프
        var html = escapeHtml(processed);

        // 3) 마크다운 → HTML 변환
        html = html.replace(/### (.+)/g, '<h3 class="text-lg font-bold text-brand-300 mt-5 mb-3">$1</h3>');
        html = html.replace(/## (.+)/g, '<h2 class="text-xl font-bold text-brand-200 mt-6 mb-3">$1</h2>');
        html = html.replace(/\*\*(.+?)\*\*/g, '<strong class="text-white">$1</strong>');
        html = html.replace(/^\s*\*\s(.+)/gm, '<li class="ml-4 text-gray-300 mb-1">$1</li>');
        html = html.replace(/(<li.*<\/li>\n?)+/g, '<ul class="space-y-1 my-2">$&</ul>');
        html = html.replace(/^(\d+)\.\s(.+)/gm, '<li class="ml-4 text-gray-300 mb-1 list-decimal">$2</li>');
        html = html.replace(/---+/g, '<hr class="my-4 border-gray-700">');
        html = html.replace(/\n\n/g, '</p><p class="mb-3 text-gray-300 leading-relaxed">');
        html = html.replace(/\n/g, '<br>');

        if (html.charAt(0) !== '<') {
            html = '<p class="mb-3 text-gray-300 leading-relaxed">' + html + '</p>';
        }
        return html;
    }

    // ── Add message to chat ──
    function addMessage(role, content, imageData) {
        var div = document.createElement('div');
        if (role === 'user') {
            div.className = 'user-message flex items-start gap-3 justify-end mb-4';
            div.innerHTML =
                '<div class="bg-brand-900/40 border border-brand-800/50 rounded-2xl rounded-br-sm px-5 py-3 max-w-[80%]">' +
                '<p class="text-sm text-brand-300 mb-1 font-medium">질문</p>' +
                (imageData ? '<img src="' + imageData + '" class="max-h-40 rounded-lg mb-2 border border-gray-700">' : '') +
                '<p class="text-gray-200">' + content + '</p></div>' +
                '<div class="w-9 h-9 rounded-full bg-brand-600 flex items-center justify-center text-white text-sm font-bold flex-shrink-0">나</div>';
        } else {
            div.className = 'answer-card p-6';
            div.innerHTML =
                '<div class="flex items-start gap-4">' +
                '<div class="w-10 h-10 rounded-xl bg-gradient-to-br from-brand-400 to-brand-600 flex items-center justify-center text-white font-bold text-sm flex-shrink-0 shadow-lg">🤖</div>' +
                '<div class="flex-1 min-w-0">' +
                '<p class="text-sm font-medium text-brand-400 mb-2">Math Master Assistant</p>' +
                '<div class="answer-content text-gray-300 leading-relaxed">' + content + '</div>' +
                '<div class="action-buttons">' +
                '<button class="action-btn" onclick="requestMore(\'hints\')">💡 힌트만 더보기</button>' +
                '<button class="action-btn" onclick="requestMore(\'solutions\')">📝 풀이법 더보기</button>' +
                '<button class="action-btn" onclick="requestMore(\'similar\')">🎯 유사문제 더보기</button>' +
                '</div>' +
                '</div></div>';
        }
        chatContainer.appendChild(div);
        clearBtn.style.display = 'block';
        setTimeout(reRenderMath, 100);
    }

    // ── Error display ──
    function showError(msg) {
        errorMessage.textContent = msg;
        errorAlert.classList.remove('hidden');
        setTimeout(function () { errorAlert.classList.add('hidden'); }, 8000);
    }

    // ── Get selected sections ──
    function getSelectedSections() {
        var parts = [];
        if (chkHints.checked) parts.push('hints');
        if (chkSolutions.checked) parts.push('solutions');
        if (chkSimilar.checked) parts.push('similar');
        // 모두 해제 시 자동 전체 선택 (기본값 유지)
        if (parts.length === 0) {
            chkHints.checked = true;
            chkSolutions.checked = true;
            chkSimilar.checked = true;
            return 'all';
        }
        return parts.length === 3 ? 'all' : parts.join(',');
    }

    // ── Post-request action (사후 요청: 힌트만/풀이법만/유사문제만) ──
    window.requestMore = function (section) {
        if (!lastQuery) {
            showError('이전 질문이 없습니다. 먼저 문제를 입력해 주세요.');
            return;
        }
        // 즉시 해당 섹션만 요청
        var sections = section; // 'hints' or 'solutions' or 'similar'
        var difficulty = lastDifficulty;
        var query = lastQuery;

        // UI 업데이트
        submitBtn.disabled = true;
        loadingIndicator.classList.remove('hidden');
        errorAlert.classList.add('hidden');

        var formData = new FormData();
        formData.append('query', query);
        formData.append('sections', sections);
        formData.append('difficulty', difficulty);

        fetch('/api/solve', { method: 'POST', body: formData })
            .then(function (res) { return res.json(); })
            .then(function (data) {
                if (!res.ok) throw new Error(data.error || ('서버 오류 (' + res.status + ')'));
                var formatted = formatAnswer(data.answer);
                addMessage('assistant', '**[추가 요청: ' + section + ']**<br>' + formatted);
                if (data.debug && Object.keys(data.debug).length > 0) {
                    showDebug(data.debug);
                }
                setTimeout(function () {
                    window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' });
                }, 100);
            })
            .catch(function (err) {
                showError(err.message);
            })
            .finally(function () {
                loadingIndicator.classList.add('hidden');
                submitBtn.disabled = false;
            });
    };

    // ── Update apply tag ──
    function updateApplyTag() {
        var count = 0;
        if (chkHints.checked) count++;
        if (chkSolutions.checked) count++;
        if (chkSimilar.checked) count++;
        var tag = document.getElementById('applyTag');
        if (count === 3) {
            tag.innerHTML = '✅ 3/3';
            tag.className = 'apply-tag active';
        } else if (count === 0) {
            tag.innerHTML = '⚠️ 0/3 → 자동 전체';
            tag.className = 'apply-tag warning';
        } else {
            tag.innerHTML = '✅ ' + count + '/3';
            tag.className = 'apply-tag active';
        }
    }

    // 체크박스 변경 시 태그 업데이트
    [chkHints, chkSolutions, chkSimilar].forEach(function (chk) {
        chk.addEventListener('change', function () {
            updateApplyTag();
        });
    });

    // 초기 태그 설정
    updateApplyTag();

    // ── Form Submit ──
    form.addEventListener('submit', async function (e) {
        e.preventDefault();

        // ---- (1) 버튼 즉시 disabled + 로딩 스피너 표시 ----
        submitBtn.disabled = true;
        loadingIndicator.classList.remove('hidden');
        errorAlert.classList.add('hidden');

        var query = queryInput.value.trim();
        if (!query && !selectedFile) {
            showError('질문을 입력하거나 이미지를 업로드해 주세요.');
            loadingIndicator.classList.add('hidden');
            submitBtn.disabled = false;
            return;
        }

        var userContent = query || '(이미지 업로드)';
        var imageDataUrl = previewImg.src || null;
        var hasDataUrl = imageDataUrl && imageDataUrl.indexOf('data:') === 0;
        var sections = getSelectedSections();
        var difficulty = difficultySelect.value;

        // 마지막 질문/난이도 저장 (사후 요청용)
        if (query) {
            lastQuery = query;
            lastDifficulty = difficulty;
        }

        // ---- (2) 사용자 메시지를 채팅에 추가 ----
        try {
            addMessage('user', userContent + ' (' + difficulty + ')', hasDataUrl ? imageDataUrl : null);
        } catch (innerErr) {
            console.warn('addMessage(user) 실패:', innerErr);
        }

        var formData = new FormData();
        if (query) formData.append('query', query);
        if (selectedFile) formData.append('image', selectedFile);
        formData.append('sections', sections);
        formData.append('difficulty', difficulty);

        try {
            var response = await fetch('/api/solve', { method: 'POST', body: formData });
            var data = await response.json();
            if (!response.ok) {
                throw new Error(data.error || ('서버 오류 (' + response.status + ')'));
            }
            var formatted = formatAnswer(data.answer);
            addMessage('assistant', formatted);
            queryInput.value = '';
            removeImage();

            // 디버그 정보 표시
            if (data.debug && Object.keys(data.debug).length > 0) {
                showDebug(data.debug);
            }

            setTimeout(function () {
                window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' });
            }, 100);
        } catch (err) {
            showError(err.message);
            if (document.getElementById('errorAlert').classList.contains('hidden')) {
                alert('❌ 오류 발생: ' + err.message);
            }
        } finally {
            loadingIndicator.classList.add('hidden');
            submitBtn.disabled = false;
        }
    });

    // ── Enter to submit (Shift+Enter for newline) ──
    queryInput.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            form.dispatchEvent(new Event('submit'));
        }
    });

    // ── Initialize MathJax on load ──
    document.addEventListener('DOMContentLoaded', function () { reRenderMath(); });

})();