import {
  buildSpeakerAliasMap,
  escapeHtml,
  formatDate,
  formatDuration,
  formatElapsed,
  shortSpeakerAlias,
  speakerAliasLabel,
} from "./formatters.js";
import { getLiveTranscriptDisplayState } from "./live-transcript.js";
import { renderLiveWorkspaceBody } from "./live-view.js?v=20260421-5";
import {
  canStopRuntime,
  isTaskActive,
  liveSubtitle,
  runtimeStatusLabel,
  taskStatusClass,
  taskStatusLabel,
} from "./status.js";

export function renderAll(context) {
  renderHistoryList(context);
  renderWorkspace(context);
}

export function renderHistoryList(context) {
  const { state, el, actions } = context;
  const meetings = visibleMeetings(state);
  el.historyList.innerHTML = "";

  if (!meetings.length) {
    el.historyList.innerHTML = '<div class="empty-box">当前没有符合条件的会议记录。</div>';
    return;
  }

  const fragment = document.createDocumentFragment();
  for (const item of meetings) {
    const archived = Boolean(state.historyMeta[item.taskId]?.archived);
    const menuOpen = state.openHistoryMenuId === item.taskId;

    const node = el.historyItemTemplate.content.cloneNode(true);
    const card = node.querySelector(".history-item");
    const selectButton = node.querySelector(".history-item-select");
    const title = node.querySelector(".history-item-title");
    const time = node.querySelector(".history-item-time");
    const taskId = node.querySelector(".history-item-id");
    const status = node.querySelector(".history-inline-status");
    const menuTrigger = node.querySelector(".history-item-menu-trigger");
    const menu = node.querySelector(".history-item-menu");
    const archiveButton = node.querySelector("[data-history-action='archive']");

    title.textContent = item.title || `会议 ${String(item.taskId || "").slice(0, 6)}`;
    time.textContent = formatDate(item.modifiedAt);
    taskId.textContent = String(item.taskId || "").slice(0, 8);
    status.textContent = archived ? "已归档" : taskStatusLabel(item.taskStatus);
    status.className = `history-inline-status ${archived ? "status-archived" : taskStatusClass(item.taskStatus)}`;
    archiveButton.textContent = archived ? "取消归档" : "归档";

    if (state.view === "detail" && state.selectedId === item.taskId) {
      card.classList.add("active");
    }
    if (menuOpen) {
      menu.hidden = false;
      menuTrigger.classList.add("active");
    }

    selectButton.addEventListener("click", () => {
      actions.selectMeeting(item.taskId);
    });

    menuTrigger.addEventListener("click", (event) => {
      event.stopPropagation();
      actions.toggleHistoryMenu(item.taskId);
    });

    archiveButton.addEventListener("click", (event) => {
      event.stopPropagation();
      actions.archiveMeeting(item.taskId, !archived);
    });

    fragment.appendChild(node);
  }

  el.historyList.appendChild(fragment);
}

export function renderWorkspace(context) {
  const { state, el } = context;
  setWorkspaceBodyLiveMode(el, state.view === "live");

  if (state.view === "create") {
    renderCreateState(context);
    return;
  }

  if (state.view === "live") {
    renderLiveState(context);
    return;
  }

  if (!state.selectedId) {
    renderWelcomeState(context);
    return;
  }

  if (state.loadingId === state.selectedId) {
    renderWorkspaceLoading(context);
    return;
  }

  const meeting = state.meetingCache.get(state.selectedId);
  if (!meeting) {
    renderWorkspaceLoading(context);
    return;
  }

  renderDetailState(context, meeting);
}

export function renderWorkspaceError(context, message) {
  const { el } = context;
  setWorkspaceBodyLiveMode(el, false);
  setWorkspaceHeader(el, "工作台异常", "无法正常加载内容");
  el.workspaceBody.innerHTML = `<div class="empty-box">${escapeHtml(message)}</div>`;
}

