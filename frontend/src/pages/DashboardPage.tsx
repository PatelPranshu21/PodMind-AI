import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Radio,
  Headphones,
  Rss,
  Search,
  Tag,
  Activity,
  ExternalLink,
  Loader2,
  Play,
  Sparkles,
  Clock,
  Cpu,
  AlertCircle,
  ArrowRight,
  BarChart3,
} from "lucide-react";
import { DashboardLayout } from "../layouts/DashboardLayout";
import { ErrorState } from "../components/ErrorState";
import { ChannelCard } from "../components/ChannelCard";
import { EmptyState, MetricCard, SkeletonCard, StatusBadge } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { fetchMyChannels, unfollowChannel } from "../services/channelService";
import { fetchEpisodes, fetchMonitoringStatus } from "../services/discoveryService";
import {
  fetchPersonalizedClips,
  fetchRecommendations,
} from "../services/recommendationService";
import { extractApiErrorMessage } from "../services/api";
import { getCachedView, invalidateViewCache, setCachedView } from "../services/viewCache";
import type {
  Episode,
  FollowedChannel,
  MonitoringStatus,
  PersonalizedClip,
  Recommendation,
} from "../types/api";

function formatClipTime(sec: number): string {
  const total = Math.max(0, Math.floor(sec));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return h > 0
    ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
    : `${m}:${String(s).padStart(2, "0")}`;
}

