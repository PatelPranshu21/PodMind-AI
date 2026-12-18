import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import {
  MessageSquare,
  Plus,
  Trash2,
  Send,
  Loader2,
  Clock,
  ExternalLink,
  RotateCcw,
  Sparkles,
  User as UserIcon,
} from "lucide-react";
import {
  createConversation,
  deleteConversation,
  getConversationDetail,
  listEpisodeConversations,
  sendChatMessage,
} from "../services/chatService";
import { extractApiErrorMessage } from "../services/api";
import type { ChatMessage, Episode, PodcastConversation } from "../types/api";

interface AskPodcastPanelProps {
  episode: Episode;
  hasTranscript: boolean;
  onJumpToTranscript: () => void;
}

const SUGGESTED_QUESTIONS = [
  "Summarize the main ideas.",
  "What are the most important takeaways?",
  "Explain the technical concepts.",
  "What examples did the speaker give?",
];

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

export function AskPodcastPanel({
  episode,
  hasTranscript,
  onJumpToTranscript,
}: AskPodcastPanelProps) {
  const [conversations, setConversations] = useState<PodcastConversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [failedRetry, setFailedRetry] = useState<{
    tempId: string;
    question: string;
    convId: string;
  } | null>(null);

  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, sending, scrollToBottom]);

  const loadConversations = useCallback(async () => {
    setLoading(true);
    setError(null);
    setFailedRetry(null);
    try {
      const list = await listEpisodeConversations(episode.id);
      setConversations(list);
      if (list.length > 0) {
        const firstId = list[0].id;
        setActiveId(firstId);
        const detail = await getConversationDetail(firstId);
        setMessages(detail?.messages ?? []);
      } else {
        setActiveId(null);
        setMessages([]);
      }
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load conversations."));
    } finally {
      setLoading(false);
    }
  }, [episode.id]);

  useEffect(() => {
    if (hasTranscript) {
      void loadConversations();
    } else {
      setLoading(false);
    }
  }, [hasTranscript, loadConversations]);

  const handleSelectConversation = async (convId: string) => {
    setActiveId(convId);
    setError(null);
    setFailedRetry(null);
    try {
      const detail = await getConversationDetail(convId);
      setMessages(detail?.messages ?? []);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load messages."));
    }
  };

  const handleNewConversation = async () => {
    setError(null);
    setFailedRetry(null);
    try {
      const created = await createConversation(episode.id);
      if (created) {
        setConversations((prev) => [created, ...prev]);
        setActiveId(created.id);
        setMessages([]);
      }
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to start a new conversation."));
    }
  };

  const handleDeleteConversation = async (convId: string) => {
    setError(null);
    setFailedRetry(null);
    try {
      await deleteConversation(convId);
      const remaining = conversations.filter((c) => c.id !== convId);
      setConversations(remaining);
      if (activeId === convId) {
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

  const submitQuestion = async (
    rawQuestion: string,
    retryContext?: { tempId: string; convId: string }
  ) => {
    const trimmed = rawQuestion.trim();
    if (trimmed.length < 2 || sending) return;

    setSending(true);
    setError(null);
    setFailedRetry(null);

    const tempId = retryContext?.tempId ?? `temp-user-${Date.now()}`;
    if (!retryContext) {
      const optimisticMsg: ChatMessage = {
        id: tempId,
        conversation_id: activeId ?? "pending",
        role: "user",
        content: trimmed,
        citations: [],
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, optimisticMsg]);
      setQuestion("");
    }

    let targetConvId = retryContext?.convId ?? activeId;
    try {
      if (!targetConvId) {
        const created = await createConversation(episode.id, trimmed.slice(0, 80));
        if (!created) throw new Error("Unable to create conversation.");
        setConversations((prev) => [created, ...prev]);
        setActiveId(created.id);
        targetConvId = created.id;
      }

      const resp = await sendChatMessage(targetConvId, trimmed);
      if (resp) {
        setMessages((prev) => [
          ...prev.filter((m) => m.id !== tempId),
          resp.user_message,
          resp.assistant_message,
        ]);
      }
    } catch (err) {
      const rawMsg = extractApiErrorMessage(err, "Unable to generate an answer right now. Please try again later.");
      const isClientTimeout =
        typeof err === "object" &&
        err !== null &&
        "code" in err &&
        (err as { code?: string }).code === "ECONNABORTED";
      setError(
        isClientTimeout || /timeout of \d+ms exceeded/i.test(rawMsg)
          ? "The AI request took too long. Please retry."
          : rawMsg
      );
      if (targetConvId) {
        setFailedRetry({ tempId, question: trimmed, convId: targetConvId });
      }
    } finally {
      setSending(false);
    }
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void submitQuestion(question);
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void submitQuestion(question);
    }
  };

  if (!hasTranscript) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-8 text-center">
        <MessageSquare className="mx-auto h-7 w-7 text-slate-500" />
        <p className="mt-2 text-sm font-medium text-slate-200">Transcript required for Q&amp;A</p>
        <p className="mt-1 text-xs text-slate-400">
          Process this episode or upload a transcript (.txt, .srt, or .vtt) first so Ask the
          Podcast can answer questions grounded in this episode.
        </p>
      </div>
    );
  }

  return (
    <div className="flex h-[58vh] min-h-[360px] flex-col">
      <div className="mb-3 flex shrink-0 flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          {conversations.length > 0 && (
            <select
              value={activeId ?? ""}
              onChange={(e) => void handleSelectConversation(e.target.value)}
              className="max-w-[220px] rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200"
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
            disabled={sending}
            onClick={() => void handleNewConversation()}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700 disabled:opacity-50"
          >
            <Plus className="h-3.5 w-3.5" />
            New Chat
          </button>
          {activeId && (
            <button
              type="button"
              disabled={sending}
              onClick={() => void handleDeleteConversation(activeId)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-800 px-2.5 py-1.5 text-xs text-slate-400 hover:border-rose-500/40 hover:text-rose-300 disabled:opacity-50"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Delete
            </button>
          )}
        </div>
      </div>

      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto rounded-xl border border-slate-800/80 bg-slate-950/40 p-4">
        {loading ? (
          <div className="flex h-full items-center justify-center text-xs text-slate-400">
            <Loader2 className="mr-2 h-4 w-4 animate-spin text-indigo-400" />
            Loading conversation...
          </div>
        ) : messages.length === 0 && !sending ? (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <Sparkles className="h-7 w-7 text-indigo-400" />
            <p className="mt-2 text-sm font-medium text-slate-200">
              Ask anything about this episode
            </p>
            <p className="mt-1 max-w-md text-xs text-slate-400">
              Answers are grounded strictly in the stored transcript with timestamped citations.
            </p>
            <div className="mt-4 flex flex-wrap justify-center gap-2">
              {SUGGESTED_QUESTIONS.map((q) => (
                <button
                  key={q}
                  type="button"
                  disabled={sending}
                  onClick={() => void submitQuestion(q)}
                  className="rounded-full border border-indigo-500/30 bg-indigo-950/30 px-3 py-1.5 text-xs text-indigo-200 transition hover:bg-indigo-900/40 disabled:opacity-50"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <>
            {messages.map((msg) => {
              const isUser = msg.role === "user";
              return (
                <div
                  key={msg.id}
                  className={`flex items-end gap-2 ${isUser ? "justify-end" : "justify-start"}`}
                >
                  {!isUser && (
                    <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-indigo-600/25 text-indigo-300">
                      <Sparkles className="h-3.5 w-3.5" />
                    </div>
                  )}

                  <div
                    className={`max-w-[82%] rounded-2xl px-4 py-3 text-xs leading-relaxed shadow-sm ${
                      isUser
                        ? "rounded-br-sm bg-indigo-600 text-white"
                        : "rounded-bl-sm border border-slate-800 bg-slate-900 text-slate-200"
                    }`}
                  >
                    <p className="whitespace-pre-wrap">{msg.content}</p>

                    {!isUser && msg.citations.length > 0 && (
                      <div className="mt-2.5 flex flex-wrap gap-1.5 border-t border-slate-800 pt-2">
                        {msg.citations.map((cit) => {
                          const ytUrl = buildYouTubeUrl(episode.media_url, cit.start_time);
                          const label = formatTs(cit.start_time);
                          return ytUrl ? (
                            <a
                              key={cit.id}
                              href={ytUrl}
                              target="_blank"
                              rel="noreferrer"
                              title={cit.excerpt}
                              className="inline-flex items-center gap-1 rounded bg-indigo-600/20 px-2 py-0.5 text-[11px] font-medium text-indigo-300 hover:bg-indigo-600/30"
                            >
                              <Clock className="h-3 w-3" />
                              {label}
                              <ExternalLink className="h-2.5 w-2.5" />
                            </a>
                          ) : (
                            <button
                              key={cit.id}
                              type="button"
                              onClick={onJumpToTranscript}
                              title={cit.excerpt}
                              className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300 hover:bg-slate-700"
                            >
                              <Clock className="h-3 w-3" />
                              {label}
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  {isUser && (
                    <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-800 text-slate-300">
                      <UserIcon className="h-3.5 w-3.5" />
                    </div>
                  )}
                </div>
              );
            })}

            {sending && (
              <div className="flex items-end justify-start gap-2">
                <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-indigo-600/25 text-indigo-300">
                  <Sparkles className="h-3.5 w-3.5" />
                </div>
                <div className="inline-flex items-center gap-2 rounded-2xl rounded-bl-sm border border-slate-800 bg-slate-900 px-4 py-3 text-xs text-slate-300">
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-400" />
                  Searching transcript &amp; generating answer...
                </div>
              </div>
            )}

            {error && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-500/30 bg-rose-950/40 px-3.5 py-2.5 text-xs text-rose-200">
                <span>{error}</span>
                {failedRetry && (
                  <button
                    type="button"
                    disabled={sending}
                    onClick={() =>
                      void submitQuestion(failedRetry.question, {
                        tempId: failedRetry.tempId,
                        convId: failedRetry.convId,
                      })
                    }
                    className="inline-flex items-center gap-1 rounded-lg bg-rose-500/20 px-2.5 py-1 text-xs font-medium text-rose-100 hover:bg-rose-500/30 disabled:opacity-50"
                  >
                    <RotateCcw className="h-3 w-3" />
                    Retry
                  </button>
                )}
              </div>
            )}

            <div ref={messagesEndRef} />
          </>
        )}
      </div>

      <form onSubmit={handleSubmit} className="mt-3 flex shrink-0 items-end gap-2">
        <textarea
          rows={1}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={handleKeyDown}
          maxLength={1000}
          disabled={sending}
          placeholder="Ask a question... (Enter to send, Shift+Enter for new line)"
          className="max-h-28 min-h-[40px] flex-1 resize-none rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-xs text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none disabled:opacity-60"
        />
        <button
          type="submit"
          disabled={sending || question.trim().length < 2}
          className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-indigo-600 px-4 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
        >
          {sending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
          Send
        </button>
      </form>
    </div>
  );
}
