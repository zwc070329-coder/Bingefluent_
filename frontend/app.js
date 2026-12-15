const state = {
  currentView: "episodes",
  episodeMode: "detail", // 'detail' | 'library'
  libraryFilter: "all", // 'all' | 'tv' | 'movie'
  expandedVocabIds: new Set(),
  episodes: [],
  activeEpisodeId: null,
  activeEpisode: null,
  settings: null,
  authUser: null,
  requireAuth: false,
  filterCategory: "all",
  hideKnown: true,
  spoilerShield: true,
  revealedSpoilers: new Set(),
  // Episode detail sub-tab & full script state
  episodeTab: "vocab", // 'vocab' | 'script'
  activeScript: null,
  scriptSpeakerFilter: "all",
  scriptSearch: "",
  scriptHighlightVocab: true,
  scriptShowImport: false,
  scriptPopupItem: null,
  scriptLookupLoading: false,
  scriptLookupTerm: "",
  // Placement test state
  placementStep: "intro", // 'intro' | 'round1' | 'round2' | 'result'
  placementBands: [],
  placementTotalR1: 30,
  placementKnownR1: new Set(),
  placementTier: "mid",
  placementQuestionIds: [],
  placementQuestions: [],
  placementAnswers: {},
  placementResult: null,
  generateMediaType: "tv", // 'tv' | 'movie'
  // Flashcard / Review runner state
  fcDeck: [],
  fcIndex: 0,
  fcRevealed: false,
  reviewDeck: [],
  reviewIndex: 0,
  reviewRevealed: false,
};

const $ = (id) => document.getElementById(id);

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function toast(msg, type = "info") {
  const container = $("toastContainer");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = msg;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3400);
}

const DEFAULT_CLOUD_SERVER = "https://bingefluent.onrender.com";

function getApiBase() {
  const saved = localStorage.getItem("bf_server_url");
  // If user explicitly chose local mode ("LOCAL"), talk to same-origin localhost
  if (saved === "LOCAL") return "";
  if (saved && saved.trim()) return saved.trim().replace(/\/+$/, "");
  // If already running on the cloud domain, use same-origin
  if (location.hostname && !["127.0.0.1", "localhost"].includes(location.hostname)) {
    return "";
  }
  // On local PC desktop app, default straight to the permanent cloud server so PC & phone sync with zero setup!
  return DEFAULT_CLOUD_SERVER;
}

function getAuthToken() {
  return localStorage.getItem("bf_token") || "";
}

async function api(path, options = {}) {
  const base = getApiBase();
  const token = getAuthToken();
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const res = await fetch(`${base}${path}`, {
    ...options,
    headers,
  });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && !path.startsWith("/api/auth/")) {
    openAuthModal("login");
    throw new Error(data.detail || "请先登录账号");
  }
  if (!res.ok) {
    throw new Error(data.detail || `请求失败 (${res.status})`);
  }
  return data;
}

// ---------- Audio TTS ----------
let activeAudioBtn = null;
function playAudio(text, slow = false, btnEl = null) {
  if (!text) return;
  const player = $("audioPlayer");
  if (activeAudioBtn) activeAudioBtn.classList.remove("playing");
  activeAudioBtn = btnEl;
  if (btnEl) btnEl.classList.add("playing");

  const voice = state.settings?.tts_voice || "en-US-AriaNeural";
  const base = getApiBase();
  const url = `${base}/api/tts?text=${encodeURIComponent(text)}&slow=${slow ? "true" : "false"}&voice=${encodeURIComponent(voice)}`;
  player.src = url;
  player.play().catch((err) => {
    toast("语音播放失败：" + err.message, "error");
    if (btnEl) btnEl.classList.remove("playing");
  });
  player.onended = () => {
    if (activeAudioBtn) activeAudioBtn.classList.remove("playing");
  };
  player.onerror = () => {
    if (activeAudioBtn) activeAudioBtn.classList.remove("playing");
    toast("语音合成暂时不可用，请检查网络连接", "error");
  };
}

// ---------- Navigation ----------
function switchView(viewName) {
  const wasEpisodes = state.currentView === "episodes";
  state.currentView = viewName;
  document.querySelectorAll(".view").forEach((el) => el.classList.remove("active"));
  document.querySelectorAll(".nav-item, .mnav-item").forEach((el) => {
    el.classList.toggle("active", el.dataset.view === viewName);
  });
  const target = $(`view-${viewName}`);
  if (target) target.classList.add("active");

  if (viewName === "episodes") {
    if (wasEpisodes && state.episodeMode === "detail" && state.episodes.length) {
      state.episodeMode = "library";
    }
    syncEpisodeModeVisibility();
  } else if (viewName === "generate") {
    $("generateKeyAlert").classList.toggle("hidden", !!state.settings?.has_api_key);
  } else if (viewName === "flashcards") {
    initFlashcardsView();
  } else if (viewName === "review") {
    loadReviewQueue();
  } else if (viewName === "placement") {
    renderPlacementView();
  } else if (viewName === "known") {
    loadKnownWords();
  } else if (viewName === "mobile") {
    loadMobileConnectView();
  } else if (viewName === "settings") {
    loadSettingsView();
  }
}

// ---------- Stats & Sidebar ----------
async function refreshStats() {
  try {
    const s = await api("/api/stats");
    $("badgeEpisodes").textContent = s.episodes_count;
    $("badgeDue").textContent = s.due_count;
    $("badgeDue").classList.toggle("hidden", s.due_count === 0);
    $("badgeKnown").textContent = s.known_vault_count;
    $("statPhrases").textContent = s.phrases_count;
    $("statMastered").textContent = s.mastered_count;
    $("statLevel").textContent = s.vocab_level === "5000-6000" ? "5k–6k" : s.vocab_level;

    const dot = $("apiStatusDot");
    const txt = $("apiStatusText");
    const meta = $("apiStatusMeta");
    const provLabel = (s.provider || "deepseek").toUpperCase();
    if (s.has_api_key) {
      dot.classList.add("ok");
      txt.textContent = s.using_shared_key ? "🎁 云端免费 AI 已就绪" : `🔑 ${provLabel} 个人 Key`;
      meta.textContent = s.using_shared_key && s.shared_ai_label ? s.shared_ai_label : `模型：${s.model}`;
    } else {
      dot.classList.remove("ok");
      txt.textContent = "未配置 API Key";
      meta.textContent = "点此填写 API Key";
    }
  } catch (e) {
    console.error(e);
  }
}

// ---------- Episodes (Scheme 1 Library + Single-Column Editorial Detail) ----------
function syncEpisodeModeVisibility() {
  const libEl = $("episodeLibraryView");
  const emptyEl = $("episodeEmptyState");
  const detailPanel = $("episodeDetailPanel");
  const detailContent = $("episodeDetailContent");

  if (!state.episodes.length) {
    libEl?.classList.add("hidden");
    detailPanel?.classList.add("hidden");
    detailContent?.classList.add("hidden");
    emptyEl?.classList.remove("hidden");
    return;
  }

  emptyEl?.classList.add("hidden");
  if (state.episodeMode === "library" || !state.activeEpisodeId) {
    libEl?.classList.remove("hidden");
    detailPanel?.classList.add("hidden");
    renderEpisodeList();
  } else {
    libEl?.classList.add("hidden");
    detailPanel?.classList.remove("hidden");
    detailContent?.classList.remove("hidden");
  }
}

async function loadEpisodes(selectId = null) {
  state.episodes = await api("/api/episodes");
  renderEpisodeList();
  refreshStats();

  const targetId = selectId || state.activeEpisodeId || (state.episodes[0]?.id ?? null);
  if (targetId && state.episodes.some((e) => e.id === targetId)) {
    if (selectId) state.episodeMode = "detail";
    await selectEpisode(targetId, false);
  } else {
    state.activeEpisodeId = null;
    state.activeEpisode = null;
  }
  syncEpisodeModeVisibility();
}

function renderEpisodeList() {
  const el = $("episodeList");
  if (!el) return;

  const hasMovies = state.episodes.some((e) => e.media_type === "movie");
  const hasTv = state.episodes.some((e) => e.media_type !== "movie");
  const filterBar = $("libraryFilterBar");
  if (filterBar) {
    filterBar.classList.toggle("hidden", !(hasMovies && hasTv));
    filterBar.querySelectorAll("[data-lib-filter]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.libFilter === state.libraryFilter);
    });
  }

  const visible = state.episodes.filter((ep) => {
    if (state.libraryFilter === "movie") return ep.media_type === "movie";
    if (state.libraryFilter === "tv") return ep.media_type !== "movie";
    return true;
  });

  if (!visible.length) {
    el.innerHTML = `<div class="empty-state" style="grid-column:1/-1;"><p>当前分类下还没有影片。</p></div>`;
    return;
  }

  el.innerHTML = visible
    .map((ep) => {
      const code = formatMediaBadge(ep);
      const title = ep.episode_title || (ep.media_type === "movie" ? "英语电影" : ep.show_query);
      return `
        <article class="lib-card" data-id="${ep.id}">
          <div class="lib-card-top">
            <div class="lib-card-show">${escapeHtml(ep.show_title)}</div>
            <span class="lib-code-pill">${escapeHtml(code)}</span>
          </div>
          <div class="lib-card-sub">${escapeHtml(title)}</div>
          <div class="lib-card-meta">
            <span>${ep.phrase_count || 0} 短语 · ${ep.vocab_count || 0} 生词</span>
            <span>已掌握 ${ep.mastered_count || 0}/${ep.total_items || 0}</span>
          </div>
        </article>
      `;
    })
    .join("");

  el.querySelectorAll(".lib-card").forEach((node) => {
    node.addEventListener("click", () => {
      state.episodeMode = "detail";
      selectEpisode(Number(node.dataset.id));
    });
  });
}

async function selectEpisode(episodeId, switchToDetail = true) {
  state.activeEpisodeId = episodeId;
  if (switchToDetail) state.episodeMode = "detail";
  state.revealedSpoilers.clear();
  state.expandedVocabIds.clear();
  state.activeScript = null;
  state.scriptSpeakerFilter = "all";
  state.scriptSearch = "";
  state.scriptShowImport = false;
  state.scriptPopupItem = null;
  state.scriptLookupLoading = false;
  state.scriptLookupTerm = "";
  hideSelectionFloat();
  state.activeEpisode = await api(`/api/episodes/${episodeId}`);
  if (state.episodeTab === "script") {
    state.activeScript = await api(`/api/episodes/${episodeId}/script`);
  }
  renderEpisodeDetail();
  syncEpisodeModeVisibility();
}

function sourceLabel(src) {
  if (src === "transcript") return "📄 完整英文台本";
  if (src === "deepseek_ai") return "🤖 DeepSeek 剧集解析";
  if (src === "ai_knowledge") return "🤖 AI 剧集解析";
  if (src === "gemini_search") return "🌐 Gemini 联网检索";
  if (src === "manual") return "✍️ 字幕精确解析";
  return "✨ 内置演示示例";
}

const SPEAKER_PALETTE_LIGHT = [
  { bg: "rgba(217, 119, 6, 0.11)", fg: "#b45309", bd: "rgba(217, 119, 6, 0.25)" },
  { bg: "rgba(37, 99, 235, 0.10)", fg: "#1d4ed8", bd: "rgba(37, 99, 235, 0.24)" },
  { bg: "rgba(5, 150, 105, 0.10)", fg: "#047857", bd: "rgba(5, 150, 105, 0.24)" },
  { bg: "rgba(124, 58, 237, 0.10)", fg: "#6d28d9", bd: "rgba(124, 58, 237, 0.24)" },
  { bg: "rgba(219, 39, 119, 0.10)", fg: "#be185d", bd: "rgba(219, 39, 119, 0.24)" },
  { bg: "rgba(13, 148, 136, 0.10)", fg: "#0f766e", bd: "rgba(13, 148, 136, 0.24)" },
  { bg: "rgba(200, 90, 50, 0.11)", fg: "#a64622", bd: "rgba(200, 90, 50, 0.25)" },
  { bg: "rgba(79, 70, 229, 0.10)", fg: "#4338ca", bd: "rgba(79, 70, 229, 0.24)" },
];

