import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Radio,
  Headphones,
  Rss,
  RefreshCw,
  Search,
  Tag,
  Activity,
  ExternalLink,
  Loader2,
  Pause,
  Play,
  Sparkles,
  Clock,
} from "lucide-react";
import { DashboardLayout } from "../layouts/DashboardLayout";
import { LoadingState } from "../components/LoadingState";
import { ErrorState } from "../components/ErrorState";
import { ChannelCard } from "../components/ChannelCard";
import { useAuth } from "../context/AuthContext";
import { fetchMyChannels, unfollowChannel } from "../services/channelService";
import {
  fetchEpisodes,
  fetchMonitoringStatus,
  pauseMonitoringAutomation,
  resumeMonitoringAutomation,
  triggerManualMonitoringCheck,
} from "../services/discoveryService";
import {
  fetchPersonalizedClips,
  fetchRecommendations,
} from "../services/recommendationService";
import { extractApiErrorMessage } from "../services/api";
import { getCachedView, invalidateViewCache, setCachedView } from "../services/viewCache";
import type {
  Episode,
  FollowedChannel,
  MonitoringCheckSummary,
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

export function DashboardPage() {
  const { user } = useAuth();

  const [channels, setChannels] = useState<FollowedChannel[]>([]);
  const [episodes, setEpisodes] = useState<Episode[]>([]);
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [clips, setClips] = useState<PersonalizedClip[]>([]);
  const [monitoring, setMonitoring] = useState<MonitoringStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const [togglingAutomation, setTogglingAutomation] = useState(false);
  const [checkSummary, setCheckSummary] = useState<MonitoringCheckSummary | null>(null);
  const [checkError, setCheckError] = useState<string | null>(null);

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
        fetchPersonalizedClips(6),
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

  const handleManualCheck = async () => {
    setChecking(true);
    setCheckError(null);
    setCheckSummary(null);
    try {
      const summary = await triggerManualMonitoringCheck();
      setCheckSummary(summary);
      invalidateViewCache("dashboard:");
      await loadDashboard(true);
    } catch (err) {
      setCheckError(extractApiErrorMessage(err, "Manual monitoring check failed."));
    } finally {
      setChecking(false);
    }
  };

  const handleToggleAutomation = async () => {
    if (!monitoring || togglingAutomation) return;
    setTogglingAutomation(true);
    setCheckError(null);
    try {
      const updated = monitoring.automation_paused || !monitoring.scheduler_running
        ? await resumeMonitoringAutomation()
        : await pauseMonitoringAutomation();
      if (updated) {
        setMonitoring(updated);
      }
    } catch (err) {
      setCheckError(extractApiErrorMessage(err, "Failed to update automation state."));
    } finally {
      setTogglingAutomation(false);
    }
  };

  return (
    <DashboardLayout title="Dashboard">
      <div className="mx-auto max-w-6xl space-y-6">
        <section className="rounded-2xl border border-indigo-500/20 bg-gradient-to-br from-indigo-950/60 via-slate-900 to-slate-900 p-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <span className="inline-block rounded-full bg-indigo-500/20 px-2.5 py-0.5 text-xs font-medium text-indigo-300">
                Welcome back{user?.full_name ? `, ${user.full_name}` : ""}
              </span>
              <h2 className="mt-2 text-2xl font-bold text-white">
                Podcast Intelligence Workspace
              </h2>
              <p className="mt-1.5 max-w-2xl text-sm text-slate-300">
                Monitor YouTube channels and RSS podcast feeds, discover new episodes, and
                track your processing queue.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Link
                to="/feeds"
                className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 transition hover:bg-slate-800"
              >
                <Rss className="h-3.5 w-3.5" />
                Manage RSS Feeds
              </Link>
              <Link
                to="/channels"
                className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-indigo-500"
              >
                <Search className="h-3.5 w-3.5" />
                Discover Channels
              </Link>
            </div>
          </div>
        </section>

        {loading ? (
          <LoadingState message="Loading your workspace..." />
        ) : error ? (
          <ErrorState message={error} onRetry={() => void loadDashboard()} />
        ) : (
          <>
            <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <Activity className="h-4 w-4 text-indigo-400" />
                  <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
                    Monitoring &amp; Queue Status
                  </h3>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {monitoring && (
                    <button
                      type="button"
                      disabled={togglingAutomation}
                      onClick={() => void handleToggleAutomation()}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800 disabled:opacity-60"
                    >
                      {togglingAutomation ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : monitoring.automation_paused || !monitoring.scheduler_running ? (
                        <Play className="h-3.5 w-3.5 text-emerald-400" />
                      ) : (
                        <Pause className="h-3.5 w-3.5 text-amber-300" />
                      )}
                      {monitoring.automation_paused || !monitoring.scheduler_running
                        ? "Resume Automation"
                        : "Pause Automation"}
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={checking}
                    onClick={() => void handleManualCheck()}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-indigo-500 disabled:opacity-60"
                  >
                    {checking ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Play className="h-3.5 w-3.5" />
                    )}
                    {checking ? "Checking..." : "Run Manual Check"}
                  </button>
                  <button
                    type="button"
                    onClick={() => void loadDashboard(true)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    Refresh
                  </button>
                </div>
              </div>

              {monitoring && (
                <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                  <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
                    <p className="text-[11px] text-slate-400">Automatic Monitoring</p>
                    <p
                      className={`mt-1 text-sm font-semibold ${
                        monitoring.scheduler_running && !monitoring.automation_paused
                          ? "text-emerald-400"
                          : "text-amber-300"
                      }`}
                    >
                      {!monitoring.monitoring_enabled
                        ? "Disabled"
                        : monitoring.automation_paused
                          ? "Paused"
                          : monitoring.scheduler_running
                            ? "Enabled"
                            : "Stopped"}
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
                    <p className="text-[11px] text-slate-400">Configured Interval</p>
                    <p className="mt-1 text-sm font-semibold text-white">
                      Every {monitoring.monitoring_interval_hours} hours
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
                    <p className="text-[11px] text-slate-400">AI Analysis</p>
                    <p
                      className={`mt-1 text-sm font-semibold ${
                        monitoring.ai_analysis_enabled ? "text-emerald-400" : "text-amber-300"
                      }`}
                    >
                      {monitoring.ai_analysis_enabled ? "Active" : "Paused"}
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
                    <p className="text-[11px] text-slate-400">RSS Feeds / Channels</p>
                    <p className="mt-1 text-sm font-semibold text-white">
                      {monitoring.followed_feeds_count} feeds · {monitoring.followed_channels_count} YT
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
                    <p className="text-[11px] text-slate-400">Queued / Processing</p>
                    <p className="mt-1 text-sm font-semibold text-indigo-300">
                      {monitoring.queued_jobs_count ?? monitoring.pending_jobs_count} queued ·{" "}
                      {monitoring.processing_jobs_count ?? 0} active
                    </p>
                  </div>
                </div>
              )}

              {monitoring && (
                <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                  <div className="rounded-xl border border-slate-800 bg-slate-950/40 px-3.5 py-2.5 text-xs">
                    <span className="text-slate-400">Discovered: </span>
                    <strong className="text-slate-200">{monitoring.discovered_jobs_count ?? 0}</strong>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950/40 px-3.5 py-2.5 text-xs">
                    <span className="text-slate-400">Completed Transcripts: </span>
                    <strong className="text-emerald-400">
                      {monitoring.completed_transcripts_count ?? 0}
                    </strong>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950/40 px-3.5 py-2.5 text-xs">
                    <span className="text-slate-400">AI Analysis Pending: </span>
                    <strong className="text-indigo-300">
                      {monitoring.ai_analysis_pending_count ?? 0}
                    </strong>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950/40 px-3.5 py-2.5 text-xs">
                    <span className="text-slate-400">Transcript Unavailable: </span>
                    <strong className="text-amber-300">
                      {monitoring.transcript_unavailable_count ?? 0}
                    </strong>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950/40 px-3.5 py-2.5 text-xs">
                    <span className="text-slate-400">Failed Jobs: </span>
                    <strong className="text-rose-300">{monitoring.failed_jobs_count ?? 0}</strong>
                  </div>
                </div>
              )}

              {monitoring?.currently_processing_episode_title && (
                <p className="mt-3 text-xs text-indigo-300">
                  Currently processing:{" "}
                  <strong className="text-white">
                    {monitoring.currently_processing_episode_title}
                  </strong>
                </p>
              )}

              {monitoring && (
                <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-xs text-slate-500">
                  <span>
                    Last check:{" "}
                    {monitoring.last_checked_at
                      ? new Date(monitoring.last_checked_at).toLocaleString()
                      : "Not run yet"}
                  </span>
                  <span>
                    Next scheduled check:{" "}
                    {monitoring.next_scheduled_check_at
                      ? new Date(monitoring.next_scheduled_check_at).toLocaleString()
                      : monitoring.automation_paused
                        ? "Paused"
                        : "Not scheduled"}
                  </span>
                </div>
              )}

              {checkError && (
                <div className="mt-3 rounded-lg border border-rose-500/30 bg-rose-950/40 p-3 text-xs text-rose-200">
                  {checkError}
                </div>
              )}

              {checkSummary && (
                <div className="mt-3 rounded-lg border border-indigo-500/30 bg-indigo-950/30 p-3 text-xs text-indigo-200">
                  Checked {checkSummary.checked_channels} channel(s) and {checkSummary.checked_feeds}{" "}
                  RSS feed(s). Discovered {checkSummary.new_episodes} new episode(s) and created{" "}
                  {checkSummary.new_jobs} pending job(s).
                  {checkSummary.skipped_sources.length > 0 && (
                    <span className="mt-1 block text-amber-300">
                      Skipped: {checkSummary.skipped_sources.join(" | ")}
                    </span>
                  )}
                </div>
              )}
            </section>

            <section>
              <div className="mb-3 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-indigo-400" />
                  <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
                    Recommended for You
                  </h3>
                </div>
                <Link
                  to="/recommendations"
                  className="text-xs font-medium text-indigo-400 hover:text-indigo-300"
                >
                  View all →
                </Link>
              </div>
              {recommendations.length === 0 ? (
                <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 text-xs text-slate-400">
                  No personalized episode recommendations yet. Select interests in{" "}
                  <Link to="/settings" className="text-indigo-400 hover:underline">
                    Settings
                  </Link>{" "}
                  and process episodes to see ranked recommendations.
                </div>
              ) : (
                <div className="grid gap-3 md:grid-cols-2">
                  {recommendations.map((rec) => (
                    <div
                      key={rec.id}
                      className="rounded-xl border border-slate-800 bg-slate-900/60 p-4"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="text-xs text-slate-400">{rec.source_name}</p>
                          <h4 className="mt-0.5 text-sm font-semibold text-white line-clamp-2">
                            {rec.episode_title}
                          </h4>
                        </div>
                        <span className="shrink-0 rounded-full bg-indigo-500/20 px-2.5 py-0.5 text-xs font-semibold text-indigo-300">
                          {Math.round(rec.relevance_score)}%
                        </span>
                      </div>
                      <p className="mt-2 text-xs text-slate-300 line-clamp-2">
                        {rec.recommendation_reason}
                      </p>
                      {rec.matched_interests.length > 0 && (
                        <div className="mt-2.5 flex flex-wrap gap-1.5">
                          {rec.matched_interests.slice(0, 3).map((tag) => (
                            <span
                              key={tag}
                              className="rounded-md bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300"
                            >
                              {tag}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section>
              <div className="mb-3 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Clock className="h-4 w-4 text-emerald-400" />
                  <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
                    Best Clips for You
                  </h3>
                </div>
                <span className="text-xs text-slate-500">
                  Timestamped from real transcripts
                </span>
              </div>
              {clips.length === 0 ? (
                <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 text-xs text-slate-400">
                  {recommendations.length === 0
                    ? "No recommended episodes yet. Once we find podcasts matching your interests, their best clips will appear here."
                    : "No relevant clips found in your recommended episodes yet."}
                </div>
              ) : (
                <div className="grid gap-3 md:grid-cols-2">
                  {clips.map((clip, idx) => (
                    <div
                      key={`${clip.episode_id}-${clip.start_seconds}-${idx}`}
                      className="rounded-xl border border-slate-800 bg-slate-900/60 p-4"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="text-xs text-slate-400">
                            {clip.source_name} · {formatClipTime(clip.start_seconds)}–
                            {formatClipTime(clip.end_seconds)}
                          </p>
                          <h4 className="mt-0.5 text-sm font-semibold text-white line-clamp-1">
                            {clip.clip_title}
                          </h4>
                        </div>
                        <span className="shrink-0 rounded-full bg-emerald-500/15 px-2 py-0.5 text-xs font-semibold text-emerald-300">
                          {Math.round(clip.relevance_score)}%
                        </span>
                      </div>
                      <p className="mt-2 text-xs text-slate-300 line-clamp-2">
                        {clip.what_you_will_learn}
                      </p>
                      <div className="mt-3 flex items-center justify-between gap-2">
                        <span className="rounded-md bg-indigo-500/15 px-2 py-0.5 text-[11px] font-medium text-indigo-300">
                          {clip.matched_interest}
                        </span>
                        <Link
                          to={`/episodes/${encodeURIComponent(clip.episode_id)}/play?t=${Math.max(0, Math.floor(clip.start_seconds))}&end=${Math.max(0, Math.floor(clip.end_seconds))}`}
                          className="inline-flex items-center gap-1 text-xs font-medium text-indigo-400 hover:text-indigo-300"
                        >
                          {clip.watch_url ? "Watch Clip →" : "Open Episode →"}
                        </Link>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section>
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
                  Recently Discovered Episodes
                </h3>
                <Link
                  to="/episodes"
                  className="text-xs font-medium text-indigo-400 hover:text-indigo-300"
                >
                  View all episodes
                </Link>
              </div>

              {episodes.length === 0 ? (
                <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-8 text-center">
                  <Headphones className="mx-auto h-7 w-7 text-slate-500" />
                  <p className="mt-2 text-sm text-slate-400">
                    No episodes discovered yet. Add an RSS feed or follow a YouTube channel.
                  </p>
                </div>
              ) : (
                <div className="grid gap-4 md:grid-cols-2">
                  {episodes.map((ep) => (
                    <div
                      key={ep.id}
                      className="flex flex-col justify-between gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4"
                    >
                      <div>
                        <div className="flex items-center gap-2">
                          <span
                            className={`rounded px-2 py-0.5 text-[10px] font-semibold uppercase ${
                              ep.source_type === "youtube"
                                ? "bg-rose-500/20 text-rose-300"
                                : "bg-amber-500/20 text-amber-300"
                            }`}
                          >
                            {ep.source_type}
                          </span>
                          <span className="truncate text-xs text-slate-400">{ep.source_name}</span>
                        </div>
                        <h4 className="mt-1.5 line-clamp-2 text-sm font-semibold text-white">
                          {ep.title}
                        </h4>
                      </div>
                      <div className="flex items-center justify-between border-t border-slate-800 pt-2.5 text-[11px] text-slate-500">
                        <span>
                          {ep.published_at
                            ? new Date(ep.published_at).toLocaleDateString()
                            : "Unknown date"}
                        </span>
                        {ep.media_url && (
                          <a
                            href={ep.media_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-indigo-400 hover:text-indigo-300"
                          >
                            Source <ExternalLink className="h-3 w-3" />
                          </a>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section>
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
                  Followed YouTube Channels ({channels.length})
                </h3>
                <Link
                  to="/channels"
                  className="text-xs font-medium text-indigo-400 hover:text-indigo-300"
                >
                  + Search YouTube
                </Link>
              </div>

              {channels.length === 0 ? (
                <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 text-center">
                  <Radio className="mx-auto h-7 w-7 text-slate-500" />
                  <p className="mt-2 text-sm text-slate-400">
                    No YouTube channels followed yet.
                  </p>
                </div>
              ) : (
                <div className="grid gap-4 md:grid-cols-2">
                  {channels.map((channel) => (
                    <ChannelCard
                      key={channel.id}
                      youtubeChannelId={channel.youtube_channel_id}
                      title={channel.title}
                      description={channel.description}
                      thumbnailUrl={channel.thumbnail_url}
                      subscriberCount={channel.subscriber_count}
                      isFollowed
                      busy={busyId === channel.youtube_channel_id}
                      onUnfollow={(id) => void handleUnfollow(id)}
                    />
                  ))}
                </div>
              )}
            </section>

            <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Tag className="h-4 w-4 text-indigo-400" />
                  <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
                    Your Interests
                  </h3>
                </div>
                <Link
                  to="/settings"
                  className="text-xs font-medium text-indigo-400 hover:text-indigo-300"
                >
                  Edit in Settings
                </Link>
              </div>
              {user && user.interests.length > 0 ? (
                <div className="mt-4 flex flex-wrap gap-2">
                  {user.interests.map((interest) => (
                    <span
                      key={interest.id}
                      className="rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3 py-1 text-xs font-medium text-indigo-200"
                    >
                      {interest.topic}
                    </span>
                  ))}
                </div>
              ) : (
                <p className="mt-3 text-sm text-slate-400">
                  No interests selected yet.{" "}
                  <Link to="/onboarding" className="text-indigo-400 hover:underline">
                    Select your interests
                  </Link>
                  .
                </p>
              )}
            </section>
          </>
        )}
      </div>
    </DashboardLayout>
  );
}
