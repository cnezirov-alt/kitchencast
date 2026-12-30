"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AuthFrame } from "@/components/AuthFrame";
import { api, ApiError, errorText } from "@/lib/api";
import { useT } from "@/lib/i18n";

export default function LoginPage() {
  const { t } = useT();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [totp, setTotp] = useState("");
  const [needTotp, setNeedTotp] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const u = await api.login(email, password, needTotp ? totp : undefined);
      router.replace(u.is_admin ? "/admin" : "/restaurants");
    } catch (err) {
      if (err instanceof ApiError && err.detail === "totp_required") setNeedTotp(true);
      else setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthFrame title={t.signIn}>
      <form onSubmit={submit} className="space-y-4">
        <div>
          <label className="label" htmlFor="email">
            {t.email}
          </label>
          <input
            id="email"
            className="field"
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => { setEmail(e.target.value); setNeedTotp(false); setTotp(""); }}
          />
        </div>
        <div>
          <div className="mb-1 flex items-center justify-between">
            <label className="text-sm text-muted" htmlFor="pw">
              {t.password}
            </label>
            <button
              type="button"
              className="text-xs font-medium text-blue hover:underline"
              onClick={() => setShowPw((v) => !v)}
            >
              {showPw ? t.hidePassword : t.showPassword}
            </button>
          </div>
          <input
            id="pw"
            className="field"
            type={showPw ? "text" : "password"}
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        {needTotp && (
          <div>
            <label className="label" htmlFor="totp">
              {t.totp}
            </label>
            <input
              id="totp"
              className="field tracking-[0.3em]"
              inputMode="numeric"
              maxLength={6}
              autoFocus
              required
              value={totp}
              onChange={(e) => setTotp(e.target.value)}
            />
            <p className="mt-1 text-sm text-muted">{t.totpHint}</p>
          </div>
        )}
        {error && <p className="error">{error}</p>}
        <button className="btn-primary w-full" disabled={busy}>
          {t.signIn}
        </button>
        <p className="text-sm text-muted">
          {t.noAccount}{" "}
          <Link href="/register" className="text-blue hover:underline">
            {t.register}
          </Link>
        </p>
      </form>
    </AuthFrame>
  );
}
