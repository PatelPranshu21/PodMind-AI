import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  Search,
  Plus,
  Trash2,
  Loader2,
  Clock,
  ExternalLink,
  Layers,
  AlertCircle,
} from "lucide-react";
import { DashboardLayout } from "../layouts/DashboardLayout";
import { LoadingState } from "../components/LoadingState";
import { ErrorState } from "../components/ErrorState";
import {
  askCrossPodcastQuestion,
  createCrossConversation,
  deleteCrossConversation,
  getCrossConversationDetail,
  listCrossConversations,
} from "../services/crossPodcastService";
import { extractApiErrorMessage } from "../services/api";
import type {
  CrossPodcastConversation,
  CrossPodcastMessage,
} from "../types/api";

function formatTs(sec: number | null): string {
  if (sec === null || sec === undefined) return "Transcript";
  const total = Math.max(0, Math.floor(sec));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return h > 0
    ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
    : `${m}:${String(s).padStart(2, "0")}`;
}

function buildYouTubeUrl(mediaUrl: string | null, startSec: number | null): string | null {
  if (!mediaUrl || startSec === null || startSec === undefined) return null;
  if (!mediaUrl.includes("youtube.com") && !mediaUrl.includes("youtu.be")) return null;
  const sep = mediaUrl.includes("?") ? "&" : "?";
  return `${mediaUrl}${sep}t=${Math.floor(startSec)}s`;
}

