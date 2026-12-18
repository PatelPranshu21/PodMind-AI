import { NavLink } from "react-router-dom";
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

interface SidebarProps {
  isOpen: boolean;
  onClose: () => void;
}

const navItems = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/recommendations", label: "Recommendations", icon: Sparkles },
  { to: "/cross-search", label: "Cross-Podcast Search", icon: Layers },
  { to: "/episodes", label: "Episodes", icon: Headphones },
  { to: "/feeds", label: "RSS Feeds", icon: Rss },
  { to: "/channels", label: "Discover Channels", icon: Search },
  { to: "/email-preferences", label: "Email Digests", icon: Mail },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function Sidebar({ isOpen, onClose }: SidebarProps) {
  return (
    <>
      {isOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-950/70 backdrop-blur-sm lg:hidden"
          onClick={onClose}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex h-dvh w-64 shrink-0 flex-col overflow-hidden border-r border-slate-800 bg-slate-900 transition-transform duration-200 lg:static lg:translate-x-0 ${
          isOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 shrink-0 items-center justify-between border-b border-slate-800 px-5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Radio className="h-4 w-4" />
            </div>
            <div>
              <span className="text-sm font-bold tracking-tight text-white">PodMind AI</span>
              <span className="block text-[10px] font-medium uppercase tracking-wider text-indigo-400">
                Podcast Intelligence
              </span>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
            aria-label="Close sidebar"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-5">
          <p className="mb-2 px-3 text-xs font-semibold uppercase tracking-wider text-slate-500">
            Navigation
          </p>
          <ul className="space-y-1">
            {navItems.map(({ to, label, icon: Icon }) => (
              <li key={to}>
                <NavLink
                  to={to}
                  onClick={onClose}
                  className={({ isActive }) =>
                    `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
                      isActive
                        ? "bg-indigo-600/20 text-indigo-300"
                        : "text-slate-300 hover:bg-slate-800 hover:text-white"
                    }`
                  }
                >
                  <Icon className="h-4 w-4" />
                  {label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>

        <div className="shrink-0 border-t border-slate-800 p-4">
          <div className="rounded-lg bg-slate-800/70 p-3 text-xs text-slate-400">
            <p className="font-medium text-slate-200">PodMind AI</p>
            <p className="mt-1">
              AI-powered podcast discovery, highlights, recommendations, and Q&amp;A.
            </p>
          </div>
        </div>
      </aside>
    </>
  );
}