function visibleMeetings(state) {
  return state.manifest
    .filter((item) => {
      const archived = Boolean(state.historyMeta[item.taskId]?.archived);
      if (state.filter === "archived") return archived;
      if (archived) return false;
      if (state.filter === "active" && !isTaskActive(item.taskStatus)) return false;
      if (state.filter === "completed" && item.taskStatus !== "COMPLETED") return false;
      return matchesMeetingSearch(item, state.search);
    })
    .sort((left, right) => new Date(right.modifiedAt) - new Date(left.modifiedAt));
}

function matchesMeetingSearch(item, search) {
  if (!search) return true;

  const normalizedSearch = search.trim().toLowerCase();
  if (!normalizedSearch) return true;

  const taskId = String(item.taskId || "").toLowerCase();
  const shortTaskId = taskId.slice(0, 8);
  if (normalizedSearch === taskId || normalizedSearch === shortTaskId) {
    return true;
  }

  const title = String(item.title || "").toLowerCase();
  return title.includes(normalizedSearch);
}

function renderWelcomeState(context) {
  const { el, actions } = context;
  configureHeaderButton(el);
  setWorkspaceHeader(el, "MeetSage 工作台", "左侧管理会议历史，右侧查看详情与总结");
  el.workspaceBody.innerHTML = `
    <section class="welcome-shell">
      <div class="welcome-panel">
        <p class="welcome-kicker">Meeting Copilot Workspace</p>
        <h2 class="welcome-title">欢迎使用会议助手</h2>
        <p class="welcome-subcopy">点击“新建会议”即可从浏览器界面直接开始会议记录。</p>
        <div class="welcome-chips">
          <span class="workspace-chip">实时转录与区分发言人</span>
          <span class="workspace-chip">自动跟随最新聊天内容</span>
          <span class="workspace-chip">自动生成摘要、章节与总结</span>
        </div>
        <button class="welcome-cta" id="welcomeCreateButton" type="button">新建会议</button>
      </div>
    </section>
  `;

  document.querySelector("#welcomeCreateButton")?.addEventListener("click", () => {
    actions.showNewMeeting();
  });
}

function renderCreateState(context) {
  const { state, el, actions } = context;
  configureHeaderButton(el, {
    label: "←",
    title: "返回首页",
    onClick: actions.showWelcome,
  });
  setWorkspaceHeader(el, "新建会议", "从页面直接开始麦克风实时录制");
  el.workspaceBody.innerHTML = `
    <section class="detail-shell create-shell">
      <div class="detail-header">
        <div>
          <h2>开始一场新的会议</h2>
          <p class="detail-meta">点击开始后，将调用本地控制服务接入麦克风，并在右侧工作区实时展示转录结果。</p>
        </div>
      </div>
      <div class="detail-stats">
        ${statCard("输入模式", "设备麦克风")}
        ${statCard("实时显示", "聊天流")}
        ${statCard("发言人数", "自动区分")}
        ${statCard("结束方式", "手动结束")}
      </div>
      <div class="detail-main create-main">
        <section class="panel">
          <h3>使用说明</h3>
          <div class="summary-block">
            <div class="summary-section"><h4>1. 启动方式</h4><p>请先运行 <code>python -m meetsage serve-web</code>。</p></div>
            <div class="summary-section"><h4>2. 实时展示</h4><p>已确认句子和当前流式句子都会直接显示在同一个聊天记录里。</p></div>
            <div class="summary-section"><h4>3. 结束后处理</h4><p>点击“结束会议”后会立即停止收音，并跳转到详情加载界面。</p></div>
          </div>
        </section>
      </div>
      <div class="create-footer-actions">
        <button class="detail-action primary" id="startMeetingButton" type="button" ${state.runtimeReachable ? "" : "disabled"}>开始会议</button>
      </div>
    </section>
  `;

  document.querySelector("#startMeetingButton")?.addEventListener("click", actions.startMeeting);
}

function renderWorkspaceLoading(context) {
  const { state, el, actions } = context;
  configureHeaderButton(el, {
    label: "←",
    title: "返回首页",
    onClick: actions.showWelcome,
  });
  setWorkspaceHeader(el, "正在整理会议结果", "已停止收音，正在生成会议详情");
  el.workspaceBody.innerHTML = `
    <div class="empty-box">
      录音已经停止，正在提取转录、摘要和章节结果，请稍候...
    </div>
  `;

  if (state.loadingId && !state.selectedId) {
    state.selectedId = state.loadingId;
  }
}

