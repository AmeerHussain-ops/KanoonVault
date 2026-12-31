/**
 * KanoonVault – Frontend Application v2
 * Key improvements:
 *  - Per-case isolated chat histories (no cross-case message bleed)
 *  - Sidebar search (live filter)
 *  - Status filter tabs (All / Active / Closed / Reopened)
 *  - Case status management menu (close / reopen / activate)
 *  - Clear Chat per case
 *  - Soft delete → Trash, restore, permanent purge + retention purge (backend)
 */

const API = '';

// ── State ──────────────────────────────────────────────────────────────────
let activeCaseId = null;
let activeCaseName = null;
let activeStatus = 'active';
let isStreaming = false;
let allCases = [];
/** Soft-deleted cases for Trash tab (from GET /cases/trash) */
let trashCases = [];
let permanentDeleteTargetId = null;
let currentFilter = 'all';
let searchQuery = '';

/**
 * Per-case chat history store.
 * chatHistories[caseId] = array of { role, html }
 * We store rendered HTML so we can restore bubbles exactly.
 */
const chatHistories = {};

// ── DOM ────────────────────────────────────────────────────────────────────
const messagesEl = document.getElementById('messages');
const chatInput = document.getElementById('chat-input');
const btnSend = document.getElementById('btn-send');
const btnUpload = document.getElementById('btn-upload');
const fileInput = document.getElementById('file-input');
const casesList = document.getElementById('cases-list');
const caseBanner = document.getElementById('case-banner');
const bannerName = document.getElementById('banner-name');
const bannerStatusBadge = document.getElementById('banner-status-badge');
const btnViewTL = document.getElementById('btn-view-timeline');
const btnViewDocs = document.getElementById('btn-view-documents');
const timelinePanel = document.getElementById('timeline-panel');
const timelineEvts = document.getElementById('timeline-events');
const btnCloseTL = document.getElementById('btn-close-timeline');
const documentsPanel = document.getElementById('documents-panel');
const documentsListEl = document.getElementById('documents-list');
const documentsEmptyEl = document.getElementById('documents-empty');
const btnCloseDocs = document.getElementById('btn-close-documents');
const btnDeleteCase = document.getElementById('btn-delete-case');
const deleteModalOverlay = document.getElementById('delete-modal-overlay');
const btnDeleteModalCancel = document.getElementById('btn-delete-modal-cancel');
const btnDeleteModalConfirm = document.getElementById('btn-delete-modal-confirm');
const permanentModalOverlay = document.getElementById('permanent-delete-modal-overlay');
const btnPermanentModalCancel = document.getElementById('btn-permanent-modal-cancel');
const btnPermanentModalConfirm = document.getElementById('btn-permanent-modal-confirm');
const previewModalOverlay = document.getElementById('preview-modal-overlay');
const previewModalBody = document.getElementById('preview-modal-body');
const previewModalTitle = document.getElementById('preview-modal-title');
const btnClosePreview = document.getElementById('btn-close-preview');
const toastEl = document.getElementById('toast');
const ollamaStatus = document.getElementById('ollama-status');
const welcomeScreen = document.getElementById('welcome-screen');
const modalOverlay = document.getElementById('modal-overlay');
const modalInput = document.getElementById('modal-case-name');
const btnNewCase = document.getElementById('btn-new-case');
const btnModalCancel = document.getElementById('btn-modal-cancel');
const btnModalCreate = document.getElementById('btn-modal-create');
const sidebarSearch = document.getElementById('sidebar-search');
const btnStatusMenu = document.getElementById('btn-status-menu');
const statusDropdown = document.getElementById('status-dropdown');
const btnClearChat = document.getElementById('btn-clear-chat');

// ── Init ───────────────────────────────────────────────────────────────────
function initApp() {
    (async () => {
        try {
            setupListeners();
        } catch (e) {
            console.error('[App] Error attaching event listeners:', e);
        }

        try {
            await loadCases();
            renderCasesList();
            checkOllama();
        } catch (e) {
            console.error('[App] Error loading cases:', e);
        }
    })();
}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initApp);
} else {
    initApp();
}

