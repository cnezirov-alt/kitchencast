"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, ApiError, errorText, type Restaurant, type Role, type User } from "@/lib/api";
import { dayLabel } from "@/lib/format";
import { useT } from "@/lib/i18n";
import { LogoMark } from "./Logo";

const UserCtx = createContext<User | null>(null);
export const useUser = () => useContext(UserCtx);
const RestCtx = createContext<Restaurant | null>(null);
export const useRestaurant = () => useContext(RestCtx) as Restaurant;

export function LangToggle({ variant = "light" }: { variant?: "light" | "dark" }) {
  const { lang, setLang } = useT();
  const dark = variant === "dark";
  return (
    <div
      className={`flex overflow-hidden rounded-lg border text-xs font-semibold tracking-wide ${
        dark ? "border-white/20 bg-white/8" : "border-line bg-white/90 shadow-xs"
      }`}
      role="group"
      aria-label="Language"
    >
      {(["en", "az"] as const).map((l) => (
        <button
          key={l}
          type="button"
          onClick={() => setLang(l)}
          aria-pressed={lang === l}
          className={`min-h-9 px-3 transition-colors ${
            lang === l
              ? dark
                ? "bg-accent text-white"
                : "bg-navy text-white"
              : dark
                ? "text-white/75 hover:bg-white/10 hover:text-white"
                : "text-muted hover:text-ink"
          }`}
        >
          {l.toUpperCase()}
        </button>
      ))}
    </div>
  );
}

const PAGES: { key: keyof ReturnType<typeof useT>["t"]["nav"]; path: string; roles: Role[] }[] = [
  { key: "plan", path: "", roles: ["OWNER", "CHEF", "PURCHASER", "COOK"] },
  { key: "waste", path: "/waste", roles: ["OWNER", "CHEF", "PURCHASER", "COOK"] },
  { key: "planning", path: "/planning", roles: ["OWNER", "CHEF"] },
  { key: "menu", path: "/menu", roles: ["OWNER", "CHEF", "PURCHASER"] },
  { key: "stock", path: "/stock", roles: ["OWNER", "CHEF", "PURCHASER"] },
  { key: "orders", path: "/orders", roles: ["OWNER", "CHEF", "PURCHASER"] },
  { key: "reports", path: "/reports", roles: ["OWNER", "CHEF"] },
  { key: "team", path: "/team", roles: ["OWNER", "CHEF", "PURCHASER", "COOK"] },
];

