import { Loader2 } from "lucide-react";

interface LoadingStateProps {
  message?: string;
}

export function LoadingState({ message = "Loading..." }: LoadingStateProps) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center">
      <Loader2 className="h-7 w-7 animate-spin text-indigo-400" />
      <p className="mt-3 text-sm text-slate-300">{message}</p>
    </div>
  );
}