// ── Event Listeners ────────────────────────────────────────────────────────
function setupListeners() {
    // Chat
    if (btnSend) btnSend.addEventListener('click', handleSend);
    if (chatInput) {
        chatInput.addEventListener('keydown', e => {
            if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSend(); }
        });
        chatInput.addEventListener('input', autoResizeTextarea);
    }

    // Upload
    if (btnUpload) btnUpload.addEventListener('click', () => fileInput?.click());
    if (fileInput) {
        fileInput.addEventListener('change', () => {
            if (fileInput.files[0]) handleFileUpload(fileInput.files[0]);
            fileInput.value = '';
        });
    }

    // Timeline
    if (btnViewTL) btnViewTL.addEventListener('click', () => loadTimeline(activeCaseId));
    if (btnCloseTL) btnCloseTL.addEventListener('click', () => timelinePanel?.classList.remove('open'));

    // Documents
    if (btnViewDocs) btnViewDocs.addEventListener('click', () => openDocumentsPanel(activeCaseId));
    if (btnCloseDocs) btnCloseDocs.addEventListener('click', () => documentsPanel?.classList.remove('open'));

    // Delete case
    if (btnDeleteCase) btnDeleteCase.addEventListener('click', openDeleteCaseModal);
    if (btnDeleteModalCancel) btnDeleteModalCancel.addEventListener('click', () => deleteModalOverlay?.classList.remove('open'));
    if (btnDeleteModalConfirm) btnDeleteModalConfirm.addEventListener('click', confirmDeleteCase);
    if (deleteModalOverlay) {
        deleteModalOverlay.addEventListener('click', e => {
            if (e.target === deleteModalOverlay) deleteModalOverlay.classList.remove('open');
        });
    }
    if (btnPermanentModalCancel) {
        btnPermanentModalCancel.addEventListener('click', () => {
            permanentDeleteTargetId = null;
            permanentModalOverlay?.classList.remove('open');
        });
    }
    if (btnPermanentModalConfirm) btnPermanentModalConfirm.addEventListener('click', confirmPermanentDeleteFromTrash);
    if (permanentModalOverlay) {
        permanentModalOverlay.addEventListener('click', e => {
            if (e.target === permanentModalOverlay) {
                permanentDeleteTargetId = null;
                permanentModalOverlay.classList.remove('open');
            }
        });
    }
    if (btnClosePreview) btnClosePreview.addEventListener('click', closePreviewModal);
    if (previewModalOverlay) {
        previewModalOverlay.addEventListener('click', e => {
            if (e.target === previewModalOverlay) closePreviewModal();
        });
    }

    // Status dropdown toggle
    if (btnStatusMenu) {
        btnStatusMenu.addEventListener('click', (e) => {
            e.stopPropagation();
            statusDropdown?.classList.toggle('hidden');
        });
    }

    // Status options
    document.querySelectorAll('.status-option').forEach(opt => {
        opt.addEventListener('click', () => {
            const newStatus = opt.dataset.status;
            statusDropdown?.classList.add('hidden');
            if (activeCaseId) updateCaseStatus(activeCaseId, newStatus);
        });
    });

    // Close dropdown when clicking outside
    document.addEventListener('click', () => statusDropdown?.classList.add('hidden'));

    // Clear chat
    if (btnClearChat) btnClearChat.addEventListener('click', clearChat);

    // Modals
    if (btnNewCase) btnNewCase.addEventListener('click', openModal);
    if (btnModalCancel) btnModalCancel.addEventListener('click', closeModal);
    if (btnModalCreate) btnModalCreate.addEventListener('click', createCaseFromModal);
    if (modalOverlay) modalOverlay.addEventListener('click', e => { if (e.target === modalOverlay) closeModal(); });
    if (modalInput) modalInput.addEventListener('keydown', e => { if (e.key === 'Enter') createCaseFromModal(); });

    // Suggestion chips
    document.querySelectorAll('.chip').forEach(chip => {
        chip.addEventListener('click', () => {
            chatInput.value = chip.dataset.prompt;
            chatInput.focus();
        });
    });

    // Drag-and-drop
    const chatArea = document.getElementById('chat-area');
    if (chatArea) {
        chatArea.addEventListener('dragover', e => e.preventDefault());
        chatArea.addEventListener('drop', e => {
            e.preventDefault();
            const file = e.dataTransfer.files[0];
            if (file) handleFileUpload(file);
        });
    }

    // Sidebar search
    if (sidebarSearch) {
        sidebarSearch.addEventListener('input', () => {
            searchQuery = sidebarSearch.value.trim().toLowerCase();
            renderCasesList();
        });
    }

    // Status filter tabs (+ Trash)
    document.querySelectorAll('.status-tab').forEach(tab => {
        tab.addEventListener('click', async () => {
            document.querySelectorAll('.status-tab').forEach(t => t.classList.remove('active'));
            tab.classList.add('active');
            currentFilter = tab.dataset.filter;
            await refreshCasesSidebarData();
        });
    });
}

// ── Ollama ─────────────────────────────────────────────────────────────────
async function checkOllama() {
    if (!ollamaStatus) return;
    try {
        const r = await fetch('http://localhost:11434/api/tags', { signal: AbortSignal.timeout(3000) });
        if (r.ok) {
            ollamaStatus.textContent = 'Qwen AI Ready';
            ollamaStatus.style.color = 'var(--success)';
        }
    } catch {
        ollamaStatus.textContent = 'AI Offline';
        ollamaStatus.style.color = 'var(--danger)';
    }
}

// ── Cases ──────────────────────────────────────────────────────────────────
async function loadCases() {
    try {
        allCases = await fetch(`${API}/cases`).then(r => r.json());
    } catch (e) {
        console.error('Failed to load cases:', e);
    }
}

async function loadTrashCases() {
    try {
        trashCases = await fetch(`${API}/cases/trash`).then(r => r.json());
    } catch (e) {
        console.error('Failed to load Trash:', e);
        trashCases = [];
    }
}

async function refreshCasesSidebarData() {
    if (currentFilter === 'trash') await loadTrashCases();
    else await loadCases();
    renderCasesList();
}

