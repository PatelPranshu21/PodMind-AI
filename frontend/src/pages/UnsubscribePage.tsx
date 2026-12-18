import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CheckCircle2, AlertTriangle, Loader2, Radio } from "lucide-react";
import { unsubscribeByToken } from "../services/emailService";
import { extractApiErrorMessage } from "../services/api";

export function UnsubscribePage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token") || "";
  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [message, setMessage] = useState("");

  useEffect(() => {
    if (!token) {
      setStatus("error");
      setMessage("Missing unsubscribe token.");
      return;
    }
    let active = true;
    async function run() {
      try {
        const msg = await unsubscribeByToken(token);
        if (!active) return;
        setStatus("success");
        setMessage(msg);
      } catch (err) {
        if (!active) return;
        setStatus("error");
        setMessage(extractApiErrorMessage(err, "Unable to process unsubscribe request."));
      }
    }
    void run();
    return () => {
      active = false;
    };
  }, [token]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-950 px-4 text-slate-100">
      <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900/70 p-8 text-center">
        <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 text-white">
          <Radio className="h-5 w-5" />
        </div>
        <h1 className="mt-4 text-lg font-bold text-white">PodMind AI Email Preferences</h1>

        {status === "loading" && (
          <div className="mt-6 flex items-center justify-center gap-2 text-sm text-slate-300">
            <Loader2 className="h-4 w-4 animate-spin text-indigo-400" />
            Processing your unsubscribe request...
          </div>
        )}

        {status === "success" && (
          <div className="mt-6 space-y-3">
            <CheckCircle2 className="mx-auto h-8 w-8 text-emerald-400" />
            <p className="text-sm text-emerald-200">{message}</p>
            <p className="text-xs text-slate-400">
              You can re-enable digest emails anytime from your account settings.
            </p>
          </div>
        )}

        {status === "error" && (
          <div className="mt-6 space-y-3">
            <AlertTriangle className="mx-auto h-8 w-8 text-rose-400" />
            <p className="text-sm text-rose-200">{message}</p>
          </div>
        )}

        <Link
          to="/"
          className="mt-6 inline-block rounded-lg border border-slate-700 px-4 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800"
        >
          Return to PodMind AI
        </Link>
      </div>
    </div>
  );
}
