import {
  buildSpeakerAliasMap,
  formatDuration,
  formatElapsed,
  shortSpeakerAlias,
  speakerAliasLabel,
} from "./formatters.js?v=20260421-5";
import { getLiveTranscriptDisplayState } from "./live-transcript.js?v=20260421-5";
import { canStopRuntime, runtimeStatusLabel } from "./status.js?v=20260421-5";

const liveViewRoots = new WeakMap();

export function renderLiveWorkspaceBody(workspaceBody, runtime, onStopMeeting) {
  const view = ensureLiveView(workspaceBody);
  const transcriptState = getLiveTranscriptDisplayState(runtime);

  view.title.textContent = runtime.title || "实时会议";
  view.meta.textContent = `${runtimeStatusLabel(runtime.status)} · 已确认 ${transcriptState.confirmedCount} 句 · 已进行 ${formatElapsed(runtime.startedAt)}`;
  view.statusPill.textContent = runtimeStatusLabel(runtime.status);
  view.statusPill.className = `live-status-pill ${runtime.status}`;
  view.stopButton.disabled = !canStopRuntime(runtime.status);
  view.stopButton.onclick = onStopMeeting || null;
  view.historyLabel.textContent = renderLiveHistoryLabel(transcriptState);
  syncErrorState(view.errorHost, runtime.error);

  const preservedScrollTop = view.historyHost.scrollTop;
  const preservedScrollLeft = view.historyHost.scrollLeft;
  syncTranscriptList(view, transcriptState.sentences);
  view.historyHost.scrollTop = preservedScrollTop;
  view.historyHost.scrollLeft = preservedScrollLeft;
}

function ensureLiveView(workspaceBody) {
  const cached = liveViewRoots.get(workspaceBody);
  if (cached?.root?.isConnected && workspaceBody.contains(cached.root)) {
    return cached;
  }

  workspaceBody.innerHTML = "";

  const root = document.createElement("section");
  root.className = "detail-shell live-shell";
  root.dataset.liveShell = "true";

  const hero = document.createElement("div");
  hero.className = "live-hero";

  const headerMain = document.createElement("div");
  headerMain.className = "detail-header-main";

  const title = document.createElement("h2");
  title.dataset.liveTitle = "true";

  const meta = document.createElement("p");
  meta.className = "detail-meta";
  meta.dataset.liveMeta = "true";

  headerMain.append(title, meta);

  const actions = document.createElement("div");
  actions.className = "detail-actions";

  const statusPill = document.createElement("span");
  statusPill.className = "live-status-pill";
  statusPill.dataset.liveStatusPill = "true";

  const stopButton = document.createElement("button");
  stopButton.className = "detail-action danger";
  stopButton.id = "stopMeetingButton";
  stopButton.type = "button";
  stopButton.textContent = "结束会议";

  actions.append(statusPill, stopButton);
  hero.append(headerMain, actions);

  const errorHost = document.createElement("div");
  errorHost.dataset.liveErrorHost = "true";

  const panel = document.createElement("section");
  panel.className = "panel";

  const panelHead = document.createElement("div");
  panelHead.className = "live-section-head";

  const panelTitle = document.createElement("h3");
  panelTitle.textContent = "实时聊天记录";

  const historyLabel = document.createElement("span");
  historyLabel.dataset.liveHistoryLabel = "true";

  panelHead.append(panelTitle, historyLabel);

  const historyHost = document.createElement("div");
  historyHost.dataset.liveHistoryHost = "true";

  const list = document.createElement("div");
  list.className = "chat-transcript-list";
  list.dataset.liveTranscript = "true";

  historyHost.appendChild(list);
  panel.append(panelHead, historyHost);
  root.append(hero, errorHost, panel);
  workspaceBody.appendChild(root);

  const view = {
    root,
    title,
    meta,
    statusPill,
    stopButton,
    errorHost,
    historyLabel,
    historyHost,
    list,
    itemsByKey: new Map(),
    emptyState: null,
  };

  liveViewRoots.set(workspaceBody, view);
  return view;
}

function renderLiveHistoryLabel(transcriptState) {
  if (transcriptState.hasStreaming) {
    return `${transcriptState.confirmedCount} 句已确认 / 1 句流式中`;
  }
  return `${transcriptState.confirmedCount} 句已确认`;
}

