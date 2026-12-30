"use client";
import { useCallback, useEffect, useState } from "react";
import { AppShell, PageTitle, Stat, useUser } from "@/components/AppShell";
import { api, errorText } from "@/lib/api";
import { dateTimeLabel, money, numFmt, pct } from "@/lib/format";
import { useT } from "@/lib/i18n";

export default function AdminPage() {
  return <AppShell><Admin /></AppShell>;
}

function Admin() {
  const { t, lang } = useT();
  const me = useUser();
  const [users, setUsers] = useState<Awaited<ReturnType<typeof api.adminUsers>>>([]);
  const [rests, setRests] = useState<Awaited<ReturnType<typeof api.adminRestaurants>>>([]);
  const [health, setHealth] = useState<Awaited<ReturnType<typeof api.adminHealth>> | null>(null);
  const [audit, setAudit] = useState<Awaited<ReturnType<typeof api.adminAudit>>>([]);
  const [err, setErr] = useState("");

  const load = useCallback(() => {
    if (!me?.is_admin) return;
    Promise.all([api.adminUsers(), api.adminRestaurants(), api.adminHealth(), api.adminAudit()])
      .then(([u, r, h, a]) => { setUsers(u); setRests(r); setHealth(h); setAudit(a); })
      .catch((e) => setErr(errorText(e)));
  }, [me?.is_admin]);
  useEffect(() => { load(); }, [load]);

  async function run(fn: () => Promise<unknown>) {
    setErr("");
    try { await fn(); load(); } catch (e) { setErr(errorText(e)); }
  }

  return (
    <>
      <PageTitle title={t.adminTitle} />
      {err && <p className="error mb-4">{err}</p>}
      {health && (
        <section className="mb-8">
          <h2 className="mb-3 text-lg font-semibold">{t.health}</h2>
          <div className="grid gap-3 sm:grid-cols-4">
            <Stat label={t.dbPing} value={`${health.db_ping_ms} ms`} tone="safe" />
            <Stat label={t.forecasts24h} value={numFmt(health.forecasts_last_24h, lang)} />
            <Stat label={t.avgForecast} value={health.avg_forecast_ms != null ? `${health.avg_forecast_ms} ms` : "—"} />
            <Stat label={t.purgeJob} value={health.purge_job ? `${health.purge_job.state}` : "—"} />
          </div>
          <div className="mt-3 grid gap-3 lg:grid-cols-2">
            <div className="panel p-4 text-sm">
              <h3 className="mb-2 font-semibold">{t.activeModels}</h3>
              {health.active_models.map((m) => (
                <p key={m.restaurant}>{m.restaurant}: {m.version} · {t.wmape} {pct(m.wmape, 1, lang)} · {t.coverage} {pct(m.coverage, 0, lang)}</p>
              ))}
              {health.purge_job && <p className="mt-2 text-muted">{t.purgeJob}: {health.purge_job.next_run}</p>}
            </div>
            <div className="panel p-4 text-sm">
              <h3 className="mb-2 font-semibold">{t.tables}</h3>
              <div className="grid grid-cols-2 gap-x-4">
                {Object.entries(health.tables).map(([k, v]) => <span key={k} className="flex justify-between"><span className="text-muted">{k}</span><b>{numFmt(v, lang)}</b></span>)}
              </div>
            </div>
          </div>
        </section>
      )}
      <section className="mb-8">
        <h2 className="mb-3 text-lg font-semibold">{t.restaurants}</h2>
        <div className="panel overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr><th className="th">{t.name}</th><th className="th">{t.city}</th><th className="th">{t.planCol}</th><th className="th">{t.teamTitle}</th><th className="th">{t.dishes}</th><th className="th">{t.wasteReport}</th><th className="th">{t.wmape}</th></tr></thead>
            <tbody>{rests.map((r) => (
              <tr key={r.id}><td className="td font-medium">{r.name}</td><td className="td">{r.city}</td><td className="td">{t.planTiers[r.plan_tier] ?? r.plan_tier}</td>
                <td className="td">{r.members}</td><td className="td">{r.dishes}</td><td className="td">{money(r.waste_value, r.currency || "AZN", lang)}</td><td className="td">{pct(r.wmape, 1, lang)}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </section>
      <section className="mb-8">
        <h2 className="mb-3 text-lg font-semibold">{t.users}</h2>
        <div className="panel overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr><th className="th">{t.fullName}</th><th className="th">{t.email}</th><th className="th">{t.status}</th><th className="th" /></tr></thead>
            <tbody>{users.map((u) => (
              <tr key={u.id}>
                <td className="td font-medium">{u.full_name}{u.is_admin && ` · ${t.adminBadge}`}</td><td className="td">{u.email}</td>
                <td className="td">{u.is_active ? t.active : "—"}</td>
                <td className="td text-right">{!u.is_admin && (
                  <div className="flex justify-end gap-2">
                    <button type="button" className="btn-quiet min-h-10 px-3 py-1 text-sm" onClick={() => run(() => api.adminSetActive(u.id, !u.is_active))}>{u.is_active ? t.deactivate : t.activate}</button>
                    <button type="button" className="btn-danger min-h-10 px-3 py-1 text-sm" onClick={() => confirm(t.confirmDelete) && run(() => api.adminDelete(u.id))}>{t.remove}</button>
                  </div>
                )}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </section>
      <section>
        <h2 className="mb-3 text-lg font-semibold">{t.auditLog}</h2>
        <div className="panel max-h-[480px] overflow-auto">
          <table className="w-full text-sm">
            <thead><tr><th className="th">{t.timeCol}</th><th className="th">{t.email}</th><th className="th">{t.actionCol}</th><th className="th">{t.entityCol}</th><th className="th">{t.detailsCol}</th></tr></thead>
            <tbody>{audit.map((a) => (
              <tr key={a.id}><td className="td whitespace-nowrap">{dateTimeLabel(a.created_at, lang)}</td>
                <td className="td">{a.user}</td><td className="td font-medium">{a.action}</td><td className="td">{a.entity}</td>
                <td className="td max-w-md truncate text-muted">{a.details ? JSON.stringify(a.details) : ""}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </section>
    </>
  );
}