export function CrossPodcastSearchPage() {
  const [conversations, setConversations] = useState<CrossPodcastConversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<CrossPodcastMessage[]>([]);
  const [query, setQuery] = useState("");
  const [sourceFilter, setSourceFilter] = useState<"" | "youtube" | "rss">("");
  const [loading, setLoading] = useState(true);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadConversations = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await listCrossConversations();
      setConversations(list);
      if (list.length > 0) {
        setActiveId(list[0].id);
        const detail = await getCrossConversationDetail(list[0].id);
        setMessages(detail?.messages ?? []);
      }
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load cross-podcast searches."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadConversations();
  }, [loadConversations]);

  const handleSelectConversation = async (id: string) => {
    setActiveId(id);
    setError(null);
    try {
      const detail = await getCrossConversationDetail(id);
      setMessages(detail?.messages ?? []);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load conversation."));
    }
  };

  const handleNewConversation = async () => {
    setError(null);
    try {
      const created = await createCrossConversation("New Cross-Podcast Search");
      if (created) {
        setConversations((prev) => [created, ...prev]);
        setActiveId(created.id);
        setMessages([]);
      }
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to create conversation."));
    }
  };

  const handleDeleteConversation = async (id: string) => {
    setError(null);
    try {
      await deleteCrossConversation(id);
      const remaining = conversations.filter((c) => c.id !== id);
      setConversations(remaining);
      if (activeId === id) {
        if (remaining.length > 0) {
          await handleSelectConversation(remaining[0].id);
        } else {
          setActiveId(null);
          setMessages([]);
        }
      }
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to delete conversation."));
    }
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = query.trim();
    if (trimmed.length < 2 || searching) return;
    setSearching(true);
    setError(null);
    try {
      let targetId = activeId;
      if (!targetId) {
        const created = await createCrossConversation(trimmed.slice(0, 80));
        if (!created) throw new Error("Unable to create conversation.");
        setConversations((prev) => [created, ...prev]);
        setActiveId(created.id);
        targetId = created.id;
      }
      const resp = await askCrossPodcastQuestion(targetId, {
        query: trimmed,
        ...(sourceFilter ? { source_type: sourceFilter } : {}),
      });
      if (resp) {
        setMessages((prev) => [...prev, resp.user_message, resp.assistant_message]);
        setQuery("");
      }
    } catch (err) {
      setError(extractApiErrorMessage(err, "Cross-podcast search failed."));
    } finally {
      setSearching(false);
    }
  };

  return (
    <DashboardLayout title="Cross-Podcast Search & Comparison">
      <div className="mx-auto max-w-6xl space-y-6">
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold text-white">
                Search &amp; Compare Across Podcasts
              </h2>
              <p className="mt-1 text-xs text-slate-400">
                Ask a question across all of your processed episodes to compare perspectives with
                timestamped evidence.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {conversations.length > 0 && (
                <select
                  value={activeId ?? ""}
                  onChange={(e) => void handleSelectConversation(e.target.value)}
                  className="max-w-[200px] rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200"
                >
                  {conversations.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.title}
                    </option>
                  ))}
                </select>
              )}
              <button
                type="button"
                onClick={() => void handleNewConversation()}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
              >
                <Plus className="h-3.5 w-3.5" />
                New Search
              </button>
              {activeId && (
                <button
                  type="button"
                  onClick={() => void handleDeleteConversation(activeId)}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-800 px-2.5 py-1.5 text-xs text-slate-400 hover:border-rose-500/40 hover:text-rose-300"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>

          <form onSubmit={handleSubmit} className="mt-4 flex flex-col gap-3 sm:flex-row">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                maxLength={1000}
                placeholder='e.g., "Compare how different speakers explain RAG and fine-tuning"'
                className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2.5 pl-10 pr-4 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
              />
            </div>
            <select
              value={sourceFilter}
              onChange={(e) => setSourceFilter(e.target.value as "" | "youtube" | "rss")}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200"
            >
              <option value="">All Sources</option>
              <option value="youtube">YouTube Only</option>
              <option value="rss">RSS Only</option>
            </select>
            <button
              type="submit"
              disabled={searching || query.trim().length < 2}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
            >
              {searching ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
              Compare
            </button>
          </form>
        </section>

        {error && <ErrorState message={error} />}

        {loading ? (
          <LoadingState message="Loading cross-podcast search history..." />
        ) : messages.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-10 text-center">
            <Layers className="mx-auto h-8 w-8 text-indigo-400" />
            <h3 className="mt-3 text-base font-semibold text-white">
              Ask across multiple podcast episodes
            </h3>
            <p className="mt-1 text-sm text-slate-400">
              Submit a topic or comparison question above to synthesize insights from your
              processed episodes.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {messages.map((msg) =>
              msg.role === "user" ? (
                <div
                  key={msg.id}
                  className="rounded-xl border border-indigo-500/30 bg-indigo-950/30 px-4 py-3 text-sm font-medium text-indigo-100"
                >
                  {msg.content}
                </div>
              ) : (
                <div
                  key={msg.id}
                  className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/70 p-6"
                >
                  {msg.single_episode_only && (
                    <div className="flex items-center gap-2 rounded-lg border border-amber-500/30 bg-amber-950/30 px-3 py-2 text-xs text-amber-200">
                      <AlertCircle className="h-4 w-4 shrink-0 text-amber-400" />
                      Only one episode matched this query; multi-episode comparison requires
                      relevant evidence across at least two episodes.
                    </div>
                  )}

                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wider text-indigo-400">
                      AI Summary
                    </h4>
                    <p className="mt-1.5 whitespace-pre-wrap text-sm leading-relaxed text-slate-200">
                      {msg.content}
                    </p>
                  </div>

                  {msg.common_ideas.length > 0 && (
                    <div>
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-emerald-400">
                        Common Ideas
                      </h4>
                      <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs text-slate-300">
                        {msg.common_ideas.map((idea, idx) => (
                          <li key={idx}>{idea}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {msg.different_perspectives.length > 0 && (
                    <div>
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-amber-400">
                        Different Perspectives
                      </h4>
                      <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs text-slate-300">
                        {msg.different_perspectives.map((p, idx) => (
                          <li key={idx}>{p}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {msg.practical_takeaways.length > 0 && (
                    <div>
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                        Practical Takeaways
                      </h4>
                      <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs text-slate-300">
                        {msg.practical_takeaways.map((t, idx) => (
                          <li key={idx}>{t}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {msg.citations.length > 0 && (
                    <div className="border-t border-slate-800 pt-4">
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                        Podcast Sources ({msg.citations.length})
                      </h4>
                      <div className="mt-2.5 grid gap-3 md:grid-cols-2">
                        {msg.citations.map((cit, idx) => {
                          const ytUrl = buildYouTubeUrl(cit.media_url, cit.start_time);
                          return (
                            <div
                              key={cit.id ?? idx}
                              className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 text-xs"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="truncate font-semibold text-indigo-300">
                                  {cit.source_name}
                                </span>
                                {ytUrl ? (
                                  <a
                                    href={ytUrl}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="inline-flex shrink-0 items-center gap-1 rounded bg-indigo-600/20 px-2 py-0.5 text-[11px] font-medium text-indigo-300 hover:bg-indigo-600/30"
                                  >
                                    <Clock className="h-3 w-3" />
                                    {formatTs(cit.start_time)}
                                    <ExternalLink className="h-2.5 w-2.5" />
                                  </a>
                                ) : (
                                  <span className="inline-flex shrink-0 items-center gap-1 text-[11px] text-slate-500">
                                    <Clock className="h-3 w-3" />
                                    {formatTs(cit.start_time)}
                                  </span>
                                )}
                              </div>
                              <p className="mt-1 font-medium text-white">{cit.episode_title}</p>
                              <p className="mt-1 line-clamp-2 italic text-slate-400">
                                &ldquo;{cit.excerpt}&rdquo;
                              </p>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>
              )
            )}
          </div>
        )}
      </div>
    </DashboardLayout>
  );
}
