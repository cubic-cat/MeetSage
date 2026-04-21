import {
  MANIFEST_PATH,
  RUNTIME_START_API,
  RUNTIME_STATE_API,
  RUNTIME_STOP_API,
} from "./constants.js";
import { buildSpeakerAliasMap, speakerAliasLabel } from "./formatters.js";

export async function loadManifest() {
  try {
    const response = await fetch(MANIFEST_PATH, { cache: "no-store" });
    if (!response.ok) {
      return [];
    }
    const payload = await response.json();
    return Array.isArray(payload.meetings) ? payload.meetings : [];
  } catch (error) {
    console.error("loadManifest failed:", error);
    return [];
  }
}

export function reconcileMeetingCache(state, manifest) {
  const validIds = new Set(manifest.map((item) => item.taskId));
  for (const taskId of state.meetingCache.keys()) {
    if (!validIds.has(taskId)) {
      state.meetingCache.delete(taskId);
    }
  }

  for (const item of manifest) {
    const cached = state.meetingCache.get(item.taskId);
    if (cached && cached.modifiedAt !== item.modifiedAt) {
      state.meetingCache.delete(item.taskId);
    }
  }
}

export async function ensureMeetingLoaded(state, taskId) {
  if (!taskId) return null;

  const item = state.manifest.find((entry) => entry.taskId === taskId);
  if (!item) return null;

  const cached = state.meetingCache.get(taskId);
  if (cached && cached.modifiedAt === item.modifiedAt) {
    return cached;
  }

  const [taskInfo, transcription, summarization, meetingAssistance, autoChapters] = await Promise.all([
    fetchJson(item.paths?.taskInfoPath),
    fetchJson(item.paths?.transcriptionPath),
    fetchJson(item.paths?.summarizationPath),
    fetchJson(item.paths?.meetingAssistancePath),
    fetchJson(item.paths?.autoChaptersPath),
  ]);

  const transcriptionPayload = transcription?.Transcription || {};
  const summarizationPayload = summarization?.Summarization || {};
  const assistancePayload = meetingAssistance?.MeetingAssistance || {};
  const chapters = Array.isArray(autoChapters?.AutoChapters) ? autoChapters.AutoChapters : [];
  const sentences = normalizeSentences(transcriptionPayload.Paragraphs || []);

  const meeting = {
    ...item,
    title: item.title || summarizationPayload.ParagraphTitle || `会议 ${String(item.taskId || "").slice(0, 6)}`,
    taskInfo: taskInfo || {},
    outputMp3Path: taskInfo?.OutputMp3Path || "",
    summarization: summarizationPayload,
    assistance: assistancePayload,
    chapters,
    sentences,
    speakers: buildSpeakers(sentences),
    durationMs:
      transcriptionPayload.AudioInfo?.Duration ||
      Math.max(0, ...sentences.map((entry) => entry.end || 0), 0),
  };

  state.meetingCache.set(taskId, meeting);
  return meeting;
}

export function fetchRuntimeState() {
  return apiGet(RUNTIME_STATE_API);
}

export function startRuntime(payload = {}) {
  return apiPost(RUNTIME_START_API, payload);
}

export function stopRuntime() {
  return apiPost(RUNTIME_STOP_API, {});
}

async function fetchJson(path) {
  if (!path) return null;
  try {
    const response = await fetch(path, { cache: "no-store" });
    if (!response.ok) return null;
    return await response.json();
  } catch (error) {
    console.error("fetchJson failed:", path, error);
    return null;
  }
}

function normalizeSentences(paragraphs) {
  const sentences = [];
  for (const paragraph of paragraphs) {
    const speakerId = paragraph.SpeakerId ?? "";
    let current = null;
    for (const word of paragraph.Words || []) {
      const sentenceId = word.SentenceId ?? `segment-${word.Id ?? sentences.length + 1}`;
      if (!current || current.sentenceId !== sentenceId) {
        if (current) {
          current.text = current.parts.join("");
          delete current.parts;
          sentences.push(current);
        }
        current = {
          sentenceId,
          speakerId,
          start: Number(word.Start) || 0,
          end: Number(word.End) || 0,
          parts: [],
        };
      }
      current.parts.push(word.Text || "");
      current.end = Number(word.End) || current.end;
    }
    if (current) {
      current.text = current.parts.join("");
      delete current.parts;
      sentences.push(current);
    }
  }
  return sentences.sort((left, right) => left.start - right.start);
}

function buildSpeakers(sentences) {
  const aliasMap = buildSpeakerAliasMap(sentences.map((sentence) => sentence.speakerId));
  const speakers = new Map();
  for (const sentence of sentences) {
    const id = String(sentence.speakerId || "");
    const current = speakers.get(id) || {
      id,
      label: speakerAliasLabel(aliasMap, id),
      sentenceCount: 0,
      totalMs: 0,
    };
    current.sentenceCount += 1;
    current.totalMs += Math.max(0, (sentence.end || 0) - (sentence.start || 0));
    speakers.set(id, current);
  }

  return Array.from(speakers.values());
}

function apiGet(url) {
  return fetch(url, {
    cache: "no-store",
    headers: { Accept: "application/json" },
  }).then(async (response) => {
    if (!response.ok) {
      throw new Error((await safeJson(response))?.error || `请求失败: ${response.status}`);
    }
    return response.json();
  });
}

function apiPost(url, payload) {
  return fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(payload || {}),
  }).then(async (response) => {
    if (!response.ok) {
      throw new Error((await safeJson(response))?.error || `请求失败: ${response.status}`);
    }
    return response.json();
  });
}

async function safeJson(response) {
  try {
    return await response.json();
  } catch {
    return null;
  }
}
