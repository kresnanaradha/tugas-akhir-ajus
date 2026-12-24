import { useState } from "react";

import { updateTranscript } from "@/lib/api";
import { buildEditorState, joinTranscriptLines, resolveLineSpeakers } from "@/lib/transcript";

export function useTranscriptEditor(id, setMeeting) {
  const [editedLines, setEditedLines] = useState([]);
  const [speakerNames, setSpeakerNames] = useState({});
  const [lineOverrides, setLineOverrides] = useState({});
  const [savingTranscript, setSavingTranscript] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [savedNotice, setSavedNotice] = useState(false);
  const [dirty, setDirty] = useState(false);

  function load(data) {
    const editor = buildEditorState(data);
    setEditedLines(editor.lines);
    setSpeakerNames(editor.names);
    setLineOverrides(editor.overrides);
  }

  async function handleSaveTranscript() {
    setSavingTranscript(true);
    setSaveError("");
    setSavedNotice(false);
    try {
      const lineSpeakers = resolveLineSpeakers(editedLines, speakerNames, lineOverrides);
      const result = await updateTranscript(
        id,
        joinTranscriptLines(editedLines, lineSpeakers),
        lineSpeakers,
        editedLines.map((l) => l.text)
      );
      setMeeting((m) => ({
        ...m,
        fixed_transcript: result.fixed_transcript,
        segments: result.segments ?? m.segments,
        summary: result.summary ?? null,
        summary_error: result.summary_error,
      }));
      setSavedNotice(true);
      setDirty(false);
    } catch (e) {
      setSaveError(e.message || "Gagal menyimpan transkrip");
    } finally {
      setSavingTranscript(false);
    }
  }

  return {
    editedLines, setEditedLines, speakerNames, setSpeakerNames, lineOverrides, setLineOverrides,
    savingTranscript, saveError, savedNotice, dirty, setDirty, load, handleSaveTranscript,
  };
}
