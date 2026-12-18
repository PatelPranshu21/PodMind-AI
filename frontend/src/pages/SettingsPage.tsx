import { useEffect, useState } from "react";
import { Check, Loader2 } from "lucide-react";
import { DashboardLayout } from "../layouts/DashboardLayout";
import { LoadingState } from "../components/LoadingState";
import { ErrorState } from "../components/ErrorState";
import { useAuth } from "../context/AuthContext";
import {
  fetchInterestCategories,
  fetchMyInterests,
  updateMyInterests,
} from "../services/interestService";
import { extractApiErrorMessage } from "../services/api";

export function SettingsPage() {
  const { user, refreshUser } = useAuth();
  const [categories, setCategories] = useState<string[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const [cats, mine] = await Promise.all([
          fetchInterestCategories(),
          fetchMyInterests(),
        ]);
        if (!active) return;
        setCategories(cats);
        setSelected(new Set(mine.map((i) => i.topic)));
      } catch (err) {
        if (!active) return;
        setError(extractApiErrorMessage(err, "Failed to load your interests."));
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  const toggleCategory = (category: string) => {
    setSuccessMessage(null);
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(category)) {
        next.delete(category);
      } else {
        next.add(category);
      }
      return next;
    });
  };

  const handleSaveInterests = async () => {
    setSaving(true);
    setError(null);
    setSuccessMessage(null);
    try {
      await updateMyInterests(Array.from(selected));
      await refreshUser();
      setSuccessMessage("Your interests have been saved.");
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to save interests."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <DashboardLayout title="Settings">
      <div className="mx-auto max-w-3xl space-y-6">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
          <h2 className="text-lg font-semibold text-white">Account</h2>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <p className="text-xs text-slate-400">Full name</p>
              <p className="mt-1 text-sm font-medium text-white">
                {user?.full_name || "—"}
              </p>
            </div>
            <div>
              <p className="text-xs text-slate-400">Email</p>
              <p className="mt-1 text-sm font-medium text-white">{user?.email || "—"}</p>
            </div>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
          <h2 className="text-lg font-semibold text-white">Podcast Interests</h2>
          <p className="mt-1 text-sm text-slate-400">
            Select the topics you want PodMind AI to prioritize in future episode highlights
            and digests.
          </p>

          <div className="mt-5">
            {loading ? (
              <LoadingState message="Loading interests..." />
            ) : error && categories.length === 0 ? (
              <ErrorState message={error} />
            ) : (
              <>
                {error && (
                  <div className="mb-4 rounded-lg border border-rose-500/30 bg-rose-950/40 p-3 text-xs text-rose-200">
                    {error}
                  </div>
                )}

                {successMessage && (
                  <div className="mb-4 rounded-lg border border-emerald-500/30 bg-emerald-950/40 p-3 text-xs text-emerald-200">
                    {successMessage}
                  </div>
                )}

                <div className="flex flex-wrap gap-2.5">
                  {categories.map((category) => {
                    const isSelected = selected.has(category);
                    return (
                      <button
                        key={category}
                        type="button"
                        onClick={() => toggleCategory(category)}
                        className={`inline-flex items-center gap-2 rounded-full border px-3.5 py-1.5 text-xs font-medium transition ${
                          isSelected
                            ? "border-indigo-500 bg-indigo-600/25 text-indigo-200"
                            : "border-slate-700 bg-slate-950 text-slate-300 hover:border-slate-500 hover:text-white"
                        }`}
                      >
                        {isSelected && <Check className="h-3.5 w-3.5 text-indigo-400" />}
                        {category}
                      </button>
                    );
                  })}
                </div>

                <div className="mt-6 flex items-center justify-between border-t border-slate-800 pt-4">
                  <span className="text-xs text-slate-400">
                    {selected.size} {selected.size === 1 ? "interest" : "interests"} selected
                  </span>
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => void handleSaveInterests()}
                    className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-60"
                  >
                    {saving && <Loader2 className="h-4 w-4 animate-spin" />}
                    {saving ? "Saving..." : "Save interests"}
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
}