function renderCasesList() {
    if (currentFilter === 'trash') {
        let filtered = trashCases || [];

        if (searchQuery) {
            filtered = filtered.filter(c =>
                String(c.case_name || '').toLowerCase().includes(searchQuery) ||
                String(c.deleted_at || '').toLowerCase().includes(searchQuery) ||
                String(c.deleted_by || '').toLowerCase().includes(searchQuery)
            );
        }

        if (!filtered.length) {
            const msg = searchQuery
                ? `No Trash items matching "<strong>${escHtml(searchQuery)}</strong>"`
                : 'Trash is empty.<br />Deleted cases appear here.';
            casesList.innerHTML = `<div class="empty-cases">${msg}</div>`;
            return;
        }

        casesList.innerHTML = '';
        filtered.forEach(c => {
            const item = document.createElement('div');
            item.className = 'case-item trash-case';
            item.dataset.caseId = c.id;
            const delBy = escHtml(c.deleted_by || '—');
            const delAt = escHtml(c.deleted_at || '—');
            item.innerHTML = `
      <div class="case-item-name">${escHtml(c.case_name)}</div>
      <div class="case-item-meta">
        <span>Deleted ${delAt}</span>
        <span> · By ${delBy}</span>
        <span class="case-doc-count">${c.doc_count} doc${c.doc_count !== 1 ? 's' : ''}</span>
      </div>
      <div class="trash-case-actions">
        <button type="button" class="btn-restore-case" data-id="${c.id}">Restore</button>
        <button type="button" class="btn-purge-case" data-id="${c.id}">Delete permanently</button>
      </div>
    `;
            item.querySelector('.btn-restore-case').addEventListener('click', ev => {
                ev.stopPropagation();
                restoreTrashCase(parseInt(ev.currentTarget.dataset.id, 10));
            });
            item.querySelector('.btn-purge-case').addEventListener('click', ev => {
                ev.stopPropagation();
                const id = parseInt(ev.currentTarget.dataset.id, 10);
                openPermanentDeleteModal(id, c.case_name || '');
            });
            casesList.appendChild(item);
        });
        return;
    }

    let filtered = allCases || [];

    if (currentFilter !== 'all') {
        filtered = filtered.filter(c => c.status === currentFilter);
    }

    if (searchQuery) {
        filtered = filtered.filter(c =>
            c.case_name.toLowerCase().includes(searchQuery) ||
            (c.case_number || '').toLowerCase().includes(searchQuery) ||
            (c.court_name || '').toLowerCase().includes(searchQuery)
        );
    }

    if (!filtered || filtered.length === 0) {
        const msg = searchQuery
            ? `No cases matching "<strong>${escHtml(searchQuery)}</strong>"`
            : currentFilter !== 'all'
                ? `No <strong>${currentFilter}</strong> cases`
                : 'No cases yet.<br />Upload a document to get started.';
        casesList.innerHTML = `<div class="empty-cases">${msg}</div>`;
        return;
    }

    casesList.innerHTML = '';
    filtered.forEach(c => {
        const isActive = c.id === activeCaseId;
        const item = document.createElement('div');
        item.className = `case-item${isActive ? ' active' : ''}`;
        item.dataset.caseId = c.id;
        item.innerHTML = `
      <div class="case-item-name">${escHtml(c.case_name)}</div>
      <div class="case-item-meta">
        <span class="case-badge ${badgeClass(c.status)}">${escHtml(c.status)}</span>
        <span class="case-doc-count">${c.doc_count} doc${c.doc_count !== 1 ? 's' : ''}</span>
      </div>
    `;
        item.addEventListener('click', () => switchCase(c.id, c.case_name, c.status));
        casesList.appendChild(item);
    });
}

// ── Case switch (isolated chat) ─────────────────────────────────────────────
function switchCase(caseId, caseName, status) {
    if (activeCaseId === caseId) return; // already active

    // Save current chat history if there is one
    if (activeCaseId !== null) {
        chatHistories[activeCaseId] = collectCurrentMessages();
    }

    activeCaseId = caseId;
    activeCaseName = caseName;
    activeStatus = status || 'active';

    // Update sidebar
    document.querySelectorAll('.case-item').forEach(el => {
        el.classList.toggle('active', parseInt(el.dataset.caseId) === caseId);
    });

    // Show banner
    bannerName.textContent = caseName;
    updateBannerBadge(status);
    caseBanner.classList.add('visible');

    // Restore or start fresh chat for this case
    restoreChatHistory(caseId, caseName);

    // Close slide-in panels
    timelinePanel.classList.remove('open');
    if (documentsPanel) documentsPanel.classList.remove('open');
}

function collectCurrentMessages() {
    return Array.from(messagesEl.querySelectorAll('.message')).map(el => el.outerHTML);
}

function restoreChatHistory(caseId, caseName) {
    // Remove all messages except welcome screen
    Array.from(messagesEl.querySelectorAll('.message')).forEach(el => el.remove());

    if (chatHistories[caseId] && chatHistories[caseId].length > 0) {
        // Restore saved messages
        chatHistories[caseId].forEach(html => {
            const div = document.createElement('div');
            div.innerHTML = html;
            const node = div.firstChild;
            if (node) messagesEl.appendChild(node);
        });
        hideWelcome();

        // Add a visual case-switch divider at the bottom
        addContextDivider(`↩ Resumed — ${caseName}`);
    } else {
        // Fresh chat for this case − show welcome or a clean intro
        hideWelcome();
        addSystemMessage(
            `📁 Case loaded: **${caseName}**\n` +
            `Upload documents or ask questions about this case.`
        );
    }

    scrollToBottom();
}

function addContextDivider(label) {
    const div = document.createElement('div');
    div.className = 'context-divider';
    div.innerHTML = `<span class="context-divider-label">${escHtml(label)}</span>`;
    messagesEl.appendChild(div);
}

function updateBannerBadge(status) {
    activeStatus = status;
    bannerStatusBadge.textContent = status;
    bannerStatusBadge.className = `case-badge ${badgeClass(status)}`;
}

