"use client";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { AppShell, PageTitle, useRestaurant } from "@/components/AppShell";
import { NumericInput } from "@/components/NumericInput";
import { api, errorText, type ForecastRow, type ImportReport, type InputRow, type LocationZone, type SyncReport, type Weather } from "@/lib/api";
import { addDays, dayLabel, pct, qty } from "@/lib/format";
import { useT } from "@/lib/i18n";

export default function PlanningPage() {
  const { rid } = useParams<{ rid: string }>();
  return <AppShell rid={rid}><Planning /></AppShell>;
}

const SLOTS: InputRow["meal_slot"][] = ["BREAKFAST", "LUNCH", "DINNER"];
const ZONES: LocationZone[] = ["TOURIST", "BUSINESS", "MALL", "RESIDENTIAL"];

function withDefaults(rows: InputRow[], start: string): InputRow[] {
  const byKey = new Map(rows.map((row) => [`${row.target_date}:${row.meal_slot}`, row]));
  const out: InputRow[] = [];
  for (let k = 0; k < 14; k++) {
    const d = addDays(start, k);
    for (const s of SLOTS) {
      out.push(byKey.get(`${d}:${s}`) ?? {
        target_date: d, meal_slot: s, weather: "SUNNY", special_event: false, is_promotion: false, confirmed_covers: 0, notes: null,
      });
    }
  }
  return out;
}

