import { Check, Loader2, Plus, Users, UserMinus } from "lucide-react";

interface ChannelCardProps {
  youtubeChannelId: string;
  title: string;
  description: string | null;
  thumbnailUrl: string | null;
  subscriberCount: number | null;
  isFollowed: boolean;
  busy?: boolean;
  onFollow?: (youtubeChannelId: string) => void;
  onUnfollow?: (youtubeChannelId: string) => void;
}

function formatSubscribers(count: number | null): string | null {
  if (count === null || count === undefined) return null;
  if (count >= 1_000_000) return `${(count / 1_000_000).toFixed(1)}M subscribers`;
  if (count >= 1_000) return `${(count / 1_000).toFixed(1)}K subscribers`;
  return `${count} subscribers`;
}

export function ChannelCard({
  youtubeChannelId,
  title,
  description,
  thumbnailUrl,
  subscriberCount,
  isFollowed,
  busy = false,
  onFollow,
  onUnfollow,
}: ChannelCardProps) {
  const formattedSubs = formatSubscribers(subscriberCount);

  return (
    <div className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/70 p-5 transition hover:border-slate-700">
      <div className="flex items-start gap-4">
        {thumbnailUrl ? (
          <img
            src={thumbnailUrl}
            alt={title}
            className="h-14 w-14 shrink-0 rounded-full border border-slate-700 object-cover"
          />
        ) : (
          <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full border border-slate-700 bg-indigo-600/20 text-lg font-bold text-indigo-300">
            {title.charAt(0).toUpperCase()}
          </div>
        )}

        <div className="min-w-0 flex-1">
          <h4 className="truncate text-base font-semibold text-white">{title}</h4>
          {formattedSubs && (
            <p className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-400">
              <Users className="h-3.5 w-3.5" />
              {formattedSubs}
            </p>
          )}
          {description && (
            <p className="mt-2 line-clamp-2 text-xs leading-relaxed text-slate-400">
              {description}
            </p>
          )}
        </div>
      </div>

      <div className="flex items-center justify-between border-t border-slate-800/80 pt-3">
        <span className="truncate text-[11px] text-slate-500">ID: {youtubeChannelId}</span>

        {isFollowed ? (
          <button
            type="button"
            disabled={busy}
            onClick={() => onUnfollow?.(youtubeChannelId)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-rose-500/50 hover:bg-rose-950/40 hover:text-rose-200 disabled:opacity-50"
          >
            {busy ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <UserMinus className="h-3.5 w-3.5" />
            )}
            Unfollow
          </button>
        ) : (
          <button
            type="button"
            disabled={busy}
            onClick={() => onFollow?.(youtubeChannelId)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-indigo-500 disabled:opacity-50"
          >
            {busy ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Plus className="h-3.5 w-3.5" />
            )}
            Follow
          </button>
        )}
      </div>
    </div>
  );
}

export function FollowedBadge() {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
      <Check className="h-3 w-3" />
      Following
    </span>
  );
}