function renderDetailState(context, meeting) {
  const { state, el, actions } = context;
  configureHeaderButton(el, {
    label: "←",
    title: "返回首页",
    onClick: actions.showWelcome,
  });
  setWorkspaceHeader(el, meeting.title, "已保存的会议结果与智能总结");

  const keywords = Array.isArray(meeting.assistance?.Keywords) ? meeting.assistance.Keywords : [];
  const summary = meeting.summarization?.ParagraphSummary || "暂无摘要内容。";
  const conversational = Array.isArray(meeting.summarization?.ConversationalSummary)
    ? meeting.summarization.ConversationalSummary
    : [];

  let tabContent = "";
  if (state.detailTab === "chapters") tabContent = renderChapters(meeting);
  else if (state.detailTab === "speakers") tabContent = renderSpeakerSummary(meeting, conversational);
  else tabContent = renderSentenceChatList(meeting.sentences);

  el.workspaceBody.innerHTML = `
    <section class="detail-shell detail-story-shell">
      <div class="detail-header detail-story-header">
        <div class="detail-header-main">
          <h2>${escapeHtml(meeting.title)}</h2>
          <p class="detail-meta">${escapeHtml(formatDate(meeting.modifiedAt))} · ${escapeHtml(taskStatusLabel(meeting.taskStatus))} · ${meeting.speakers.length} 位发言人 · 时长 ${escapeHtml(formatDuration(meeting.durationMs))}</p>
        </div>
      </div>
      <section class="insight-board">
        <div class="insight-title-row">
          <div class="insight-badge">AI</div>
          <div>
            <h3 class="insight-title">智能速览</h3>
            <p class="insight-subtitle">基于通义听悟结果生成完整会议、章节速览和发言总结</p>
          </div>
        </div>
        <div class="insight-block">
          <h4 class="insight-label">关键词</h4>
          ${keywords.length ? `<div class="keyword-row insight-keywords">${keywords.map((item) => `<span class="keyword-pill">${escapeHtml(String(item))}</span>`).join("")}</div>` : '<div class="insight-empty">暂无关键词。</div>'}
        </div>
        <div class="insight-block">
          <h4 class="insight-label">全文概要</h4>
          <p class="insight-summary">${escapeHtml(summary)}</p>
        </div>
        <div class="insight-tabs">
          <button class="insight-tab ${state.detailTab === "full" ? "active" : ""}" data-detail-tab="full" type="button">完整会议</button>
          <button class="insight-tab ${state.detailTab === "chapters" ? "active" : ""}" data-detail-tab="chapters" type="button">章节速览</button>
          <button class="insight-tab ${state.detailTab === "speakers" ? "active" : ""}" data-detail-tab="speakers" type="button">发言总结</button>
        </div>
        <div class="insight-tab-panel">${tabContent}</div>
      </section>
      ${meeting.outputMp3Path ? `<div class="detail-player-dock"><div class="detail-player-meta"><strong>${escapeHtml(meeting.title)}</strong><span>${escapeHtml(formatDuration(meeting.durationMs))}</span></div><audio class="audio-player" controls src="${escapeHtml(meeting.outputMp3Path)}"></audio></div>` : ""}
    </section>
  `;

  document.querySelectorAll("[data-detail-tab]").forEach((button) => {
    button.addEventListener("click", () => {
      actions.changeDetailTab(button.dataset.detailTab);
    });
  });
}

function renderChapters(meeting) {
  const speakerAliasMap = buildSpeakerAliasMap(meeting.sentences.map((sentence) => sentence.speakerId));
  const items = meeting.chapters.length
    ? meeting.chapters.map((chapter) => ({
        time: formatDuration(chapter.Start || 0),
        title: chapter.Headline || "章节",
        summary: chapter.Summary || "暂无章节摘要。",
      }))
    : meeting.sentences.slice(0, 6).map((sentence, index) => ({
        time: formatDuration(sentence.start || 0),
        title: `${speakerAliasLabel(speakerAliasMap, sentence.speakerId)} · 片段 ${index + 1}`,
        summary: sentence.text || "暂无内容。",
      }));

  if (!items.length) {
    return '<div class="insight-empty large">暂无可展示的章节内容。</div>';
  }

  return `
    <div class="timeline-list">
      ${items
        .map(
          (item) => `
            <article class="timeline-item">
              <div class="timeline-time">${escapeHtml(item.time)}</div>
              <div class="timeline-dot"></div>
              <div class="timeline-card">
                <h4>${escapeHtml(item.title)}</h4>
                <p>${escapeHtml(item.summary)}</p>
              </div>
            </article>
          `
        )
        .join("")}
    </div>
  `;
}

