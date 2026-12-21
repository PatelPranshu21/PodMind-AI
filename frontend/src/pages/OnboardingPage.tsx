import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Check, Loader2, Radio, ArrowRight, Plus, X } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  fetchInterestCategories,
  fetchMyInterests,
  updateMyInterests,
} from "../services/interestService";
import { extractApiErrorMessage } from "../services/api";
import { invalidateViewCache } from "../services/viewCache";
import { LoadingState } from "../components/LoadingState";
import { ErrorState } from "../components/ErrorState";

export function OnboardingPage() {
  const { refreshUser } = useAuth();
  const navigate = useNavigate();

  const [categories, setCategories] = useState<string[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [customInput, setCustomInput] = useState("");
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

  const handleAddCustomInterest = () => {
    const cleaned = customInput.replace(/\s+/g, " ").trim();
    if (cleaned.length < 2 || cleaned.length > 60) {
      setError("Custom interest must be between 2 and 60 characters.");
      return;
    }
    const existingLower = new Set(Array.from(selected).map((s) => s.toLowerCase()));
    if (existingLower.has(cleaned.toLowerCase())) {
      setError("You have already selected this interest.");
      return;
    }
    const predefinedMatch = categories.find((c) => c.toLowerCase() === cleaned.toLowerCase());
    setError(null);
    setSelected((prev) => new Set(prev).add(predefinedMatch ?? cleaned));
    setCustomInput("");
  };

  const customSelected = Array.from(selected).filter(
    (item) => !categories.some((c) => c.toLowerCase() === item.toLowerCase())
  );

  const handleSave = async () => {
    setSaving(true);
    setError(null);
    try {
      await updateMyInterests(Array.from(selected));
      invalidateViewCache("dashboard:");
      invalidateViewCache("recs:");
      await refreshUser();
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to save your interests."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[#050814] px-4 py-12 text-slate-100">
      <div className="w-full max-w-2xl pm-card p-8 shadow-xl">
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
                          : "border-slate-700 bg-[#050814] text-slate-300 hover:border-slate-500 hover:text-white"
                      }`}
                    >
                      {isSelected && <Check className="h-4 w-4 text-indigo-400" />}
                      {category}
                    </button>
                  );
                })}
              </div>

              {customSelected.length > 0 && (
                <div className="mt-4">
                  <p className="mb-2 text-xs font-medium text-slate-400">Your Custom Interests</p>
                  <div className="flex flex-wrap gap-2">
                    {customSelected.map((item) => (
                      <span
                        key={item}
                        className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-3 py-1 text-xs font-medium text-emerald-200"
                      >
                        {item}
                        <button
                          type="button"
                          onClick={() => toggleCategory(item)}
                          aria-label={`Remove ${item}`}
                          className="rounded-full p-0.5 hover:bg-emerald-500/25"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </span>
                    ))}
                  </div>
                </div>
              )}

              <div className="mt-4 flex flex-col gap-2 sm:flex-row">
                <input
                  type="text"
                  value={customInput}
                  maxLength={60}
                  onChange={(e) => setCustomInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      handleAddCustomInterest();
                    }
                  }}
                  placeholder="Add custom interest (e.g., Psychology, Blockchain, Investing)"
                  className="flex-1 rounded-lg border border-slate-700 bg-[#050814] px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
                />
                <button
                  type="button"
                  onClick={handleAddCustomInterest}
                  className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Add Custom Interest
                </button>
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
