"use client";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { AppShell, PageTitle, useRestaurant } from "@/components/AppShell";
import { NumericInput } from "@/components/NumericInput";
import { api, errorText, newEventId, type Dish, type Ingredient, type Reason, type WasteReport } from "@/lib/api";
import { money, numFmt, unitLabel } from "@/lib/format";
import { useT } from "@/lib/i18n";

export default function WastePage() {
  const { rid } = useParams<{ rid: string }>();
  return <AppShell rid={rid}><WasteTablet /></AppShell>;
}

type Target = { kind: "dish" | "ingredient"; id: string; name: string; rawUnit: string; unitText: string };
const REASONS: Reason[] = ["EXPIRED", "OVER_PREPPED", "ERROR", "STAFF_MEAL", "SUPPLIER_REJECT", "CUSTOMER_RETURN"];
const REASON_BG: Record<Reason, string> = {
  EXPIRED: "bg-danger",
  OVER_PREPPED: "bg-warn",
  ERROR: "bg-navy",
  STAFF_MEAL: "bg-blue",
  SUPPLIER_REJECT: "bg-accent",
  CUSTOMER_RETURN: "bg-navy/80",
};

function WasteTablet() {
  const { t, lang } = useT();
  const r = useRestaurant();
  const kitchen = r.role === "OWNER" || r.role === "CHEF";
  const [tab, setTab] = useState<"dish" | "ingredient">("dish");
  const [dishes, setDishes] = useState<Dish[]>([]);
  const [ings, setIngs] = useState<Ingredient[]>([]);
  const [target, setTarget] = useState<Target | null>(null);
  const [qtyVal, setQtyVal] = useState<number | null>(1);
  const [eventId, setEventId] = useState(() => newEventId());
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [report, setReport] = useState<WasteReport | null>(null);

  const loadReport = useCallback(() => {
    if (kitchen) api.wasteReport(r.id).then(setReport).catch(() => undefined);
  }, [kitchen, r.id]);

  useEffect(() => {
    api.dishes(r.id).then((d) => setDishes(d.filter((x) => x.is_active && x.category !== "PREP"))).catch((e) => setErr(errorText(e)));
    api.ingredients(r.id).then((i) => setIngs(i.filter((x) => x.is_active))).catch(() => undefined);
    loadReport();
  }, [r.id, loadReport]);

  function selectTarget(x: Target | null) {
    setTarget(x);
    setQtyVal(1);
    setEventId(newEventId());
    setErr("");
  }

  async function logReason(reason: Reason) {
    if (!target) return;
    if (qtyVal == null || !Number.isFinite(qtyVal) || qtyVal < 0.001) {
      setErr(`${t.quantity}: >= 0.001`);
      return;
    }
    setBusy(true); setErr(""); setMsg("");
    try {
      const out = await api.logWaste(r.id, {
        client_event_id: eventId, quantity: qtyVal, reason,
        ...(target.kind === "dish" ? { dish_id: target.id } : { ingredient_id: target.id }),
      });
      setMsg(`${target.name} × ${numFmt(qtyVal, lang, target.rawUnit === "UNIT" || target.kind === "dish" ? 0 : 3)} — ${t.reasons[reason]} · ${out.duplicate ? t.duplicate : t.logged(money(out.value, r.currency, lang))}`);
      selectTarget(null);
      loadReport();
    } catch (e) { setErr(errorText(e)); } finally { setBusy(false); }
  }

  async function reverse(id: string) {
    try { await api.reverseWaste(r.id, id); loadReport(); } catch (e) { setErr(errorText(e)); }
  }

  const items: Target[] = tab === "dish"
    ? dishes.map((d) => ({ kind: "dish", id: d.id, name: d.name, rawUnit: "UNIT", unitText: t.portions }))
    : ings.map((i) => ({ kind: "ingredient", id: i.id, name: i.name, rawUnit: i.unit, unitText: unitLabel(i.unit, lang) }));
  const step = target?.kind === "ingredient" && target.rawUnit !== "UNIT" ? 0.5 : 1;

  function nudge(delta: number) {
    const base = qtyVal != null && Number.isFinite(qtyVal) && qtyVal > 0 ? qtyVal : step;
    const next = Math.max(step, +(base + delta).toFixed(3));
    setQtyVal(next);
  }

  return (
    <>
      <PageTitle title={t.wasteTitle} />
      {msg && <p className="ok enter-once mb-4 text-base">{msg}</p>}
      {err && <p className="error mb-4">{err}</p>}
      <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
        <section>
          <div className="mb-3 flex items-center justify-between gap-3">
            <h2 className="font-semibold">{t.wasteStep1}</h2>
            <div className="flex overflow-hidden rounded-lg border border-line/90 bg-white/90 shadow-xs backdrop-blur-xs" role="tablist">
              {(["dish", "ingredient"] as const).map((k) => (
                <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => { setTab(k); selectTarget(null); }}
                  className={`min-h-12 px-4 text-sm font-medium ${tab === k ? "bg-navy text-white" : "text-ink/75 hover:bg-paper/70 hover:text-ink"}`}>
                  {k === "dish" ? t.dishes : t.ingredients}
                </button>
              ))}
            </div>
          </div>
          {items.length === 0 ? (
            <p className="panel p-6 text-muted">{t.emptyWasteItems}</p>
          ) : (
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-4">
              {items.map((x) => (
                <button key={x.id} type="button" onClick={() => selectTarget(x)} aria-pressed={target?.id === x.id}
                  className={`min-h-20 rounded-xl border px-3.5 py-3 text-left text-[15px] font-medium shadow-xs transition-all duration-150 ${target?.id === x.id ? "border-accent bg-accent-soft/90 text-ink shadow-md ring-2 ring-accent/25" : "border-[#143e36]/12 bg-white/88 backdrop-blur-xs hover:-translate-y-0.5 hover:border-blue/50 hover:bg-white hover:shadow-md"}`}>
                  {x.name}
                </button>
              ))}
            </div>
          )}
        </section>
        <section className="panel h-fit space-y-4 p-4">
          <h2 className="font-semibold">{t.wasteStep2}</h2>
          {target ? (
            <>
              <div className="text-lg font-semibold">{target.name}</div>
              <div className="flex items-center gap-2">
                <button type="button" className="btn-quiet w-14 text-xl" onClick={() => nudge(-step)} aria-label="−">−</button>
                <NumericInput nullable min={0} className="field text-center text-xl" value={qtyVal}
                  onChange={setQtyVal} aria-label={t.quantity} />
                <button type="button" className="btn-quiet w-14 text-xl" onClick={() => nudge(step)} aria-label="+">+</button>
                <span className="text-muted">{target.unitText}</span>
              </div>
              <div className="grid grid-cols-2 gap-2">
                {REASONS.map((reason) => (
                  <button key={reason} type="button" disabled={busy} onClick={() => logReason(reason)}
                    className={`btn min-h-14 text-sm text-white ${REASON_BG[reason]}`}>
                    {t.reasons[reason]}
                  </button>
                ))}
              </div>
            </>
          ) : <p className="text-muted">{t.wasteStep1}</p>}
        </section>
      </div>
      {kitchen && report && (
        <section className="mt-8">
          <h2 className="mb-2 font-semibold">{t.recentWaste}</h2>
          {report.entries.length === 0 ? (
            <p className="panel p-6 text-sm text-muted">{t.emptyWasteRecent}</p>
          ) : (
            <div className="panel overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr><th className="th">{t.name}</th><th className="th">{t.quantity}</th><th className="th">{t.status}</th><th className="th">{t.value}</th><th className="th" /></tr></thead>
                <tbody>
                  {report.entries.slice(0, 15).map((e) => (
                    <tr key={e.id} className={e.type === "REVERSAL" ? "text-muted" : ""}>
                      <td className="td">{e.item}</td>
                      <td className="td">{numFmt(e.quantity, lang, 3)}</td>
                      <td className="td">{e.type === "REVERSAL" ? t.reversed : t.reasons[e.reason]}</td>
                      <td className="td">{money(e.type === "REVERSAL" ? -e.value : e.value, r.currency, lang)}</td>
                      <td className="td text-right">
                        {e.type === "WASTE" && !e.reversed && (
                          <button type="button" className="btn-quiet min-h-10 px-3 py-1 text-sm" onClick={() => reverse(e.id)}>{t.reverse}</button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </>
  );
}