function renderSpeakerSummary(meeting, conversational) {
  const speakerAliasMap = buildSpeakerAliasMap(meeting.sentences.map((sentence) => sentence.speakerId));
  const grouped = [];
  const groups = new Map();

  for (const sentence of meeting.sentences) {
    if (!groups.has(sentence.speakerId)) {
      const group = {
        speakerId: sentence.speakerId,
        label: speakerAliasLabel(speakerAliasMap, sentence.speakerId),
        sentences: [],
      };
      groups.set(sentence.speakerId, group);
      grouped.push(group);
    }
    groups.get(sentence.speakerId).sentences.push(sentence);
  }

  if (!grouped.length) {
    return '<div class="insight-empty large">暂无发言总结内容。</div>';
  }

  return `
    <div class="speaker-summary-list">
      ${grouped
        .map(
          (group) => `
            <article class="speaker-summary-card">
              <div class="speaker-summary-head">
                <strong>${escapeHtml(group.label)}</strong>
                <span>${group.sentences.length} 句</span>
              </div>
              <div class="speaker-summary-lines">
                ${group.sentences
                  .map((sentence) => `<p>${escapeHtml(sentence.text || "暂无内容。")}</p>`)
                  .join("")}
              </div>
            </article>
          `
        )
        .join("")}
    </div>
  `;
}

function renderSentenceChatList(sentences, options = {}) {
  if (!sentences.length) {
    return '<div class="insight-empty large">暂无可展示的句子内容。</div>';
  }

  const live = Boolean(options.live);
  const speakerAliasMap = buildSpeakerAliasMap(sentences.map((sentence) => sentence.speakerId));
  return `
    <div class="chat-transcript-list" ${live ? 'data-live-transcript="true"' : ""}>
      ${sentences
        .map(
          (sentence) => `
            <article class="chat-message left ${sentence.streaming ? "is-streaming" : ""}">
              <div class="chat-avatar">${escapeHtml(shortSpeakerAlias(speakerAliasMap, sentence.speakerId))}</div>
              <div class="chat-bubble-wrap">
                <div class="chat-meta">
                  <strong>${escapeHtml(speakerAliasLabel(speakerAliasMap, sentence.speakerId))}</strong>
                  <span>${renderTranscriptTimeLabel(sentence)}</span>
                </div>
                <div class="chat-bubble">
                  ${renderChatBubbleParts(sentence)}
                </div>
                ${sentence.streaming ? '<div class="chat-streaming-indicator"></div>' : ""}
              </div>
            </article>
          `
        )
        .join("")}
    </div>
  `;
}

function renderChatBubbleParts(sentence) {
  const parts = Array.isArray(sentence.parts) && sentence.parts.length
    ? sentence.parts
    : [{ text: sentence.text || "暂无内容。" }];

  return parts
    .map((item) => `<p>${escapeHtml(item.text || "暂无内容。")}</p>`)
    .join("");
}

// 核心实时会议渲染函数
function renderLiveState(context) {
  const { state, el, actions } = context;
  const transcriptState = getLiveTranscriptDisplayState(state.runtime);

  configureHeaderButton(el, {
    label: "<-",
    title: "返回首页",
    onClick: actions.showWelcome,
  });

  setWorkspaceHeader(el, state.runtime.title || "实时会议", liveSubtitle(state.runtime));
  
  // 优先使用优化后的实时渲染
  try {
    renderLiveWorkspaceBody(el.workspaceBody, state.runtime, actions.stopMeeting);
  } catch (e) {
    // 降级使用完整渲染
    el.workspaceBody.innerHTML = renderLiveShellMarkup(state.runtime, transcriptState);
    document.querySelector("#stopMeetingButton")?.addEventListener("click", actions.stopMeeting);
  }
}

