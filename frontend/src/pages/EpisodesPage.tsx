import { useCallback, useEffect, useState } from "react";
import {
  ExternalLink,
  Headphones,
  ChevronLeft,
  ChevronRight,
  Clock,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { DashboardLayout } from "../layouts/DashboardLayout";
import { LoadingState } from "../components/LoadingState";
import { ErrorState } from "../components/ErrorState";
import { EpisodeIntelligenceModal } from "../components/EpisodeIntelligenceModal";
import { fetchEpisodes } from "../services/discoveryService";
import { extractApiErrorMessage } from "../services/api";
import type { Episode } from "../types/api";

function formatDate(iso: string | null): string {
  if (!iso) return "Unknown date";
  return new Date(iso).toLocaleString();
}

function stripHtml(raw: string): string {
  return raw
    .replace(/<(br|\/p|\/div|\/li)\s*\/?>/gi, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&quot;/gi, '"')
    .replace(/&#39;|&apos;/gi, "'")
    .replace(/&mdash;/gi, "—")
    .replace(/&ndash;/gi, "–")
    .replace(/\s+/g, " ")
    .trim();
}

function getStatusBadge(status: string | null | undefined): { label: string; className: string } | null {
  if (!status) return null;
  switch (status) {
    case "analysis_pending":
      return {
        label: "Transcript Ready · AI Analysis Paused",
        className: "bg-emerald-500/15 text-emerald-300",
      };
    case "transcript_unavailable":
      return {
        label: "No Transcript Available",
        className: "bg-amber-500/15 text-amber-300",
      };
    case "queued":
      return {
        label: "Queued",
        className: "bg-indigo-500/15 text-indigo-300",
      };
    case "processing":
    case "acquiring_transcript":
    case "downloading_audio":
    case "transcribing":
    case "analyzing":
      return {
        label: "Processing",
        className: "bg-indigo-500/20 text-indigo-200",
      };
    case "completed":
      return {
        label: "Processing Complete",
        className: "bg-emerald-500/20 text-emerald-300",
      };
    case "failed":
      return {
        label: "Processing Failed",
        className: "bg-rose-500/15 text-rose-300",
      };
    case "excluded_short":
      return {
        label: "Short Episode Excluded",
        className: "bg-slate-800 text-slate-400",
      };
    case "discovered":
      return {
        label: "Discovered",
        className: "bg-slate-800 text-slate-300",
      };
    default:
      return {
        label: status,
        className: "bg-slate-800 text-slate-300",
      };
  }
}

export function EpisodesPage() {
  const [episodes, setEpisodes] = useState<Episode[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [sourceFilter, setSourceFilter] = useState<"" | "youtube" | "rss">("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedEpisode, setSelectedEpisode] = useState<Episode | null>(null);
  const pageSize = 20;

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchEpisodes(page, pageSize, sourceFilter);
      setEpisodes(data.items);
      setTotal(data.total);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load discovered episodes."));
    } finally {
      setLoading(false);
    }
  }, [page, sourceFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <DashboardLayout title="Discovered Episodes">
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            {(["", "youtube", "rss"] as const).map((filter) => (
              <button
                key={filter || "all"}
                type="button"
                onClick={() => {
                  setPage(1);
                  setSourceFilter(filter);
                }}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                  sourceFilter === filter
                    ? "border-indigo-500 bg-indigo-600/25 text-indigo-200"
                    : "border-slate-800 bg-slate-900 text-slate-300 hover:bg-slate-800"
                }`}
              >
                {filter === "" ? "All Sources" : filter === "youtube" ? "YouTube" : "RSS"}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => void load()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        {loading ? (
          <LoadingState message="Loading discovered episodes..." />
        ) : error ? (
          <ErrorState message={error} onRetry={() => void load()} />
        ) : episodes.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-10 text-center">
            <Headphones className="mx-auto h-8 w-8 text-slate-500" />
            <h3 className="mt-3 text-base font-semibold text-white">No episodes discovered yet</h3>
            <p className="mt-1 text-sm text-slate-400">
              Add an RSS podcast feed or follow a YouTube channel and run a monitoring check.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {episodes.map((ep) => {
              const badge = getStatusBadge(ep.processing_status);
              const cleanDesc = ep.description ? stripHtml(ep.description) : "";
              return (
              <div
                key={ep.id}
                className="flex flex-col justify-between gap-4 overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/60 p-5 sm:flex-row sm:items-start"
              >
                <div className="flex min-w-0 flex-1 items-start gap-4">
                  {ep.thumbnail_url ? (
                    <img
                      src={ep.thumbnail_url}
                      alt={ep.title}
                      className="h-16 w-16 shrink-0 rounded-xl border border-slate-700 object-cover"
                    />
                  ) : (
                    <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-xl border border-slate-700 bg-slate-800 text-indigo-400">
                      <Headphones className="h-6 w-6" />
                    </div>
                  )}
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`rounded px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
                          ep.source_type === "youtube"
                            ? "bg-rose-500/20 text-rose-300"
                            : "bg-amber-500/20 text-amber-300"
                        }`}
                      >
                        {ep.source_type}
                      </span>
                      <span className="truncate text-xs font-medium text-slate-400">
                        {ep.source_name}
                      </span>
                      {badge && (
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[10px] font-medium ${badge.className}`}
                        >
                          {badge.label}
                        </span>
                      )}
                    </div>
                    <h4 className="mt-1.5 break-words text-base font-semibold text-white">
                      {ep.title}
                    </h4>
                    {cleanDesc && (
                      <p className="mt-1 line-clamp-2 break-words text-xs text-slate-400">
                        {cleanDesc}
                      </p>
                    )}
                    <p className="mt-2 flex items-center gap-1.5 text-[11px] text-slate-500">
                      <Clock className="h-3 w-3 shrink-0" />
                      Published: {formatDate(ep.published_at)}
                    </p>
                  </div>
                </div>

                <div className="flex shrink-0 flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setSelectedEpisode(ep)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-indigo-500"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    Intelligence
                  </button>
                  {ep.media_url && (
                    <a
                      href={ep.media_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                      Source
                    </a>
                  )}
                </div>
              </div>
              );
            })}

            {totalPages > 1 && (
              <div className="flex items-center justify-between pt-2 text-xs text-slate-400">
                <span>
                  Page {page} of {totalPages} ({total} episodes)
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-slate-200 disabled:opacity-40"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" />
                    Prev
                  </button>
                  <button
                    type="button"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-slate-200 disabled:opacity-40"
                  >
                    Next
                    <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {selectedEpisode && (
        <EpisodeIntelligenceModal
          episode={selectedEpisode}
          onClose={() => {
            setSelectedEpisode(null);
            void load();
          }}
        />
      )}
    </DashboardLayout>
  );
}