const SPEAKER_PALETTE_DARK = [
  { bg: "rgba(245, 158, 11, 0.16)", fg: "#fbbf24", bd: "rgba(245, 158, 11, 0.35)" },
  { bg: "rgba(59, 130, 246, 0.16)", fg: "#93c5fd", bd: "rgba(59, 130, 246, 0.35)" },
  { bg: "rgba(16, 185, 129, 0.16)", fg: "#6ee7b7", bd: "rgba(16, 185, 129, 0.35)" },
  { bg: "rgba(168, 85, 247, 0.16)", fg: "#d8b4fe", bd: "rgba(168, 85, 247, 0.35)" },
  { bg: "rgba(236, 72, 153, 0.16)", fg: "#f9a8d4", bd: "rgba(236, 72, 153, 0.35)" },
  { bg: "rgba(20, 184, 166, 0.16)", fg: "#5eead4", bd: "rgba(20, 184, 166, 0.35)" },
  { bg: "rgba(249, 115, 22, 0.16)", fg: "#fdba74", bd: "rgba(249, 115, 22, 0.35)" },
  { bg: "rgba(99, 102, 241, 0.16)", fg: "#a5b4fc", bd: "rgba(99, 102, 241, 0.35)" },
];

const THEME_META = {
  light: { color: "#fafafa", icon: "白", label: "极简白" },
  cream: { color: "#f6f2ea", icon: "奶", label: "奶油纸" },
  dark: { color: "#0b0c0f", icon: "黑", label: "极简黑" },
};

function getCurrentTheme() {
  const t = localStorage.getItem("bf_theme") || "light";
  return THEME_META[t] ? t : "light";
}

function applyTheme(theme, silent = false) {
  const valid = THEME_META[theme] ? theme : "light";
  document.documentElement.setAttribute("data-theme", valid);
  localStorage.setItem("bf_theme", valid);
  const meta = $("metaThemeColor");
  if (meta) meta.setAttribute("content", THEME_META[valid].color);
  document.querySelectorAll("[data-set-theme]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.setTheme === valid);
  });
  const mobBtn = $("btnMobileThemeCycle");
  if (mobBtn) mobBtn.textContent = THEME_META[valid].icon;
  if (!silent) {
    toast(`已切换至「${THEME_META[valid].label}」主题`, "info");
    if (state.episodeTab === "script" && state.activeEpisode) {
      renderEpisodeDetail();
    }
  }
}

function speakerStyle(speaker) {
  let h = 0;
  for (let i = 0; i < speaker.length; i++) {
    h = (h * 31 + speaker.charCodeAt(i)) >>> 0;
  }
  const palette = getCurrentTheme() === "dark" ? SPEAKER_PALETTE_DARK : SPEAKER_PALETTE_LIGHT;
  const c = palette[h % palette.length];
  return `background:${c.bg};color:${c.fg};border-color:${c.bd};`;
}

function highlightScriptLine(textEn, items) {
  let html = escapeHtml(textEn);

  // Build list of searchable episode vocab/phrases sorted longest first
  const tokens = [];
  if (state.scriptHighlightVocab && items?.length) {
    const candidates = [];
    for (const it of items) {
      if (it.status === "known") continue;
      const base = String(it.term || "").replace(/\([^)]*\)/g, "").trim();
      if (base.length >= 3) {
        candidates.push({ term: base, id: it.id });
      }
    }
    candidates.sort((a, b) => b.term.length - a.term.length);

    for (const c of candidates) {
      const escapedRe = c.term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      const re = new RegExp(`\\b(${escapedRe})\\b`, "gi");
      html = html.replace(re, (match) => {
        const idx = tokens.length;
        tokens.push(`<span class="vocab-hl" data-hl-item="${c.id}" title="已在词卡中 · 点击查看释义">${match}</span>`);
        return `__VOCAB_HL_${idx}__`;
      });
    }
  }

  // Wrap remaining English words in clickable spans (skip placeholders & HTML entities)
  html = html.replace(/(__VOCAB_HL_\d+__|&[a-z#0-9]+;)|([A-Za-z]+(?:['’][A-Za-z]+)?)/gi, (full, protectedTok, word) => {
    if (protectedTok) return protectedTok;
    if (!word) return full;
    return `<span class="script-word" data-word="${escapeHtml(word)}">${word}</span>`;
  });

  for (let i = 0; i < tokens.length; i++) {
    html = html.replaceAll(`__VOCAB_HL_${i}__`, tokens[i]);
  }
  return html;
}

// Floating phrase lookup button for drag-selection
let selectionFloatEl = null;
function hideSelectionFloat() {
  if (selectionFloatEl) {
    selectionFloatEl.remove();
    selectionFloatEl = null;
  }
}

function showSelectionFloat(selectedText, lineObj, rect) {
  hideSelectionFloat();
  const btn = document.createElement("button");
  btn.className = "selection-float-btn";
  const shortLabel = selectedText.length > 28 ? selectedText.slice(0, 28) + "…" : selectedText;
  btn.textContent = `🔍 查词组 "${shortLabel}"`;
  const left = Math.max(16, Math.min(window.innerWidth - 260, rect.left + rect.width / 2 - 90));
  const top = Math.max(12, rect.top - 42);
  btn.style.left = `${left}px`;
  btn.style.top = `${top}px`;
  btn.addEventListener("mousedown", (e) => {
    e.preventDefault(); // prevent clearing selection before click fires
  });
  btn.addEventListener("click", () => {
    hideSelectionFloat();
    window.getSelection()?.removeAllRanges();
    lookupScriptTerm(selectedText, lineObj);
  });
  document.body.appendChild(btn);
  selectionFloatEl = btn;
}

async function lookupScriptTerm(term, lineObj) {
  const ep = state.activeEpisode;
  if (!ep || !term) return;
  const cleanTerm = term.trim().replace(/^[^A-Za-z0-9]+|[^A-Za-z0-9]+$/g, "");
  if (!cleanTerm) return;

  state.scriptLookupLoading = true;
  state.scriptLookupTerm = cleanTerm;
  state.scriptPopupItem = null;
  renderEpisodeDetail();

  try {
    const res = await api(`/api/episodes/${ep.id}/script/lookup`, {
      method: "POST",
      body: JSON.stringify({
        term: cleanTerm,
        context_line: lineObj?.text_en || cleanTerm,
        speaker: lineObj?.speaker || "",
      }),
    });
    state.scriptPopupItem = { ...res, _lineObj: lineObj };
  } catch (err) {
    toast(err.message, "error");
    state.scriptPopupItem = null;
  } finally {
    state.scriptLookupLoading = false;
    renderEpisodeDetail();
  }
}

async function addPopupItemToFlashcards() {
  const ep = state.activeEpisode;
  const item = state.scriptPopupItem;
  if (!ep || !item) return;

  const btn = $("btnAddPopupToFlashcard");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "⏳ 加入中...";
  }
  try {
    const added = await api(`/api/episodes/${ep.id}/vocab/add`, {
      method: "POST",
      body: JSON.stringify({
        term: item.term,
        category: item.category || (item.term.includes(" ") ? "phrase" : "vocab"),
        phonetic: item.phonetic || "",
        pronunciation_tip: item.pronunciation_tip || "",
        meaning_zh: item.meaning_zh || "",
        nuance_note: item.nuance_note || "",
        safe_example: item.safe_example || "",
        safe_example_zh: item.safe_example_zh || "",
        original_line: item.original_line || item._lineObj?.text_en || "",
        original_line_zh: item.original_line_zh || "",
        difficulty: item.difficulty || "B2",
      }),
    });
    // Update local episode items immediately so script highlights & tab count refresh without losing scroll
    state.activeEpisode = await api(`/api/episodes/${ep.id}`);
    state.scriptPopupItem = { ...item, ...added, in_flashcards: true, _lineObj: item._lineObj };
    toast(`✅ 「${added.term}」已加入本集词卡与盲听闪卡！`, "success");
    refreshStats();
    renderEpisodeList();
    renderEpisodeDetail();
  } catch (err) {
    toast(err.message, "error");
    if (btn) {
      btn.disabled = false;
      btn.textContent = "➕ 加入盲听闪卡";
    }
  }
}