function Planning() {
  const { t, lang } = useT();
  const r = useRestaurant();
  const isOwner = r.role === "OWNER";
  const [inputs, setInputs] = useState<InputRow[]>(() => withDefaults([], r.business_date));
  const [fc, setFc] = useState<ForecastRow[]>([]);
  const [zone, setZone] = useState<LocationZone>(r.location_zone ?? "TOURIST");
  const [city, setCity] = useState(r.city ?? "Baku");
  const [coords, setCoords] = useState<[number | null, number | null]>([r.latitude ?? null, r.longitude ?? null]);
  const [resetManual, setResetManual] = useState(false);
  const [syncRes, setSyncRes] = useState<{ days: number; src: string } | null>(null);
  const [zoneSaved, setZoneSaved] = useState(false);
  const [err, setErr] = useState("");
  const [savedKey, setSavedKey] = useState("");
  const [report, setReport] = useState<ImportReport | null>(null);
  const [eod, setEod] = useState<Awaited<ReturnType<typeof api.eod>> | null>(null);
  const [retrain, setRetrain] = useState<Awaited<ReturnType<typeof api.retrain>> | null>(null);
  const [busy, setBusy] = useState("");

  const load = useCallback(() => {
    api.inputs(r.id).then((rows) => setInputs(withDefaults(rows, r.business_date))).catch((e) => setErr(errorText(e)));
    api.forecasts(r.id).then(setFc).catch((e) => setErr(errorText(e)));
  }, [r.id, r.business_date]);
  useEffect(() => { load(); }, [load]);

  async function saveRow(row: InputRow, prev: InputRow[]) {
    setErr("");
    try {
      await api.saveInput(r.id, {
        target_date: row.target_date, meal_slot: row.meal_slot, weather: row.weather,
        special_event: row.special_event, is_promotion: row.is_promotion,
        confirmed_covers: row.confirmed_covers, notes: row.notes,
      });
      setSavedKey(`${row.target_date}${row.meal_slot}`);
      load();
    } catch (e) {
      setInputs(prev);
      setErr(errorText(e));
    }
  }

  const edit = (i: number, patch: Partial<InputRow>) => {
    const prev = inputs;
    const next = [...inputs];
    next[i] = { ...next[i], ...patch, is_manual: true };
    setInputs(next);
    saveRow(next[i], prev);
  };

  async function run<T>(key: string, fn: () => Promise<T>, done: (v: T) => void) {
    setBusy(key); setErr("");
    try { done(await fn()); load(); } catch (e) { setErr(errorText(e)); } finally { setBusy(""); }
  }

  async function saveZoneCity(e: React.FormEvent) {
    e.preventDefault();
    setBusy("zone"); setErr(""); setSyncRes(null); setZoneSaved(false);
    try {
      const updated = await api.updateRestaurant(r.id, {
        name: r.name, city: city.trim() || "Baku", restaurant_type: r.restaurant_type,
        currency: r.currency, vat_rate: r.vat_rate, plan_tier: r.plan_tier,
        location_zone: zone, latitude: null, longitude: null,
      });
      setCoords([updated.latitude, updated.longitude]);
      setZoneSaved(true);
      load();
    } catch (x) { setErr(errorText(x)); } finally { setBusy(""); }
  }

  async function doSync() {
    setBusy("sync"); setErr(""); setSyncRes(null); setZoneSaved(false);
    try {
      const res: SyncReport = await api.syncInputs(r.id, resetManual);
      setCoords([res.latitude, res.longitude]);
      setSyncRes({ days: res.synced_days, src: res.weather_source });
      load();
    } catch (x) { setErr(errorText(x)); } finally { setBusy(""); }
  }

  const uniqueEvents = Array.from(
    new Map(
      inputs
        .filter((row) => row.event_label_en || row.event_label_az)
        .map((row) => [row.target_date, {
          date: row.target_date,
          kind: row.event_kind,
          label: lang === "az" ? row.event_label_az : row.event_label_en,
        }])
    ).values()
  );

  const byDay = fc.reduce<Record<string, ForecastRow[]>>((acc, f) => ((acc[f.date] ??= []).push(f), acc), {});

  return (
    <>
      <PageTitle title={t.planningTitle} />
      {err && <p className="error mb-4">{err}</p>}

      <section className="panel mb-6 space-y-3 p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="font-semibold">{t.autoIntelTitle}</h2>
            <p className="text-sm text-muted">{t.autoIntelHelp}</p>
          </div>
          {coords[0] != null && coords[1] != null && (
            <span className="rounded bg-paper px-2.5 py-1 text-xs tabular-nums text-muted">
              {t.coordsLabel}: {coords[0].toFixed(2)}°N, {coords[1].toFixed(2)}°E · Open-Meteo
            </span>
          )}
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <form onSubmit={saveZoneCity} className="flex flex-wrap items-end gap-2">
            <div>
              <label className="label" htmlFor="pl-zone">{t.zoneLabel}</label>
              <select id="pl-zone" className="field min-h-10 py-1" disabled={!isOwner || !!busy} value={zone} onChange={(e) => setZone(e.target.value as LocationZone)}>
                {ZONES.map((z) => <option key={z} value={z}>{t.zones[z]}</option>)}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="pl-city">{t.city}</label>
              <input id="pl-city" className="field min-h-10 w-36 py-1" disabled={!isOwner || !!busy} value={city} onChange={(e) => setCity(e.target.value)} />
            </div>
            {isOwner && (
              <button className="btn-quiet min-h-10 py-1" disabled={!!busy}>{busy === "zone" ? t.saving : t.save}</button>
            )}
          </form>
          <div className="ml-auto flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-1.5 text-sm text-muted">
              <input type="checkbox" className="size-4" checked={resetManual} onChange={(e) => setResetManual(e.target.checked)} />
              {t.resetManual}
            </label>
            <button type="button" className="btn-accent min-h-10 py-1" disabled={!!busy} onClick={doSync}>
              {busy === "sync" ? t.syncing : t.syncBtn}
            </button>
          </div>
        </div>
        {uniqueEvents.length > 0 && (
          <div className="flex flex-wrap gap-2 pt-1">
            {uniqueEvents.map((ev) => (
              <span key={ev.date} className={`rounded px-2 py-0.5 text-xs font-medium ${
                ev.kind === "PAYDAY" ? "bg-blue-soft text-blue"
                  : ev.kind === "MOURNING" ? "bg-paper text-muted"
                  : "bg-accent-soft text-accent"
              }`}>
                {dayLabel(ev.date, lang)} · {ev.label}
              </span>
            ))}
          </div>
        )}
        {syncRes && <p className="ok text-sm">{t.syncedOk(syncRes.days, syncRes.src)}</p>}
        {zoneSaved && <p className="ok text-sm">{t.zones[zone]} · {city}</p>}
      </section>

      <div className="grid gap-4 lg:grid-cols-3">
        <section className="panel space-y-3 p-4">
          <h2 className="font-semibold">{t.importTitle}</h2>
          <p className="text-sm text-muted">{t.importHelp}</p>
          <label className="btn-quiet w-full cursor-pointer">
            {busy === "import" ? t.loading : t.chooseFile}
            <input type="file" accept=".csv,text/csv" className="sr-only" onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) run("import", () => api.importSales(r.id, f), setReport);
              e.target.value = "";
            }} />
          </label>
          {report && (
            <div className="text-sm">
              <p>{t.imported}: <b>{report.imported}</b> · {t.updated}: <b>{report.updated}</b> · {t.rejected}: <b className={report.rejected_count ? "text-danger" : ""}>{report.rejected_count}</b>
                {report.skipped_other_restaurants > 0 && <> · {t.skipped}: {report.skipped_other_restaurants}</>}</p>
              {report.rejected.length > 0 && (
                <ul className="mt-2 max-h-32 overflow-y-auto text-danger">
                  {report.rejected.map((x) => <li key={x.line}>#{x.line}: {x.reason}</li>)}
                </ul>
              )}
            </div>
          )}
        </section>
        <section className="panel space-y-3 p-4">
          <h2 className="font-semibold">{t.eodTitle} · {dayLabel(r.business_date, lang)}</h2>
          <p className="text-sm text-muted">{t.eodHelp}</p>
          <button type="button" className="btn-primary w-full" disabled={!!busy} onClick={() => run("eod", () => api.eod(r.id), setEod)}>{t.closeDay}</button>
          {eod && (
            <div className="text-sm">
              <p>{eod.sales_rows} · {t.ingredients}: {eod.ingredients}</p>
              {eod.shortfalls.length === 0 ? <p className="text-safe">{t.noShortfall}</p> : (
                <><p className="font-medium text-danger">{t.shortfalls}</p>
                  <ul>{eod.shortfalls.map((s) => <li key={s.ingredient}>{s.ingredient}: {qty(s.shortfall, s.unit, lang)}</li>)}</ul></>
              )}
            </div>
          )}
        </section>
        <section className="panel space-y-3 p-4">
          <h2 className="font-semibold">{t.retrain}</h2>
          <p className="text-sm text-muted">{t.retrainHelp}</p>
          <button type="button" className="btn-quiet w-full" disabled={!!busy} onClick={() => run("retrain", () => api.retrain(r.id), setRetrain)}>
            {busy === "retrain" ? t.loading : t.retrain}
          </button>
          {retrain && (
            <p className="text-sm">
              {retrain.version}: <b className={retrain.activated ? "text-safe" : "text-danger"}>{retrain.activated ? t.activated : t.notActivated}</b>
              {" "}· {t.wmape} {pct(retrain.metrics.wmape, 1, lang)} · {t.coverage} {pct(retrain.metrics.coverage, 0, lang)}
              {retrain.reason && <span className="block text-muted">{retrain.reason}</span>}
            </p>
          )}
        </section>
      </div>

      <section className="mt-8">
        <h2 className="mb-1 font-semibold">{t.inputsTitle}</h2>
        <p className="mb-3 text-sm text-muted">{t.inputsHelp}</p>
        <div className="panel overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr>
              <th className="th">{t.businessDate}</th><th className="th" /><th className="th">{t.weatherCol}</th>
              <th className="th">{t.event}</th><th className="th">{t.promo}</th><th className="th">{t.covers}</th>
              <th className="th">{t.zoneImpact}</th><th className="th">{t.sourceCol}</th>
            </tr></thead>
            <tbody>
              {inputs.map((row, i) => {
                const evLabel = lang === "az" ? row.event_label_az : row.event_label_en;
                return (
                  <tr key={`${row.target_date}${row.meal_slot}`} className={savedKey === `${row.target_date}${row.meal_slot}` ? "bg-blue-soft/50" : ""}>
                    <td className="td whitespace-nowrap">
                      {row.meal_slot === "BREAKFAST" && (
                        <div className="flex flex-col gap-0.5">
                          <span className="font-medium">{dayLabel(row.target_date, lang)}</span>
                          {evLabel && (
                            <span className={`w-fit rounded px-1.5 py-0.5 text-[11px] font-medium ${
                              row.event_kind === "PAYDAY" ? "bg-blue-soft text-blue"
                                : row.event_kind === "MOURNING" ? "bg-paper text-muted"
                                : "bg-accent-soft text-accent"
                            }`}>{evLabel}</span>
                          )}
                        </div>
                      )}
                    </td>
                    <td className="td">{t.slots[row.meal_slot]}</td>
                    <td className="td">
                      <div className="flex items-center gap-2">
                        <select className="field min-h-10 w-28 shrink-0 py-1" value={row.weather} onChange={(e) => edit(i, { weather: e.target.value as Weather })}>
                          {(["SUNNY", "CLOUDY", "RAINY"] as const).map((w) => <option key={w} value={w}>{t.weather[w]}</option>)}
                        </select>
                        {row.temp_max_c != null && (
                          <span className="shrink-0 whitespace-nowrap text-xs tabular-nums text-muted">{Math.round(row.temp_max_c)}°C</span>
                        )}
                      </div>
                    </td>
                    <td className="td"><input type="checkbox" className="size-6" checked={row.special_event} onChange={(e) => edit(i, { special_event: e.target.checked })} /></td>
                    <td className="td"><input type="checkbox" className="size-6" checked={row.is_promotion} onChange={(e) => edit(i, { is_promotion: e.target.checked })} /></td>
                    <td className="td"><NumericInput integer min={0} fallback={0} commitOnEnter className="field min-h-10 w-24 py-1" value={row.confirmed_covers}
                      onCommit={(val) => {
                        const n = val ?? 0;
                        if (n !== row.confirmed_covers) edit(i, { confirmed_covers: n });
                      }} /></td>
                    <td className="td whitespace-nowrap tabular-nums">
                      {row.zone_mult != null && (
                        <span className={row.zone_mult > 1 ? "font-medium text-safe" : row.zone_mult < 1 ? "font-medium text-warn" : "text-muted"}>
                          ×{row.zone_mult.toFixed(2)}
                        </span>
                      )}
                    </td>
                    <td className="td whitespace-nowrap">
                      <span className={`rounded px-1.5 py-0.5 text-xs ${row.is_manual ? "bg-accent-soft text-accent" : "bg-paper text-muted"}`}>
                        {row.is_manual ? t.manualTag : t.autoTag}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section className="mt-8">
        <h2 className="mb-3 font-semibold">{t.forecastTable}</h2>
        <div className="panel overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr><th className="th">{t.businessDate}</th><th className="th" /><th className="th">{t.dishes}</th><th className="th">{t.min}</th><th className="th">{t.target}</th><th className="th">{t.max}</th></tr></thead>
            <tbody>
              {fc.length === 0 ? (
                <tr><td colSpan={6} className="td text-muted">{t.emptyForecasts}</td></tr>
              ) : Object.entries(byDay).map(([d, rows]) => rows.map((f, k) => (
                <tr key={f.id}>
                  <td className="td whitespace-nowrap">{k === 0 ? dayLabel(d, lang) : ""}</td>
                  <td className="td">{t.slots[f.slot]}</td>
                  <td className="td">{f.dish}</td>
                  <td className="td tabular-nums">{f.effective[0]}</td>
                  <td className="td font-semibold tabular-nums">{f.effective[1]}</td>
                  <td className="td tabular-nums">{f.effective[2]}</td>
                </tr>
              )))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
