"use client";
import Link from "next/link";
import { useT } from "@/lib/i18n";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  const { t } = useT();
  return (
    <main className="mx-auto max-w-lg px-6 py-16">
      <div className="panel space-y-4 p-6">
        <h1 className="text-xl font-semibold text-danger">{t.sessionLost}</h1>
        {error?.message && <p className="text-sm text-muted">{error.message}</p>}
        <div className="flex gap-3">
          <button type="button" className="btn-primary" onClick={reset}>
            {t.retry}
          </button>
          <Link href="/restaurants" className="btn-quiet">
            {t.restaurants}
          </Link>
        </div>
      </div>
    </main>
  );
}