// ── Case Status Management ─────────────────────────────────────────────────
async function updateCaseStatus(caseId, newStatus) {
    try {
        const today = new Date().toISOString().split('T')[0];
        const resp = await fetch(`${API}/case/update/${caseId}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ status: newStatus, date: today }),
        });
        if (!resp.ok) throw new Error(`Server error ${resp.status}`);

        updateBannerBadge(newStatus);

        // Update in allCases array
        const c = allCases.find(x => x.id === caseId);
        if (c) c.status = newStatus;
        renderCasesList();

        const labels = { active: '✅ Case marked active', closed: '🔒 Case closed', reopened: '🔁 Case reopened' };
        addSystemMessage(labels[newStatus] || `Status updated to ${newStatus}`);
    } catch (e) {
        addSystemMessage(`❌ Failed to update status: ${e.message}`);
    }
}

// ── Welcome ────────────────────────────────────────────────────────────────
function hideWelcome() {
    if (welcomeScreen) welcomeScreen.style.display = 'none';
}

// ── Clear Chat ─────────────────────────────────────────────────────────────
function clearChat() {
    if (!activeCaseId) return;
    if (!confirm(`Clear chat history for "${activeCaseName}"? (The case memory and documents are not deleted.)`)) return;

    Array.from(messagesEl.querySelectorAll('.message, .context-divider')).forEach(el => el.remove());
    chatHistories[activeCaseId] = [];
    addSystemMessage(`🗑 Chat cleared for case: **${activeCaseName}**`);
}

// ── Messages ───────────────────────────────────────────────────────────────
function addMessage(role, text) {
    hideWelcome();

    const avatars = { user: '👤', ai: '⚖', system: '●' };
    const labels = { user: 'You', ai: 'KanoonVault AI', system: 'System' };

    const el = document.createElement('div');
    el.className = `message ${role}`;
    el.innerHTML = `
    <div class="msg-avatar">${avatars[role] || '?'}</div>
    <div class="msg-body">
      <div class="msg-role">${labels[role] || role}</div>
      <div class="msg-bubble"></div>
    </div>
  `;
    el.querySelector('.msg-bubble').innerHTML = markdownToHtml(text);
    messagesEl.appendChild(el);
    scrollToBottom();
    return el.querySelector('.msg-bubble');
}

function addSystemMessage(text) { addMessage('system', text); }

function addStreamingBubble() {
    hideWelcome();
    const el = document.createElement('div');
    el.className = 'message ai';
    el.innerHTML = `
    <div class="msg-avatar">⚖</div>
    <div class="msg-body">
      <div class="msg-role">KanoonVault AI</div>
      <div class="msg-bubble"><span class="cursor"></span></div>
    </div>
  `;
    messagesEl.appendChild(el);
    scrollToBottom();
    return el.querySelector('.msg-bubble');
}

function docOpenHref(documentId, caseId = activeCaseId) {
    const id = encodeURIComponent(documentId);
    if (caseId == null) return `${API}/documents/${id}/open`;
    return `${API}/documents/${id}/open?case_id=${encodeURIComponent(caseId)}`;
}

function markdownToHtml(md) {
    if (!md) return '';
    let html = escHtml(md);
    html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
    html = html.replace(/`([^`]+)`/g, '<code>$1</code>');

    const lines = html.split('\n');
    const out = [];
    let inList = false;
    for (const line of lines) {
        if (line.match(/^[-•]\s/)) {
            if (!inList) { out.push('<ul>'); inList = true; }
            out.push(`<li>${line.replace(/^[-•]\s/, '')}</li>`);
        } else {
            if (inList) { out.push('</ul>'); inList = false; }
            out.push(line ? `<p>${line}</p>` : '');
        }
    }
    if (inList) out.push('</ul>');
    return out.join('');
}

/** Only known statuses may become a CSS class. */
function badgeClass(status) {
    return ['active', 'closed', 'reopened'].includes(status) ? `badge-${status}` : '';
}

function escHtml(str) {
    const d = document.createElement('div');
    d.appendChild(document.createTextNode(str));
    return d.innerHTML;
}

function scrollToBottom() {
    messagesEl.scrollTo({ top: messagesEl.scrollHeight, behavior: 'smooth' });
}

function autoResizeTextarea() {
    chatInput.style.height = 'auto';
    chatInput.style.height = Math.min(chatInput.scrollHeight, 120) + 'px';
}

// ── Chat send ──────────────────────────────────────────────────────────────
async function handleSend() {
    const text = chatInput.value.trim();
    if (!text || isStreaming) return;
    chatInput.value = '';
    chatInput.style.height = 'auto';
    addMessage('user', text);
    await streamChat(text);
}

async function streamChat(question) {
    isStreaming = true;
    btnSend.disabled = true;

    const caseId = activeCaseId; // the user may switch case while this runs
    const bubble = addStreamingBubble();
    let text = '';
    let sources = [];
    let readingWarning = '';
    const notes = []; // { level: 'info' | 'warning', message }

    const render = (streaming) => {
        bubble.innerHTML = markdownToHtml(text) + (streaming ? '<span class="cursor"></span>' : '');
        if (readingWarning) bubble.prepend(noteElement({ level: 'warning', message: readingWarning }));
        notes.forEach(n => bubble.appendChild(noteElement(n)));
        if (sources.length) bubble.appendChild(sourcesElement(sources, caseId));
        scrollToBottom();
    };

    const parser = createChatStreamParser(event => {
        if (event.type === 'token') text += event.text;
        else if (event.type === 'sources') sources = event.sources;
        else if (event.type === 'warning') readingWarning = event.message;
        else if (event.type === 'notice') notes.push({ level: 'info', message: event.message });
        else if (event.type === 'incomplete' || event.type === 'error') notes.push({ level: 'warning', message: event.message });
        render(true);
    });

    try {
        const resp = await fetch(`${API}/chat/query`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ question, case_id: caseId, stream: true }),
        });
        if (!resp.ok) throw new Error(`Server error ${resp.status}`);

        const reader = resp.body.getReader();
        while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            parser.push(value);
        }
        parser.end();
    } catch (err) {
        // Keep whatever text already arrived
        notes.push({ level: 'warning', message: text ? `This answer is incomplete. ${err.message}` : err.message });
    } finally {
        render(false);
        isStreaming = false;
        btnSend.disabled = false;
    }
}