export function AppShell({ children, rid, wide = true }: { children: ReactNode; rid?: string; wide?: boolean }) {
  const { t, lang } = useT();
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState<User | null>(null);
  const [rest, setRest] = useState<Restaurant | null>(null);
  const [loadErr, setLoadErr] = useState("");
  const [pwOpen, setPwOpen] = useState(false);

  const load = useCallback(() => {
    setLoadErr("");
    Promise.all([api.me(), rid ? api.restaurant(rid) : Promise.resolve(null)])
      .then(([u, r]) => { setUser(u); setRest(r); })
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) router.replace("/login");
        else setLoadErr(errorText(e) || t.sessionLost);
      });
  }, [router, rid, t.sessionLost]);

  useEffect(() => { load(); }, [load]);

  if (loadErr) {
    return (
      <div className="mx-auto max-w-md p-8">
        <p className="error mb-4">{loadErr}</p>
        <div className="flex gap-3">
          <button type="button" className="btn-primary" onClick={load}>{t.retry}</button>
          <Link href="/restaurants" className="btn-quiet">{t.restaurants}</Link>
        </div>
      </div>
    );
  }
  if (!user || (rid && !rest)) return <p className="p-8 text-muted">{t.loading}</p>;

  const pages = rest ? PAGES.filter((p) => p.roles.includes(rest.role)) : [];
  const subPath = rest && pathname.startsWith(`/r/${rest.id}`) ? pathname.slice(`/r/${rest.id}`.length) : "";
  const matchedPage = rest ? PAGES.find((p) => (p.path === "" ? subPath === "" || subPath === "/" : subPath.startsWith(p.path))) : undefined;
  const blocked = (rest && matchedPage && !matchedPage.roles.includes(rest.role)) || (pathname.startsWith("/admin") && !user.is_admin);
  return (
    <UserCtx.Provider value={user}>
      <RestCtx.Provider value={rest}>
        <header className="no-print sticky top-0 z-30">
          <div className="kc-topbar border-b border-white/10 text-white shadow-[0_6px_24px_-12px_rgba(7,24,20,0.45)]">
            <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5 sm:px-6">
              <Link href="/restaurants" className="flex items-center gap-2.5 text-base font-bold tracking-tight text-white">
                <span className="rounded-lg ring-1 ring-white/15">
                  <LogoMark size={30} />
                </span>
                <span>{t.appName}</span>
              </Link>
              {rest && (
                <span className="inline-flex flex-wrap items-center gap-2 rounded-lg border border-white/14 bg-white/8 px-3 py-1 text-xs sm:text-sm text-white/80">
                  <span className="size-2 rounded-full bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.8)]" aria-hidden="true" />
                  <b className="font-semibold text-white">{rest.name}</b>
                  <span className="text-white/40">·</span>
                  <span>{t.roles[rest.role]}</span>
                  <span className="text-white/40">·</span>
                  <span>
                    {t.businessDate}: <b className="font-semibold text-[#f6be6f]">{dayLabel(rest.business_date, lang)}</b>
                  </span>
                </span>
              )}
              <div className="ml-auto flex flex-wrap items-center gap-2">
                {(!user.is_admin && (!rest || rest.role === "OWNER" || rest.role === "CHEF")) && (
                  <Link
                    href="/hq"
                    className={`inline-flex min-h-9 items-center rounded-lg px-3 py-1 text-sm font-medium transition-colors ${
                      pathname === "/hq"
                        ? "bg-accent text-white shadow-sm"
                        : "border border-white/18 bg-white/8 text-white/90 hover:bg-white/16"
                    }`}
                  >
                    {t.hqTitle}
                  </Link>
                )}
                {user.is_admin && (
                  <Link
                    href="/admin"
                    className={`inline-flex min-h-9 items-center rounded-lg px-3 py-1 text-sm font-medium transition-colors ${
                      pathname === "/admin"
                        ? "bg-accent text-white shadow-sm"
                        : "border border-white/18 bg-white/8 text-white/90 hover:bg-white/16"
                    }`}
                  >
                    {t.admin}
                  </Link>
                )}
                <LangToggle variant="dark" />
                <span className="hidden text-sm text-white/70 md:inline">{user.full_name}</span>
                <button
                  type="button"
                  className="inline-flex min-h-9 items-center rounded-lg border border-white/16 bg-white/8 px-3 py-1 text-sm font-medium text-white/90 transition-colors hover:bg-white/16"
                  onClick={() => setPwOpen(true)}
                >
                  {t.changePassword}
                </button>
                <button
                  type="button"
                  className="inline-flex min-h-9 items-center rounded-lg border border-white/16 bg-white/8 px-3 py-1 text-sm font-medium text-white/90 transition-colors hover:bg-white/16"
                  onClick={async () => { await api.logout(); router.replace("/login"); }}
                >
                  {t.signOut}
                </button>
              </div>
            </div>
          </div>
          {rest && (
            <div className="border-b border-[#143e36]/12 bg-white/78 shadow-[0_6px_20px_-14px_rgba(15,42,36,0.16)] backdrop-blur-md">
              <nav className="mx-auto flex max-w-7xl gap-1 overflow-x-auto px-4 sm:px-6" aria-label="Restaurant">
                {pages.map((p) => {
                  const href = `/r/${rest.id}${p.path}`;
                  const on = p.path === "" ? pathname === href : pathname.startsWith(href);
                  return (
                    <Link
                      key={p.key}
                      href={href}
                      aria-current={on ? "page" : undefined}
                      className={`min-h-12 whitespace-nowrap border-b-2 px-3.5 py-3 text-[15px] transition-colors ${
                        on
                          ? "border-accent bg-accent-soft/40 font-semibold text-navy"
                          : "border-transparent text-muted hover:bg-paper/60 hover:text-ink"
                      }`}
                    >
                      {t.nav[p.key]}
                    </Link>
                  );
                })}
              </nav>
            </div>
          )}
        </header>
        <main className={`mx-auto px-4 py-7 sm:px-6 ${wide ? "max-w-7xl" : "max-w-4xl"}`}>
          {blocked ? (
            <div className="panel max-w-md space-y-3 p-6">
              <p className="error">{t.accessDenied}</p>
              <Link href={rest ? `/r/${rest.id}` : "/restaurants"} className="btn-primary inline-flex">
                {rest ? t.backToPlan : t.restaurants}
              </Link>
            </div>
          ) : children}
        </main>
        {pwOpen && <ChangePasswordModal onClose={() => setPwOpen(false)} />}
      </RestCtx.Provider>
    </UserCtx.Provider>
  );
}

