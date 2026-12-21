import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import { createPortal } from "react-dom";
import {
  X,
  Sparkles,
  FileText,
  Upload,
  Play,
  Loader2,
  ExternalLink,
  Clock,
  RefreshCw,
  MessageSquare,
} from "lucide-react";
import { AskPodcastPanel } from "./AskPodcastPanel";
import {
  fetchEpisodeAnalysis,
  fetchEpisodeProcessingStatus,
  fetchEpisodeTranscript,
  triggerEpisodeProcessing,
  uploadEpisodeTranscript,
} from "../services/intelligenceService";
import { extractApiErrorMessage } from "../services/api";
import type {
  Episode,
  EpisodeAnalysis,
  EpisodeProcessingStatus,
  EpisodeTranscript,
} from "../types/api";

interface EpisodeIntelligenceModalProps {
  episode: Episode;
  onClose: () => void;
}

function formatSeconds(sec: number | null): string {
  if (sec === null || sec === undefined) return "Timestamp unavailable";
  const total = Math.max(0, Math.floor(sec));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  if (h > 0) {
    return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }
  return `${m}:${String(s).padStart(2, "0")}`;
}

function buildYouTubeTimestampUrl(mediaUrl: string | null, startSeconds: number | null): string | null {
  if (!mediaUrl || startSeconds === null || startSeconds === undefined) return null;
  if (!mediaUrl.includes("youtube.com") && !mediaUrl.includes("youtu.be")) return null;
  const sep = mediaUrl.includes("?") ? "&" : "?";
  return `${mediaUrl}${sep}t=${Math.floor(startSeconds)}s`;
}

function formatTranscriptSource(source: string | null | undefined): string {
  switch (source) {
    case "youtube_captions":
      return "YouTube Captions";
    case "rss_transcript":
      return "RSS Transcript";
    case "publisher_transcript":
      return "Publisher Transcript";
    case "whisper":
      return "Whisper CPU";
    case "user_upload":
      return "User Upload";
    default:
      return source || "Not available";
  }
}

