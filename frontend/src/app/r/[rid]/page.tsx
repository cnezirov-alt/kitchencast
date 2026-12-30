"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { AppShell, PageTitle, useRestaurant } from "@/components/AppShell";
import { NumericInput } from "@/components/NumericInput";
import { api, errorText, type Plan, type PlanItem } from "@/lib/api";
import { addDays, dayLabel, numFmt, pct, qty } from "@/lib/format";
import { useT } from "@/lib/i18n";

export default function PrepPlanPage() {
  const { rid } = useParams<{ rid: string }>();
  return <AppShell rid={rid}><PrepPlan /></AppShell>;
}

function PrepPlan() {
  const { t, lang } = useT();
  const r = useRestaurant();
  const canEdit = r.role === "OWNER" || r.role === "CHEF";
  const [day, setDay] = useState(r.business_date);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [err, setErr] = useState("");

  const load = useCallback(() => {
    setErr("");
    api.plan(r.id, day).then(setPlan).catch((e) => setErr(errorText(e)));
  }, [r.id, day]);
  useEffect(() => { load(); }, [load]);

  const days = Array.from({ length: 7 }, (_, i) => addDays(r.business_date, i));
  return (
    <>
      <PageTitle title={t.prepTitle}>
        <span className="rounded bg-paper px-2.5 py-1 text-sm text-muted">
          {t.zones[r.location_zone] ?? r.location_zone}
        </span>
        {plan && (
          <span className={`rounded px-2 py-1 text-sm ${plan.stored ? "bg-blue-soft text-blue" : "bg-accent-soft text-accent"}`}>
            {plan.stored ? t.storedPlan : t.newPlan} · {t.model} {plan.model.version} · {t.accuracyShort} {pct(plan.model.wmape, 1, lang)} · {t.coverageShort} {pct(plan.model.coverage, 0, lang)}
          </span>
        )}
      </PageTitle>
      <p className="mb-4 max-w-3xl text-muted">{t.prepIntro}</p>
      <div className="mb-6 flex gap-2 overflow-x-auto pb-1" role="tablist" aria-label="Day">
        {days.map((d) => (
          <button key={d} type="button" role="tab" aria-selected={d === day} onClick={() => setDay(d)}
            className={`btn whitespace-nowrap ${d === day ? "btn-primary" : "border border-line/90 bg-white/85 text-ink backdrop-blur-xs hover:border-blue/60 hover:bg-white"}`}>
            {dayLabel(d, lang)}
          </button>
        ))}
      </div>
      {err && <p className="error mb-4">{err}</p>}
      {!plan ? <p className="text-muted">{t.loading}</p> : (
        <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
          <div className="space-y-6">
            {plan.slots.length === 0 ? (
              <div className="panel space-y-3 p-6">
                <p className="text-muted">{t.emptyPlan}</p>
                <div className="flex flex-wrap gap-2">
                  {r.role !== "COOK" && <Link href={`/r/${r.id}/menu`} className="btn-quiet">{t.nav.menu}</Link>}
                  {canEdit && <Link href={`/r/${r.id}/planning`} className="btn-primary">{t.nav.planning}</Link>}
                </div>
              </div>
            ) : plan.slots.map((s) => (
              <section key={s.slot} className="enter-once">
                <div className="mb-2 flex flex-wrap items-center gap-x-2.5 gap-y-1">
                  <h2 className="text-xl font-semibold">{t.slots[s.slot]}</h2>
                  {s.inputs && (
                    <span className="flex flex-wrap items-center gap-1.5 text-sm text-muted">
                      <span>
                        {t.weather[s.inputs.weather]}
                        {s.inputs.temp_max_c != null && ` · ${Math.round(s.inputs.temp_max_c)}°C`}
                      </span>
                      {(s.inputs.event_label_az || s.inputs.event_label_en) && (
                        <span className={`rounded px-2 py-0.5 text-xs font-medium ${
                          s.inputs.event_kind === "PAYDAY" ? "bg-blue-soft text-blue"
                            : s.inputs.event_kind === "MOURNING" ? "bg-paper text-muted"
                            : "bg-accent-soft text-accent"
                        }`}>
                          {lang === "az" ? s.inputs.event_label_az : s.inputs.event_label_en}
                        </span>
                      )}
                      {s.inputs.special_event && !s.inputs.event_label_en && <b className="text-accent">· {t.event}</b>}
                      {s.inputs.is_promotion && <b className="text-accent">· {t.promo}</b>}
                      <span>· {t.covers}: {s.inputs.confirmed_covers}</span>
                      {s.inputs.zone_mult != null && Math.abs(s.inputs.zone_mult - 1) >= 0.01 && (
                        <span className={`rounded px-1.5 py-0.5 text-xs tabular-nums ${s.inputs.zone_mult > 1 ? "bg-safe/10 text-safe" : "bg-warn/15 text-warn"}`}>
                          {t.zones[plan.location_zone ?? r.location_zone]} ×{s.inputs.zone_mult.toFixed(2)}
                        </span>
                      )}
                    </span>
                  )}
                </div>
                <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                  {s.items.map((it) => <DishCard key={it.forecast_id} it={it} canEdit={canEdit} onSaved={load} />)}
                </div>
              </section>
            ))}
            <p className="text-xs text-muted">{t.forecastMs(plan.duration_ms)}</p>
          </div>
          <aside className="panel h-fit p-4">
            <h2 className="mb-3 font-semibold">{t.expiryAlerts}</h2>
            {plan.alerts.length === 0 ? <p className="text-sm text-muted">{t.noAlerts}</p> : (
              <ul className="space-y-2">
                {plan.alerts.map((a) => (
                  <li key={a.batch_id} className={`rounded border-l-4 px-3 py-2 text-sm ${a.level === "AMBER" ? "border-warn bg-warn/10" : "border-danger bg-danger/10"}`}>
                    <div className="font-medium">{a.ingredient}</div>
                    <div className="text-muted">{qty(a.quantity, a.unit, lang)} · {t.hoursLeft(a.hours_left)}</div>
                  </li>
                ))}
              </ul>
            )}
          </aside>
        </div>
      )}
    </>
  );
}