function syncErrorState(errorHost, error) {
  if (!error) {
    errorHost.replaceChildren();
    return;
  }

  const panel = document.createElement("section");
  panel.className = "panel panel-note";

  const title = document.createElement("h3");
  title.textContent = "运行异常";

  const message = document.createElement("p");
  message.textContent = error;

  panel.append(title, message);
  errorHost.replaceChildren(panel);
}

function syncTranscriptList(view, sentences) {
  if (!sentences.length) {
    view.itemsByKey.forEach((item) => item.article.remove());
    view.itemsByKey.clear();
    if (!view.emptyState) {
      const empty = document.createElement("div");
      empty.className = "empty-box live-empty";
      empty.dataset.liveEmpty = "true";
      empty.textContent = "会议开始后，聊天记录会在这里自动追加。";
      view.historyHost.replaceChildren(empty);
      view.emptyState = empty;
    }
    return;
  }

  if (view.emptyState) {
    view.emptyState.remove();
    view.emptyState = null;
    if (!view.list.isConnected) {
      view.historyHost.replaceChildren(view.list);
    }
  }

  const speakerAliasMap = buildSpeakerAliasMap(sentences.map((sentence) => sentence.speakerId));
  const activeKeys = new Set();

  sentences.forEach((sentence, index) => {
    const key = buildTranscriptSentenceKey(sentence, index);
    activeKeys.add(key);

    let item = view.itemsByKey.get(key);
    if (!item) {
      item = createTranscriptItem();
      view.itemsByKey.set(key, item);
      view.list.appendChild(item.article);
    }

    updateTranscriptItem(item, sentence, speakerAliasMap, key);
  });

  for (const [key, item] of view.itemsByKey) {
    if (!activeKeys.has(key)) {
      item.article.remove();
      view.itemsByKey.delete(key);
    }
  }
}

function createTranscriptItem() {
  const article = document.createElement("article");
  article.className = "chat-message left";

  const avatar = document.createElement("div");
  avatar.className = "chat-avatar";

  const bubbleWrap = document.createElement("div");
  bubbleWrap.className = "chat-bubble-wrap";

  const meta = document.createElement("div");
  meta.className = "chat-meta";

  const speaker = document.createElement("strong");
  const time = document.createElement("span");
  meta.append(speaker, time);

  const bubble = document.createElement("div");
  bubble.className = "chat-bubble";

  const indicator = document.createElement("div");
  indicator.className = "chat-streaming-indicator";
  indicator.hidden = true;

  bubbleWrap.append(meta, bubble, indicator);
  article.append(avatar, bubbleWrap);

  return {
    article,
    avatar,
    speaker,
    time,
    bubble,
    indicator,
    signature: "",
  };
}

function updateTranscriptItem(item, sentence, speakerAliasMap, key) {
  const nextSignature = [
    sentence.speakerId,
    sentence.start,
    sentence.end,
    sentence.streaming ? "stream" : "final",
    sentence.text,
    shortSpeakerAlias(speakerAliasMap, sentence.speakerId),
    speakerAliasLabel(speakerAliasMap, sentence.speakerId),
  ].join("|");

  item.article.dataset.transcriptKey = key;
  item.article.className = `chat-message left ${sentence.streaming ? "is-streaming" : ""}`.trim();

  if (item.signature === nextSignature) {
    return;
  }

  item.avatar.textContent = shortSpeakerAlias(speakerAliasMap, sentence.speakerId);
  item.speaker.textContent = speakerAliasLabel(speakerAliasMap, sentence.speakerId);
  item.time.textContent = renderTranscriptTimeLabel(sentence);
  item.indicator.hidden = !sentence.streaming;
  syncTranscriptParagraphs(item.bubble, sentence);
  item.signature = nextSignature;
}

function syncTranscriptParagraphs(bubble, sentence) {
  const parts = getTranscriptParts(sentence);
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

function getTranscriptParts(sentence) {
  const parts = Array.isArray(sentence.parts) && sentence.parts.length
    ? sentence.parts
    : [{ text: sentence.text || "" }];

  return parts.map((item) => ({
    text: String(item?.text || ""),
  }));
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
