import { useState, type FormEvent } from "react";
import { Search, ChevronLeft, ChevronRight, Radio } from "lucide-react";
import { DashboardLayout } from "../layouts/DashboardLayout";
import { ChannelCard } from "../components/ChannelCard";
import { LoadingState } from "../components/LoadingState";
import { ErrorState } from "../components/ErrorState";
import {
  followChannel,
  searchYouTubeChannels,
  unfollowChannel,
} from "../services/channelService";
import { extractApiErrorMessage } from "../services/api";
import { invalidateViewCache } from "../services/viewCache";
import type { YouTubeChannelSearchItem } from "../types/api";

export function ChannelsPage() {
  const [query, setQuery] = useState("");
  const [activeQuery, setActiveQuery] = useState("");
  const [results, setResults] = useState<YouTubeChannelSearchItem[]>([]);
  const [nextPageToken, setNextPageToken] = useState<string | null>(null);
  const [prevPageToken, setPrevPageToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [hasSearched, setHasSearched] = useState(false);

  const runSearch = async (searchQuery: string, pageToken?: string | null) => {
    const trimmed = searchQuery.trim();
    if (!trimmed) return;

    setLoading(true);
    setError(null);
    setActionError(null);
    setHasSearched(true);
    setActiveQuery(trimmed);

    try {
      const data = await searchYouTubeChannels(trimmed, pageToken);
      setResults(data.items);
      setNextPageToken(data.next_page_token);
      setPrevPageToken(data.prev_page_token);
    } catch (err) {
      setResults([]);
      setNextPageToken(null);
      setPrevPageToken(null);
      setError(
        extractApiErrorMessage(err, "Unable to search YouTube channels right now.")
      );
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void runSearch(query);
  };

  const handleFollow = async (youtubeChannelId: string) => {
    setBusyId(youtubeChannelId);
    setActionError(null);
    try {
      await followChannel(youtubeChannelId);
      setResults((prev) =>
        prev.map((item) =>
          item.youtube_channel_id === youtubeChannelId
            ? { ...item, is_followed: true }
            : item
        )
      );
    } catch (err) {
      setActionError(extractApiErrorMessage(err, "Could not follow this channel."));
    } finally {
      setBusyId(null);
    }
  };

  const handleUnfollow = async (youtubeChannelId: string) => {
    const confirmed = window.confirm(
      "Unfollow this YouTube channel? Its episodes, recommendations, and clips will be removed from your library."
    );
    if (!confirmed) return;

    setBusyId(youtubeChannelId);
    setActionError(null);
    try {
      await unfollowChannel(youtubeChannelId);
      setResults((prev) =>
        prev.map((item) =>
          item.youtube_channel_id === youtubeChannelId
            ? { ...item, is_followed: false }
            : item
        )
      );
      invalidateViewCache("dashboard:");
      invalidateViewCache("recs:");
    } catch (err) {
      setActionError(extractApiErrorMessage(err, "Could not unfollow this channel."));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <DashboardLayout title="Discover YouTube Channels">
      <div className="mx-auto max-w-6xl space-y-6">
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
          <h2 className="text-lg font-semibold text-white">Search YouTube Podcast Channels</h2>
          <p className="mt-1 text-sm text-slate-400">
            Search live YouTube channels via the YouTube Data API v3 and follow the ones you
            want PodMind AI to track.
          </p>

          <form onSubmit={handleSubmit} className="mt-4 flex flex-col gap-3 sm:flex-row">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search by channel name (e.g., Lex Fridman, Huberman Lab, Y Combinator)..."
                className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2.5 pl-10 pr-4 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={loading || !query.trim()}
              className="rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
            >
              Search
            </button>
          </form>
        </section>

        {actionError && (
          <ErrorState title="Channel action failed" message={actionError} />
        )}

        {loading ? (
          <LoadingState message={`Searching YouTube for "${activeQuery}"...`} />
        ) : error ? (
          <ErrorState
            title="YouTube search unavailable"
            message={error}
            onRetry={() => void runSearch(activeQuery)}
          />
        ) : hasSearched && results.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-10 text-center">
            <Radio className="mx-auto h-8 w-8 text-slate-500" />
            <h3 className="mt-3 text-base font-semibold text-white">No channels found</h3>
            <p className="mt-1 text-sm text-slate-400">
              No YouTube channels matched &ldquo;{activeQuery}&rdquo;. Try a different search term.
            </p>
          </div>
        ) : results.length > 0 ? (
          <section className="space-y-4">
            <div className="grid gap-4 md:grid-cols-2">
              {results.map((channel) => (
                <ChannelCard
                  key={channel.youtube_channel_id}
                  youtubeChannelId={channel.youtube_channel_id}
                  title={channel.title}
                  description={channel.description}
                  thumbnailUrl={channel.thumbnail_url}
                  subscriberCount={channel.subscriber_count}
                  isFollowed={channel.is_followed}
                  busy={busyId === channel.youtube_channel_id}
                  onFollow={(id) => void handleFollow(id)}
                  onUnfollow={(id) => void handleUnfollow(id)}
                />
              ))}
            </div>

            {(prevPageToken || nextPageToken) && (
              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  disabled={!prevPageToken || loading}
                  onClick={() => void runSearch(activeQuery, prevPageToken)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800 disabled:opacity-40"
                >
                  <ChevronLeft className="h-4 w-4" />
                  Previous
                </button>
                <button
                  type="button"
                  disabled={!nextPageToken || loading}
                  onClick={() => void runSearch(activeQuery, nextPageToken)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800 disabled:opacity-40"
                >
                  Next
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            )}
          </section>
        ) : null}
      </div>
    </DashboardLayout>
  );
}