function DishCard({ it, canEdit, onSaved }: { it: PlanItem; canEdit: boolean; onSaved: () => void }) {
  const { t, lang } = useT();
  const r = useRestaurant();
  const [editing, setEditing] = useState(false);
  const [v, setV] = useState({ min: it.min, target: it.target, max: it.max });
  const [err, setErr] = useState("");
  const scale = Math.max(it.max, it.model[2], 1);

  useEffect(() => {
    setV({ min: it.min, target: it.target, max: it.max });
  }, [it.min, it.target, it.max]);

  async function save(reset = false) {
    setErr("");
    try {
      await api.override(r.id, it.forecast_id, reset ? { min: null, target: null, max: null } : v);
      setEditing(false);
      onSaved();
    } catch (e) { setErr(errorText(e)); }
  }

  return (
    <article className={`panel relative overflow-hidden p-4 transition-all duration-200 hover:-translate-y-0.5 hover:shadow-[0_16px_34px_-18px_rgba(15,42,36,0.22)] ${it.overridden ? "border-accent/60 ring-1 ring-accent/25" : ""}`}>
      {it.overridden && <div className="absolute inset-x-0 top-0 h-[3px] bg-gradient-to-r from-accent to-[#f2a541]" aria-hidden="true" />}
      <div className="flex items-start justify-between gap-2">
        <h3 className="font-semibold text-ink">{it.dish}</h3>
        <div className="flex flex-wrap justify-end gap-1 text-xs">
          {it.signature && <span className="rounded-md bg-blue-soft px-2 py-0.5 font-medium text-blue">{t.signature}</span>}
          {it.cold_start && <span className="rounded-md bg-warn/15 px-2 py-0.5 font-medium text-warn">{t.coldStart}</span>}
          {it.overridden && <span className="rounded-md bg-accent-soft px-2 py-0.5 font-medium text-accent">{t.overridden}</span>}
        </div>
      </div>
      <div className="mt-2.5 flex items-baseline gap-2">
        <span className="text-4xl font-bold tracking-tight tabular-nums text-navy">{numFmt(it.target, lang)}</span>
        <span className="text-sm text-muted">{t.portions}</span>
      </div>
      <div className="relative mt-3 h-3 overflow-hidden rounded-full bg-[#e9e3d7]" aria-hidden="true">
        <div className="absolute h-3 rounded-full bg-gradient-to-r from-blue/30 via-blue/45 to-blue/30" style={{ left: `${(it.min / scale) * 100}%`, width: `${((it.max - it.min) / scale) * 100}%` }} />
        <div className="absolute h-3 w-1.5 rounded-full bg-accent shadow-[0_0_8px_rgba(217,111,36,0.65)]" style={{ left: `calc(${(it.target / scale) * 100}% - 3px)` }} />
      </div>
      <p className="mt-2 text-sm text-muted">{t.prepare(it.target, it.max)}</p>
      <div className="mt-1 text-xs text-muted">
        {t.min} {it.min} · {t.target} {it.target} · {t.max} {it.max}
        {it.overridden && <> · {t.modelSays} {it.model.join(" / ")}</>}
      </div>
      {canEdit && !editing && (
        <button type="button" className="btn-quiet mt-3 w-full" onClick={() => {
          setV({ min: it.min, target: it.target, max: it.max });
          setErr("");
          setEditing(true);
        }}>{t.override}</button>
      )}
      {editing && (
        <div className="mt-3 space-y-2">
          <div className="grid grid-cols-3 gap-2">
            {(["min", "target", "max"] as const).map((k) => (
              <label key={k} className="text-xs text-muted">{t[k]}
                <NumericInput integer min={0} fallback={0} className="field mt-1" value={v[k]}
                  onChange={(val) => setV((cur) => ({ ...cur, [k]: val ?? 0 }))} />
              </label>
            ))}
          </div>
          {err && <p className="error">{err}</p>}
          <div className="flex gap-2">
            <button type="button" className="btn-primary flex-1" onClick={() => save()}>{t.save}</button>
            {it.overridden && <button type="button" className="btn-quiet" onClick={() => save(true)}>{t.resetOverride}</button>}
            <button type="button" className="btn-quiet" onClick={() => setEditing(false)}>{t.cancel}</button>
          </div>
        </div>
      )}
    </article>
  );
}
