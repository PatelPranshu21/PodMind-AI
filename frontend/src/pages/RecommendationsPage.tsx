import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Sparkles,
  Bookmark,
  ThumbsDown,
  ExternalLink,
  RefreshCw,
  Loader2,
  Headphones,
  Clock,
  Tag,
} from "lucide-react";
import { DashboardLayout } from "../layouts/DashboardLayout";
import { LoadingState } from "../components/LoadingState";
import { ErrorState } from "../components/ErrorState";
import { useAuth } from "../context/AuthContext";
import {
  dismissRecommendation,
  fetchRecommendations,
  fetchSavedRecommendations,
  generateRecommendations,
  markRecommendationViewed,
  saveRecommendation,
} from "../services/recommendationService";
import { extractApiErrorMessage } from "../services/api";
import { getCachedView, invalidateViewCache, setCachedView } from "../services/viewCache";
import type { Recommendation } from "../types/api";

export function RecommendationsPage() {
  const { user } = useAuth();
  const userInterests = (user?.interests ?? []).map((i) => i.topic);

  const [tab, setTab] = useState<"for_you" | "saved">("for_you");
  const [selectedInterest, setSelectedInterest] = useState<string>("");
  const [sortBy, setSortBy] = useState<"relevance" | "newest" | "score">("relevance");
  const [items, setItems] = useState<Recommendation[]>([]);
  const [hasInterests, setHasInterests] = useState<boolean>(true);
  const [loading, setLoading] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (force = false) => {
    const cacheKey = `recs:${tab}:${selectedInterest}:${sortBy}`;
    const cached = !force
      ? getCachedView<{ items: Recommendation[]; hasInterests: boolean }>(cacheKey)
      : null;
    if (cached) {
      setItems(cached.items);
      setHasInterests(cached.hasInterests);
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const data =
        tab === "saved"
          ? await fetchSavedRecommendations(1, 20)
          : await fetchRecommendations({
              page: 1,
              pageSize: 20,
              interest: selectedInterest || undefined,
              sortBy,
            });
      setItems(data.items);
      setHasInterests(data.has_interests);
      setCachedView(cacheKey, { items: data.items, hasInterests: data.has_interests });
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load recommendations."));
    } finally {
      setLoading(false);
    }
  }, [tab, selectedInterest, sortBy]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleGenerate = async () => {
    setRefreshing(true);
    setError(null);
    try {
      await generateRecommendations();
      invalidateViewCache("recs:");
      invalidateViewCache("dashboard:");
      await load(true);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to refresh recommendations."));
    } finally {
      setRefreshing(false);
    }
  };

  const handleSave = async (id: string) => {
    setBusyId(id);
    try {
      const updated = await saveRecommendation(id);
      if (updated) {
        setItems((prev) => prev.map((r) => (r.id === id ? updated : r)));
      }
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to save recommendation."));
    } finally {
      setBusyId(null);
    }
  };

  const handleDismiss = async (id: string) => {
    setBusyId(id);
    try {
      await dismissRecommendation(id);
      setItems((prev) => prev.filter((r) => r.id !== id));
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to dismiss recommendation."));
    } finally {
      setBusyId(null);
    }
  };

  const handleViewEpisode = async (rec: Recommendation) => {
    try {
      await markRecommendationViewed(rec.id);
      setItems((prev) =>
        prev.map((r) => (r.id === rec.id && r.status === "recommended" ? { ...r, status: "viewed" } : r))
      );
    } catch {
      // Non-blocking
    }
    if (rec.media_url) {
      window.open(rec.media_url, "_blank", "noopener,noreferrer");
    }
  };

  return (
    <DashboardLayout title="Recommendations">
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setTab("for_you")}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3.5 py-1.5 text-xs font-medium transition ${
                tab === "for_you"
                  ? "border-indigo-500 bg-indigo-600/25 text-indigo-200"
                  : "border-slate-800 bg-slate-900 text-slate-300 hover:bg-slate-800"
              }`}
            >
              <Sparkles className="h-3.5 w-3.5" />
              For You
            </button>
            <button
              type="button"
              onClick={() => setTab("saved")}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3.5 py-1.5 text-xs font-medium transition ${
                tab === "saved"
                  ? "border-indigo-500 bg-indigo-600/25 text-indigo-200"
                  : "border-slate-800 bg-slate-900 text-slate-300 hover:bg-slate-800"
              }`}
            >
              <Bookmark className="h-3.5 w-3.5" />
              Saved
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {tab === "for_you" && (
              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as "relevance" | "newest" | "score")}
                className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs text-slate-200 focus:border-indigo-500 focus:outline-none"
              >
                <option value="relevance">Most relevant</option>
                <option value="newest">Newest</option>
                <option value="score">Highest relevance score</option>
              </select>
            )}
            <button
              type="button"
              disabled={refreshing}
              onClick={() => void handleGenerate()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-60"
            >
              {refreshing ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <RefreshCw className="h-3.5 w-3.5" />
              )}
              Refresh Recommendations
            </button>
          </div>
        </div>

        {tab === "for_you" && userInterests.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setSelectedInterest("")}
              className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                selectedInterest === ""
                  ? "border-indigo-500 bg-indigo-600/25 text-indigo-200"
                  : "border-slate-800 bg-slate-900 text-slate-300 hover:border-slate-600"
              }`}
            >
              All interests
            </button>
            {userInterests.map((interest) => (
              <button
                key={interest}
                type="button"
                onClick={() => setSelectedInterest(interest)}
                className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                  selectedInterest === interest
                    ? "border-indigo-500 bg-indigo-600/25 text-indigo-200"
                    : "border-slate-800 bg-slate-900 text-slate-300 hover:border-slate-600"
                }`}
              >
                {interest}
              </button>
            ))}
          </div>
        )}

        {loading ? (
          <LoadingState message="Loading personalized recommendations..." />
        ) : error ? (
          <ErrorState message={error} onRetry={() => void load()} />
        ) : !hasInterests && tab === "for_you" ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-10 text-center">
            <Tag className="mx-auto h-8 w-8 text-indigo-400" />
            <h3 className="mt-3 text-base font-semibold text-white">No interests selected yet</h3>
            <p className="mt-1 text-sm text-slate-400">
              Select your podcast topics so PodMind AI can score and recommend relevant episodes.
            </p>
            <Link
              to="/settings"
              className="mt-4 inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
            >
              Select Interests in Settings
            </Link>
          </div>
        ) : items.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-10 text-center">
            <Sparkles className="mx-auto h-8 w-8 text-slate-500" />
            <h3 className="mt-3 text-base font-semibold text-white">
              {tab === "saved" ? "No saved recommendations yet" : "No matching recommendations yet"}
            </h3>
            <p className="mt-1 text-sm text-slate-400">
              {tab === "saved"
                ? "Save episodes from your For You feed to revisit them here."
                : "Process episodes with Phase 4 analysis, then click Refresh Recommendations."}
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {items.map((rec) => (
              <div
                key={rec.id}
                className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
              >
                <div className="flex flex-col gap-4 sm:flex-row sm:items-start">
                  {rec.thumbnail_url ? (
                    <img
                      src={rec.thumbnail_url}
                      alt={rec.episode_title}
                      className="h-20 w-20 shrink-0 rounded-xl border border-slate-700 object-cover"
                    />
                  ) : (
                    <div className="flex h-20 w-20 shrink-0 items-center justify-center rounded-xl border border-slate-700 bg-slate-800 text-indigo-400">
                      <Headphones className="h-7 w-7" />
                    </div>
                  )}

                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-xs font-medium text-indigo-400">
                          {rec.source_name}
                        </span>
                        {rec.published_at && (
                          <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
                            <Clock className="h-3 w-3" />
                            {new Date(rec.published_at).toLocaleDateString()}
                          </span>
                        )}
                      </div>
                      <span className="rounded-full border border-emerald-500/30 bg-emerald-500/15 px-2.5 py-0.5 text-xs font-semibold text-emerald-300">
                        {Math.round(rec.relevance_score)}% match
                      </span>
                    </div>

                    <h3 className="mt-1 text-base font-bold text-white">{rec.episode_title}</h3>

                    <p className="mt-2 rounded-lg border border-indigo-500/20 bg-indigo-950/30 px-3 py-2 text-xs text-indigo-200">
                      {rec.recommendation_reason}
                    </p>

                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      {rec.matched_interests.map((interest) => (
                        <span
                          key={interest}
                          className="rounded-full bg-indigo-600/20 px-2.5 py-0.5 text-[11px] font-medium text-indigo-300"
                        >
                          {interest}
                        </span>
                      ))}
                    </div>

                    {rec.episode_summary && (
                      <p className="mt-3 text-sm leading-relaxed text-slate-300">
                        {rec.episode_summary}
                      </p>
                    )}

                    {rec.highlights.length > 0 && (
                      <div className="mt-3 space-y-1.5 border-t border-slate-800 pt-3">
                        <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                          Key Highlights
                        </p>
                        {rec.highlights.slice(0, 2).map((h) => (
                          <p key={h.id} className="text-xs text-slate-300">
                            <strong className="text-white">{h.title}:</strong> {h.key_takeaway}
                          </p>
                        ))}
                      </div>
                    )}

                    <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-800 pt-3">
                      <button
                        type="button"
                        onClick={() => void handleViewEpisode(rec)}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-indigo-500"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                        View Episode
                      </button>
                      <button
                        type="button"
                        disabled={busyId === rec.id || rec.status === "saved"}
                        onClick={() => void handleSave(rec.id)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700 disabled:opacity-50"
                      >
                        <Bookmark className="h-3.5 w-3.5" />
                        {rec.status === "saved" ? "Saved" : "Save"}
                      </button>
                      <button
                        type="button"
                        disabled={busyId === rec.id}
                        onClick={() => void handleDismiss(rec.id)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 px-3 py-1.5 text-xs font-medium text-slate-400 transition hover:border-rose-500/40 hover:bg-rose-950/30 hover:text-rose-200 disabled:opacity-50"
                      >
                        <ThumbsDown className="h-3.5 w-3.5" />
                        Not Interested
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </DashboardLayout>
  );
}