function renderLiveShellMarkup(runtime, transcriptState) {
  return `
    <section class="detail-shell live-shell" data-live-shell="true">
      <div class="live-hero">
        <div class="detail-header-main">
          <h2 data-live-title>${escapeHtml(runtime.title || "实时会议")}</h2>
          <p class="detail-meta" data-live-meta>${escapeHtml(renderLiveMeta(runtime, transcriptState))}</p>
        </div>
        <div class="detail-actions">
          <span class="live-status-pill ${runtime.status}" data-live-status-pill>${escapeHtml(runtimeStatusLabel(runtime.status))}</span>
          <button class="detail-action danger" id="stopMeetingButton" type="button" ${canStopRuntime(runtime.status) ? "" : "disabled"}>结束会议</button>
        </div>
      </div>
      <div data-live-error-host>${renderLiveErrorMarkup(runtime.error)}</div>
      <section class="panel">
        <div class="live-section-head">
          <h3>实时聊天记录</h3>
          <span data-live-history-label>${escapeHtml(renderLiveHistoryLabel(runtime))}</span>
        </div>
        <div data-live-history-host>
          ${renderLiveTranscriptMarkup(transcriptState)}
        </div>
      </section>
    </section>
  `;
}

function renderLiveTranscriptMarkup(transcriptState) {
  if (!transcriptState.sentences.length) {
    return '<div class="empty-box live-empty" data-live-empty="true">会议开始后，聊天记录会在这里自动追加。</div>';
  }

  const speakerAliasMap = buildSpeakerAliasMap(transcriptState.sentences.map((sentence) => sentence.speakerId));
  return `
    <div class="chat-transcript-list" data-live-transcript="true">
      ${transcriptState.sentences
        .map((sentence, index) => renderTranscriptArticleMarkup(sentence, speakerAliasMap, buildTranscriptSentenceKey(sentence, index)))
        .join("")}
    </div>
  `;
}

function renderLiveHistoryLabel(runtime) {
  const transcriptState = getLiveTranscriptDisplayState(runtime);
  if (transcriptState.hasStreaming) {
    return `${transcriptState.confirmedCount} 句已确认 / 1 句流式中`;
  }
  return `${transcriptState.confirmedCount} 句已确认`;
}

function hasLiveShellStructure(liveShell) {
  return Boolean(
    liveShell.querySelector("[data-live-title]") &&
      liveShell.querySelector("[data-live-meta]") &&
      liveShell.querySelector("[data-live-status-pill]") &&
      liveShell.querySelector("[data-live-error-host]") &&
      liveShell.querySelector("[data-live-history-label]") &&
      liveShell.querySelector("[data-live-history-host]")
  );
}

export function patchLiveState(context) {
  const { state, el } = context;
  const liveShell = el.workspaceBody.querySelector('[data-live-shell="true"]');
  if (!liveShell || !hasLiveShellStructure(liveShell)) {
    renderLiveState(context);
    return;
  }

  const transcriptState = getLiveTranscriptDisplayState(state.runtime);
  const title = liveShell.querySelector("[data-live-title]");
  const meta = liveShell.querySelector("[data-live-meta]");
  const statusPill = liveShell.querySelector("[data-live-status-pill]");
  const stopButton = liveShell.querySelector("#stopMeetingButton");
  const errorHost = liveShell.querySelector("[data-live-error-host]");
  const historyLabel = liveShell.querySelector("[data-live-history-label]");
  const historyHost = liveShell.querySelector("[data-live-history-host]");

  title.textContent = state.runtime.title || "实时会议";
  meta.textContent = renderLiveMeta(state.runtime, transcriptState);
  historyLabel.textContent = renderLiveHistoryLabel(state.runtime);
  statusPill.textContent = runtimeStatusLabel(state.runtime.status);
  statusPill.className = `live-status-pill ${state.runtime.status}`;
  stopButton.disabled = !canStopRuntime(state.runtime.status);

  const nextErrorMarkup = renderLiveErrorMarkup(state.runtime.error);
  if (errorHost.innerHTML !== nextErrorMarkup) {
    errorHost.innerHTML = nextErrorMarkup;
  }

  syncLiveTranscript(historyHost, transcriptState);
}