export function EpisodeIntelligenceModal({ episode, onClose }: EpisodeIntelligenceModalProps) {
  const [tab, setTab] = useState<"analysis" | "transcript" | "chat">("analysis");
  const [statusData, setStatusData] = useState<EpisodeProcessingStatus | null>(null);
  const [transcript, setTranscript] = useState<EpisodeTranscript | null>(null);
  const [analysis, setAnalysis] = useState<EpisodeAnalysis | null>(null);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const st = await fetchEpisodeProcessingStatus(episode.id);
      setStatusData(st);

      if (st?.has_transcript && !st?.has_analysis) {
        setTab("transcript");
      }

      if (st?.has_transcript) {
        try {
          setTranscript(await fetchEpisodeTranscript(episode.id));
        } catch {
          setTranscript(null);
        }
      } else {
        setTranscript(null);
      }

      if (st?.has_analysis) {
        try {
          setAnalysis(await fetchEpisodeAnalysis(episode.id));
        } catch {
          setAnalysis(null);
        }
      } else {
        setAnalysis(null);
      }
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load episode intelligence."));
    } finally {
      setLoading(false);
    }
  }, [episode.id]);

  const activeStatuses = new Set([
    "queued",
    "acquiring_transcript",
    "downloading_audio",
    "transcribing",
    "analyzing",
  ]);
  const isActivelyProcessing = Boolean(statusData && activeStatuses.has(statusData.status));

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (!isActivelyProcessing) return;
    const timer = window.setInterval(() => {
      void loadAll();
    }, 4000);
    return () => window.clearInterval(timer);
  }, [isActivelyProcessing, loadAll]);

  const handleUpload = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setError(null);
    setMessage(null);
    try {
      await uploadEpisodeTranscript(episode.id, file);
      setMessage("Transcript uploaded successfully. You can now click Process Episode.");
      await loadAll();
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to upload transcript."));
    } finally {
      setUploading(false);
      event.target.value = "";
    }
  };

  const handleProcess = async () => {
    setProcessing(true);
    setError(null);
    setMessage(null);
    try {
      const st = await triggerEpisodeProcessing(episode.id);
      setStatusData(st);
      setMessage("Episode queued for sequential processing (1 episode at a time).");
      setTimeout(() => void loadAll(), 1500);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to queue episode processing."));
    } finally {
      setProcessing(false);
    }
  };

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  const modalContent = (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Episode intelligence for ${episode.title}`}
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          onClose();
        }
      }}
      className="fixed inset-0 z-[100] flex items-center justify-center bg-[#050814]/80 p-4 backdrop-blur-md"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="relative z-10 flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden pm-card shadow-2xl"
      >
        <div className="flex items-start justify-between gap-4 border-b border-slate-800 p-5">
          <div className="min-w-0">
            <span className="text-xs font-medium text-indigo-400">{episode.source_name}</span>
            <h3 className="mt-0.5 text-lg font-bold text-white">{episode.title}</h3>
            <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
              <span className="rounded-full bg-slate-800 px-2.5 py-0.5 font-medium text-slate-200">
                Status: {statusData?.status ?? episode.processing_status ?? "pending"}
              </span>
              <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-slate-300">
                Transcript:{" "}
                {statusData?.has_transcript
                  ? formatTranscriptSource(statusData.transcript_source)
                  : "Not available"}
              </span>
              {statusData?.has_transcript && statusData.coverage_percentage != null && (
                <span
                  className={`rounded-full px-2.5 py-0.5 font-medium ${
                    statusData.is_partial
                      ? "bg-amber-500/20 text-amber-300"
                      : "bg-emerald-500/20 text-emerald-300"
                  }`}
                >
                  {statusData.is_partial
                    ? `Partial (${statusData.coverage_percentage}% coverage)`
                    : `Complete (${statusData.coverage_percentage}% coverage)`}
                </span>
              )}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
            aria-label="Close modal"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-[#050814]/50 px-5 py-3">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setTab("analysis")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                tab === "analysis"
                  ? "bg-indigo-600/25 text-indigo-200"
                  : "text-slate-400 hover:bg-slate-800 hover:text-white"
              }`}
            >
              <Sparkles className="h-3.5 w-3.5" />
              Summary &amp; Highlights
            </button>
            <button
              type="button"
              onClick={() => setTab("transcript")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                tab === "transcript"
                  ? "bg-indigo-600/25 text-indigo-200"
                  : "text-slate-400 hover:bg-slate-800 hover:text-white"
              }`}
            >
              <FileText className="h-3.5 w-3.5" />
              Transcript
            </button>
            <button
              type="button"
              onClick={() => setTab("chat")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                tab === "chat"
                  ? "bg-indigo-600/25 text-indigo-200"
                  : "text-slate-400 hover:bg-slate-800 hover:text-white"
              }`}
            >
              <MessageSquare className="h-3.5 w-3.5" />
              Ask the Podcast
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800">
              {uploading ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Upload className="h-3.5 w-3.5" />
              )}
              Upload (.txt/.srt/.vtt)
              <input
                type="file"
                accept=".txt,.srt,.vtt"
                onChange={(e) => void handleUpload(e)}
                className="hidden"
                disabled={uploading}
              />
            </label>

            <button
              type="button"
              disabled={processing}
              onClick={() => void handleProcess()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-60"
            >
              {processing ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Play className="h-3.5 w-3.5" />
              )}
              Process Episode
            </button>

            <button
              type="button"
              onClick={() => void loadAll()}
              className="rounded-lg border border-slate-800 p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
              aria-label="Refresh status"
            >
              <RefreshCw className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {message && (
            <div className="rounded-lg border border-indigo-500/30 bg-indigo-950/40 p-3 text-xs text-indigo-200">
              {message}
            </div>
          )}
          {error && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-950/40 p-3 text-xs text-rose-200">
              {error}
            </div>
          )}
          {statusData?.error_message && (
            <div className="rounded-lg border border-amber-500/30 bg-amber-950/30 p-3 text-xs text-amber-200">
              {statusData.error_message}
            </div>
          )}

          {loading ? (
            <div className="flex items-center justify-center py-12 text-sm text-slate-400">
              <Loader2 className="mr-2 h-5 w-5 animate-spin text-indigo-400" />
              Loading episode intelligence...
            </div>
          ) : tab === "chat" ? (
            <AskPodcastPanel
              episode={episode}
              hasTranscript={Boolean(statusData?.has_transcript)}
              onJumpToTranscript={() => setTab("transcript")}
            />
          ) : tab === "analysis" ? (
            analysis ? (
              <div className="space-y-5">
                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Summary
                  </h4>
                  <p className="mt-1.5 text-sm leading-relaxed text-slate-200">
                    {analysis.summary}
                  </p>
                </div>

                {(analysis.main_topics ?? []).length > 0 && (
                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                      Main Topics
                    </h4>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {(analysis.main_topics ?? []).map((topic) => (
                        <span
                          key={topic}
                          className="rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 text-xs text-slate-200"
                        >
                          {topic}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {(analysis.topic_tags ?? []).length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {(analysis.topic_tags ?? []).map((tag) => (
                      <span
                        key={tag}
                        className="rounded-full border border-indigo-500/30 bg-indigo-500/10 px-2.5 py-0.5 text-xs text-indigo-200"
                      >
                        {tag}
                      </span>
                    ))}
                  </div>
                )}

                {(analysis.key_takeaways ?? []).length > 0 && (
                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                      Key Takeaways
                    </h4>
                    <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-300">
                      {(analysis.key_takeaways ?? []).map((item, idx) => (
                        <li key={idx}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Highlights ({(analysis.highlights ?? []).length})
                  </h4>
                  <div className="mt-2 space-y-3">
                    {(analysis.highlights ?? []).map((h) => {
                      const ytUrl = buildYouTubeTimestampUrl(episode.media_url, h.start_seconds);
                      return (
                        <div
                          key={h.id}
                          className="rounded-xl border border-slate-800 bg-[#060a18]/80 backdrop-blur-sm p-4"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <h5 className="text-sm font-semibold text-white">{h.title}</h5>
                            {ytUrl ? (
                              <a
                                href={ytUrl}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 rounded bg-indigo-600/20 px-2 py-0.5 text-xs font-medium text-indigo-300 hover:bg-indigo-600/30"
                              >
                                <Clock className="h-3 w-3" />
                                {formatSeconds(h.start_seconds)}
                                <ExternalLink className="h-3 w-3" />
                              </a>
                            ) : (
                              <span className="inline-flex items-center gap-1 text-xs text-slate-500">
                                <Clock className="h-3 w-3" />
                                {formatSeconds(h.start_seconds)}
                              </span>
                            )}
                          </div>
                          <p className="mt-1.5 text-xs text-slate-300">{h.explanation}</p>
                          <p className="mt-2 text-xs text-indigo-300">
                            <strong>Takeaway:</strong> {h.key_takeaway}
                          </p>
                          <p className="mt-1.5 border-l-2 border-slate-700 pl-2.5 text-[11px] italic text-slate-400">
                            &ldquo;{h.supporting_text}&rdquo;
                          </p>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            ) : isActivelyProcessing ? (
              <div className="rounded-xl border border-indigo-500/30 bg-indigo-950/20 p-8 text-center">
                <Loader2 className="mx-auto h-7 w-7 animate-spin text-indigo-400" />
                <p className="mt-3 text-sm font-medium text-white">
                  Processing episode ({statusData?.status})...
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  PodMind AI processes one episode at a time. This view refreshes automatically.
                </p>
              </div>
            ) : statusData?.status === "analysis_unavailable" ||
              statusData?.status === "failed" ||
              statusData?.status === "transcript_unavailable" ? (
              <div className="rounded-xl border border-amber-500/30 bg-amber-950/20 p-8 text-center">
                <Sparkles className="mx-auto h-7 w-7 text-amber-400" />
                <p className="mt-2 text-sm font-medium text-amber-200">
                  Analysis status: {statusData.status}
                </p>
                <p className="mt-1 text-xs text-slate-300">
                  {statusData.error_message ||
                    "AI analysis could not be completed for this episode."}
                </p>
                <button
                  type="button"
                  disabled={processing}
                  onClick={() => void handleProcess()}
                  className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-60"
                >
                  <Play className="h-3.5 w-3.5" />
                  Retry Processing
                </button>
              </div>
            ) : (
              <div className="rounded-xl border border-slate-800 bg-[#050814]/50 p-8 text-center">
                <Sparkles className="mx-auto h-7 w-7 text-slate-500" />
                <p className="mt-2 text-sm font-medium text-slate-200">
                  {statusData?.has_transcript
                    ? "Transcript ready — AI analysis not generated yet"
                    : "No AI analysis yet"}
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  {statusData?.has_transcript
                    ? "Click Process Episode to generate the summary, topics, takeaways, and timestamped highlights."
                    : "Click Process Episode to attempt automatic transcript acquisition, or upload a .txt, .srt, or .vtt transcript."}
                </p>
                <button
                  type="button"
                  disabled={processing}
                  onClick={() => void handleProcess()}
                  className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-60"
                >
                  <Play className="h-3.5 w-3.5" />
                  Process Episode
                </button>
              </div>
            )
          ) : transcript ? (
            <div className="space-y-2">
              {transcript.segments.map((seg) => (
                <div
                  key={seg.id}
                  className="flex gap-3 rounded-lg border border-slate-800/70 bg-[#050814]/40 p-3 text-xs"
                >
                  {seg.start_seconds !== null && (
                    <span className="shrink-0 font-mono text-indigo-400">
                      {formatSeconds(seg.start_seconds)}
                    </span>
                  )}
                  <p className="text-slate-300">{seg.text}</p>
                </div>
              ))}
            </div>
          ) : (
            <div className="rounded-xl border border-slate-800 bg-[#050814]/50 p-8 text-center">
              <FileText className="mx-auto h-7 w-7 text-slate-500" />
              <p className="mt-2 text-sm font-medium text-slate-200">Transcript not available</p>
              <p className="mt-1 text-xs text-slate-400">
                Use the Upload button above to attach a .txt, .srt, or .vtt transcript file.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );

  return createPortal(modalContent, document.body);
}
