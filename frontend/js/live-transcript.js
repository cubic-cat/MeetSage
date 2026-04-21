const MAX_PREFIX_LOOKBACK = 2;
const UNKNOWN_SPEAKER_KEY = "__unknown__";

export function getLiveTranscriptDisplayState(runtime) {
  const finalSentences = Array.isArray(runtime?.finalSentences) ? runtime.finalSentences : [];
  const sentences = finalSentences
    .map((item) => toSentenceEntry(item, false))
    .filter(Boolean);

  const partialSentence = buildPartialSentence(runtime?.partialSentence, sentences);
  if (partialSentence) {
    sentences.push(partialSentence);
  }

  return {
    sentences,
    confirmedCount: finalSentences.length,
    hasStreaming: Boolean(partialSentence),
    partialCursor: partialSentence?.sourceIndex || null,
  };
}

function toSentenceEntry(source, streaming) {
  const text = normalizeChunk(source?.text || "");
  if (!text) {
    return null;
  }

  return {
    speakerId: normalizeSpeakerId(source?.speaker_id),
    start: Number(source?.begin_time) || 0,
    end: Number(source?.time) || 0,
    sourceIndex: String(source?.index ?? ""),
    text,
    streaming,
  };
}

function buildPartialSentence(source, confirmedSentences) {
  if (!source) return null;

  const partialSentence = toSentenceEntry(source, true);
  if (!partialSentence) return null;

  const dedupedText = stripConfirmedPrefix(partialSentence.text, confirmedSentences);
  if (!dedupedText) {
    return null;
  }

  return {
    ...partialSentence,
    text: dedupedText,
  };
}

function stripConfirmedPrefix(text, confirmedSentences) {
  let normalized = normalizeChunk(text);
  if (!normalized) {
    return "";
  }

  const candidates = confirmedSentences
    .slice(-MAX_PREFIX_LOOKBACK)
    .map((item) => normalizeChunk(item.text))
    .filter(Boolean);

  for (let start = 0; start < candidates.length; start += 1) {
    const suffix = candidates.slice(start).join("");
    if (suffix && normalized.startsWith(suffix)) {
      normalized = normalizeChunk(normalized.slice(suffix.length));
      break;
    }
  }

  return normalized;
}

function normalizeSpeakerId(value) {
  const raw = String(value ?? "").trim();
  if (!raw) {
    return UNKNOWN_SPEAKER_KEY;
  }

  const normalized = raw.toLowerCase();
  if (
    normalized === "unknown" ||
    normalized === "unknown speaker" ||
    normalized === "speaker_unknown" ||
    normalized === "未知发言人"
  ) {
    return UNKNOWN_SPEAKER_KEY;
  }

  return raw;
}

function normalizeChunk(value) {
  return String(value || "").trim();
}