function renderScriptTabBody(ep) {
  const sc = state.activeScript;
  if (!sc) {
    return `<div class="empty-state"><div class="spinner" style="margin:0 auto 12px;"></div><p>正在加载整集剧本...</p></div>`;
  }

  const lines = sc.lines || [];
  const importPanelHtml = `
    <div class="script-import-box">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <strong>📄 导入字幕 / 粘贴整集台词（AI 自动标注每句说话人）</strong>
        <label class="btn-secondary-sm file-label">
          📂 选择 .srt / .ass / .txt 文件
          <input type="file" id="scriptFileInput" accept=".srt,.ass,.ssa,.vtt,.txt" hidden />
        </label>
      </div>
      <textarea id="scriptImportText" rows="6" placeholder="把本集的英文字幕或台词粘贴到这里。如果原本没有说话人名字，系统会用 DeepSeek 自动为每一句标注说话人！"></textarea>
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
        <label class="toggle-pill">
          <input type="checkbox" id="chkAutoLabelSpeakers" checked />
          <span>若文本无说话人，自动用 AI 标注每句是谁说的</span>
        </label>
        <div style="display:flex;gap:8px;">
          ${lines.length ? `<button class="btn-secondary-sm" id="btnCancelImport">取消</button>` : ""}
          <button class="btn-primary-sm" id="btnSubmitImportScript">✨ 保存并标注说话人</button>
        </div>
      </div>
    </div>
  `;

  if (!lines.length) {
    return `
      <div class="empty-state card-surface" style="margin-top:16px;">
        <div class="empty-icon">📜</div>
        <h3>本集还没有提取整集剧本</h3>
        <p style="margin-bottom:18px;">点击下方按钮自动联网获取完整英文剧本（自带每一句的说话人标注），或直接导入字幕让 AI 自动标注说话人。</p>
        <button class="btn-primary-lg" id="btnAutoFetchScript">🔍 自动联网提取本集完整剧本</button>
      </div>
      ${importPanelHtml}
    `;
  }

  const query = state.scriptSearch.trim().toLowerCase();
  const visibleLines = lines.filter((ln) => {
    if (state.scriptSpeakerFilter !== "all") {
      if (state.scriptSpeakerFilter === "__STAGE__") {
        if (!ln.is_stage) return false;
      } else if (ln.speaker !== state.scriptSpeakerFilter) {
        return false;
      }
    }
    if (query) {
      const hay = `${ln.speaker} ${ln.text_en} ${ln.text_zh || ""}`.toLowerCase();
      if (!hay.includes(query)) return false;
    }
    return true;
  });

  const speakerOpts = [
    `<option value="all">全部角色 (${sc.speakers?.length || 0} 人 · 共 ${lines.length} 句)</option>`,
    ...(sc.speakers || []).map(
      (sp) => `<option value="${escapeHtml(sp)}" ${state.scriptSpeakerFilter === sp ? "selected" : ""}>👤 ${escapeHtml(sp)}</option>`
    ),
  ].join("");

  const popup = state.scriptPopupItem;
  let popupHtml = "";
  if (state.scriptLookupLoading) {
    popupHtml = `
      <div class="vocab-popup-banner">
        <div style="display:flex;align-items:center;gap:12px;">
          <div class="spinner" style="width:22px;height:22px;border-width:2.5px;"></div>
          <div>正在结合这句台词查询 <strong>"${escapeHtml(state.scriptLookupTerm)}"</strong> 的语境释义与连读提示...</div>
        </div>
      </div>
    `;
  } else if (popup) {
    const alreadyIn = !!popup.in_flashcards;
    popupHtml = `
      <div class="vocab-popup-banner">
        <div class="popup-top-row">
          <div>
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <strong style="font-size:18px;color:var(--text-primary);" class="selectable">${escapeHtml(popup.term)}</strong>
              ${popup.phonetic ? `<span class="vocab-phonetic">${escapeHtml(popup.phonetic)}</span>` : ""}
              ${popup.difficulty ? `<span class="badge badge-diff">${escapeHtml(popup.difficulty)}</span>` : ""}
              <span style="color:var(--meaning-fg);font-weight:700;font-size:15px;">${escapeHtml(popup.meaning_zh)}</span>
            </div>
            ${popup.nuance_note ? `<div style="font-size:12.5px;color:var(--text-secondary);margin-top:4px;">💬 ${escapeHtml(popup.nuance_note)}</div>` : ""}
            ${popup.pronunciation_tip ? `<div class="pron-tip" style="margin-top:6px;">👂 <strong>连读提示：</strong>${escapeHtml(popup.pronunciation_tip)}</div>` : ""}
            ${
              popup.safe_example
                ? `<div style="font-size:12.5px;color:var(--text-primary);margin-top:5px;">✨ ${escapeHtml(popup.safe_example)} <span style="color:var(--text-secondary);">— ${escapeHtml(popup.safe_example_zh || "")}</span></div>`
                : ""
            }
          </div>
          <div class="popup-actions">
            <button class="btn-audio" data-play-text="${escapeHtml(popup.term)}" data-slow="false">🔊 朗读</button>
            <button class="btn-audio" data-play-text="${escapeHtml(popup.term)}" data-slow="true">🐢 慢速</button>
            ${
              alreadyIn
                ? `<button class="btn-secondary-sm" disabled style="color:var(--green-fg);border-color:var(--green);">✅ 已在闪卡中</button>`
                : `<button class="btn-primary-sm" id="btnAddPopupToFlashcard">➕ 加入盲听闪卡</button>`
            }
            <button class="btn-secondary-sm" id="btnClosePopup">关闭</button>
          </div>
        </div>
        ${
          popup.detected_phrase && popup.detected_phrase.toLowerCase() !== (popup.term || "").toLowerCase()
            ? `
            <div class="popup-phrase-tip">
              <span>💡 检测到它在这句中属于固定短语：<strong>${escapeHtml(popup.detected_phrase)}</strong>${popup.detected_phrase_zh ? `（${escapeHtml(popup.detected_phrase_zh)}）` : ""}</span>
              <button class="btn-primary-sm" id="btnLookupDetectedPhrase" data-detected="${escapeHtml(popup.detected_phrase)}">查这个完整短语</button>
            </div>
          `
            : ""
        }
      </div>
    `;
  }

  return `
    <div class="script-toolbar">
      <div class="script-toolbar-left">
        <select id="scriptSpeakerSelect" class="select-input">${speakerOpts}</select>
        <input type="text" id="scriptSearchInput" class="script-search" placeholder="🔍 搜索台词或角色..." value="${escapeHtml(state.scriptSearch)}" />
        <label class="toggle-pill">
          <input type="checkbox" id="chkHighlightVocab" ${state.scriptHighlightVocab ? "checked" : ""} />
          <span>✨ 高亮生词</span>
        </label>
      </div>
      <div class="script-toolbar-right">
        <button class="btn-secondary-sm" id="btnBatchTranslate" title="用 AI 翻译当前未翻译的前 20 句并缓存">🌐 翻译前 20 句</button>
        <button class="btn-secondary-sm" id="btnToggleImportBox">📄 导入/替换</button>
      </div>
    </div>

    <div class="script-hint-bar">💡 <strong>查词技巧：</strong>直接点击台词中的任意单词即可查词；用鼠标拖选多个词可查整段短语，并一键加入「盲听闪卡」。</div>

    ${state.scriptShowImport ? importPanelHtml : ""}

    <div class="script-reader">
      ${
        visibleLines.length
          ? visibleLines
              .map((ln) => {
                if (ln.is_stage) {
                  return `
                    <div class="script-line is-stage">
                      <span class="script-lineno">${ln.line_no}</span>
                      <div class="selectable">🎬 ${escapeHtml(ln.text_en)}</div>
                    </div>
                  `;
                }
                const sp = ln.speaker || "未知角色";
                return `
                  <div class="script-line" data-line-id="${ln.id}">
                    <span class="script-lineno">${ln.line_no}</span>
                    <span class="speaker-tag" style="${speakerStyle(sp)}" title="${escapeHtml(sp)}">${escapeHtml(sp)}</span>
                    <div class="script-text-col">
                      <div class="script-en selectable">${highlightScriptLine(ln.text_en, ep.items)}</div>
                      ${ln.text_zh ? `<div class="script-zh selectable">${escapeHtml(ln.text_zh)}</div>` : ""}
                    </div>
                    <div class="script-line-actions">
                      <button class="btn-mini" data-play-text="${escapeHtml(ln.text_en)}" data-slow="false" title="正常语速朗读">🔊</button>
                      <button class="btn-mini" data-play-text="${escapeHtml(ln.text_en)}" data-slow="true" title="慢速精听">🐢</button>
                      <button class="btn-mini" data-translate-line="${ln.id}" title="翻译这一句">译</button>
                    </div>
                  </div>
                `;
              })
              .join("")
          : `<div class="empty-state" style="padding:36px;"><p>没有匹配当前搜索/角色筛选的台词。</p></div>`
      }
    </div>
    ${popupHtml}
  `;
}

