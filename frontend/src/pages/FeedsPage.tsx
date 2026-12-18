import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Rss, Trash2, Plus, Loader2 } from "lucide-react";
import { DashboardLayout } from "../layouts/DashboardLayout";
import { LoadingState } from "../components/LoadingState";
import { ErrorState } from "../components/ErrorState";
import {
  addPodcastFeed,
  deletePodcastFeed,
  fetchMyFeeds,
} from "../services/discoveryService";
import { extractApiErrorMessage } from "../services/api";
import { invalidateViewCache } from "../services/viewCache";
import type { PodcastFeed } from "../types/api";

export function FeedsPage() {
  const [feedUrl, setFeedUrl] = useState("");
  const [feeds, setFeeds] = useState<PodcastFeed[]>([]);
  const [loading, setLoading] = useState(true);
  const [adding, setAdding] = useState(false);
  const [removingId, setRemovingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchMyFeeds(1, 50);
      setFeeds(data.items);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load podcast feeds."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleAdd = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!feedUrl.trim()) return;
    setAdding(true);
    setActionError(null);
    try {
      const created = await addPodcastFeed(feedUrl.trim());
      setFeeds((prev) => [created, ...prev]);
      setFeedUrl("");
    } catch (err) {
      setActionError(extractApiErrorMessage(err, "Unable to add this RSS feed."));
    } finally {
      setAdding(false);
    }
  };

  const handleRemove = async (feedId: string) => {
    const confirmed = window.confirm(
      "Remove this RSS feed? Its episodes, recommendations, and clips will be removed from your library."
    );
    if (!confirmed) return;

    setRemovingId(feedId);
    setActionError(null);
    try {
      await deletePodcastFeed(feedId);
      setFeeds((prev) => prev.filter((f) => f.id !== feedId));
      invalidateViewCache("dashboard:");
      invalidateViewCache("recs:");
    } catch (err) {
      setActionError(extractApiErrorMessage(err, "Unable to remove this RSS feed."));
    } finally {
      setRemovingId(null);
    }
  };

  return (
    <DashboardLayout title="Podcast RSS Feeds">
      <div className="mx-auto max-w-5xl space-y-6">
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
          <h2 className="text-lg font-semibold text-white">Add Podcast RSS Feed</h2>
          <p className="mt-1 text-sm text-slate-400">
            Enter a public HTTP/HTTPS podcast RSS or Atom feed URL to monitor new episodes.
          </p>

          <form onSubmit={handleAdd} className="mt-4 flex flex-col gap-3 sm:flex-row">
            <input
              type="url"
              required
              value={feedUrl}
              onChange={(e) => setFeedUrl(e.target.value)}
              placeholder="https://example.com/podcast/feed.xml"
              className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={adding || !feedUrl.trim()}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
            >
              {adding ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
              {adding ? "Adding..." : "Add Feed"}
            </button>
          </form>
        </section>

        {actionError && <ErrorState title="Feed action failed" message={actionError} />}

        {loading ? (
          <LoadingState message="Loading followed RSS feeds..." />
        ) : error ? (
          <ErrorState message={error} onRetry={() => void load()} />
        ) : feeds.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-10 text-center">
            <Rss className="mx-auto h-8 w-8 text-slate-500" />
            <h3 className="mt-3 text-base font-semibold text-white">No RSS feeds followed yet</h3>
            <p className="mt-1 text-sm text-slate-400">
              Add your first podcast RSS feed URL above to start discovering episodes.
            </p>
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {feeds.map((feed) => (
              <div
                key={feed.id}
                className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
              >
                <div className="flex items-start gap-3">
                  {feed.image_url ? (
                    <img
                      src={feed.image_url}
                      alt={feed.title}
                      className="h-12 w-12 shrink-0 rounded-xl border border-slate-700 object-cover"
                    />
                  ) : (
                    <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border border-slate-700 bg-amber-500/15 text-amber-400">
                      <Rss className="h-5 w-5" />
                    </div>
                  )}
                  <div className="min-w-0 flex-1">
                    <h4 className="truncate text-base font-semibold text-white">{feed.title}</h4>
                    <p className="mt-0.5 truncate text-xs text-slate-500">{feed.feed_url}</p>
                    {feed.description && (
                      <p className="mt-1.5 line-clamp-2 text-xs text-slate-400">
                        {feed.description}
                      </p>
                    )}
                  </div>
                </div>

                <div className="flex items-center justify-between border-t border-slate-800 pt-3 text-xs text-slate-400">
                  <span>
                    Status: <strong className="text-slate-200">{feed.status}</strong>
                  </span>
                  <button
                    type="button"
                    disabled={removingId === feed.id}
                    onClick={() => void handleRemove(feed.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-2.5 py-1 text-xs font-medium text-slate-300 transition hover:border-rose-500/50 hover:bg-rose-950/40 hover:text-rose-200 disabled:opacity-50"
                  >
                    {removingId === feed.id ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Trash2 className="h-3.5 w-3.5" />
                    )}
                    Remove
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </DashboardLayout>
  );
}