function syncLiveTranscript(host, transcriptState) {
  const { sentences } = transcriptState;
  if (!sentences.length) {
    if (!host.querySelector("[data-live-empty='true']")) {
      host.innerHTML = '<div class="empty-box live-empty" data-live-empty="true">会议开始后，聊天记录会在这里自动追加。</div>';
    }
    return;
  }

  let list = host.querySelector('[data-live-transcript="true"]');
  if (!list) {
    host.innerHTML = '<div class="chat-transcript-list" data-live-transcript="true"></div>';
    list = host.querySelector('[data-live-transcript="true"]');
  }

  const speakerAliasMap = buildSpeakerAliasMap(sentences.map((sentence) => sentence.speakerId));
  const existingByKey = new Map(
    Array.from(list.children)
      .filter((node) => node instanceof HTMLElement)
      .map((node) => [node.dataset.transcriptKey || "", node])
  );

  const activeKeys = new Set();
  sentences.forEach((sentence, index) => {
    const key = buildTranscriptSentenceKey(sentence, index);
    activeKeys.add(key);
    let article = existingByKey.get(key);

    if (!article) {
      article = createTranscriptArticleElement();
      list.appendChild(article);
    }

    updateTranscriptArticle(article, sentence, speakerAliasMap, key);
  });

  existingByKey.forEach((node, key) => {
    if (!activeKeys.has(key)) {
      node.remove();
    }
  });

  list.scrollTop = list.scrollHeight;
}
function updateTranscriptArticle(article, sentence, speakerAliasMap, key) {
  const refs = ensureTranscriptArticleStructure(article);
  const nextSignature = [
    sentence.speakerId,
    sentence.start,
    sentence.end,
    sentence.streaming ? "stream" : "final",
    sentence.text,
    shortSpeakerAlias(speakerAliasMap, sentence.speakerId),
    speakerAliasLabel(speakerAliasMap, sentence.speakerId),
  ].join("|");

  article.dataset.transcriptKey = key;
  article.className = `chat-message left ${sentence.streaming ? "is-streaming" : ""}`.trim();

  if (article.dataset.transcriptSignature === nextSignature) {
    return;
  }

  refs.avatar.textContent = shortSpeakerAlias(speakerAliasMap, sentence.speakerId);
  refs.speaker.textContent = speakerAliasLabel(speakerAliasMap, sentence.speakerId);
  refs.time.textContent = renderTranscriptTimeLabel(sentence);
  syncTranscriptBubbleParts(refs.bubble, sentence);
  refs.indicator.hidden = !sentence.streaming;
  article.dataset.transcriptSignature = nextSignature;
}

function createTranscriptArticleElement() {
  const article = document.createElement("article");
  article.innerHTML = renderTranscriptArticleInnerMarkup();
  return article;
}

function ensureTranscriptArticleStructure(article) {
  let avatar = article.querySelector("[data-transcript-avatar]");
  let speaker = article.querySelector("[data-transcript-speaker]");
  let time = article.querySelector("[data-transcript-time]");
  let bubble = article.querySelector("[data-transcript-bubble]");
  let indicator = article.querySelector("[data-transcript-indicator]");

  if (!avatar || !speaker || !time || !bubble || !indicator) {
    article.innerHTML = renderTranscriptArticleInnerMarkup();
    avatar = article.querySelector("[data-transcript-avatar]");
    speaker = article.querySelector("[data-transcript-speaker]");
    time = article.querySelector("[data-transcript-time]");
    bubble = article.querySelector("[data-transcript-bubble]");
    indicator = article.querySelector("[data-transcript-indicator]");
  }

  return { avatar, speaker, time, bubble, indicator };
}

