"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";

/** Re-renders the current page on the server (e.g. after the API was briefly down). */
export function RetryButton({ label, onRetry }: { label: string; onRetry?: () => void }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();

  return (
    <button
      type="button"
      disabled={pending}
      onClick={() =>
        startTransition(() => {
          router.refresh();
          onRetry?.();
        })
      }
      className="bg-accent text-ink inline-flex min-h-11 items-center rounded-xl px-5 font-medium transition active:scale-[0.97] disabled:opacity-60"
    >
      {label}
    </button>
  );
}
