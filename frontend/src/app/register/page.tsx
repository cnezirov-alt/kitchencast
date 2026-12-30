"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AuthFrame } from "@/components/AuthFrame";
import { api, errorText } from "@/lib/api";
import { useT } from "@/lib/i18n";

export default function RegisterPage() {
  const { t } = useT();
  const router = useRouter();
  const [form, setForm] = useState({ full_name: "", email: "", password: "" });
  const [showPw, setShowPw] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api.register(form.email, form.password, form.full_name);
      router.replace("/restaurants");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [k]: e.target.value });

  return (
    <AuthFrame title={t.register}>
      <form onSubmit={submit} className="space-y-4">
        <div>
          <label className="label" htmlFor="n">
            {t.fullName}
          </label>
          <input id="n" className="field" required value={form.full_name} onChange={set("full_name")} />
        </div>
        <div>
          <label className="label" htmlFor="e">
            {t.email}
          </label>
          <input id="e" className="field" type="email" required value={form.email} onChange={set("email")} />
        </div>
        <div>
          <div className="mb-1 flex items-center justify-between">
            <label className="text-sm text-muted" htmlFor="p">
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
            id="p"
            className="field"
            type={showPw ? "text" : "password"}
            minLength={8}
            required
            value={form.password}
            onChange={set("password")}
          />
          <p className="mt-1 text-xs text-muted">{t.passwordHint}</p>
        </div>
        {error && <p className="error">{error}</p>}
        <button className="btn-primary w-full" disabled={busy}>
          {t.register}
        </button>
        <p className="text-sm text-muted">
          {t.haveAccount}{" "}
          <Link href="/login" className="text-blue hover:underline">
            {t.signIn}
          </Link>
        </p>
      </form>
    </AuthFrame>
  );
}
