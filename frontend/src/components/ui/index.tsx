import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";

interface PageHeaderProps {
  title: string;
  description?: string;
  actions?: ReactNode;
}

export function PageHeader({ title, description, actions }: PageHeaderProps) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <div className="min-w-0">
        <h2 className="text-xl font-bold tracking-tight text-white sm:text-2xl">{title}</h2>
        {description && <p className="mt-1 text-sm text-slate-400">{description}</p>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2.5">{actions}</div>}
    </div>
  );
}

interface MetricCardProps {
  label: string;
  value: string | number;
  sublabel?: string;
  icon?: LucideIcon;
  accent?: "indigo" | "emerald" | "amber" | "cyan";
}

const ACCENT_ICON_MAP = {
  indigo:
    "bg-gradient-to-br from-violet-500/25 to-indigo-500/20 text-violet-300 ring-1 ring-violet-400/25",
  cyan:
    "bg-gradient-to-br from-cyan-500/25 to-blue-500/20 text-cyan-300 ring-1 ring-cyan-400/25",
  emerald:
    "bg-gradient-to-br from-emerald-500/25 to-teal-500/20 text-emerald-300 ring-1 ring-emerald-400/25",
  amber:
    "bg-gradient-to-br from-amber-500/25 to-orange-500/20 text-amber-300 ring-1 ring-amber-400/25",
};

export function MetricCard({
  label,
  value,
  sublabel,
  icon: Icon,
  accent = "indigo",
}: MetricCardProps) {
  return (
    <div className="pm-card-interactive group relative overflow-hidden p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-medium tracking-wide text-slate-400">{label}</p>
          <p className="mt-2 text-2xl font-bold tabular-nums tracking-tight text-white">
            {value}
          </p>
          {sublabel && <p className="mt-1 truncate text-xs text-slate-400">{sublabel}</p>}
        </div>
        {Icon && (
          <div
            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl transition-transform duration-200 group-hover:scale-105 ${ACCENT_ICON_MAP[accent]}`}
          >
            <Icon className="h-4.5 w-4.5" />
          </div>
        )}
      </div>
    </div>
  );
}

interface StatusBadgeProps {
  enabled: boolean;
  enabledLabel?: string;
  disabledLabel?: string;
}

export function StatusBadge({
  enabled,
  enabledLabel = "Enabled",
  disabledLabel = "Not enabled",
}: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ring-1 ring-inset ${
        enabled
          ? "bg-emerald-500/15 text-emerald-300 ring-emerald-400/35 shadow-[0_0_14px_rgba(16,185,129,0.2)]"
          : "bg-rose-500/15 text-rose-300 ring-rose-400/35 shadow-[0_0_14px_rgba(244,63,94,0.18)]"
      }`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${
          enabled ? "bg-emerald-400 shadow-[0_0_6px_#34d399]" : "bg-rose-400"
        }`}
      />
      {enabled ? enabledLabel : disabledLabel}
    </span>
  );
}

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description: string;
  action?: ReactNode;
}

export function EmptyState({ icon: Icon, title, description, action }: EmptyStateProps) {
  return (
    <div className="pm-card flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-violet-500/20 to-cyan-500/15 text-cyan-300 ring-1 ring-violet-400/25">
        <Icon className="h-5 w-5" />
      </div>
      <h3 className="mt-4 text-sm font-semibold text-white">{title}</h3>
      <p className="mt-1.5 max-w-md text-xs leading-relaxed text-slate-400">{description}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function SkeletonCard({ lines = 3 }: { lines?: number }) {
  return (
    <div className="pm-card p-5">
      <div className="pm-skeleton h-4 w-1/3 rounded-lg" />
      <div className="mt-3.5 space-y-2.5">
        {Array.from({ length: lines }).map((_, idx) => (
          <div
            key={idx}
            className="pm-skeleton h-3 rounded-lg"
            style={{ width: `${Math.max(45, 92 - idx * 14)}%` }}
          />
        ))}
      </div>
    </div>
  );
}
