import { Link, useNavigate } from "react-router-dom";
import { Menu, LogIn, UserPlus, LogOut } from "lucide-react";
import { useAuth } from "../context/AuthContext";

interface NavbarProps {
  title: string;
  onMenuClick: () => void;
}

export function Navbar({ title, onMenuClick }: NavbarProps) {
  const { user, isAuthenticated, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  return (
    <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center justify-between border-b border-white/[0.07] bg-[#050814]/75 px-4 backdrop-blur-xl sm:px-6 lg:px-8">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onMenuClick}
          className="rounded-xl p-2 text-slate-400 hover:bg-white/[0.07] hover:text-white lg:hidden"
          aria-label="Open menu"
        >
          <Menu className="h-5 w-5" />
        </button>
        <h1 className="truncate text-base font-semibold tracking-tight text-white sm:text-lg">
          {title}
        </h1>
      </div>

      <div className="flex items-center gap-2.5">
        {isAuthenticated && user ? (
          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/[0.04] px-3.5 py-1.5 text-xs font-medium text-slate-200 transition hover:border-violet-400/40 hover:bg-violet-500/10 hover:text-white"
          >
            <LogOut className="h-3.5 w-3.5 text-violet-300" />
            <span>Sign out</span>
          </button>
        ) : (
          <>
            <Link to="/login" className="pm-btn-secondary py-1.5 text-xs">
              <LogIn className="h-3.5 w-3.5" />
              Sign in
            </Link>
            <Link to="/register" className="pm-btn-primary py-1.5 text-xs">
              <UserPlus className="h-3.5 w-3.5" />
              Register
            </Link>
          </>
        )}
      </div>
    </header>
  );
}
