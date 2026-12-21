import { useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import {
  ArrowLeft,
  Clock,
  ExternalLink,
  Headphones,
  Play,
  RotateCcw,
  AlertCircle,
} from "lucide-react";
import { DashboardLayout } from "../layouts/DashboardLayout";
import { LoadingState } from "../components/LoadingState";
import { ErrorState } from "../components/ErrorState";
import { fetchEpisodeById } from "../services/discoveryService";
import { recordClipWatchProgress } from "../services/recommendationService";
import { extractApiErrorMessage } from "../services/api";
import type { Episode } from "../types/api";

function formatTimestamp(sec: number): string {
  const total = Math.max(0, Math.floor(sec));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return h > 0
    ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
    : `${m}:${String(s).padStart(2, "0")}`;
}

function isValidHttpUrl(url: string | null | undefined): boolean {
  if (!url) return false;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

function extractYouTubeVideoId(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    const host = parsed.hostname.toLowerCase();
    if (host.includes("youtu.be")) {
      const id = parsed.pathname.replace(/^\//, "").split("/")[0];
      return id || null;
    }
    if (host.includes("youtube.com")) {
      const v = parsed.searchParams.get("v");
      if (v) return v;
      const parts = parsed.pathname.split("/").filter(Boolean);
      if (parts[0] === "embed" && parts[1]) return parts[1];
    }
  } catch {
    return null;
  }
  return null;
}

function buildYouTubeTimestampUrl(url: string, startSec: number): string {
  const sep = url.includes("?") ? "&" : "?";
  return `${url}${sep}t=${Math.max(0, Math.floor(startSec))}s`;
}

export function EpisodePlayerPage() {
  const { episodeId } = useParams<{ episodeId: string }>();
  const [searchParams] = useSearchParams();
  const rawStart = Number(searchParams.get("start") ?? searchParams.get("t") ?? "0");
  const startSeconds = Number.isFinite(rawStart) && rawStart > 0 ? Math.floor(rawStart) : 0;
  const rawEnd = Number(searchParams.get("end") ?? "0");
  const endSeconds =
    Number.isFinite(rawEnd) && rawEnd > startSeconds ? Math.floor(rawEnd) : null;

  const [episode, setEpisode] = useState<Episode | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [seeked, setSeeked] = useState(false);
  const [clipEnded, setClipEnded] = useState(false);
  const [ytReplayNonce, setYtReplayNonce] = useState(0);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const clipEndedRef = useRef(false);
  const lastReportedMilestoneRef = useRef(0);
  const lastAudioTimeRef = useRef<number | null>(null);
  const accumulatedPlayedRef = useRef(0);

  useEffect(() => {
    setSeeked(false);
    setClipEnded(false);
    clipEndedRef.current = false;
    lastReportedMilestoneRef.current = 0;
    lastAudioTimeRef.current = null;
    accumulatedPlayedRef.current = 0;
  }, [episodeId, startSeconds, endSeconds]);

  const maybeReportClipProgress = (playedSeconds: number) => {
    if (!episodeId || endSeconds === null) return;
    const duration = endSeconds - startSeconds;
    if (duration <= 0) return;
    const ratio = Math.min(1, Math.max(0, playedSeconds / duration));
    // Report only at meaningful milestones (25%, 50%, 80%, 100%) to avoid excessive API calls
    const milestone =
      ratio >= 0.99 ? 100 : ratio >= 0.8 ? 80 : ratio >= 0.5 ? 50 : ratio >= 0.25 ? 25 : 0;
    if (milestone > lastReportedMilestoneRef.current) {
      lastReportedMilestoneRef.current = milestone;
      void recordClipWatchProgress({
        episode_id: episodeId,
        start_seconds: startSeconds,
        end_seconds: endSeconds,
        played_seconds: Math.min(duration, playedSeconds),
      });
    }
  };

  // Listen for YouTube iframe postMessage progress events (enablejsapi=1)
  useEffect(() => {
    if (!episodeId || endSeconds === null) return;
    const handleMessage = (event: MessageEvent) => {
      if (typeof event.origin !== "string" || !event.origin.includes("youtube.com")) return;
      try {
        const data = typeof event.data === "string" ? JSON.parse(event.data) : event.data;
        const currentTime = data?.info?.currentTime;
        if (typeof currentTime === "number" && currentTime >= startSeconds) {
          const played = Math.min(endSeconds - startSeconds, currentTime - startSeconds);
          maybeReportClipProgress(played);
        }
      } catch {
        // Ignore non-JSON YouTube postMessages
      }
    };
    window.addEventListener("message", handleMessage);
    return () => window.removeEventListener("message", handleMessage);
  }, [episodeId, startSeconds, endSeconds]);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      if (!episodeId) {
        setError("Missing episode ID.");
        setLoading(false);
        return;
      }
      setLoading(true);
      setError(null);
      try {
        const ep = await fetchEpisodeById(episodeId);
        if (!cancelled) {
          if (!ep) {
            setError("Episode not found.");
          } else {
            setEpisode(ep);
          }
        }
      } catch (err) {
        if (!cancelled) {
          setError(extractApiErrorMessage(err, "Failed to load episode."));
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [episodeId]);

  const handleLoadedMetadata = () => {
    if (audioRef.current && startSeconds > 0 && !seeked) {
      audioRef.current.currentTime = startSeconds;
      setSeeked(true);
    }
  };

  const handleAudioTimeUpdate = () => {
    const audio = audioRef.current;
    if (!audio || endSeconds === null) return;
    const nowTime = audio.currentTime;
    // Accumulate actual played time inside clip bounds (ignores jumps/seeks > 2s)
    if (!audio.paused && nowTime >= startSeconds && nowTime <= endSeconds + 1) {
      if (lastAudioTimeRef.current !== null) {
        const delta = nowTime - lastAudioTimeRef.current;
        if (delta > 0 && delta <= 2.5) {
          accumulatedPlayedRef.current += delta;
          maybeReportClipProgress(accumulatedPlayedRef.current);
        }
      }
      lastAudioTimeRef.current = nowTime;
    } else {
      lastAudioTimeRef.current = nowTime;
    }
    if (!clipEndedRef.current && nowTime >= endSeconds) {
      clipEndedRef.current = true;
      setClipEnded(true);
      audio.pause();
    }
  };

  const handleReplayAudioClip = () => {
    const audio = audioRef.current;
    if (!audio) return;
    clipEndedRef.current = false;
    setClipEnded(false);
    audio.currentTime = startSeconds;
    void audio.play().catch(() => {
      // Autoplay may be blocked by browser policy
    });
  };

  const hasValidMedia = isValidHttpUrl(episode?.media_url);
  const ytVideoId = hasValidMedia ? extractYouTubeVideoId(episode?.media_url) : null;
  const ytEmbedUrl = ytVideoId
    ? `https://www.youtube.com/embed/${encodeURIComponent(ytVideoId)}?start=${startSeconds}${
        endSeconds !== null ? `&end=${endSeconds}` : ""
      }&autoplay=1&rel=0&enablejsapi=1`
    : null;

  return (
    <DashboardLayout title="Episode Playback">
      <div className="mx-auto max-w-3xl space-y-5">
        <div className="flex items-center justify-between">
          <Link
            to="/dashboard"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-400 hover:text-slate-200"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Dashboard
          </Link>
          <Link
            to="/episodes"
            className="text-xs font-medium text-indigo-400 hover:text-indigo-300"
          >
            All Episodes →
          </Link>
        </div>

        {loading ? (
          <LoadingState message="Loading episode player..." />
        ) : error || !episode ? (
          <ErrorState message={error ?? "Episode not found."} />
        ) : (
          <section className="pm-card p-6">
            <div className="flex items-start gap-3">
              <div className="rounded-xl bg-indigo-500/15 p-2.5 text-indigo-400">
                <Headphones className="h-5 w-5" />
              </div>
              <div className="min-w-0 flex-1">
                <p className="text-xs font-medium text-slate-400">
                  {episode.source_name} · {episode.source_type.toUpperCase()}
                </p>
                <h2 className="mt-1 text-lg font-bold text-white">{episode.title}</h2>
                <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-300">
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2.5 py-0.5 font-medium text-emerald-300">
                    <Clock className="h-3 w-3" />
                    {endSeconds !== null
                      ? `Bounded Clip: ${formatTimestamp(startSeconds)} – ${formatTimestamp(endSeconds)}`
                      : `Starts at ${formatTimestamp(startSeconds)}`}
                  </span>
                </div>
              </div>
            </div>

            <div className="mt-6">
              {!hasValidMedia ? (
                <div className="flex items-start gap-2.5 rounded-xl border border-amber-500/30 bg-amber-950/30 p-4 text-xs text-amber-200">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                  <div>
                    <p className="font-semibold">Playable media URL unavailable</p>
                    <p className="mt-1 text-amber-200/80">
                      This episode does not have a valid audio or video URL stored. You can still
                      view its transcript and highlights from the Episodes page.
                    </p>
                  </div>
                </div>
              ) : ytEmbedUrl && episode.media_url ? (
                <div className="space-y-3 rounded-xl border border-slate-800 bg-[#060a18]/80 backdrop-blur-sm p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-xs font-medium text-slate-300">
                      YouTube Bounded Clip Player ({formatTimestamp(startSeconds)}
                      {endSeconds !== null ? ` – ${formatTimestamp(endSeconds)}` : ""})
                    </p>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => setYtReplayNonce((n) => n + 1)}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-500"
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        Replay Clip
                      </button>
                      <a
                        href={buildYouTubeTimestampUrl(episode.media_url, startSeconds)}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
                      >
                        YouTube
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    </div>
                  </div>
                  <div className="aspect-video w-full overflow-hidden rounded-lg border border-slate-800">
                    <iframe
                      key={`${ytVideoId}-${startSeconds}-${endSeconds}-${ytReplayNonce}`}
                      src={ytEmbedUrl}
                      title={episode.title}
                      className="h-full w-full"
                      allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                      allowFullScreen
                    />
                  </div>
                </div>
              ) : (
                <div className="space-y-3 rounded-xl border border-slate-800 bg-[#060a18]/80 backdrop-blur-sm p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-xs font-medium text-slate-300">
                      {clipEnded && endSeconds !== null
                        ? `Clip finished at ${formatTimestamp(endSeconds)}.`
                        : `RSS Podcast Audio Player (auto-seeks to ${formatTimestamp(startSeconds)}${
                            endSeconds !== null ? `, pauses at ${formatTimestamp(endSeconds)}` : ""
                          })`}
                    </p>
                    <button
                      type="button"
                      onClick={handleReplayAudioClip}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-500"
                    >
                      {clipEnded ? (
                        <>
                          <RotateCcw className="h-3.5 w-3.5" />
                          Replay Clip
                        </>
                      ) : (
                        <>
                          <Play className="h-3.5 w-3.5" />
                          Play from {formatTimestamp(startSeconds)}
                        </>
                      )}
                    </button>
                  </div>
                  <audio
                    ref={audioRef}
                    controls
                    preload="metadata"
                    src={episode.media_url ?? undefined}
                    onLoadedMetadata={handleLoadedMetadata}
                    onTimeUpdate={handleAudioTimeUpdate}
                    className="w-full"
                  >
                    Your browser does not support the HTML5 audio element.
                  </audio>
                </div>
              )}
            </div>
          </section>
        )}
      </div>
    </DashboardLayout>
  );
}