function renderEpisodeDetail() {
  const ep = state.activeEpisode;
  if (!ep) return;
  const scrollPanel = $("view-episodes");
  const prevScrollTop = scrollPanel ? scrollPanel.scrollTop : 0;
  $("episodeEmptyState")?.classList.add("hidden");
  const container = $("episodeDetailContent");
  container.classList.remove("hidden");

  const code = formatMediaBadge(ep);
  const allItems = ep.items || [];
  const phraseCount = allItems.filter((i) => i.category === "phrase").length;
  const vocabCount = allItems.filter((i) => i.category === "vocab").length;
  const plotCount = allItems.filter((i) => i.category === "plot").length;
  const scriptCount = state.activeScript?.total_lines ?? ep.script_count ?? 0;

  const filtered = allItems.filter((i) => {
    if (state.filterCategory !== "all" && i.category !== state.filterCategory) return false;
    if (state.hideKnown && i.status === "known") return false;
    return true;
  });

  const mediaCategoryLabel = ep.media_type === "movie" ? "英语电影" : "经典美剧";
  const epSwitcherHtml =
    state.episodes.length > 1
      ? `<select class="ep-switcher-select" id="epQuickSwitcher" title="快速切换影片">
          ${state.episodes
            .map(
              (item) =>
                `<option value="${item.id}" ${item.id === ep.id ? "selected" : ""}>${escapeHtml(item.show_title)} · ${escapeHtml(formatMediaBadge(item))}</option>`
            )
            .join("")}
        </select>`
      : "";

  const vocabBodyHtml = `
    <div class="quiet-toolbar">
      <div class="quiet-filters">
        <button class="text-filter ${state.filterCategory === "all" ? "active" : ""}" data-cat="all">全部 (${allItems.length})</button>
        <button class="text-filter ${state.filterCategory === "phrase" ? "active" : ""}" data-cat="phrase">短语 (${phraseCount})</button>
        <button class="text-filter ${state.filterCategory === "vocab" ? "active" : ""}" data-cat="vocab">生词 (${vocabCount})</button>
        ${plotCount ? `<button class="text-filter ${state.filterCategory === "plot" ? "active" : ""}" data-cat="plot">剧情 (${plotCount})</button>` : ""}
      </div>
      <div class="quiet-right">
        <label class="minimal-check">
          <input type="checkbox" id="chkSpoilerShield" ${state.spoilerShield ? "checked" : ""} />
          <span>防剧透</span>
        </label>
        <label class="minimal-check">
          <input type="checkbox" id="chkHideKnown" ${state.hideKnown ? "checked" : ""} />
          <span>隐藏已认识</span>
        </label>
      </div>
    </div>

    <div class="phrase-stack">
      ${
        filtered.length
          ? filtered.map(renderVocabCard).join("")
          : `<div class="empty-state"><p>当前筛选条件下没有词条。</p></div>`
      }
    </div>
  `;

  container.innerHTML = `
    <div class="ep-top-bar">
      <div class="breadcrumb" style="margin-bottom:0;">
        <button class="breadcrumb-link" id="btnBackToLibrary" type="button">我的片库</button>
        <span>/</span>
        <span>${mediaCategoryLabel}</span>
      </div>
      <div class="ep-top-actions">
        ${epSwitcherHtml}
        <button class="btn-ghost-sm" id="btnStudyThisEp" type="button">盲听</button>
        <button class="btn-ghost-sm" id="btnRegenEp" type="button" title="按当前词汇水平重新生成词表">重生成</button>
        <button class="btn-danger-sm" id="btnDeleteEp" type="button">删除</button>
      </div>
    </div>

    <div class="ep-title-block">
      <h1 class="editorial-title">${escapeHtml(ep.show_title)} · ${escapeHtml(code)}</h1>
      ${ep.episode_title ? `<div class="ep-title-sub">${escapeHtml(ep.episode_title)}</div>` : ""}
    </div>

    <div class="segmented-control" role="tablist">
      <button class="seg-btn ${state.episodeTab === "vocab" ? "active" : ""}" data-ep-tab="vocab" type="button">
        精选短语
      </button>
      <button class="seg-btn ${state.episodeTab === "script" ? "active" : ""}" data-ep-tab="script" type="button">
        整集剧本${scriptCount ? ` (${scriptCount})` : ""}
      </button>
    </div>

    ${state.episodeTab === "vocab" ? vocabBodyHtml : renderScriptTabBody(ep)}
  `;

  // Back to library grid
  $("btnBackToLibrary")?.addEventListener("click", () => {
    state.episodeMode = "library";
    syncEpisodeModeVisibility();
  });

  // Quick episode switcher dropdown
  $("epQuickSwitcher")?.addEventListener("change", (e) => {
    selectEpisode(Number(e.target.value));
  });

  // Tab switch events
  container.querySelectorAll("[data-ep-tab]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      state.episodeTab = btn.dataset.epTab;
      if (state.episodeTab === "script" && !state.activeScript) {
        renderEpisodeDetail();
        state.activeScript = await api(`/api/episodes/${ep.id}/script`);
      }
      renderEpisodeDetail();
    });
  });

  // Bind header events
  $("btnStudyThisEp").addEventListener("click", () => {
    switchView("flashcards");
    $("flashcardEpisodeSelect").value = String(ep.id);
    buildFlashcardDeck(ep.id);
  });

  $("btnRegenEp").addEventListener("click", async () => {
    const btn = $("btnRegenEp");
    btn.disabled = true;
    btn.textContent = "生成中...";
    try {
      const updated = await api(`/api/episodes/${ep.id}/regenerate`, { method: "POST" });
      toast(`已重新生成 ${updated.items?.length || 0} 个精选词条`, "success");
      await loadEpisodes(updated.id);
    } catch (err) {
      toast(err.message, "error");
      btn.disabled = false;
      btn.textContent = "重生成";
    }
  });

  $("btnDeleteEp").addEventListener("click", async () => {
    if (!confirm(`确定删除《${ep.show_title} · ${code}》吗？`)) return;
    await api(`/api/episodes/${ep.id}`, { method: "DELETE" });
    toast("已删除该记录", "success");
    state.activeEpisodeId = null;
    state.episodeMode = "library";
    await loadEpisodes();
  });

  // Shared audio buttons (works in both phrase cards & script lines)
  container.querySelectorAll("[data-play-text]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      playAudio(btn.dataset.playText, btn.dataset.slow === "true", btn);
    });
  });

  if (state.episodeTab === "vocab") {
    container.querySelectorAll("[data-cat]").forEach((b) => {
      b.addEventListener("click", () => {
        state.filterCategory = b.dataset.cat;
        renderEpisodeDetail();
      });
    });

    // Click phrase card header to toggle clean details drawer
    container.querySelectorAll("[data-toggle-card]").forEach((row) => {
      row.addEventListener("click", () => {
        const id = Number(row.dataset.toggleCard);
        if (state.expandedVocabIds.has(id)) state.expandedVocabIds.delete(id);
        else state.expandedVocabIds.add(id);
        renderEpisodeDetail();
      });
    });

    $("chkSpoilerShield")?.addEventListener("change", (e) => {
      state.spoilerShield = e.target.checked;
      state.revealedSpoilers.clear();
      renderEpisodeDetail();
    });

    $("chkHideKnown")?.addEventListener("change", (e) => {
      state.hideKnown = e.target.checked;
      renderEpisodeDetail();
    });

    container.querySelectorAll("[data-reveal-spoiler]").forEach((el) => {
      el.addEventListener("click", () => {
        state.revealedSpoilers.add(Number(el.dataset.revealSpoiler));
        renderEpisodeDetail();
      });
    });

    container.querySelectorAll("[data-set-status]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = Number(btn.dataset.itemId);
        const status = btn.dataset.setStatus;
        try {
          await api(`/api/vocab/${id}/status`, {
            method: "PATCH",
            body: JSON.stringify({ status }),
          });
          if (status === "known") {
            toast("已加入个人已知词库，以后新剧不再推送", "success");
          } else if (status === "mastered") {
            toast("已标记为学会（7天后复习巩固）", "success");
          } else if (status === "starred") {
            toast("已加入重点收藏", "success");
          }
          await loadEpisodes(state.activeEpisodeId);
        } catch (err) {
          toast(err.message, "error");
        }
      });
    });
  } else {
    // Bind Script tab controls
    $("btnAutoFetchScript")?.addEventListener("click", async () => {
      const btn = $("btnAutoFetchScript");
      btn.disabled = true;
      btn.textContent = "⏳ 正在联网拉取本集完整剧本...";
      try {
        state.activeScript = await api(`/api/episodes/${ep.id}/script/fetch`, { method: "POST" });
        ep.script_count = state.activeScript.total_lines;
        toast(`成功提取整集剧本，共 ${state.activeScript.total_lines} 句（含说话人标注）！`, "success");
        renderEpisodeDetail();
      } catch (err) {
        toast(err.message, "error");
        btn.disabled = false;
        btn.textContent = "🔍 自动联网提取本集完整剧本";
      }
    });

    $("scriptFileInput")?.addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const text = await file.text();
      $("scriptImportText").value = text;
      toast(`已载入字幕文件：${file.name}`, "success");
    });

    $("btnSubmitImportScript")?.addEventListener("click", async () => {
      const rawText = $("scriptImportText")?.value.trim();
      if (!rawText) {
        toast("请先粘贴台词或选择字幕文件", "error");
        return;
      }
      const btn = $("btnSubmitImportScript");
      btn.disabled = true;
      btn.textContent = "⏳ 正在解析并标注说话人...";
      try {
        state.activeScript = await api(`/api/episodes/${ep.id}/script/import`, {
          method: "POST",
          body: JSON.stringify({
            raw_text: rawText,
            auto_label_speakers: $("chkAutoLabelSpeakers")?.checked ?? true,
          }),
        });
        ep.script_count = state.activeScript.total_lines;
        state.scriptShowImport = false;
        toast(`剧本导入成功，共 ${state.activeScript.total_lines} 句！`, "success");
        renderEpisodeDetail();
      } catch (err) {
        toast(err.message, "error");
        btn.disabled = false;
        btn.textContent = "✨ 保存并标注说话人";
      }
    });

    $("btnCancelImport")?.addEventListener("click", () => {
      state.scriptShowImport = false;
      renderEpisodeDetail();
    });

    $("btnToggleImportBox")?.addEventListener("click", () => {
      state.scriptShowImport = !state.scriptShowImport;
      renderEpisodeDetail();
    });

    $("scriptSpeakerSelect")?.addEventListener("change", (e) => {
      state.scriptSpeakerFilter = e.target.value;
      renderEpisodeDetail();
    });

    $("scriptSearchInput")?.addEventListener("input", (e) => {
      state.scriptSearch = e.target.value;
      renderEpisodeDetail();
      const inp = $("scriptSearchInput");
      if (inp) {
        inp.focus();
        inp.setSelectionRange(inp.value.length, inp.value.length);
      }
    });

    $("chkHighlightVocab")?.addEventListener("change", (e) => {
      state.scriptHighlightVocab = e.target.checked;
      renderEpisodeDetail();
    });

    $("btnClosePopup")?.addEventListener("click", () => {
      state.scriptPopupItem = null;
      renderEpisodeDetail();
    });

    $("btnAddPopupToFlashcard")?.addEventListener("click", addPopupItemToFlashcards);

    $("btnLookupDetectedPhrase")?.addEventListener("click", (e) => {
      const phrase = e.currentTarget.dataset.detected;
      const lineObj = state.scriptPopupItem?._lineObj;
      if (phrase) lookupScriptTerm(phrase, lineObj);
    });

    // Click on already-highlighted episode vocab/phrase
    container.querySelectorAll("[data-hl-item]").forEach((el) => {
      el.addEventListener("click", () => {
        const sel = window.getSelection()?.toString().trim();
        if (sel && sel.includes(" ")) return; // User dragged to select a multi-word phrase
        const id = Number(el.dataset.hlItem);
        const found = (ep.items || []).find((i) => i.id === id);
        if (found) {
          state.scriptPopupItem = { ...found, in_flashcards: found.status !== "known" };
          renderEpisodeDetail();
        }
      });
    });

    // Click on ANY single word in the script -> instant contextual lookup!
    container.querySelectorAll(".script-word").forEach((el) => {
      el.addEventListener("click", () => {
        const sel = window.getSelection()?.toString().trim();
        if (sel && sel.length > (el.dataset.word || "").length + 1) return;
        hideSelectionFloat();
        const word = el.dataset.word;
        const lineEl = el.closest("[data-line-id]");
        const lineId = Number(lineEl?.dataset.lineId);
        const lineObj = (state.activeScript?.lines || []).find((l) => l.id === lineId);
        lookupScriptTerm(word, lineObj);
      });
    });

    // Drag-select ANY multi-word phrase inside script dialogue -> floating lookup button!
    const readerEl = container.querySelector(".script-reader");
    readerEl?.addEventListener("mouseup", () => {
      setTimeout(() => {
        const sel = window.getSelection();
        const text = sel?.toString().trim() || "";
        if (!text || text.length < 2 || text.length > 90 || !/[A-Za-z]/.test(text)) {
          hideSelectionFloat();
          return;
        }
        // Only show floating phrase button when user selected multiple words (or across words)
        if (!text.includes(" ")) {
          hideSelectionFloat();
          return;
        }
        const anchorNode = sel.anchorNode?.nodeType === 3 ? sel.anchorNode.parentElement : sel.anchorNode;
        const lineEl = anchorNode?.closest?.("[data-line-id]");
        if (!lineEl) {
          hideSelectionFloat();
          return;
        }
        const lineId = Number(lineEl.dataset.lineId);
        const lineObj = (state.activeScript?.lines || []).find((l) => l.id === lineId);
        const range = sel.getRangeAt(0);
        const rect = range.getBoundingClientRect();
        if (rect && rect.width > 0) {
          showSelectionFloat(text, lineObj, rect);
        }
      }, 10);
    });

    // Single-line translate
    container.querySelectorAll("[data-translate-line]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const lineId = Number(btn.dataset.translateLine);
        btn.disabled = true;
        btn.textContent = "...";
        try {
          const res = await api(`/api/episodes/${ep.id}/script/translate`, {
            method: "POST",
            body: JSON.stringify({ line_ids: [lineId] }),
          });
          const zh = res.translations?.[String(lineId)];
          if (zh && state.activeScript?.lines) {
            const target = state.activeScript.lines.find((l) => l.id === lineId);
            if (target) target.text_zh = zh;
          }
          renderEpisodeDetail();
        } catch (err) {
          toast(err.message, "error");
          btn.disabled = false;
          btn.textContent = "译";
        }
      });
    });

    // Batch translate first 20 untranslated visible lines
    $("btnBatchTranslate")?.addEventListener("click", async () => {
      const btn = $("btnBatchTranslate");
      const lines = state.activeScript?.lines || [];
      const q = state.scriptSearch.trim().toLowerCase();
      const targets = lines
        .filter((ln) => {
          if (ln.is_stage || ln.text_zh) return false;
          if (state.scriptSpeakerFilter !== "all" && ln.speaker !== state.scriptSpeakerFilter) return false;
          if (q && !`${ln.speaker} ${ln.text_en}`.toLowerCase().includes(q)) return false;
          return true;
        })
        .slice(0, 20);

      if (!targets.length) {
        toast("当前筛选的台词已经全部翻译完了！", "success");
        return;
      }

      btn.disabled = true;
      btn.textContent = `⏳ 正在翻译 ${targets.length} 句...`;
      try {
        const res = await api(`/api/episodes/${ep.id}/script/translate`, {
          method: "POST",
          body: JSON.stringify({ line_ids: targets.map((t) => t.id) }),
        });
        for (const [idStr, zh] of Object.entries(res.translations || {})) {
          const ln = state.activeScript.lines.find((l) => String(l.id) === idStr);
          if (ln) ln.text_zh = zh;
        }
        toast(`已翻译 ${targets.length} 句并保存到本地！`, "success");
        renderEpisodeDetail();
      } catch (err) {
        toast(err.message, "error");
        btn.disabled = false;
        btn.textContent = "🌐 翻译前 20 句";
      }
    });
  }

  if (scrollPanel && prevScrollTop > 0) {
    scrollPanel.scrollTop = prevScrollTop;
  }
}

function concisePronCue(item) {
  const tip = (item.pronunciation_tip || "").trim();
  if (tip) {
    // Take concise first clause (<= 28 chars) so the card stays clean like Scheme 1
    const first = tip.split(/[。；;，,]/)[0].trim();
    return first.length > 30 ? first.slice(0, 30) + "…" : first;
  }
  if (item.phonetic) return item.phonetic;
  if (item.category === "phrase") return "口语短语";
  if (item.category === "plot") return "剧情词";
  return item.difficulty || "核心生词";
}

