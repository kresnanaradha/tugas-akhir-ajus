import { colors } from "@/constants/theme";

const SPEAKER_PALETTE = [colors.info, colors.success, colors.goldDeep, colors.danger];
export function speakerColor(speaker) {
  if (!speaker) return SPEAKER_PALETTE[0];
  let hash = 0;
  for (let i = 0; i < speaker.length; i++) hash = (hash * 31 + speaker.charCodeAt(i)) >>> 0;
  return SPEAKER_PALETTE[hash % SPEAKER_PALETTE.length];
}

const LINE_PATTERN = /^\[(.+?)\]\s?(.*)$/;
export function parseTranscriptLines(text) {
  return (text || "").split("\n").map((line) => {
    const match = LINE_PATTERN.exec(line);
    return match ? { speaker: match[1], text: match[2] } : { speaker: null, text: line };
  });
}

export function resolveLineSpeakers(lines, speakerNames, lineOverrides) {
  return lines.map((l, i) => (l.speaker ? lineOverrides[i] || speakerNames[l.speaker] || l.speaker : null));
}

export function joinTranscriptLines(lines, lineSpeakers) {
  return lines.map((l, i) => (lineSpeakers[i] ? `[${lineSpeakers[i]}] ${l.text}` : l.text)).join("\n");
}

export function buildEditorState(meeting) {
  let lines = parseTranscriptLines(meeting.transcript);
  const names = {};
  const overrides = {};
  const segs = meeting.segments;
  if (segs && segs.length === lines.length) {
    const counts = {};
    lines.forEach((l, i) => {
      if (!l.speaker) return;
      const n = segs[i].speaker || l.speaker;
      counts[l.speaker] = counts[l.speaker] || {};
      counts[l.speaker][n] = (counts[l.speaker][n] || 0) + 1;
    });
    for (const raw of Object.keys(counts)) {
      const [best] = Object.entries(counts[raw]).sort((a, b) => b[1] - a[1])[0];
      if (best !== raw) names[raw] = best;
    }
    lines.forEach((l, i) => {
      if (!l.speaker) return;
      const n = segs[i].speaker || l.speaker;
      if (n !== (names[l.speaker] || l.speaker)) overrides[i] = n;
    });
    lines = lines.map((l, i) => ({ ...l, text: segs[i].text ?? l.text }));
  }
  return { lines, names, overrides };
}

export function meetingStats(meeting) {
  const text = meeting.fixed_transcript || meeting.transcript || "";
  const items = meeting.summary?.action_items || [];
  const speakers = new Set((meeting.segments || []).map((seg) => seg.speaker).filter(Boolean));
  return {
    words: text.trim() ? text.trim().split(/\s+/).length : 0,
    speakerCount: speakers.size || new Set(text.match(/^\[(.+?)\]/gm) || []).size,
    actionTotal: items.length,
    actionDone: items.filter((i) => i.done).length,
    decisions: meeting.summary?.key_decisions?.length || 0,
  };
}

export function formatBytes(bytes) {
  if (bytes == null) return null;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatElapsed(seconds) {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}
