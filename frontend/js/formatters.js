const UNKNOWN_SPEAKER_KEY = "__unknown__";

export function formatDate(value) {
  if (!value) return "未知时间";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString("zh-CN", {
    hour12: false,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDuration(durationMs) {
  const totalSeconds = Math.max(0, Math.round((Number(durationMs) || 0) / 1000));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  return hours > 0
    ? `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`
    : `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
}

export function formatElapsed(startedAt) {
  if (!startedAt) return "00:00";
  const timestamp = new Date(startedAt).getTime();
  if (Number.isNaN(timestamp)) return "00:00";
  return formatDuration(Date.now() - timestamp);
}

export function speakerLabel(speakerId) {
  if (speakerId === undefined || speakerId === null || speakerId === "") {
    return "未知发言人";
  }

  const rawSpeakerId = String(speakerId).trim();
  if (/^\d+$/.test(rawSpeakerId)) {
    return `发言人${Math.max(1, Number(rawSpeakerId))}`;
  }

  return `发言人${rawSpeakerId}`;
}

export function shortSpeakerLabel(speakerId) {
  if (speakerId === undefined || speakerId === null || speakerId === "") {
    return "?";
  }

  const rawSpeakerId = String(speakerId).trim();
  if (/^\d+$/.test(rawSpeakerId)) {
    return String(Math.max(1, Number(rawSpeakerId)));
  }

  return rawSpeakerId.slice(0, 2);
}

export function buildSpeakerAliasMap(speakerIds) {
  const aliasMap = new Map();
  let nextAliasNumber = 1;

  for (const speakerId of speakerIds || []) {
    const normalizedKey = normalizeSpeakerKey(String(speakerId ?? "").trim());
    if (aliasMap.has(normalizedKey)) {
      continue;
    }
    aliasMap.set(normalizedKey, nextAliasNumber);
    nextAliasNumber += 1;
  }

  return aliasMap;
}

export function speakerAliasLabel(aliasMap, speakerId) {
  const raw = String(speakerId ?? "").trim();
  if (!raw || raw === UNKNOWN_SPEAKER_KEY) {
    return "未知发言人";
  }
  return raw;
}

export function shortSpeakerAlias(aliasMap, speakerId) {
  const raw = String(speakerId ?? "").trim();
  if (!raw || raw === UNKNOWN_SPEAKER_KEY) {
    return "?";
  }
  // 取前两个字符作为头像显示
  return raw.slice(0, 2);
}

function resolveSpeakerAliasNumber(aliasMap, speakerId) {
  const key = normalizeSpeakerKey(String(speakerId ?? "").trim());
  return aliasMap.get(key) || 1;
}

function normalizeSpeakerKey(rawSpeakerId) {
  if (!rawSpeakerId) {
    return UNKNOWN_SPEAKER_KEY;
  }

  const normalized = rawSpeakerId.toLowerCase();
  if (
    normalized === "未知发言人" ||
    normalized === "unknown" ||
    normalized === "unknown speaker" ||
    normalized === "speaker_unknown"
  ) {
    return UNKNOWN_SPEAKER_KEY;
  }

  return rawSpeakerId;
}

export function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}