function renderVocabCard(item) {
  const statusClass =
    item.status === "known"
      ? "is-known"
      : item.status === "starred"
      ? "is-starred"
      : item.status === "mastered"
      ? "is-mastered"
      : "";

  const isExpanded = state.expandedVocabIds.has(item.id);
  const showOriginal = !state.spoilerShield || state.revealedSpoilers.has(item.id);
  const cue = concisePronCue(item);
  const catLabel =
    item.category === "phrase" ? "口语短语" : item.category === "vocab" ? "核心生词" : "剧情词";

  const statusTag =
    item.status === "mastered"
      ? `<span class="phrase-status-dot">✓ 已掌握</span>`
      : item.status === "starred"
      ? `<span class="phrase-status-dot starred">★ 重点</span>`
      : "";

  const drawerHtml = isExpanded
    ? `
      <div class="phrase-drawer">
        <div class="drawer-meta-line">
          <span class="drawer-tag">${catLabel}</span>
          ${item.difficulty ? `<span class="drawer-tag">${escapeHtml(item.difficulty)}</span>` : ""}
          ${item.phonetic ? `<span>${escapeHtml(item.phonetic)}</span>` : ""}
          ${item.seen_before ? `<span class="drawer-tag">曾在 ${escapeHtml(item.seen_before)} 学过</span>` : ""}
        </div>

        ${item.pronunciation_tip ? `<div class="drawer-note"><strong>连读 / 发音：</strong>${escapeHtml(item.pronunciation_tip)}</div>` : ""}
        ${item.nuance_note ? `<div class="drawer-note">${escapeHtml(item.nuance_note)}</div>` : ""}

        ${
          item.safe_example
            ? `
          <div class="example-row">
            <div class="example-head">
              <span class="example-tag">无剧透例句</span>
              <div class="drawer-actions-right">
                <button class="btn-audio" data-play-text="${escapeHtml(item.safe_example)}" data-slow="false" type="button">朗读</button>
                <button class="btn-audio" data-play-text="${escapeHtml(item.safe_example)}" data-slow="true" type="button">慢速</button>
              </div>
            </div>
            <div class="example-en selectable">${escapeHtml(item.safe_example)}</div>
            <div class="example-zh">${escapeHtml(item.safe_example_zh)}</div>
          </div>`
            : ""
        }

        ${
          item.original_line
            ? showOriginal
              ? `
                <div class="example-row spoiler-box">
                  <div class="example-head">
                    <span class="example-tag" style="color:var(--spoiler-fg);">原剧台词</span>
                    <div class="drawer-actions-right">
                      <button class="btn-audio" data-play-text="${escapeHtml(item.original_line)}" data-slow="false" type="button">朗读</button>
                      <button class="btn-audio" data-play-text="${escapeHtml(item.original_line)}" data-slow="true" type="button">慢速</button>
                    </div>
                  </div>
                  <div class="example-en selectable">${escapeHtml(item.original_line)}</div>
                  <div class="example-zh">${escapeHtml(item.original_line_zh)}</div>
                </div>`
              : `<div class="spoiler-mask" data-reveal-spoiler="${item.id}">防剧透已隐藏原剧台词 · 点击查看</div>`
            : ""
        }

        <div class="drawer-actions">
          <div class="drawer-actions-left">
            <button class="btn-audio" data-play-text="${escapeHtml(item.term)}" data-slow="true" type="button">慢速朗读</button>
          </div>
          <div class="drawer-actions-right">
            <button class="action-btn ${item.status === "starred" ? "active-star" : ""}" data-item-id="${item.id}" data-set-status="${item.status === "starred" ? "learning" : "starred"}" type="button">
              ${item.status === "starred" ? "★ 已收藏" : "☆ 收藏"}
            </button>
            <button class="action-btn ${item.status === "mastered" ? "active-master" : ""}" data-item-id="${item.id}" data-set-status="${item.status === "mastered" ? "learning" : "mastered"}" type="button">
              ${item.status === "mastered" ? "✓ 已掌握" : "标记学会"}
            </button>
            <button class="action-btn" data-item-id="${item.id}" data-set-status="known" type="button">
              早就认识
            </button>
          </div>
        </div>
      </div>
    `
    : "";

  return `
    <article class="phrase-card ${statusClass}">
      <div class="phrase-card-main" data-toggle-card="${item.id}" title="点击展开例句与操作">
        <div class="phrase-card-body">
          <div class="phrase-title-row">
            <span class="phrase-term selectable">${escapeHtml(item.term)}</span>
            ${statusTag}
          </div>
          <div class="phrase-cue-row">
            <span class="pron-pill">${escapeHtml(cue)}</span>
          </div>
          <div class="phrase-meaning selectable">${escapeHtml(item.meaning_zh)}</div>
        </div>
        <button
          class="speaker-icon-btn"
          data-play-text="${escapeHtml(item.term)}"
          data-slow="false"
          type="button"
          title="朗读发音"
          aria-label="朗读 ${escapeHtml(item.term)}"
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
            <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"></polygon>
            <path d="M15.54 8.46a5 5 0 0 1 0 7.07"></path>
            <path d="M19.07 4.93a10 10 0 0 1 0 14.14"></path>
          </svg>
        </button>
      </div>
      ${drawerHtml}
    </article>
  `;
}

// ---------- Generate Episode ----------
async function handleGenerateEpisode() {
  const mediaType = state.generateMediaType || "tv";
  const showQuery = $("inputShowName").value.trim();
  const season = mediaType === "movie" ? 0 : Number($("inputSeason").value) || 1;
  const episode =
    mediaType === "movie"
      ? Number($("inputMovieYear")?.value) || 0
      : Number($("inputEpisode").value) || 1;
  const manualTranscript = $("inputManualTranscript").value.trim();

  if (!showQuery) {
    toast(mediaType === "movie" ? "请先输入电影名称（例如：盗梦空间）" : "请先输入电视剧名称（例如：摩登家庭）", "error");
    return;
  }

  const btn = $("btnStartGenerate");
  const prog = $("generateProgress");
  btn.disabled = true;
  prog.classList.remove("hidden");
  $("progressTitle").textContent =
    mediaType === "movie"
      ? `正在解析电影《${showQuery}》...`
      : `正在解析《${showQuery}》第 ${season} 季第 ${episode} 集...`;

  try {
    const detail = await api("/api/episodes/generate", {
      method: "POST",
      body: JSON.stringify({
        media_type: mediaType,
        show_query: showQuery,
        season,
        episode,
        manual_transcript: manualTranscript,
      }),
    });
    toast(`解析成功！已生成 ${detail.items?.length || 0} 个精选词条`, "success");
    $("inputManualTranscript").value = "";
    $("subFileHint").textContent = "留空则自动解析影片/剧集核心短语与台词";
    switchView("episodes");
    await loadEpisodes(detail.id);
  } catch (err) {
    toast(err.message, "error");
  } finally {
    btn.disabled = false;
    prog.classList.add("hidden");
  }
}

// ---------- Flashcards & Review Shared Renderer ----------
async function initFlashcardsView() {
  const sel = $("flashcardEpisodeSelect");
  sel.innerHTML = state.episodes
    .map((e) => {
      const code = `S${String(e.season).padStart(2, "0")}E${String(e.episode).padStart(2, "0")}`;
      return `<option value="${e.id}">${escapeHtml(e.show_title)} ${code}</option>`;
    })
    .join("");

  if (!state.episodes.length) {
    $("flashcardStage").innerHTML = `<div class="empty-state"><div class="empty-icon">🎧</div><h3>还没有可刷的剧集</h3><p>先解析一集电视剧，再来用盲听闪卡练听力吧。</p></div>`;
    return;
  }

  const chosen = state.activeEpisodeId || state.episodes[0].id;
  sel.value = String(chosen);
  await buildFlashcardDeck(Number(sel.value));
}

async function buildFlashcardDeck(episodeId) {
  const ep = await api(`/api/episodes/${episodeId}`);
  state.fcDeck = (ep.items || []).filter((i) => i.status !== "known" && i.category !== "plot");
  state.fcIndex = 0;
  state.fcRevealed = false;
  renderDeckStage("flashcardStage", state.fcDeck, "fc");
}

async function loadReviewQueue() {
  state.reviewDeck = await api("/api/reviews/due");
  state.reviewIndex = 0;
  state.reviewRevealed = false;
  renderDeckStage("reviewStage", state.reviewDeck, "review");
}

function renderDeckStage(containerId, deck, mode) {
  const stage = $(containerId);
  const idx = mode === "fc" ? state.fcIndex : state.reviewIndex;
  const revealed = mode === "fc" ? state.fcRevealed : state.reviewRevealed;
  const blind = mode === "fc" ? $("chkBlindMode").checked : true;

  if (!deck.length) {
    stage.innerHTML = `
      <div class="empty-state card-surface">
        <div class="empty-icon">🎉</div>
        <h3>${mode === "review" ? "今天的复习任务全部清零！" : "本集没有待学习的卡片了"}</h3>
        <p>${mode === "review" ? "可以放心打开 Cinejoy 去看剧，或者解析下一集新剧。" : "所有词条都已掌握或移入已知词库。"}</p>
      </div>
    `;
    return;
  }

  if (idx >= deck.length) {
    stage.innerHTML = `
      <div class="empty-state card-surface">
        <div class="empty-icon">🏆</div>
        <h3>本轮 ${deck.length} 张卡片全部刷完！</h3>
        <p>现在打开 Cinejoy 去看剧，耳朵会对这些短语超级敏感！</p>
        <div style="margin-top:18px;">
          <button class="btn-primary-sm" id="btnRestart_${mode}">再来一轮</button>
        </div>
      </div>
    `;
    $(`btnRestart_${mode}`).addEventListener("click", () => {
      if (mode === "fc") {
        state.fcIndex = 0;
        state.fcRevealed = false;
        renderDeckStage(containerId, deck, mode);
      } else {
        loadReviewQueue();
      }
    });
    return;
  }

  const item = deck[idx];
  const pct = Math.round(((idx + 1) / deck.length) * 100);
  const catText = item.category === "phrase" ? "🔥 口语短语" : "📘 核心生词";
  const fromEp = item.show_title
    ? `${item.show_title} S${String(item.season).padStart(2, "0")}E${String(item.episode).padStart(2, "0")}`
    : "";

  stage.innerHTML = `
    <div class="flashcard-wrap">
      <div class="fc-progress">
        <span>进度：<strong>${idx + 1}</strong> / ${deck.length} ${fromEp ? `· 来自 ${escapeHtml(fromEp)}` : ""}</span>
        <span>快捷键：空格翻面 · R 重听</span>
      </div>
      <div class="fc-bar"><div class="fc-bar-fill" style="width:${pct}%"></div></div>

      <div class="fc-card">
        <div style="display:flex;gap:8px;align-items:center;">
          <span class="badge ${item.category === "phrase" ? "badge-phrase" : "badge-vocab"}">${catText}</span>
          ${item.difficulty ? `<span class="badge badge-diff">${escapeHtml(item.difficulty)}</span>` : ""}
        </div>

        <button class="fc-big-audio" id="fcPlayMain_${mode}" title="播放正常语速">🔊</button>
        <div style="display:flex;gap:8px;">
          <button class="btn-audio" id="fcPlaySlow_${mode}">🐢 慢速精听</button>
          ${item.safe_example ? `<button class="btn-audio" id="fcPlayEx_${mode}">💬 听例句猜词</button>` : ""}
        </div>

        ${
          !blind || revealed
            ? `<div class="fc-term selectable">${escapeHtml(item.term)}</div>
               ${item.phonetic ? `<div class="vocab-phonetic">${escapeHtml(item.phonetic)}</div>` : ""}`
            : `<p style="color:var(--text-secondary);font-size:14px;">先听声音，试着在脑海里回想它的拼写和中文意思</p>`
        }

        ${
          !revealed
            ? `<button class="btn-primary-lg" id="fcReveal_${mode}" style="margin-top:8px;">👀 翻开答案（空格）</button>`
            : `
              <div class="fc-reveal-panel">
                <div class="vocab-meaning" style="margin-top:0;">${escapeHtml(item.meaning_zh)}</div>
                ${item.pronunciation_tip ? `<div class="pron-tip" style="margin-top:2px;">👂 ${escapeHtml(item.pronunciation_tip)}</div>` : ""}
                ${
                  item.safe_example
                    ? `<div class="example-row">
                        <div class="example-en">${escapeHtml(item.safe_example)}</div>
                        <div class="example-zh">${escapeHtml(item.safe_example_zh)}</div>
                       </div>`
                    : ""
                }
                ${
                  item.original_line
                    ? `<div class="example-row" style="border-color:var(--spoiler-border);background:var(--spoiler-bg);">
                        <div class="example-tag" style="color:var(--spoiler-fg);margin-bottom:3px;">🎬 原剧台词</div>
                        <div class="example-en">${escapeHtml(item.original_line)}</div>
                        <div class="example-zh">${escapeHtml(item.original_line_zh)}</div>
                       </div>`
                    : ""
                }
              </div>
            `
        }
      </div>

      ${
        revealed
          ? `
        <div class="fc-rating-row">
          <button class="rate-btn rate-again" data-rate="again"><strong>1 · 忘了</strong><span>15 分钟后重刷</span></button>
          <button class="rate-btn rate-hard" data-rate="hard"><strong>2 · 模糊</strong><span>明天再复习</span></button>
          <button class="rate-btn rate-good" data-rate="good"><strong>3 · 记住了</strong><span>拉长间隔</span></button>
          <button class="rate-btn rate-known" data-rate="known"><strong>4 · 早就认识</strong><span>永久移入已知库</span></button>
        </div>`
          : ""
      }
    </div>
  `;

  // Auto-play audio on card arrival when front is shown
  if (!revealed) {
    playAudio(item.term, false, null);
  }

  $(`fcPlayMain_${mode}`).addEventListener("click", (e) => playAudio(item.term, false, e.currentTarget));
  $(`fcPlaySlow_${mode}`).addEventListener("click", (e) => playAudio(item.term, true, e.currentTarget));
  const exBtn = $(`fcPlayEx_${mode}`);
  if (exBtn) {
    exBtn.addEventListener("click", (e) => playAudio(item.safe_example, false, e.currentTarget));
  }

  const revealBtn = $(`fcReveal_${mode}`);
  if (revealBtn) {
    revealBtn.addEventListener("click", () => {
      if (mode === "fc") state.fcRevealed = true;
      else state.reviewRevealed = true;
      renderDeckStage(containerId, deck, mode);
    });
  }

  stage.querySelectorAll("[data-rate]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const rate = btn.dataset.rate;
      try {
        if (rate === "known") {
          await api(`/api/vocab/${item.id}/status`, {
            method: "PATCH",
            body: JSON.stringify({ status: "known" }),
          });
        } else {
          await api(`/api/vocab/${item.id}/review`, {
            method: "POST",
            body: JSON.stringify({ rating: rate }),
          });
        }
        if (mode === "fc") {
          state.fcIndex += 1;
          state.fcRevealed = false;
        } else {
          state.reviewIndex += 1;
          state.reviewRevealed = false;
        }
        refreshStats();
        renderDeckStage(containerId, deck, mode);
      } catch (err) {
        toast(err.message, "error");
      }
    });
  });
}