function noteElement({ level, message }) {
    const el = document.createElement('div');
    el.className = `answer-note ${level === 'warning' ? 'answer-note-warning' : ''}`;
    el.textContent = `${level === 'warning' ? '⚠️' : 'ℹ️'} ${message}`;
    return el;
}

/**
 * Saved warnings about a document or page, or "Never checked". Returns null if there is
 * nothing to show. The text comes from documents, so it is never used as HTML.
 */
function readingWarningsElement(warnings, checked) {
    if (checked !== false && !(warnings || []).length) return null;
    const box = document.createElement('div');
    box.className = 'reading-warnings';
    if (checked === false) {
        box.textContent = '⚠️ Never checked';
        return box;
    }
    const listOf = items => {
        const list = document.createElement('ul');
        items.forEach(w => {
            const item = document.createElement('li');
            item.dir = 'auto';
            item.textContent = w;
            list.appendChild(item);
        });
        return list;
    };
    const title = document.createElement('strong');
    title.textContent = `⚠️ Check the original (${warnings.length})`;
    box.append(title, listOf(warnings.slice(0, 3)));
    if (warnings.length > 3) {
        const more = document.createElement('details');
        const label = document.createElement('summary');
        label.textContent = `Show ${warnings.length - 3} more`;
        more.append(label, listOf(warnings.slice(3)));
        box.appendChild(more);
    }
    return box;
}

/** Sources come from the server, not from the AI's own text. */
function sourcesElement(sources, caseId) {
    const box = document.createElement('div');
    box.className = 'answer-sources';
    const title = document.createElement('div');
    title.className = 'answer-sources-title';
    title.textContent = 'Documents given to the AI';
    box.appendChild(title);
    sources.forEach(s => {
        const row = document.createElement('div');
        row.className = 'source-link';
        const link = document.createElement('a');
        link.className = 'file-link';
        link.href = docOpenHref(s.document_id, caseId);
        link.target = '_blank';
        link.rel = 'noopener';
        link.textContent = s.filename;
        row.appendChild(link);
        const extra = [];
        if (s.page) extra.push(`page ${s.page}`);
        if (!s.matched) extra.push('did not match your question');
        if (extra.length) row.appendChild(document.createTextNode(` (${extra.join(', ')})`));
        const problems = readingWarningsElement(s.warnings, s.checked);
        if (problems) row.appendChild(problems);
        box.appendChild(row);
    });
    return box;
}

// ── File upload ────────────────────────────────────────────────────────────
async function handleFileUpload(file) {
    // CASE WORKSPACE MEMORY RULE: Check if case is open
    if (!activeCaseId) {
        addSystemMessage('❌ **Upload failed**: Please open or create a case before uploading documents.');
        return;
    }

    hideWelcome();

    // Another case may be opened, or this one closed, while the document is read.
    const caseId = activeCaseId;
    const progressEl = addOcrProgressBubble(file.name);

    try {
        await animateStep(progressEl, 0, 'Uploading…');
        const limit = await fetch(`${API}/upload/limit`).then(r => r.json());
        if (file.size > limit.max_bytes) throw new Error(limit.message);
        const formData = new FormData();
        formData.append('file', file);

        await animateStep(progressEl, 1, 'Running OCR…');
        // Pass case_id as query parameter - file inherits case_id from workspace
        const resp = await fetch(`${API}/upload?case_id=${caseId}`, { method: 'POST', body: formData });

        if (!resp.ok) {
            const err = await resp.json().catch(() => ({}));
            throw new Error(typeof err.detail === 'string' ? err.detail : 'Upload failed');
        }

        const result = await resp.json();
        await animateStep(progressEl, 2, 'Processing document…');
        await delay(250);
        await animateStep(progressEl, 3, 'Updating timeline…');
        await delay(250);

        progressEl.closest('.message').remove();

        // Files uploaded in case workspace inherit the case_id
        const msg =
            `✅ **Document added to case**: \`${result.filename}\`\n` +
            `📄 Case: **${result.case_name}**\n` +
            `📅 Timeline events found: **${result.events_extracted}**\n` +
            (result.ocr_preview ? `*Preview:* ${result.ocr_preview}` : '*Preview:* no text was found');

        addSystemMessage(msg);
        showUploadWarnings(result.filename, result.warnings || []);

        // Load updated case info
        await refreshCasesSidebarData();
        if (activeCaseId !== caseId) return;

        // Refresh timeline panel for current case
        await loadTimeline(activeCaseId);

        if (documentsPanel && documentsPanel.classList.contains('open')) {
            await refreshDocumentsList(activeCaseId);
        }

        // Patch the active item highlight without full restore
        document.querySelectorAll('.case-item').forEach(el => {
            el.classList.toggle('active', parseInt(el.dataset.caseId) === activeCaseId);
        });

        bannerName.textContent = activeCaseName;
        caseBanner.classList.add('visible');
        const freshCase = allCases.find(c => c.id === activeCaseId);
        if (freshCase) updateBannerBadge(freshCase.status);

        await delay(300);
        addMessage('ai',
            `**${result.filename}** was added to case **${result.case_name}**.\n\n` +
            `You can ask me:\n` +
            `- What is this case about?\n` +
            `- Who are the parties involved?\n` +
            `- List all dates and events\n` +
            `- Summarize the key facts`
        );
    } catch (err) {
        progressEl.closest('.message').remove();
        addSystemMessage(`❌ Upload failed: **${err.message}**`);
    }
}