function formatDateTime(value?: string | null): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function DashboardPage() {
  const { user } = useAuth();

  const [channels, setChannels] = useState<FollowedChannel[]>([]);
  const [episodes, setEpisodes] = useState<Episode[]>([]);
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [clips, setClips] = useState<PersonalizedClip[]>([]);
  const [clipsLimit, setClipsLimit] = useState(12);
  const [loadingMoreClips, setLoadingMoreClips] = useState(false);
  const [monitoring, setMonitoring] = useState<MonitoringStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadDashboard = useCallback(async (force = false) => {
    const cached = !force
      ? getCachedView<{
          channels: FollowedChannel[];
          episodes: Episode[];
          monitoring: MonitoringStatus | null;
          recommendations: Recommendation[];
          clips: PersonalizedClip[];
        }>("dashboard:main")
      : null;

    if (cached) {
      setChannels(cached.channels);
      setEpisodes(cached.episodes);
      setMonitoring(cached.monitoring);
      setRecommendations(cached.recommendations);
      setClips(cached.clips);
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const [chRes, epRes, monRes, recRes, clipRes] = await Promise.allSettled([
        fetchMyChannels(1, 10),
        fetchEpisodes(1, 6),
        fetchMonitoringStatus(),
        fetchRecommendations({ page: 1, pageSize: 4, sortBy: "relevance" }),
        fetchPersonalizedClips(12),
      ]);

      const nextChannels = chRes.status === "fulfilled" ? chRes.value.items : [];
      const nextEpisodes = epRes.status === "fulfilled" ? epRes.value.items : [];
      const nextMonitoring = monRes.status === "fulfilled" ? monRes.value : null;
      const nextRecs = recRes.status === "fulfilled" ? recRes.value.items : [];
      const nextClips = clipRes.status === "fulfilled" ? clipRes.value.items : [];

      if (chRes.status === "fulfilled") setChannels(nextChannels);
      if (epRes.status === "fulfilled") setEpisodes(nextEpisodes);
      if (monRes.status === "fulfilled") setMonitoring(nextMonitoring);
      if (recRes.status === "fulfilled") setRecommendations(nextRecs);
      if (clipRes.status === "fulfilled") setClips(nextClips);

      const allFailed = [chRes, epRes, monRes, recRes, clipRes].every(
        (r) => r.status === "rejected"
      );
      if (allFailed && chRes.status === "rejected") {
        setError(extractApiErrorMessage(chRes.reason, "Failed to load dashboard data."));
      } else {
        setCachedView("dashboard:main", {
          channels: nextChannels,
          episodes: nextEpisodes,
          monitoring: nextMonitoring,
          recommendations: nextRecs,
          clips: nextClips,
        });
      }
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load dashboard data."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const handleUnfollow = async (youtubeChannelId: string) => {
    const confirmed = window.confirm(
      "Unfollow this YouTube channel? Its episodes, recommendations, and clips will be removed from your library."
    );
    if (!confirmed) return;

    setBusyId(youtubeChannelId);
    try {
      await unfollowChannel(youtubeChannelId);
      invalidateViewCache("dashboard:");
      invalidateViewCache("recs:");
      await loadDashboard(true);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to unfollow channel."));
    } finally {
      setBusyId(null);
    }
  };

  const handleShowMoreClips = async () => {
    if (loadingMoreClips) return;
    const nextLimit = Math.min(48, clipsLimit + 12);
    setLoadingMoreClips(true);
    try {
      const res = await fetchPersonalizedClips(nextLimit);
      setClips(res.items);
      setClipsLimit(nextLimit);
    } catch {
      // Non-blocking
    } finally {
      setLoadingMoreClips(false);
    }
  };

  const aiEnabled =
    monitoring?.ai_analysis_status === "enabled" ||
    (monitoring?.ai_analysis_status === undefined && Boolean(monitoring?.ai_analysis_enabled));

  const monitoringEnabled =
    monitoring?.monitoring_status === "enabled" ||
    (monitoring?.monitoring_status === undefined &&
      Boolean(
        monitoring?.monitoring_enabled &&
          monitoring?.scheduler_running &&
          !monitoring?.automation_paused
      ));

  const completedCount = monitoring?.completed_jobs_count ?? 0;
  const pendingAnalysisCount = monitoring?.ai_analysis_pending_count ?? 0;
  const activeQueueCount =
    (monitoring?.queued_jobs_count ?? 0) + (monitoring?.processing_jobs_count ?? 0);
  const discoveredCount = monitoring?.discovered_jobs_count ?? 0;
  const totalPipeline = Math.max(
    1,
    completedCount + pendingAnalysisCount + activeQueueCount + discoveredCount
  );

  return (
    <DashboardLayout title="Dashboard">
      <div className="space-y-7">
        {/* Hero Banner */}
        <section className="relative overflow-hidden rounded-3xl border border-violet-400/20 bg-gradient-to-br from-violet-950/70 via-[#0d142c]/90 to-cyan-950/40 p-6 shadow-[0_14px_45px_rgba(124,58,237,0.16)] sm:p-8">
          <div
            className="pointer-events-none absolute -right-12 -top-12 h-56 w-56 rounded-full bg-cyan-500/20 blur-3xl"
            aria-hidden="true"
          />
          <div
            className="pointer-events-none absolute -bottom-16 left-1/3 h-48 w-48 rounded-full bg-violet-600/25 blur-3xl"
            aria-hidden="true"
          />
          <div className="relative flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
            <div className="max-w-2xl">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3 py-1 text-xs font-medium text-cyan-300">
                <Sparkles className="h-3.5 w-3.5" />
                Welcome back{user?.full_name ? `, ${user.full_name.split(" ")[0]}` : ""}
              </span>
              <h2 className="mt-3 text-2xl font-bold tracking-tight text-white sm:text-3xl">
                Your <span className="pm-text-gradient">AI Podcast Intelligence</span> Hub
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-slate-300/90">
                Skip 90 minutes of searching. PodMind automatically monitors your sources,
                analyzes transcripts, and surfaces the exact moments that match your interests.
              </p>
            </div>
            <div className="flex shrink-0 flex-wrap items-center gap-3">
              <Link to="/feeds" className="pm-btn-secondary">
                <Rss className="h-4 w-4 text-cyan-300" />
                Manage Feeds
              </Link>
              <Link to="/channels" className="pm-btn-primary">
                <Search className="h-4 w-4" />
                Discover Channels
              </Link>
            </div>
          </div>
        </section>

        {loading ? (
          <div className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <SkeletonCard lines={1} />
              <SkeletonCard lines={1} />
              <SkeletonCard lines={1} />
              <SkeletonCard lines={1} />
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
              <SkeletonCard lines={3} />
              <SkeletonCard lines={3} />
            </div>
          </div>
        ) : error ? (
          <ErrorState message={error} onRetry={() => void loadDashboard(true)} />
        ) : (
          <>
            {/* Glass Metric Cards */}
            <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <MetricCard
                label="YouTube Channels"
                value={monitoring?.followed_channels_count ?? channels.length}
                sublabel="Monitored automatically"
                icon={Radio}
                accent="indigo"
              />
              <MetricCard
                label="RSS Feeds"
                value={monitoring?.followed_feeds_count ?? 0}
                sublabel="Active subscriptions"
                icon={Rss}
                accent="cyan"
              />
              <MetricCard
                label="Transcripts Ready"
                value={monitoring?.completed_transcripts_count ?? 0}
                sublabel={`${completedCount} AI analyzed`}
                icon={Headphones}
                accent="emerald"
              />
              <MetricCard
                label="Active Queue"
                value={activeQueueCount}
                sublabel={
                  monitoring?.currently_processing_episode_title
                    ? `Active: ${monitoring.currently_processing_episode_title}`
                    : `${discoveredCount} discovered`
                }
                icon={Activity}
                accent="amber"
              />
            </section>

            {/* Automatic Service Status (Read-only — no manual toggles) + Pipeline Visual */}
            {monitoring && (
              <section className="grid gap-4 lg:grid-cols-2">
                <div className="pm-card relative overflow-hidden p-5">
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-violet-500/25 to-indigo-500/20 text-violet-300 ring-1 ring-violet-400/25">
                        <Cpu className="h-4.5 w-4.5" />
                      </div>
                      <div>
                        <h3 className="text-sm font-semibold text-white">AI Analysis</h3>
                        <p className="text-xs text-slate-400">
                          Automatic transcript summarization &amp; highlights
                        </p>
                      </div>
                    </div>
                    <StatusBadge enabled={aiEnabled} />
                  </div>
                  {!aiEnabled && monitoring.ai_analysis_error && (
                    <div className="mt-3.5 flex items-start gap-2 rounded-xl border border-rose-500/25 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
                      <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400" />
                      <span>{monitoring.ai_analysis_error}</span>
                    </div>
                  )}
                  <div className="mt-4 flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-400">
                    <span>
                      Completed: <strong className="text-slate-200">{completedCount}</strong>
                    </span>
                    <span>
                      Pending analysis:{" "}
                      <strong className="text-slate-200">{pendingAnalysisCount}</strong>
                    </span>
                    {(monitoring.failed_jobs_count ?? 0) > 0 && (
                      <span className="text-rose-300">Failed: {monitoring.failed_jobs_count}</span>
                    )}
                  </div>
                </div>

                <div className="pm-card relative overflow-hidden p-5">
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-500/25 to-emerald-500/20 text-cyan-300 ring-1 ring-cyan-400/25">
                        <Clock className="h-4.5 w-4.5" />
                      </div>
                      <div>
                        <h3 className="text-sm font-semibold text-white">Automatic Monitoring</h3>
                        <p className="text-xs text-slate-400">
                          Checks all sources every {monitoring.monitoring_interval_hours} hours
                        </p>
                      </div>
                    </div>
                    <StatusBadge enabled={monitoringEnabled} />
                  </div>
                  {!monitoringEnabled && monitoring.monitoring_error && (
                    <div className="mt-3.5 flex items-start gap-2 rounded-xl border border-rose-500/25 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
                      <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400" />
                      <span>{monitoring.monitoring_error}</span>
                    </div>
                  )}
                  <div className="mt-4 flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-400">
                    <span>
                      Last check:{" "}
                      <strong className="text-slate-200">
                        {formatDateTime(monitoring.last_checked_at)}
                      </strong>
                    </span>
                    <span>
                      Next check:{" "}
                      <strong className="text-cyan-300">
                        {formatDateTime(monitoring.next_scheduled_check_at)}
                      </strong>
                    </span>
                  </div>
                </div>

                {/* Visual Pipeline Distribution Bar */}
                <div className="pm-card p-5 lg:col-span-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <BarChart3 className="h-4 w-4 text-cyan-400" />
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                        Episode Intelligence Pipeline
                      </h3>
                    </div>
                    <div className="flex flex-wrap items-center gap-4 text-[11px] text-slate-400">
                      <span className="inline-flex items-center gap-1.5">
                        <span className="h-2 w-2 rounded-full bg-emerald-400" />
                        Analyzed ({completedCount})
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <span className="h-2 w-2 rounded-full bg-violet-400" />
                        Transcript Ready ({pendingAnalysisCount})
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <span className="h-2 w-2 rounded-full bg-cyan-400" />
                        In Queue ({activeQueueCount})
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <span className="h-2 w-2 rounded-full bg-slate-500" />
                        Discovered ({discoveredCount})
                      </span>
                    </div>
                  </div>
                  <div className="mt-3 flex h-2.5 w-full overflow-hidden rounded-full bg-white/[0.06]">
                    {completedCount > 0 && (
                      <div
                        className="bg-gradient-to-r from-emerald-500 to-teal-400 transition-all duration-500"
                        style={{ width: `${(completedCount / totalPipeline) * 100}%` }}
                      />
                    )}
                    {pendingAnalysisCount > 0 && (
                      <div
                        className="bg-gradient-to-r from-violet-500 to-indigo-400 transition-all duration-500"
                        style={{ width: `${(pendingAnalysisCount / totalPipeline) * 100}%` }}
                      />
                    )}
                    {activeQueueCount > 0 && (
                      <div
                        className="bg-gradient-to-r from-cyan-500 to-blue-400 transition-all duration-500"
                        style={{ width: `${(activeQueueCount / totalPipeline) * 100}%` }}
                      />
                    )}
                    {discoveredCount > 0 && (
                      <div
                        className="bg-slate-600 transition-all duration-500"
                        style={{ width: `${(discoveredCount / totalPipeline) * 100}%` }}
                      />
                    )}
                  </div>
                </div>
              </section>
            )}

            {/* Recommended for You */}
            <section className="space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Sparkles className="h-4.5 w-4.5 text-violet-400" />
                  <h3 className="text-base font-semibold text-white">Recommended for You</h3>
                </div>
                <Link
                  to="/recommendations"
                  className="inline-flex items-center gap-1 text-xs font-medium text-cyan-300 transition hover:text-cyan-200"
                >
                  View all <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>

              {recommendations.length === 0 ? (
                <EmptyState
                  icon={Sparkles}
                  title="No recommendations yet"
                  description="Add your interests in Settings and follow podcasts to receive personalized episode recommendations."
                  action={
                    <Link to="/settings" className="pm-btn-secondary">
                      Manage Interests
                    </Link>
                  }
                />
              ) : (
                <div className="grid gap-4 md:grid-cols-2">
                  {recommendations.map((rec) => (
                    <div
                      key={rec.id}
                      className="pm-card-interactive flex flex-col justify-between p-5"
                    >
                      <div>
                        <div className="flex items-center justify-between gap-2">
                          <span className="truncate text-xs font-medium text-cyan-300">
                            {rec.source_name}
                          </span>
                          <span className="shrink-0 rounded-full bg-gradient-to-r from-violet-500/25 to-cyan-500/20 px-2.5 py-0.5 text-xs font-semibold tabular-nums text-violet-200 ring-1 ring-violet-400/30">
                            {Math.round(rec.relevance_score)}% match
                          </span>
                        </div>
                        <h4 className="mt-2.5 line-clamp-2 text-sm font-semibold text-white">
                          {rec.episode_title}
                        </h4>
                        {rec.episode_summary && (
                          <p className="mt-1.5 line-clamp-2 text-xs leading-relaxed text-slate-400">
                            {rec.episode_summary}
                          </p>
                        )}
                      </div>
                      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.07] pt-3">
                        <div className="flex flex-wrap gap-1.5">
                          {(rec.matched_interests || []).slice(0, 3).map((interest) => (
                            <span
                              key={interest}
                              className="inline-flex items-center gap-1 rounded-lg border border-white/[0.07] bg-white/[0.04] px-2 py-0.5 text-[11px] text-slate-300"
                            >
                              <Tag className="h-2.5 w-2.5 text-violet-400" />
                              {interest}
                            </span>
                          ))}
                        </div>
                        <Link
                          to={`/episodes/${rec.episode_id}/play`}
                          className="inline-flex items-center gap-1 text-xs font-medium text-cyan-300 hover:text-cyan-200"
                        >
                          Open <ArrowRight className="h-3 w-3" />
                        </Link>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Useful Podcast Clips */}
            <section className="space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Play className="h-4.5 w-4.5 text-cyan-400" />
                  <h3 className="text-base font-semibold text-white">Best Clips for You</h3>
                </div>
                <span className="text-xs text-slate-400">
                  Timestamped moments from recommended episodes
                </span>
              </div>

              {clips.length === 0 ? (
                <EmptyState
                  icon={Play}
                  title="No personalized clips yet"
                  description="Once recommended episodes have transcripts, the most relevant timestamped moments will appear here."
                />
              ) : (
                <>
                  <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
                    {clips.map((clip, idx) => {
                      const startSec = Math.max(0, Math.floor(clip.start_seconds));
                      const endSec = Math.max(startSec + 1, Math.ceil(clip.end_seconds));
                      const playerHref = `/episodes/${clip.episode_id}/play?start=${startSec}&end=${endSec}`;
                      return (
                        <div
                          key={`${clip.episode_id}-${clip.start_seconds}-${idx}`}
                          className="pm-card-interactive flex flex-col justify-between p-4"
                        >
                          <div>
                            <div className="flex items-center justify-between gap-2">
                              <span className="truncate text-[11px] font-semibold text-violet-300">
                                {clip.matched_interest}
                              </span>
                              <span className="shrink-0 rounded-lg border border-cyan-400/25 bg-cyan-500/10 px-2 py-0.5 text-[11px] font-medium tabular-nums text-cyan-200">
                                {formatClipTime(clip.start_seconds)} –{" "}
                                {formatClipTime(clip.end_seconds)}
                              </span>
                            </div>
                            <h4 className="mt-2.5 line-clamp-2 text-sm font-semibold text-white">
                              {clip.episode_title}
                            </h4>
                            <p className="mt-1.5 line-clamp-3 text-xs leading-relaxed text-slate-400">
                              {clip.what_you_will_learn}
                            </p>
                          </div>
                          <div className="mt-4 flex items-center justify-between gap-2 border-t border-white/[0.07] pt-3">
                            <span className="truncate text-[11px] text-slate-400">
                              {clip.source_name}
                            </span>
                            <div className="flex shrink-0 items-center gap-1.5">
                              <Link
                                to={playerHref}
                                className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-violet-600/80 to-cyan-600/80 px-2.5 py-1 text-xs font-medium text-white shadow-sm transition hover:brightness-110"
                              >
                                <Play className="h-3 w-3" />
                                Play Clip
                              </Link>
                              {clip.watch_url && clip.source_type === "youtube" && (
                                <a
                                  href={clip.watch_url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="pm-btn-ghost"
                                  title="Open on YouTube"
                                >
                                  <ExternalLink className="h-3.5 w-3.5" />
                                </a>
                              )}
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  {clips.length >= clipsLimit && clipsLimit < 48 && (
                    <div className="flex justify-center pt-1">
                      <button
                        type="button"
                        onClick={() => void handleShowMoreClips()}
                        disabled={loadingMoreClips}
                        className="pm-btn-secondary"
                      >
                        {loadingMoreClips && <Loader2 className="h-4 w-4 animate-spin" />}
                        Show more clips
                      </button>
                    </div>
                  )}
                </>
              )}
            </section>

            {/* Latest Episodes & Followed Channels */}
            <div className="grid gap-6 lg:grid-cols-2">
              <section className="pm-card p-5">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-white">Latest Episodes</h3>
                  <Link
                    to="/episodes"
                    className="text-xs font-medium text-cyan-300 hover:text-cyan-200"
                  >
                    View all
                  </Link>
                </div>
                {episodes.length === 0 ? (
                  <p className="mt-4 text-xs text-slate-400">
                    No episodes discovered yet. Follow a YouTube channel or add an RSS feed to start.
                  </p>
                ) : (
                  <ul className="mt-3 divide-y divide-white/[0.06]">
                    {episodes.slice(0, 5).map((ep) => (
                      <li key={ep.id} className="flex items-center justify-between gap-3 py-3">
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-slate-100">{ep.title}</p>
                          <p className="mt-0.5 truncate text-xs text-slate-400">
                            {ep.source_name} · {ep.source_type.toUpperCase()}
                          </p>
                        </div>
                        <Link
                          to={`/episodes/${ep.id}/play`}
                          className="shrink-0 text-xs font-medium text-cyan-300 hover:text-cyan-200"
                        >
                          Open
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <section className="pm-card p-5">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-white">Followed YouTube Channels</h3>
                  <Link
                    to="/channels"
                    className="text-xs font-medium text-cyan-300 hover:text-cyan-200"
                  >
                    Discover
                  </Link>
                </div>
                {channels.length === 0 ? (
                  <p className="mt-4 text-xs text-slate-400">
                    You are not following any YouTube channels yet.
                  </p>
                ) : (
                  <div className="mt-3 space-y-3">
                    {channels.slice(0, 4).map((ch) => (
                      <ChannelCard
                        key={ch.id}
                        youtubeChannelId={ch.youtube_channel_id}
                        title={ch.title}
                        description={ch.description}
                        thumbnailUrl={ch.thumbnail_url}
                        subscriberCount={ch.subscriber_count}
                        isFollowed={true}
                        busy={busyId === ch.youtube_channel_id}
                        onUnfollow={() => void handleUnfollow(ch.youtube_channel_id)}
                      />
                    ))}
                  </div>
                )}
              </section>
            </div>
          </>
        )}
      </div>
    </DashboardLayout>
  );
}