// ---------- Known Words ----------
async function loadKnownWords() {
  const words = await api("/api/known-words");
  const box = $("knownWordsList");
  if (!words.length) {
    box.innerHTML = `<div class="empty-state card-surface" style="width:100%;"><div class="empty-icon">📚</div><h3>已知词库还是空的</h3><p>预习剧集时点击「早就认识」，或直接在上方批量添加你已经熟知的词。</p></div>`;
    return;
  }

  box.innerHTML = words
    .map(
      (w) => `
      <span class="known-chip">
        <span>${escapeHtml(w.display_term)}</span>
        <button data-del-known="${w.id}" title="从已知库移除">×</button>
      </span>
    `
    )
    .join("");

  box.querySelectorAll("[data-del-known]").forEach((b) => {
    b.addEventListener("click", async () => {
      await api(`/api/known-words/${b.dataset.delKnown}`, { method: "DELETE" });
      await loadKnownWords();
      refreshStats();
    });
  });
}

async function handleAddKnownWords() {
  const raw = $("inputKnownWord").value.trim();
  if (!raw) return;
  const parts = raw
    .split(/[,，\n]+/)
    .map((s) => s.trim())
    .filter(Boolean);
  for (const term of parts) {
    await api("/api/known-words", {
      method: "POST",
      body: JSON.stringify({ term }),
    });
  }
  $("inputKnownWord").value = "";
  toast(`已将 ${parts.length} 个词条加入已知库`, "success");
  await loadKnownWords();
  refreshStats();
}

// ---------- Vocabulary Placement Test ----------
async function startPlacementRound1() {
  const data = await api("/api/placement/round1");
  state.placementBands = data.bands || [];
  state.placementTotalR1 = data.total_words || 30;
  state.placementKnownR1 = new Set();
  state.placementQuestionIds = [];
  state.placementAnswers = {};
  state.placementResult = null;
  state.placementStep = "round1";
  renderPlacementView();
}

async function startPlacementRound2() {
  const knownArr = Array.from(state.placementKnownR1);
  const data = await api("/api/placement/round2", {
    method: "POST",
    body: JSON.stringify({ known_round1: knownArr }),
  });
  state.placementTier = data.tier;
  state.placementQuestionIds = data.question_ids || (data.questions || []).map((q) => q.id);
  state.placementQuestions = data.questions || [];
  state.placementAnswers = {};
  state.placementStep = "round2";
  renderPlacementView();
}

async function submitPlacementTest() {
  const btn = $("btnSubmitPlacement");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "⏳ 正在评估并配置词库...";
  }
  try {
    const res = await api("/api/placement/submit", {
      method: "POST",
      body: JSON.stringify({
        known_round1: Array.from(state.placementKnownR1),
        tier: state.placementTier,
        answers: state.placementAnswers,
        question_ids: state.placementQuestionIds,
        apply_now: true,
        save_known_words: $("chkSyncKnownR1")?.checked ?? true,
      }),
    });
    state.placementResult = res;
    state.placementStep = "result";
    toast(`✅ 测评完成！已自动为你设定 ${res.recommended_level} 词库筛选门槛`, "success");
    await loadSettingsView();
    await refreshStats();
    renderPlacementView();
  } catch (err) {
    toast(err.message, "error");
    if (btn) {
      btn.disabled = false;
      btn.textContent = "✅ 提交并自动应用筛选规则";
    }
  }
}

function renderPlacementView() {
  const stage = $("placementStage");
  if (!stage) return;

  if (state.placementStep === "intro") {
    stage.innerHTML = `
      <div class="card-surface" style="text-align:center;padding:34px 24px;">
        <div style="font-size:48px;margin-bottom:10px;">🎯</div>
        <h2 style="font-size:21px;margin-bottom:8px;">测出真实词汇边界，告别“推一堆简单词”</h2>
        <p style="color:var(--text-secondary);max-width:540px;margin:0 auto 22px;font-size:14px;">
          第 1 轮：从大词库中<strong>随机抽取 30 个分级单词</strong>快速定位区间；<br/>
          第 2 轮：<strong>随机抽取 12 道影视台词语境题</strong>（8 道临界单字 + 4 道高频口语短语），每次重测题目都不同！<br/>
          测完后系统会自动校准词频过滤阈值，彻底告别“推一堆早就认识的低级词”。
        </p>
        <button class="btn-primary-lg" id="btnStartPlacement">🚀 开始 2 分钟词汇量测评</button>
      </div>
    `;
    $("btnStartPlacement").addEventListener("click", startPlacementRound1);
    return;
  }

  if (state.placementStep === "round1") {
    const count = state.placementKnownR1.size;
    stage.innerHTML = `
      <div class="card-surface">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:8px;">
          <div>
            <h3 style="margin:0;">第 1 轮：请点选你确定认识的单词</h3>
            <div style="font-size:12.5px;color:var(--text-secondary);margin-top:3px;">看到能立刻反应出意思的就点亮，模棱两可的不要选</div>
          </div>
          <div style="display:flex;gap:8px;align-items:center;">
            <button class="btn-secondary-sm" id="btnRerollR1" type="button">🎲 换一批随机词</button>
            <span class="ep-code-pill">已选 ${count} / ${state.placementTotalR1 || 30}</span>
          </div>
        </div>

        ${state.placementBands
          .map(
            (b) => `
          <div class="placement-band">
            <div class="placement-band-title">${escapeHtml(b.label)}</div>
            <div class="placement-word-grid">
              ${b.words
                .map((w) => {
                  const sel = state.placementKnownR1.has(w) ? "selected" : "";
                  return `<button class="pword-btn ${sel}" data-r1-word="${escapeHtml(w)}">${escapeHtml(w)}</button>`;
                })
                .join("")}
            </div>
          </div>
        `
          )
          .join("")}

        <div style="display:flex;justify-content:space-between;align-items:center;margin-top:20px;flex-wrap:wrap;gap:10px;">
          <button class="btn-secondary-sm" id="btnPlacementBackIntro">返回</button>
          <button class="btn-primary-lg" id="btnGoRound2">下一步：进入第 2 轮语境校准 →</button>
        </div>
      </div>
    `;

    stage.querySelectorAll("[data-r1-word]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const w = btn.dataset.r1Word;
        if (state.placementKnownR1.has(w)) state.placementKnownR1.delete(w);
        else state.placementKnownR1.add(w);
        renderPlacementView();
      });
    });
    $("btnPlacementBackIntro").addEventListener("click", () => {
      state.placementStep = "intro";
      renderPlacementView();
    });
    $("btnRerollR1")?.addEventListener("click", startPlacementRound1);
    $("btnGoRound2").addEventListener("click", startPlacementRound2);
    return;
  }

  if (state.placementStep === "round2") {
    const answeredCount = Object.keys(state.placementAnswers).length;
    const total = state.placementQuestions.length;
    stage.innerHTML = `
      <div class="card-surface">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:8px;">
          <div>
            <h3 style="margin:0;">第 2 轮：美剧台词精准校准（${answeredCount}/${total}）</h3>
            <div style="font-size:12.5px;color:var(--text-secondary);margin-top:3px;">选出加粗部分最贴合句意的中文；不会的请直接点「不知道（不蒙）」，这样测出来最准！</div>
          </div>
        </div>

        ${state.placementQuestions
          .map((q, idx) => {
            const chosen = state.placementAnswers[q.id];
            const formattedSent = escapeHtml(q.sentence).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
            const badge = q.type === "phrase" ? `<span class="badge badge-phrase">🔥 美剧口语短语</span>` : `<span class="badge badge-vocab">📘 核心单字</span>`;
            return `
              <div class="quiz-card">
                <div style="margin-bottom:6px;display:flex;align-items:center;gap:8px;">
                  <span style="font-size:12px;color:var(--text-muted);font-weight:700;">第 ${idx + 1} 题</span>
                  ${badge}
                </div>
                <div class="quiz-sentence">${formattedSent}</div>
                <div class="quiz-options">
                  ${q.options
                    .map(
                      (opt, oi) => `
                    <button class="quiz-opt-btn ${chosen === oi ? "chosen" : ""}" data-qid="${q.id}" data-oi="${oi}">
                      ${String.fromCharCode(65 + oi)}. ${escapeHtml(opt)}
                    </button>
                  `
                    )
                    .join("")}
                  <button class="quiz-opt-btn skip-btn ${chosen === -1 ? "chosen" : ""}" data-qid="${q.id}" data-oi="-1">
                    ❓ 不知道（不蒙，直接跳过）
                  </button>
                </div>
              </div>
            `;
          })
          .join("")}

        <div style="display:flex;justify-content:space-between;align-items:center;margin-top:16px;flex-wrap:wrap;gap:12px;">
          <label class="toggle-pill">
            <input type="checkbox" id="chkSyncKnownR1" checked />
            <span>顺便把第 1 轮已认识的词加入「已知词库」</span>
          </label>
          <button class="btn-primary-lg" id="btnSubmitPlacement">✅ 提交并自动应用筛选规则</button>
        </div>
      </div>
    `;

    stage.querySelectorAll("[data-qid]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.placementAnswers[btn.dataset.qid] = Number(btn.dataset.oi);
        renderPlacementView();
      });
    });
    $("btnSubmitPlacement").addEventListener("click", submitPlacementTest);
    return;
  }

  if (state.placementStep === "result" && state.placementResult) {
    const r = state.placementResult;
    const focusName =
      r.recommended_focus === "phrases_first"
        ? "🔥 口语短语 & 动词短语优先"
        : r.recommended_focus === "balanced"
        ? "⚖️ 短语与单字均衡"
        : "📘 进阶单字优先";

    stage.innerHTML = `
      <div class="card-surface">
        <div style="display:flex;align-items:center;gap:10px;margin-bottom:16px;">
          <span class="badge badge-recur" style="font-size:13px;padding:5px 12px;">✅ 已自动应用到生词筛选引擎</span>
        </div>

        <div class="result-hero">
          <div class="result-metric">
            <div class="result-metric-label">估算单字词汇量（自动设定档位：${escapeHtml(r.recommended_level)}）</div>
            <div class="result-metric-value">${escapeHtml(r.estimated_vocab_range)}</div>
            <div style="font-size:12px;color:var(--text-secondary);margin-top:4px;">第 2 轮单字答对 ${r.vocab_correct} / ${r.vocab_total} 题</div>
          </div>
          <div class="result-metric blue">
            <div class="result-metric-label">美剧口语短语掌握度 · 推荐模式</div>
            <div class="result-metric-value">${escapeHtml(r.phrase_level_label)}</div>
            <div style="font-size:12px;color:var(--text-secondary);margin-top:4px;">短语题答对 ${r.phrase_correct} / ${r.phrase_total} 题 · ${focusName}</div>
          </div>
        </div>

        <div class="ep-summary" style="margin-bottom:18px;">💡 ${escapeHtml(r.diagnosis_zh)}</div>

        <h3 style="margin-bottom:10px;">📖 第 2 轮题目解析（顺手记住不会的词）</h3>
        <div style="display:flex;flex-direction:column;gap:8px;margin-bottom:20px;">
          ${(r.review_details || [])
            .map(
              (d) => `
            <div class="example-row" style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
              <div>
                <strong>${d.is_correct ? "✅" : "❌"} ${escapeHtml(d.term)}</strong>
                <span style="color:var(--text-secondary);font-size:13px;margin-left:8px;">${escapeHtml(d.explain)}</span>
              </div>
              <button class="btn-mini" data-play-placement="${escapeHtml(d.term)}">🔊</button>
            </div>
          `
            )
            .join("")}
        </div>

        <div style="display:flex;gap:10px;justify-content:flex-end;flex-wrap:wrap;">
          <button class="btn-secondary-sm" id="btnRetakePlacement">🔄 重新测评</button>
          <button class="btn-primary-lg" id="btnGoGenerateAfterTest">✨ 马上按新水平解析一集剧</button>
        </div>
      </div>
    `;

    stage.querySelectorAll("[data-play-placement]").forEach((b) => {
      b.addEventListener("click", () => playAudio(b.dataset.playPlacement, false, b));
    });
    $("btnRetakePlacement").addEventListener("click", startPlacementRound1);
    $("btnGoGenerateAfterTest").addEventListener("click", () => switchView("generate"));
  }
}