/** Things the lawyer must check. They are also saved and shown in Documents. */
function showUploadWarnings(filename, warnings) {
    if (!warnings.length) return;
    const bubble = addMessage('system', '');
    const title = document.createElement('strong');
    title.textContent = `⚠️ Check ${filename} against the original (${warnings.length})`;
    const list = document.createElement('ul');
    warnings.forEach(w => {
        const item = document.createElement('li');
        item.textContent = w;
        list.appendChild(item);
    });
    const note = document.createElement('p');
    note.textContent = 'These warnings are saved. You can see them again in Documents.';
    bubble.className += ' answer-note-warning';
    bubble.append(title, list, note);
}

function addOcrProgressBubble(filename) {
    hideWelcome();
    const el = document.createElement('div');
    el.className = 'message system';
    el.innerHTML = `
    <div class="msg-avatar">●</div>
    <div class="msg-body">
      <div class="msg-role">System</div>
      <div class="msg-bubble">
        <div class="ocr-progress-bubble">
          <div style="font-size:11px;margin-bottom:6px;color:var(--accent-secondary);font-family:var(--font-mono)">
            Processing: ${escHtml(filename)}
          </div>
          <div class="ocr-step" id="pstep-0"><span class="step-icon">·</span> Uploading document…</div>
          <div class="ocr-step" id="pstep-1"><span class="step-icon">·</span> Running OCR…</div>
          <div class="ocr-step" id="pstep-2"><span class="step-icon">·</span> Detecting case…</div>
          <div class="ocr-step" id="pstep-3"><span class="step-icon">·</span> Updating timeline…</div>
        </div>
      </div>
    </div>
  `;
    messagesEl.appendChild(el);
    scrollToBottom();
    return el.querySelector('.ocr-progress-bubble');
}

async function animateStep(bubble, stepIdx, label) {
    for (let i = 0; i < stepIdx; i++) {
        const s = bubble.querySelector(`#pstep-${i}`);
        if (s) { s.className = 'ocr-step done'; s.querySelector('.step-icon').textContent = '✓'; }
    }
    const cur = bubble.querySelector(`#pstep-${stepIdx}`);
    if (cur) {
        cur.className = 'ocr-step active';
        cur.querySelector('.step-icon').textContent = '›';
        cur.childNodes[1].textContent = ` ${label}`;
    }
    scrollToBottom();
    await delay(550);
}

// ── Timeline ───────────────────────────────────────────────────────────────
async function loadTimeline(caseId) {
    if (!caseId) return;
    try {
        const data = await fetch(`${API}/timeline/${caseId}`).then(r => r.json());
        renderTimeline(data.events, data.case_name);
        timelinePanel.classList.add('open');
    } catch (e) { console.error('Timeline load failed:', e); }
}

function formatBytes(n) {
    if (n == null || n === '') return '—';
    const num = Number(n);
    if (Number.isNaN(num)) return '—';
    if (num < 1024) return `${num} B`;
    if (num < 1024 * 1024) return `${(num / 1024).toFixed(1)} KB`;
    return `${(num / (1024 * 1024)).toFixed(1)} MB`;
}

function showToast(message) {
    if (!toastEl) return;
    toastEl.textContent = message;
    toastEl.classList.remove('hidden');
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => toastEl.classList.add('hidden'), 4200);
}

function docPreviewUrl(documentId) {
    return `${API}/documents/${documentId}/preview?case_id=${activeCaseId}`;
}

async function openDocumentsPanel(caseId) {
    if (!caseId || !documentsPanel) return;
    timelinePanel.classList.remove('open');
    documentsPanel.classList.add('open');
    await refreshDocumentsList(caseId);
}

async function refreshDocumentsList(caseId) {
    if (!caseId || !documentsListEl) return;
    try {
        const data = await fetch(`${API}/cases/${caseId}/documents`).then(r => {
            if (!r.ok) throw new Error(`HTTP ${r.status}`);
            return r.json();
        });
        if (activeCaseId !== caseId) return; // another case was opened meanwhile
        renderDocumentsList(data.documents || [], data.check_sends_pages);
        const title = document.querySelector('.documents-header h3');
        if (title && activeCaseName) title.textContent = `${activeCaseName.toUpperCase()} — DOCUMENTS`;
    } catch (e) {
        console.error('Documents load failed:', e);
        renderDocumentsList([]);
    }
}