function ChangePasswordModal({ onClose }: { onClose: () => void }) {
  const { t } = useT();
  const [cur, setCur] = useState("");
  const [nextPw, setNextPw] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr(""); setMsg(""); setBusy(true);
    try {
      await api.changePassword(cur, nextPw);
      setMsg(t.passwordChanged); setCur(""); setNextPw("");
    } catch (error) {
      setErr(errorText(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/45 p-4 backdrop-blur-xs" role="dialog" aria-modal="true">
      <div className="panel w-full max-w-md space-y-4 p-6">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">{t.changePassword}</h2>
          <button type="button" className="text-sm text-muted hover:text-ink" onClick={onClose}>{t.close}</button>
        </div>
        <form onSubmit={submit} className="space-y-3">
          <div>
            <label className="label" htmlFor="cp-cur">{t.currentPassword}</label>
            <input id="cp-cur" className="field" type="password" required value={cur} onChange={(e) => setCur(e.target.value)} />
          </div>
          <div>
            <label className="label" htmlFor="cp-new">{t.newPassword}</label>
            <input id="cp-new" className="field" type="password" minLength={8} required value={nextPw} onChange={(e) => setNextPw(e.target.value)} />
            <p className="mt-1 text-xs text-muted">{t.passwordHint}</p>
          </div>
          {err && <p className="error">{err}</p>}
          {msg && <p className="ok">{msg}</p>}
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" className="btn-quiet" onClick={onClose}>{t.close}</button>
            <button className="btn-primary" disabled={busy}>{busy ? t.saving : t.save}</button>
          </div>
        </form>
      </div>
    </div>
  );
}

export function PageTitle({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <h1 className="text-2xl font-bold tracking-[-0.02em] text-ink sm:text-[28px]">{title}</h1>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  );
}

export function Stat({ label, value, tone }: { label: string; value: ReactNode; tone?: "warn" | "danger" | "safe" }) {
  const color = tone === "danger" ? "text-danger" : tone === "warn" ? "text-warn" : tone === "safe" ? "text-safe" : "text-ink";
  const bar =
    tone === "danger"
      ? "bg-danger"
      : tone === "warn"
        ? "bg-warn"
        : tone === "safe"
          ? "bg-safe"
          : "bg-gradient-to-r from-navy to-blue";
  return (
    <div className="panel relative overflow-hidden px-4 py-3.5">
      <div className={`absolute inset-x-0 top-0 h-[3px] ${bar}`} aria-hidden="true" />
      <div className="text-[11px] font-semibold tracking-wider text-muted uppercase">{label}</div>
      <div className={`mt-1 text-2xl font-bold tracking-tight tabular-nums ${color}`}>{value}</div>
    </div>
  );
}