// ---------- Mobile Connect & Share View ----------
async function loadMobileConnectView() {
  const stage = $("mobileConnectStage");
  if (!stage) return;
  stage.innerHTML = `<div class="empty-state"><div class="spinner" style="margin:0 auto 12px;"></div><p>正在获取局域网地址与手机安装二维码...</p></div>`;
  try {
    const info = await api("/api/mobile/info");
    stage.innerHTML = `
      <div class="card-surface">
        <div class="mobile-qr-grid">
          <div class="qr-box">
            <img src="${info.qr_data_url}" alt="手机扫码打开刷剧英语" />
            <div style="color:#111318;font-size:12px;font-weight:700;margin-top:6px;">手机扫码立刻打开</div>
          </div>
          <div>
            <h3 style="margin-bottom:8px;">📡 同 Wi-Fi 手机秒连电脑（数据 100% 同步）</h3>
            <p style="font-size:13.5px;color:var(--text-secondary);margin-bottom:12px;">
              确保手机和当前电脑连接的是<strong>同一个 Wi-Fi</strong>，用手机相机或浏览器扫描左侧二维码，或在手机浏览器输入下方地址：
            </p>
            <div class="input-with-action" style="margin-bottom:12px;">
              <input type="text" id="mobileUrlInput" value="${escapeHtml(info.mobile_url)}" readonly />
              <button class="btn-primary-sm" id="btnCopyMobileUrl">复制链接</button>
            </div>
            <div class="field-hint">
              💡 若手机扫不开，请在 Windows 防火墙弹窗中点击「允许访问」（放行端口 ${info.port}）。
            </div>
          </div>
        </div>
      </div>

      <div class="os-cards">
        <div class="card-surface">
          <h3>🤖 安卓手机（Android）安装成独立 App</h3>
          <ol class="guide-steps">
            <li>用安卓自带浏览器或 <strong>Chrome / Edge</strong> 扫码打开上方链接。</li>
            <li>点击页面右上角 <strong>「📲 安装 App」</strong>，或点浏览器菜单里的 <strong>「添加到主屏幕 / 安装应用」</strong>。</li>
            <li>手机桌面就会出现<strong>爆米花耳机图标的「刷剧英语」</strong>，点击即全屏打开！</li>
          </ol>
        </div>
        <div class="card-surface">
          <h3>🍎 苹果手机（iPhone / iPad）安装成独立 App</h3>
          <ol class="guide-steps">
            <li>用 iPhone 自带的 <strong>Safari 浏览器</strong> 打开上方链接（微信内请点右上角「在 Safari 中打开」）。</li>
            <li>点击底部工具栏中间的 <strong>「分享」按钮 ⬆️</strong>。</li>
            <li>向下滑动选择 <strong>「添加到主屏幕」→「添加」</strong>，iPhone 桌面即刻拥有原生全屏图标！</li>
          </ol>
        </div>
      </div>

      <div class="card-surface" style="margin-top:16px;">
        <h3>🤝 如何分享给不同 Wi-Fi 的异地好友使用？</h3>
        <p style="font-size:13.5px;color:var(--text-secondary);line-height:1.7;">
          本软件前后端完全标准化（FastAPI + 响应式 PWA），支持两种分享方式：<br/>
          1. <strong>零成本免费上线公网</strong>：把文件夹部署到 Render / Railway / 阿里云轻量服务器后，把网址发给任何安卓或苹果好友，好友点开即可免费用，并能先用内置的 <strong>「🧪 词汇量测评」</strong> 测出自己的水平！<br/>
          2. <strong>直接发文件夹给电脑端好友</strong>：好友双击即可在自己电脑运行，并扫自己的二维码装到手机上。
        </p>
      </div>
    `;

    $("btnCopyMobileUrl")?.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(info.mobile_url);
        toast("已复制手机访问链接！", "success");
      } catch {
        $("mobileUrlInput")?.select();
        document.execCommand("copy");
        toast("已复制手机访问链接！", "success");
      }
    });
  } catch (err) {
    stage.innerHTML = `<div class="card-surface"><p>加载手机连接信息失败：${escapeHtml(err.message)}</p></div>`;
  }
}

// ---------- Auth & Cloud Sync ----------
function formatMediaBadge(ep) {
  if (ep.media_type === "movie") {
    return ep.episode && ep.episode > 1900 ? `电影 · ${ep.episode}` : "电影";
  }
  return `S${String(ep.season).padStart(2, "0")}E${String(ep.episode).padStart(2, "0")}`;
}

function setGenerateMediaType(type) {
  state.generateMediaType = type === "movie" ? "movie" : "tv";
  const isMovie = state.generateMediaType === "movie";
  $("tabMediaTv")?.classList.toggle("active", !isMovie);
  $("tabMediaMovie")?.classList.toggle("active", isMovie);
  $("groupSeason")?.classList.toggle("hidden", isMovie);
  $("groupEpisode")?.classList.toggle("hidden", isMovie);
  $("groupMovieYear")?.classList.toggle("hidden", !isMovie);
  $("quickChipsTv")?.classList.toggle("hidden", isMovie);
  $("quickChipsMovie")?.classList.toggle("hidden", !isMovie);
  if ($("labelMediaName")) {
    $("labelMediaName").textContent = isMovie
      ? "英语电影名称（中文或英文均可）"
      : "电视剧名称（中文或英文均可）";
  }
  if ($("inputShowName")) {
    $("inputShowName").placeholder = isMovie
      ? "例如：盗梦空间、疯狂动物城、阿甘正传、Inception"
      : "例如：摩登家庭、老友记、南方公园、Breaking Bad";
  }
}

function getEffectiveCloudDisplayUrl() {
  const apiBase = getApiBase();
  if (apiBase) return apiBase;
  if (location.hostname && !["127.0.0.1", "localhost"].includes(location.hostname)) {
    return location.origin;
  }
  return "";
}

function renderAccountBadge() {
  const u = state.authUser;
  const cloudUrl = getEffectiveCloudDisplayUrl();
  if (u) {
    $("accountName").textContent = u.display_name || u.username;
    $("accountSub").textContent = cloudUrl ? "云端已同步" : "本地已登录";
    if ($("btnMobileAccount")) $("btnMobileAccount").textContent = u.display_name || u.username;
    $("authLoggedInActions")?.classList.remove("hidden");
    if ($("authCurrentInfo")) $("authCurrentInfo").textContent = `当前账号：${u.username}`;
  } else {
    $("accountName").textContent = state.requireAuth ? "请登录" : "未登录";
    $("accountSub").textContent = cloudUrl ? "点击登录同步" : "本地模式";
    if ($("btnMobileAccount")) $("btnMobileAccount").textContent = "登录";
    $("authLoggedInActions")?.classList.add("hidden");
  }
  if ($("settingCloudUrl")) $("settingCloudUrl").value = cloudUrl || DEFAULT_CLOUD_SERVER;
  if ($("cloudUrlHint")) {
    $("cloudUrlHint").textContent = cloudUrl
      ? `已自动连接云端同步服务器：${cloudUrl}（手机与电脑同账号实时同步）`
      : "当前处于本地离线模式（填入云端网址即可恢复云同步）";
  }
}

function openAuthModal(tab = "login") {
  $("authModal")?.classList.remove("hidden");
  const isLogin = tab === "login";
  $("tabAuthLogin")?.classList.toggle("active", isLogin);
  $("tabAuthRegister")?.classList.toggle("active", !isLogin);
  $("authLoginForm")?.classList.toggle("hidden", !isLogin);
  $("authRegisterForm")?.classList.toggle("hidden", isLogin);
  renderAccountBadge();
}

function closeAuthModal() {
  if (state.requireAuth && !state.authUser) {
    toast("云端模式请先登录或注册一个账号", "error");
    return;
  }
  $("authModal")?.classList.add("hidden");
}

async function checkAuthStatus() {
  try {
    const info = await api("/api/auth/me");
    state.authUser = info.user || null;
    state.requireAuth = !!info.require_auth;
    renderAccountBadge();
    if (state.requireAuth && !state.authUser) {
      openAuthModal("login");
      return false;
    }
    return true;
  } catch {
    renderAccountBadge();
    return true;
  }
}

async function handleLoginSubmit() {
  const identifier = $("authLoginId").value.trim();
  const password = $("authLoginPw").value;
  if (!identifier || !password) {
    toast("请填写用户名/邮箱和密码", "error");
    return;
  }
  try {
    const res = await api("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ identifier, password }),
    });
    localStorage.setItem("bf_token", res.token);
    state.authUser = res.user;
    $("authModal").classList.add("hidden");
    toast(`欢迎回来，${res.user.display_name}！已开启跨端数据同步`, "success");
    renderAccountBadge();
    await loadSettingsView();
    await loadEpisodes();
    await refreshStats();
  } catch (err) {
    toast(err.message, "error");
  }
}

async function handleRegisterSubmit() {
  const username = $("authRegUser").value.trim();
  const email = $("authRegEmail").value.trim();
  const password = $("authRegPw").value;
  if (!username || password.length < 6) {
    toast("请填写用户名且密码不少于 6 位", "error");
    return;
  }
  try {
    const res = await api("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ username, email: email || null, password, display_name: username }),
    });
    localStorage.setItem("bf_token", res.token);
    state.authUser = res.user;
    $("authModal").classList.add("hidden");
    toast(`🎉 注册成功！欢迎加入刷剧英语，${res.user.display_name}`, "success");
    renderAccountBadge();
    await loadSettingsView();
    await loadEpisodes();
    await refreshStats();
  } catch (err) {
    toast(err.message, "error");
  }
}