function syncTranscriptBubbleParts(bubble, sentence) {
  const parts = getTranscriptBubbleParts(sentence);
  const paragraphs = Array.from(bubble.children).filter((node) => node.tagName === "P");

  parts.forEach((part, index) => {
    let paragraph = paragraphs[index];
    if (!paragraph) {
      paragraph = document.createElement("p");
      bubble.appendChild(paragraph);
    }
    paragraph.textContent = part.text;
  });

  for (let index = bubble.children.length - 1; index >= parts.length; index -= 1) {
    bubble.children[index]?.remove();
  }
}

function getTranscriptBubbleParts(sentence) {
  const parts = Array.isArray(sentence.parts) && sentence.parts.length
    ? sentence.parts
    : [{ text: sentence.text || "" }];

  return parts.map((item) => ({
    text: String(item?.text || ""),
  }));
}

function renderTranscriptArticleMarkup(sentence, speakerAliasMap, key) {
  return `
    <article class="chat-message left ${sentence.streaming ? "is-streaming" : ""}" data-transcript-key="${escapeHtml(key)}">
      ${renderTranscriptArticleInnerMarkup(sentence, speakerAliasMap)}
    </article>
  `;
}

function renderTranscriptArticleInnerMarkup(sentence = null, speakerAliasMap = null) {
  const avatar = sentence && speakerAliasMap ? escapeHtml(shortSpeakerAlias(speakerAliasMap, sentence.speakerId)) : "";
  const speaker = sentence && speakerAliasMap ? escapeHtml(speakerAliasLabel(speakerAliasMap, sentence.speakerId)) : "";
  const time = sentence ? escapeHtml(renderTranscriptTimeLabel(sentence)) : "";
  const parts = sentence ? getTranscriptBubbleParts(sentence) : [];

  return `
    <div class="chat-avatar" data-transcript-avatar>${avatar}</div>
    <div class="chat-bubble-wrap">
      <div class="chat-meta">
        <strong data-transcript-speaker>${speaker}</strong>
        <span data-transcript-time>${time}</span>
      </div>
      <div class="chat-bubble" data-transcript-bubble>
        ${parts.map((item) => `<p>${escapeHtml(item.text)}</p>`).join("")}
      </div>
      <div class="chat-streaming-indicator" data-transcript-indicator ${sentence?.streaming ? "" : "hidden"}></div>
    </div>
  `;
}

function buildTranscriptSentenceKey(sentence, index) {
  if (sentence.sourceIndex) {
    return `source:${sentence.sourceIndex}`;
  }
  return `fallback:${sentence.speakerId || "unknown"}:${sentence.start}:${index}`;
}

function renderTranscriptTimeLabel(sentence) {
  if (sentence.streaming) {
    return `${formatDuration(sentence.start || 0)} · 流式中`;
  }
  return `${formatDuration(sentence.start || 0)} - ${formatDuration(sentence.end || 0)}`;
}

function renderLiveMeta(runtime, transcriptState) {
  return `${runtimeStatusLabel(runtime.status)} · 已确认 ${transcriptState.confirmedCount} 句 · 已进行 ${formatElapsed(runtime.startedAt)}`;
}

function renderLiveErrorMarkup(error) {
  if (!error) {
    return "";
  }
  return `<section class="panel panel-note"><h3>运行异常</h3><p>${escapeHtml(error)}</p></section>`;
}

function statCard(label, value) {
  return `<article class="detail-stat-card"><div class="detail-sub">${escapeHtml(label)}</div><strong>${escapeHtml(String(value))}</strong></article>`;
}

function setWorkspaceHeader(el, title, subtitle) {
  el.workspaceHeading.textContent = title;
  el.workspaceSubheading.textContent = subtitle;
}

function configureHeaderButton(el, options = null) {
  if (!options) {
    el.headerIcon.textContent = "";
    el.headerIcon.title = "";
    el.headerIcon.classList.remove("is-back");
    el.headerIcon.classList.add("is-hidden");
    el.headerIcon.onclick = null;
    return;
  }

  el.headerIcon.textContent = options.label || "←";
  el.headerIcon.title = options.title || "返回";
  el.headerIcon.classList.add("is-back");
  el.headerIcon.classList.remove("is-hidden");
  el.headerIcon.onclick = options.onClick || null;
}

function setWorkspaceBodyLiveMode(el, enabled) {
  el.workspaceBody.classList.toggle("workspace-body-live", Boolean(enabled));
}