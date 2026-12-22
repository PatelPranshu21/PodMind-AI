import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Mail, Eye, Send, Loader2, CheckCircle2 } from "lucide-react";
import { DashboardLayout } from "../layouts/DashboardLayout";
import { LoadingState } from "../components/LoadingState";
import { ErrorState } from "../components/ErrorState";
import {
  fetchEmailHistory,
  fetchEmailPreferences,
  previewEmailDigest,
  sendTestEmailDigest,
  updateEmailPreferences,
} from "../services/emailService";
import { extractApiErrorMessage } from "../services/api";
import type {
  DigestPreview,
  EmailDigestHistoryItem,
  EmailDigestPreference,
} from "../types/api";

function detectBrowserTimezone(): string {
  try {
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
    return tz && tz.includes("/") ? tz : "UTC";
  } catch {
    return "UTC";
  }
}

const BASE_TIMEZONES = [
  "UTC",
  "Asia/Kolkata",
  "America/New_York",
  "America/Chicago",
  "America/Denver",
  "America/Los_Angeles",
  "Europe/London",
  "Europe/Berlin",
  "Europe/Paris",
  "Asia/Dubai",
  "Asia/Singapore",
  "Asia/Tokyo",
  "Australia/Sydney",
];

const WEEKDAYS = [
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
  "sunday",
];