/** Read an older document again, to find and save its warnings. */
async function checkDocument(doc, sendsPages, button) {
    if (sendsPages && !confirm(
        `Checking "${doc.filename}" can send pictures of its pages to the online reading service set up in this app. Continue?`
    )) return;
    button.disabled = true;
    button.textContent = 'Checking…';
    try {
        const resp = await fetch(`${API}/documents/${doc.document_id}/check?case_id=${doc.case_id}`, { method: 'POST' });
        const body = await resp.json().catch(() => ({}));
        if (!resp.ok) throw new Error(typeof body.detail === 'string' ? body.detail : `Server error ${resp.status}`);
        showToast(body.warnings.length ? `Checked: ${body.warnings.length} warning(s) found.` : 'Checked: no problems found.');
        if (activeCaseId !== doc.case_id) return;
        await refreshDocumentsList(doc.case_id);
        if (timelinePanel.classList.contains('open')) await loadTimeline(doc.case_id);
    } catch (e) {
        showToast(`Not checked: ${e.message}`);
        button.disabled = false;
        button.textContent = 'Check now';
    }
}

function renderDocumentsList(docs, checkSendsPages) {
    if (!documentsListEl || !documentsEmptyEl) return;
    if (!docs || docs.length === 0) {
        documentsListEl.innerHTML = '';
        documentsEmptyEl.classList.add('visible');
        return;
    }
    documentsEmptyEl.classList.remove('visible');
    documentsListEl.innerHTML = '';
    docs.forEach(d => {
        const card = document.createElement('div');
        card.className = 'document-card';
        const pages = d.page_count != null ? `${d.page_count} pp.` : 'pages n/a';
        card.innerHTML = `
      <div class="document-card-name">${escHtml(d.filename)}</div>
      <div class="document-card-meta">${escHtml(d.uploaded_at || '')} · ${escHtml(d.file_type || '')} · ${formatBytes(d.file_size)} · ${escHtml(pages)}</div>
      <div class="document-card-actions">
        <button type="button" class="doc-btn-open" data-id="${d.document_id}">Open file</button>
        <button type="button" class="doc-btn-preview" data-id="${d.document_id}">Preview</button>
      </div>
    `;
        card.querySelector('.doc-btn-open').addEventListener('click', () => {
            window.open(docOpenHref(d.document_id), '_blank', 'noopener,noreferrer');
        });
        card.querySelector('.doc-btn-preview').addEventListener('click', () => {
            previewDocument(d.filename, d.document_id);
        });
        const problems = readingWarningsElement(d.warnings, d.checked);
        if (problems) card.querySelector('.document-card-actions').before(problems);
        if (!d.checked) {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'doc-btn-check';
            button.textContent = 'Check now';
            button.addEventListener('click', () => checkDocument(d, checkSendsPages, button));
            card.querySelector('.document-card-actions').appendChild(button);
        }
        documentsListEl.appendChild(card);
    });
}

function closePreviewModal() {
    if (previewModalOverlay) previewModalOverlay.classList.remove('open');
    if (previewModalBody) previewModalBody.innerHTML = '';
}

async function previewDocument(filename, documentId) {
    if (activeCaseId == null) return;
    const ext = (filename.split('.').pop() || '').toLowerCase();

    if (ext === 'pdf') {
        window.open(docPreviewUrl(documentId), '_blank', 'noopener,noreferrer');
        return;
    }

    const imageExt = ['jpg', 'jpeg', 'png', 'bmp', 'tiff', 'webp'];
    if (imageExt.includes(ext)) {
        if (!previewModalOverlay) return;
        if (previewModalTitle) previewModalTitle.textContent = filename;
        if (previewModalBody) {
            previewModalBody.innerHTML = `<img src="${docPreviewUrl(documentId)}" alt="">`;
        }
        previewModalOverlay.classList.add('open');
        return;
    }

    if (ext === 'txt') {
        if (!previewModalOverlay) return;
        try {
            const r = await fetch(docPreviewUrl(documentId));
            const data = await r.json();
            if (previewModalTitle) previewModalTitle.textContent = filename;
            const txt = escHtml(data.text || '');
            const note = data.truncated ? '<p style="font-size:10px;color:var(--text-muted);margin:0 0 8px">Preview truncated.</p>' : '';
            if (previewModalBody) {
                previewModalBody.innerHTML = `${note}<pre class="text-preview">${txt}</pre>`;
            }
            previewModalOverlay.classList.add('open');
        } catch (e) {
            showToast('Could not load text preview.');
        }
        return;
    }

    showToast('Preview not available — use Open file for the original.');
}

function openDeleteCaseModal() {
    if (!activeCaseId || !deleteModalOverlay) return;
    deleteModalOverlay.classList.add('open');
}

function resetWorkspaceUI() {
    activeCaseId = null;
    activeCaseName = null;
    activeStatus = 'active';
    timelinePanel.classList.remove('open');
    if (documentsPanel) documentsPanel.classList.remove('open');
    caseBanner.classList.remove('visible');
    Array.from(messagesEl.querySelectorAll('.message, .context-divider')).forEach(el => el.remove());
    if (welcomeScreen) welcomeScreen.style.display = '';
}

