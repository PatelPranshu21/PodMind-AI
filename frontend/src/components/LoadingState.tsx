import { Loader2 } from "lucide-react";

interface LoadingStateProps {
  message?: string;
}

export function LoadingState({ message = "Loading..." }: LoadingStateProps) {
  return (
    <div className="pm-card flex flex-col items-center justify-center px-6 py-12 text-center">
      <Loader2 className="h-6 w-6 animate-spin text-indigo-400" />
      <p className="mt-3 text-sm font-medium text-slate-300">{message}</p>
    </div>
  );
}