export function EmailPreferencesPage() {
  const [pref, setPref] = useState<EmailDigestPreference | null>(null);
  const [history, setHistory] = useState<EmailDigestHistoryItem[]>([]);
  const [preview, setPreview] = useState<DigestPreview | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const [sendingTest, setSendingTest] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Form state
  const [enabled, setEnabled] = useState(false);
  const [frequency, setFrequency] = useState<"daily" | "weekly">("daily");
  const detectedTz = detectBrowserTimezone();
  const [deliveryTime, setDeliveryTime] = useState("08:00");
  const [timezone, setTimezone] = useState(detectedTz);
  const [weeklyDay, setWeeklyDay] = useState("monday");
  const [maxRecs, setMaxRecs] = useState(5);

  const timezoneOptions = Array.from(new Set([detectedTz, timezone, ...BASE_TIMEZONES])).filter(
    Boolean
  );

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [p, h] = await Promise.all([fetchEmailPreferences(), fetchEmailHistory(1, 20)]);
      if (p) {
        setPref(p);
        setEnabled(p.enabled);
        setFrequency(p.frequency);
        setDeliveryTime(p.delivery_time);
        setTimezone(!p.enabled && p.timezone === "UTC" ? detectedTz : p.timezone);
        setWeeklyDay(p.weekly_day);
        setMaxRecs(p.max_recommendations);
      }
      setHistory(h.items);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load email preferences."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleSave = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    setSuccess(null);
    try {
      const updated = await updateEmailPreferences({
        enabled,
        frequency,
        delivery_time: deliveryTime,
        timezone,
        weekly_day: weeklyDay,
        max_recommendations: maxRecs,
        minimum_relevance_score: pref?.minimum_relevance_score ?? 50,
      });
      if (updated) setPref(updated);
      setSuccess("Email digest preferences saved.");
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to save email preferences."));
    } finally {
      setSaving(false);
    }
  };

  const handlePreview = async () => {
    setPreviewing(true);
    setError(null);
    try {
      setPreview(await previewEmailDigest());
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to generate digest preview."));
    } finally {
      setPreviewing(false);
    }
  };

  const handleSendTest = async () => {
    setSendingTest(true);
    setError(null);
    setSuccess(null);
    try {
      await sendTestEmailDigest();
      setSuccess("Test digest email sent to your registered email address.");
      await load();
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to send test email."));
    } finally {
      setSendingTest(false);
    }
  };

  const canSendTest = Boolean(pref?.email_enabled_globally && pref?.email_delivery_configured);

  return (
    <DashboardLayout title="Email Digest Preferences">
      <div className="mx-auto max-w-4xl space-y-6">
        {loading ? (
          <LoadingState message="Loading email digest preferences..." />
        ) : (
          <>
            {error && <ErrorState message={error} />}
            {success && (
              <div className="flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-950/30 p-3.5 text-xs text-emerald-200">
                <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                {success}
              </div>
            )}

            <form
              onSubmit={handleSave}
              className="space-y-5 pm-card p-6"
            >
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-lg font-semibold text-white">Digest Schedule &amp; Filters</h2>
                  <p className="mt-0.5 text-xs text-slate-400">
                    Control when and how PodMind AI delivers your personalized podcast digest.
                  </p>
                </div>
                <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-200">
                  <input
                    type="checkbox"
                    checked={enabled}
                    onChange={(e) => setEnabled(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-600 bg-[#050814] text-indigo-600"
                  />
                  Enable Digest
                </label>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-medium text-slate-300">Frequency</label>
                  <select
                    value={frequency}
                    onChange={(e) => setFrequency(e.target.value as "daily" | "weekly")}
                    className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#050814] px-3 py-2 text-sm text-white"
                  >
                    <option value="daily">Daily</option>
                    <option value="weekly">Weekly</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-300">
                    Delivery Time (24h)
                  </label>
                  <input
                    type="time"
                    value={deliveryTime}
                    onChange={(e) => setDeliveryTime(e.target.value)}
                    className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#050814] px-3 py-2 text-sm text-white"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-300">Timezone</label>
                  <select
                    value={timezone}
                    onChange={(e) => setTimezone(e.target.value)}
                    className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#050814] px-3 py-2 text-sm text-white"
                  >
                    {timezoneOptions.map((tz) => (
                      <option key={tz} value={tz}>
                        {tz}
                      </option>
                    ))}
                  </select>
                </div>

                {frequency === "weekly" && (
                  <div>
                    <label className="block text-xs font-medium text-slate-300">
                      Weekly Delivery Day
                    </label>
                    <select
                      value={weeklyDay}
                      onChange={(e) => setWeeklyDay(e.target.value)}
                      className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#050814] px-3 py-2 text-sm capitalize text-white"
                    >
                      {WEEKDAYS.map((day) => (
                        <option key={day} value={day}>
                          {day.charAt(0).toUpperCase() + day.slice(1)}
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                <div>
                  <label className="block text-xs font-medium text-slate-300">
                    Max Recommendations (1–20)
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={20}
                    value={maxRecs}
                    onChange={(e) => setMaxRecs(Number(e.target.value))}
                    className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#050814] px-3 py-2 text-sm text-white"
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-3 border-t border-slate-800 pt-4">
                <button
                  type="submit"
                  disabled={saving}
                  className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-60"
                >
                  {saving && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  Save Preferences
                </button>

                <button
                  type="button"
                  disabled={previewing}
                  onClick={() => void handlePreview()}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-4 py-2 text-xs font-medium text-slate-200 hover:bg-slate-700 disabled:opacity-60"
                >
                  {previewing ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Eye className="h-3.5 w-3.5" />
                  )}
                  Preview Digest
                </button>

                <button
                  type="button"
                  disabled={!canSendTest || sendingTest}
                  onClick={() => void handleSendTest()}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-500/40 bg-indigo-950/40 px-4 py-2 text-xs font-medium text-indigo-200 hover:bg-indigo-900/40 disabled:opacity-40"
                >
                  {sendingTest ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Send className="h-3.5 w-3.5" />
                  )}
                  Send Test Email
                </button>
              </div>
            </form>

            {preview && (
              <section className="pm-card p-6">
                <div className="mb-3 flex items-center justify-between">
                  <div>
                    <h3 className="text-sm font-semibold text-white">Digest Preview</h3>
                    <p className="text-xs text-slate-400">
                      Subject: {preview.subject} ({preview.recommendation_count} recommendations)
                    </p>
                  </div>
                </div>
                <iframe
                  title="Email Digest Preview"
                  srcDoc={preview.html_body}
                  sandbox=""
                  className="h-96 w-full rounded-xl border border-slate-800 bg-[#050814]"
                />
              </section>
            )}

            <section className="pm-card p-6">
              <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
                Delivery History
              </h3>
              {history.length === 0 ? (
                <div className="mt-4 rounded-xl border border-slate-800 bg-[#050814]/50 p-6 text-center">
                  <Mail className="mx-auto h-6 w-6 text-slate-500" />
                  <p className="mt-2 text-xs text-slate-400">No digest emails sent yet.</p>
                </div>
              ) : (
                <div className="mt-4 space-y-2">
                  {history.map((item) => (
                    <div
                      key={item.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-[#050814]/50 p-3.5 text-xs"
                    >
                      <div>
                        <p className="font-medium text-white">
                          {item.frequency.toUpperCase()} · {item.recommendation_count} episode(s)
                        </p>
                        <p className="text-slate-400">
                          {item.recipient_email} · {new Date(item.scheduled_at).toLocaleString()}
                        </p>
                      </div>
                      <span
                        className={`rounded-full px-2.5 py-0.5 font-medium ${
                          item.status === "sent"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : item.status === "failed"
                              ? "bg-rose-500/15 text-rose-300"
                              : "bg-slate-800 text-slate-300"
                        }`}
                      >
                        {item.status}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </>
        )}
      </div>
    </DashboardLayout>
  );
}
