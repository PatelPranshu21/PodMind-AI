import { NavLink, Link } from "react-router-dom";
import {
  LayoutDashboard,
  Settings,
  Radio,
  Sparkles,
  Mail,
  Search,
  Headphones,
  Rss,
  Layers,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

interface SidebarProps {
  isOpen: boolean;
  onClose: () => void;
}

const navSections = [
  {
    label: "Intelligence",
    items: [
      { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
      { to: "/recommendations", label: "Recommendations", icon: Sparkles },
      { to: "/cross-search", label: "Cross-Podcast Search", icon: Layers },
      { to: "/episodes", label: "Episodes", icon: Headphones },
    ],
  },
  {
    label: "Sources",
    items: [
      { to: "/feeds", label: "RSS Feeds", icon: Rss },
      { to: "/channels", label: "Discover Channels", icon: Search },
    ],
  },
  {
    label: "Preferences",
    items: [
      { to: "/email-preferences", label: "Email Digests", icon: Mail },
      { to: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

export function Sidebar({ isOpen, onClose }: SidebarProps) {
  const { user } = useAuth();
  const initials = (user?.full_name || user?.email || "PM")
    .split(/[\s@]+/)
    .slice(0, 2)
    .map((s) => s[0]?.toUpperCase() || "")
    .join("");

  return (
    <>
      {isOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/70 backdrop-blur-sm lg:hidden"
          onClick={onClose}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex h-dvh w-64 shrink-0 flex-col overflow-hidden border-r border-white/[0.08] bg-[#070b1a]/90 backdrop-blur-xl transition-transform duration-200 lg:static lg:translate-x-0 ${
          isOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 shrink-0 items-center justify-between border-b border-white/[0.07] px-5">
          <Link to="/dashboard" className="group flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-violet-600 via-indigo-600 to-cyan-500 text-white shadow-[0_0_20px_rgba(124,58,237,0.45)] transition-transform duration-200 group-hover:scale-105">
              <Radio className="h-4 w-4" />
            </div>
            <div>
              <span className="text-sm font-bold tracking-tight text-white">PodMind AI</span>
              <span className="block bg-gradient-to-r from-violet-400 to-cyan-400 bg-clip-text text-[10px] font-semibold uppercase tracking-widest text-transparent">
                Podcast Intelligence
              </span>
            </div>
          </Link>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-white/[0.07] hover:text-white lg:hidden"
            aria-label="Close sidebar"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-5">
          {navSections.map((section) => (
            <div key={section.label}>
              <p className="mb-2 px-3 text-[10.5px] font-semibold uppercase tracking-widest text-slate-500">
                {section.label}
              </p>
              <ul className="space-y-1">
                {section.items.map(({ to, label, icon: Icon }) => (
                  <li key={to}>
                    <NavLink
                      to={to}
                      onClick={onClose}
                      className={({ isActive }) =>
                        `group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-[13.5px] font-medium transition-all duration-150 ${
                          isActive
                            ? "bg-gradient-to-r from-violet-600/25 via-indigo-600/15 to-cyan-500/10 text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.08)] ring-1 ring-inset ring-violet-400/30"
                            : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-100"
                        }`
                      }
                    >
                      {({ isActive }) => (
                        <>
                          {isActive && (
                            <span className="absolute left-0 top-1/2 h-5 w-1 -translate-y-1/2 rounded-r-full bg-gradient-to-b from-violet-400 to-cyan-400 shadow-[0_0_10px_rgba(34,211,238,0.8)]" />
                          )}
                          <Icon
                            className={`h-4 w-4 shrink-0 transition-transform duration-150 group-hover:scale-110 ${
                              isActive
                                ? "text-cyan-300"
                                : "text-slate-500 group-hover:text-violet-300"
                            }`}
                          />
                          <span className="truncate">{label}</span>
                        </>
                      )}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>

        <div className="shrink-0 border-t border-white/[0.07] p-3.5">
          {user ? (
            <Link
              to="/settings"
              onClick={onClose}
              className="flex items-center gap-3 rounded-xl border border-white/[0.07] bg-white/[0.03] p-2.5 transition hover:border-violet-400/30 hover:bg-violet-500/10"
            >
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-violet-600/40 to-cyan-500/30 text-xs font-bold text-white ring-1 ring-violet-400/30">
                {initials}
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-semibold text-white">
                  {user.full_name || "PodMind Member"}
                </p>
                <p className="truncate text-[11px] text-slate-400">{user.email}</p>
              </div>
            </Link>
          ) : (
            <div className="rounded-xl border border-white/[0.07] bg-white/[0.03] p-3 text-xs text-slate-400">
              <p className="font-semibold text-white">PodMind AI</p>
              <p className="mt-0.5 text-[11px] text-slate-400">
                AI-powered podcast intelligence.
              </p>
            </div>
          )}
        </div>
      </aside>
    </>
  );
}