async function confirmDeleteCase() {
    const id = activeCaseId;
    if (!id || !btnDeleteModalConfirm) return;
    btnDeleteModalConfirm.disabled = true;
    try {
        const resp = await fetch(`${API}/cases/${id}`, { method: 'DELETE' });
        const raw = await resp.text();
        let body = {};
        if (raw) {
            try { body = JSON.parse(raw); } catch { /* ignore */ }
        }
        if (!resp.ok) {
            let detail = body.detail;
            if (Array.isArray(detail)) detail = detail.map(d => d.msg || d).join('; ');
            if (detail && typeof detail === 'object') detail = JSON.stringify(detail);
            throw new Error(detail || `Server error ${resp.status}`);
        }
        // Keep chatHistories[id] until permanent delete — restore recovers UX history client-side.
        deleteModalOverlay.classList.remove('open');
        resetWorkspaceUI();
        showToast(body.message || 'Case moved to Trash.');
        await refreshCasesSidebarData();
    } catch (e) {
        showToast(`Move to Trash failed: ${e.message}`);
    } finally {
        btnDeleteModalConfirm.disabled = false;
    }
}

async function restoreTrashCase(caseId) {
    try {
        const resp = await fetch(`${API}/cases/${caseId}/restore`, { method: 'POST' });
        const raw = await resp.text();
        let body = {};
        if (raw) {
            try { body = JSON.parse(raw); } catch { /* ignore */ }
        }
        if (!resp.ok) {
            let detail = body.detail;
            if (Array.isArray(detail)) detail = detail.map(d => d.msg || d).join('; ');
            throw new Error(detail || `Server error ${resp.status}`);
        }
        showToast(body.message || 'Case restored successfully.');
        await refreshCasesSidebarData();
    } catch (e) {
        showToast(`Restore failed: ${e.message}`);
    }
}

function openPermanentDeleteModal(caseId, caseName) {
    permanentDeleteTargetId = caseId;
    if (permanentModalOverlay) permanentModalOverlay.classList.add('open');
    const ttl = permanentModalOverlay?.querySelector('h3');
    if (ttl && caseName) {
        ttl.textContent = `Permanently delete “${caseName.trim().slice(0, 72)}”?`;
    } else if (ttl) ttl.textContent = 'Permanently delete this case?';
}

async function confirmPermanentDeleteFromTrash() {
    const id = permanentDeleteTargetId;
    if (!id || !btnPermanentModalConfirm || !permanentModalOverlay) return;
    btnPermanentModalConfirm.disabled = true;
    try {
        const resp = await fetch(`${API}/cases/${id}/permanent`, { method: 'DELETE' });
        const raw = await resp.text();
        let body = {};
        if (raw) {
            try { body = JSON.parse(raw); } catch { /* ignore */ }
        }
        if (!resp.ok) {
            let detail = body.detail;
            if (Array.isArray(detail)) detail = detail.map(d => d.msg || d).join('; ');
            throw new Error(detail || `Server error ${resp.status}`);
        }
        delete chatHistories[id];
        if (activeCaseId === id) resetWorkspaceUI();
        permanentModalOverlay.classList.remove('open');
        permanentDeleteTargetId = null;
        showToast(body.message || 'Case permanently deleted.');
        await refreshCasesSidebarData();
    } catch (e) {
        showToast(`Permanent delete failed: ${e.message}`);
    } finally {
        btnPermanentModalConfirm.disabled = false;
    }
}

function renderTimeline(events, caseName) {
    document.querySelector('.timeline-header h3').textContent = caseName.toUpperCase();
    if (!events || events.length === 0) {
        timelineEvts.innerHTML = '<div class="no-events">No timeline events yet.<br/>Upload documents to build the timeline.</div>';
        return;
    }
    timelineEvts.innerHTML = '';
    events.forEach(ev => {
        const el = document.createElement('div');
        el.className = 'timeline-event';
        el.innerHTML = `
      <div class="timeline-dot"></div>
      <div class="timeline-content">
        <div class="timeline-date">${escHtml(ev.event_date || 'Date unknown')}</div>
        <div class="timeline-desc">${escHtml(ev.event_desc)}</div>
        ${ev.source_file ? `<div class="timeline-source">${escHtml(ev.source_file)}</div>` : ''}
      </div>
    `;
        const problems = readingWarningsElement(ev.warnings, ev.checked);
        if (problems) el.querySelector('.timeline-content').appendChild(problems);
        timelineEvts.appendChild(el);
    });
}

// ── Modal ──────────────────────────────────────────────────────────────────
function openModal() {
    modalInput.value = '';
    modalOverlay.classList.add('open');
    setTimeout(() => modalInput.focus(), 100);
}

function closeModal() { modalOverlay.classList.remove('open'); }

async function createCaseFromModal() {
    const name = modalInput.value.trim();
    if (!name) { modalInput.focus(); return; }
    try {
        const resp = await fetch(`${API}/case/create`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ case_name: name, notes: '' }),
        });
        const data = await resp.json();
        closeModal();
        if (currentFilter === 'trash') {
            currentFilter = 'all';
            document.querySelectorAll('.status-tab').forEach(t =>
                t.classList.toggle('active', t.dataset.filter === 'all'));
        }
        await loadCases();
        renderCasesList();
        switchCase(data.case_id, name, 'active');
    } catch (e) {
        alert('Failed to create case: ' + e.message);
    }
}

// ── Utility ────────────────────────────────────────────────────────────────
function delay(ms) { return new Promise(r => setTimeout(r, ms)); }