async function handleLogout() {
  localStorage.removeItem("bf_token");
  state.authUser = null;
  state.activeEpisodeId = null;
  state.activeEpisode = null;
  renderAccountBadge();
  toast("已退出登录", "info");
  if (state.requireAuth) {
    openAuthModal("login");
  } else {
    $("authModal").classList.add("hidden");
    await loadSettingsView();
    await loadEpisodes();
    await refreshStats();
  }
}

// ---------- Settings ----------
function populateProviderModels(providerId, selectedModel = null) {
  const providers = state.settings?.providers || {};
  const preset = providers[providerId] || { models: [], base_url: "" };
  const modelSelect = $("settingModel");

  if (preset.models && preset.models.length) {
    modelSelect.innerHTML = preset.models
      .map((m) => `<option value="${m.id}">${escapeHtml(m.label)}</option>`)
      .join("");
    if (selectedModel && preset.models.some((m) => m.id === selectedModel)) {
      modelSelect.value = selectedModel;
    } else {
      modelSelect.value = preset.models[0].id;
    }
  } else {
    const val = selectedModel || "gpt-4o-mini";
    modelSelect.innerHTML = `<option value="${escapeHtml(val)}">${escapeHtml(val)}</option>`;
  }

  const baseGroup = $("customBaseUrlGroup");
  if (providerId === "gemini") {
    baseGroup.classList.add("hidden");
  } else {
    baseGroup.classList.remove("hidden");
    if (!selectedModel) {
      $("settingBaseUrl").value = preset.base_url || "";
    }
  }
}

async function loadSettingsView() {
  const s = await api("/api/settings");
  state.settings = s;
  state.spoilerShield = s.spoiler_shield_default;

  const providers = s.providers || {};
  $("settingProvider").innerHTML = Object.entries(providers)
    .map(([id, p]) => `<option value="${id}">${escapeHtml(p.name)}</option>`)
    .join("");
  $("settingProvider").value = s.provider || "deepseek";

  populateProviderModels(s.provider || "deepseek", s.model);
  $("settingBaseUrl").value = s.api_base_url || providers[s.provider]?.base_url || "";

  $("settingVoice").innerHTML = s.available_voices
    .map((v) => `<option value="${v.id}">${escapeHtml(v.label)}</option>`)
    .join("");
  $("settingVoice").value = s.tts_voice;

  $("settingLevel").value = s.vocab_level;
  $("settingFocus").value = s.focus_mode;
  $("settingTargetItems").value = s.target_items;
  $("targetItemsVal").textContent = s.target_items;
  $("settingSpoilerDefault").checked = s.spoiler_shield_default;
  $("settingApiKey").value = "";

  const clearBtn = $("btnClearPersonalKey");
  if (clearBtn) {
    clearBtn.classList.toggle("hidden", !(s.has_server_free_ai && !s.using_shared_key && s.has_api_key));
  }

  $("settingKeyStatus").textContent = s.using_shared_key
    ? `🎁 当前正在使用：${s.shared_ai_label || "云端官方免费 AI"}（免填 Key 直接用；如需自定义更强模型，在上方填自己的 Key 保存即可）`
    : s.has_api_key
    ? `🔑 当前使用你的个人专属密钥：${s.api_key_masked}（仅你个人账号可用，如需更换请重新输入）`
    : "当前状态：未配置（请粘贴你的 API Key）";
}

async function handleSaveSettings() {
  const payload = {
    provider: $("settingProvider").value,
    api_base_url: $("settingBaseUrl").value.trim(),
    model: $("settingModel").value,
    vocab_level: $("settingLevel").value,
    focus_mode: $("settingFocus").value,
    target_items: Number($("settingTargetItems").value),
    tts_voice: $("settingVoice").value,
    spoiler_shield_default: $("settingSpoilerDefault").checked,
  };
  const newKey = $("settingApiKey").value.trim();
  if (newKey) payload.api_key = newKey;

  try {
    await api("/api/settings", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    toast("设置已保存！", "success");
    await loadSettingsView();
    await refreshStats();
  } catch (err) {
    toast(err.message, "error");
  }
}

async function handleTestKey() {
  const btn = $("btnTestKey");
  btn.disabled = true;
  btn.textContent = "测试中...";
  try {
    const res = await api("/api/settings/test-key", {
      method: "POST",
      body: JSON.stringify({
        provider: $("settingProvider").value,
        api_key: $("settingApiKey").value.trim(),
        api_base_url: $("settingBaseUrl").value.trim(),
        model: $("settingModel").value,
      }),
    });
    toast(`✅ 连接成功！响应：${res.reply}`, "success");
  } catch (err) {
    toast(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.textContent = "测试连接";
  }
}

// ---------- Boot ----------
function bindGlobalEvents() {
  applyTheme(getCurrentTheme(), true);
  document.querySelectorAll("[data-set-theme]").forEach((btn) => {
    btn.addEventListener("click", () => applyTheme(btn.dataset.setTheme));
  });
  $("btnMobileThemeCycle")?.addEventListener("click", () => {
    const order = ["light", "cream", "dark"];
    const next = order[(order.indexOf(getCurrentTheme()) + 1) % order.length];
    applyTheme(next);
  });

  document.querySelectorAll(".nav-item, .mnav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  $("brandHome")?.addEventListener("click", () => {
    state.episodeMode = "library";
    switchView("episodes");
  });
  $("btnEmptyNew")?.addEventListener("click", () => switchView("generate"));
  $("libraryFilterBar")?.querySelectorAll("[data-lib-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.libraryFilter = btn.dataset.libFilter;
      renderEpisodeList();
    });
  });

  $("btnOpenGenerate")?.addEventListener("click", () => switchView("generate"));
  $("btnMobileNewEp")?.addEventListener("click", () => switchView("generate"));
  $("btnQuickNew")?.addEventListener("click", () => switchView("generate"));
  $("apiStatusCard")?.addEventListener("click", () => switchView("settings"));
  $("btnJumpSettingsFromGen")?.addEventListener("click", () => switchView("settings"));
  $("btnOpenPlacementFromSettings")?.addEventListener("click", () => {
    state.placementStep = "intro";
    switchView("placement");
  });

  // Account & Auth modal events
  $("accountCard")?.addEventListener("click", () => openAuthModal("login"));
  $("btnMobileAccount")?.addEventListener("click", () => openAuthModal("login"));
  $("btnCloseAuthModal")?.addEventListener("click", closeAuthModal);
  $("tabAuthLogin")?.addEventListener("click", () => openAuthModal("login"));
  $("tabAuthRegister")?.addEventListener("click", () => openAuthModal("register"));
  $("btnSubmitLogin")?.addEventListener("click", handleLoginSubmit);
  $("btnSubmitRegister")?.addEventListener("click", handleRegisterSubmit);
  $("btnLogout")?.addEventListener("click", handleLogout);
  document.querySelectorAll("[data-oauth]").forEach((b) => {
    b.addEventListener("click", async () => {
      try {
        await api(`/api/auth/oauth/${b.dataset.oauth}`);
      } catch (err) {
        toast(err.message, "info");
      }
    });
  });

  $("btnApplyCloudUrl")?.addEventListener("click", () => {
    const val = ($("settingCloudUrl")?.value || "").trim().replace(/\/+$/, "");
    if (val) localStorage.setItem("bf_server_url", val);
    else localStorage.setItem("bf_server_url", "LOCAL");
    toast(val ? `已切换至云端服务器：${val}` : "已切回本地离线模式", "success");
    setTimeout(() => window.location.reload(), 500);
  });

  // PWA Service Worker & Android Install Prompt
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
  let deferredInstallPrompt = null;
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferredInstallPrompt = e;
    const btn = $("btnMobileInstall");
    if (btn) btn.style.display = "inline-flex";
  });
  $("btnMobileInstall")?.addEventListener("click", async () => {
    if (!deferredInstallPrompt) return;
    deferredInstallPrompt.prompt();
    await deferredInstallPrompt.userChoice;
    deferredInstallPrompt = null;
    $("btnMobileInstall").style.display = "none";
  });

  $("tabMediaTv")?.addEventListener("click", () => setGenerateMediaType("tv"));
  $("tabMediaMovie")?.addEventListener("click", () => setGenerateMediaType("movie"));

  document.querySelectorAll(".chip").forEach((c) => {
    c.addEventListener("click", () => {
      $("inputShowName").value = c.dataset.show;
      $("inputShowName").focus();
    });
  });

  $("inputSubFile").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    $("inputManualTranscript").value = text;
    $("subFileHint").textContent = `已加载：${file.name}（${Math.round(text.length / 1024)} KB）`;
    toast("字幕文件已载入", "success");
  });

  $("btnStartGenerate").addEventListener("click", handleGenerateEpisode);
  $("flashcardEpisodeSelect").addEventListener("change", (e) => buildFlashcardDeck(Number(e.target.value)));
  $("chkBlindMode").addEventListener("change", () => renderDeckStage("flashcardStage", state.fcDeck, "fc"));
  $("btnRefreshReview").addEventListener("click", loadReviewQueue);

  $("btnAddKnownWord").addEventListener("click", handleAddKnownWords);
  $("inputKnownWord").addEventListener("keydown", (e) => {
    if (e.key === "Enter") handleAddKnownWords();
  });

  $("settingProvider").addEventListener("change", (e) => {
    populateProviderModels(e.target.value, null);
  });
  $("settingTargetItems").addEventListener("input", (e) => {
    $("targetItemsVal").textContent = e.target.value;
  });
  $("btnToggleKeyVis").addEventListener("click", () => {
    const inp = $("settingApiKey");
    const isPwd = inp.type === "password";
    inp.type = isPwd ? "text" : "password";
    $("btnToggleKeyVis").textContent = isPwd ? "隐藏" : "显示";
  });
  $("btnTestKey").addEventListener("click", handleTestKey);
  $("btnClearPersonalKey")?.addEventListener("click", async () => {
    try {
      await api("/api/settings", {
        method: "POST",
        body: JSON.stringify({ clear_personal_key: true }),
      });
      toast("已清除个人 Key，恢复使用云端官方免费 AI！", "success");
      await loadSettingsView();
      await refreshStats();
    } catch (err) {
      toast(err.message, "error");
    }
  });
  $("btnSaveSettings").addEventListener("click", handleSaveSettings);
  $("btnPreviewVoice").addEventListener("click", (e) => {
    const voice = $("settingVoice").value;
    state.settings = { ...(state.settings || {}), tts_voice: voice };
    playAudio("Cut me some slack, we're on the same page!", false, e.currentTarget);
  });

  document.addEventListener("mousedown", (e) => {
    if (selectionFloatEl && !selectionFloatEl.contains(e.target)) {
      hideSelectionFloat();
    }
  });

  // Keyboard shortcuts for flashcards / review
  document.addEventListener("keydown", (e) => {
    if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
    if (state.currentView !== "flashcards" && state.currentView !== "review") return;

    const mode = state.currentView === "flashcards" ? "fc" : "review";
    const deck = mode === "fc" ? state.fcDeck : state.reviewDeck;
    const idx = mode === "fc" ? state.fcIndex : state.reviewIndex;
    const revealed = mode === "fc" ? state.fcRevealed : state.reviewRevealed;
    if (!deck.length || idx >= deck.length) return;

    if (e.code === "Space" && !revealed) {
      e.preventDefault();
      $(`fcReveal_${mode}`)?.click();
    } else if (e.key.toLowerCase() === "r") {
      $(`fcPlayMain_${mode}`)?.click();
    } else if (revealed && ["1", "2", "3", "4"].includes(e.key)) {
      const map = { "1": "again", "2": "hard", "3": "good", "4": "known" };
      const stageId = mode === "fc" ? "flashcardStage" : "reviewStage";
      $(stageId)?.querySelector(`[data-rate="${map[e.key]}"]`)?.click();
    }
  });
}

async function boot() {
  bindGlobalEvents();
  const ok = await checkAuthStatus();
  if (!ok) return;
  await loadSettingsView();
  await loadEpisodes();
  await refreshStats();
}

boot();
