import { useEffect, useState } from "react";
import { Check, Loader2, Plus, X } from "lucide-react";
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
import { invalidateViewCache } from "../services/viewCache";

export function SettingsPage() {
  const { user, refreshUser } = useAuth();
  const [categories, setCategories] = useState<string[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [customInput, setCustomInput] = useState("");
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
    setSuccessMessage(null);
    setSelected((prev) => new Set(prev).add(predefinedMatch ?? cleaned));
    setCustomInput("");
  };

  const customSelected = Array.from(selected).filter(
    (item) => !categories.some((c) => c.toLowerCase() === item.toLowerCase())
  );

  const handleSaveInterests = async () => {
    setSaving(true);
    setError(null);
    setSuccessMessage(null);
    try {
      await updateMyInterests(Array.from(selected));
      invalidateViewCache("dashboard:");
      invalidateViewCache("recs:");
      await refreshUser();
      setSuccessMessage("Your interests have been saved and recommendations refreshed.");
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to save interests."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <DashboardLayout title="Settings">
      <div className="mx-auto max-w-3xl space-y-6">
        <div className="pm-card p-6">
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

        <div className="pm-card p-6">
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
                            : "border-slate-700 bg-[#050814] text-slate-300 hover:border-slate-500 hover:text-white"
                        }`}
                      >
                        {isSelected && <Check className="h-3.5 w-3.5 text-indigo-400" />}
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

                <div className="mt-6 flex items-center justify-between border-t border-slate-800 pt-4">
                  <span className="text-xs text-slate-400">
                    {selected.size} {selected.size === 1 ? "interest" : "interests"} selected
                  </span>
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => void handleSaveInterests()}
                    className="inline-flex items-center gap-2 rounded-lg pm-btn-primary disabled:opacity-60"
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
