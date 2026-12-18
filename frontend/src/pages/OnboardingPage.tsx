import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Check, Loader2, Radio, ArrowRight } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  fetchInterestCategories,
  fetchMyInterests,
  updateMyInterests,
} from "../services/interestService";
import { extractApiErrorMessage } from "../services/api";
import { LoadingState } from "../components/LoadingState";
import { ErrorState } from "../components/ErrorState";

export function OnboardingPage() {
  const { refreshUser } = useAuth();
  const navigate = useNavigate();

  const [categories, setCategories] = useState<string[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
        setError(extractApiErrorMessage(err, "Failed to load interest categories."));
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

  const handleSave = async () => {
    setSaving(true);
    setError(null);
    try {
      await updateMyInterests(Array.from(selected));
      await refreshUser();
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to save your interests."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-950 px-4 py-12 text-slate-100">
      <div className="w-full max-w-2xl rounded-2xl border border-slate-800 bg-slate-900/70 p-8 shadow-xl">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 text-white">
            <Radio className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-white">Choose your podcast interests</h1>
            <p className="text-sm text-slate-400">
              Select the topics you care about. You can update these anytime in Settings.
            </p>
          </div>
        </div>

        <div className="mt-6">
          {loading ? (
            <LoadingState message="Loading interest categories..." />
          ) : error && categories.length === 0 ? (
            <ErrorState message={error} />
          ) : (
            <>
              {error && (
                <div className="mb-4 rounded-lg border border-rose-500/30 bg-rose-950/40 p-3 text-xs text-rose-200">
                  {error}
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
                      className={`inline-flex items-center gap-2 rounded-full border px-4 py-2 text-sm font-medium transition ${
                        isSelected
                          ? "border-indigo-500 bg-indigo-600/25 text-indigo-200"
                          : "border-slate-700 bg-slate-950 text-slate-300 hover:border-slate-500 hover:text-white"
                      }`}
                    >
                      {isSelected && <Check className="h-4 w-4 text-indigo-400" />}
                      {category}
                    </button>
                  );
                })}
              </div>

              <div className="mt-8 flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-5">
                <span className="text-xs text-slate-400">
                  {selected.size} {selected.size === 1 ? "topic" : "topics"} selected
                </span>

                <div className="flex items-center gap-3">
                  <button
                    type="button"
                    onClick={() => navigate("/dashboard")}
                    className="rounded-lg border border-slate-700 px-4 py-2 text-sm font-medium text-slate-300 transition hover:bg-slate-800"
                  >
                    Skip for now
                  </button>
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => void handleSave()}
                    className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-5 py-2 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-60"
                  >
                    {saving ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <ArrowRight className="h-4 w-4" />
                    )}
                    {saving ? "Saving..." : "Continue to Dashboard"}
                  </button>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
