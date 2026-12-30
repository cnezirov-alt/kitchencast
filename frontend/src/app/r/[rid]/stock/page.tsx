"use client";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { AppShell, PageTitle, Stat, useRestaurant } from "@/components/AppShell";
import { NumericInput } from "@/components/NumericInput";
import { api, errorText, type Alert, type Movement, type StockRow } from "@/lib/api";
import { dateTimeLabel, dayLabel, money, numFmt, qty, unitLabel } from "@/lib/format";
import { useT } from "@/lib/i18n";

export default function StockPage() {
  const { rid } = useParams<{ rid: string }>();
  return <AppShell rid={rid}><Stock /></AppShell>;
}

function Stock() {
  const { t, lang } = useT();
  const r = useRestaurant();
  const canEdit = r.role === "OWNER" || r.role === "PURCHASER";
  const [rows, setRows] = useState<StockRow[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [moves, setMoves] = useState<Movement[]>([]);
  const [input, setInput] = useState<Record<string, number | null>>({});
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.stock(r.id).then(setRows).catch((e) => setErr(errorText(e)));
    api.alerts(r.id).then(setAlerts).catch(() => undefined);
    api.movements(r.id).then(setMoves).catch(() => undefined);
  }, [r.id]);
  useEffect(() => { load(); }, [load]);

  async function act(row: StockRow, kind: "count" | "receive") {
    const v = input[row.ingredient_id];
    if (v == null || !Number.isFinite(v) || v < 0) return;
    if (kind === "receive" && v < 0.001) {
      setErr(`${t.receive}: >= 0.001`);
      return;
    }
    setBusy(true); setErr(""); setMsg("");
    try {
      if (kind === "count") {
        const out = await api.count(r.id, row.ingredient_id, v);
        setMsg(`${row.name}: ${t.difference} ${numFmt(out.difference, lang, row.unit === "UNIT" ? 0 : 3)}`);
      } else {
        await api.receive(r.id, row.ingredient_id, v);
        setMsg(`${row.name}: +${qty(v, row.unit, lang)}`);
      }
      setInput((cur) => ({ ...cur, [row.ingredient_id]: null }));
      load();
    } catch (e) { setErr(errorText(e)); } finally { setBusy(false); }
  }

  const total = rows.reduce((s, x) => s + x.value, 0);
  return (
    <>
      <PageTitle title={t.stockTitle} />
      <div className="mb-5 grid gap-3 sm:grid-cols-3">
        <Stat label={t.value} value={money(total, r.currency, lang, 0)} />
        <Stat label={t.expiryAlerts} value={alerts.length} tone={alerts.length ? "warn" : "safe"} />
        <Stat label={t.ingredients} value={rows.length} />
      </div>
      {msg && <p className="ok mb-3">{msg}</p>}
      {err && <p className="error mb-3">{err}</p>}
      <div className="panel overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr><th className="th">{t.name}</th><th className="th">{t.onHand}</th><th className="th">{t.value}</th><th className="th">{t.nextExpiry}</th><th className="th">{t.supplier}</th>{canEdit && <th className="th">{t.count} / {t.receive}</th>}</tr></thead>
          <tbody>
            {rows.length === 0 ? (
              <tr><td colSpan={canEdit ? 6 : 5} className="td text-muted">{t.emptyStock}</td></tr>
            ) : rows.map((x) => {
              const alert = alerts.find((a) => a.ingredient === x.name);
              return (
                <tr key={x.ingredient_id}>
                  <td className="td font-medium">{x.name}</td>
                  <td className="td whitespace-nowrap tabular-nums">{qty(x.on_hand, x.unit, lang)}</td>
                  <td className="td whitespace-nowrap">{money(x.value, r.currency, lang)}</td>
                  <td className={`td ${alert ? (alert.level === "AMBER" ? "font-medium text-warn" : "font-medium text-danger") : ""}`}>
                    {x.next_expiry ? dateTimeLabel(x.next_expiry, lang) : "—"}
                    {alert && ` · ${t.hoursLeft(alert.hours_left)}`}
                  </td>
                  <td className="td">{x.supplier ?? "—"}</td>
                  {canEdit && (
                    <td className="td">
                      <div className="flex gap-1">
                        <NumericInput nullable min={0} className="field min-h-10 w-24 py-1" placeholder={unitLabel(x.unit, lang)}
                          value={input[x.ingredient_id] ?? null} onChange={(val) => setInput((cur) => ({ ...cur, [x.ingredient_id]: val }))} />
                        <button type="button" disabled={busy} className="btn-quiet min-h-10 px-2 py-1 text-sm" onClick={() => act(x, "count")}>{t.count}</button>
                        <button type="button" disabled={busy} className="btn-quiet min-h-10 px-2 py-1 text-sm" onClick={() => act(x, "receive")}>{t.receive}</button>
                      </div>
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <h2 className="mt-8 mb-2 font-semibold">{t.movements}</h2>
      <div className="panel max-h-96 overflow-auto">
        <table className="w-full text-sm">
          <thead><tr><th className="th">{t.businessDate}</th><th className="th">{t.name}</th><th className="th">{t.type}</th><th className="th">{t.quantity}</th></tr></thead>
          <tbody>
            {moves.length === 0 ? (
              <tr><td colSpan={4} className="td text-muted">{t.emptyMovements}</td></tr>
            ) : moves.slice(0, 100).map((m) => (
              <tr key={m.id}>
                <td className="td whitespace-nowrap">{dayLabel(m.business_date, lang)}</td><td className="td">{m.ingredient}</td><td className="td">{t.movementTypes[m.type] ?? m.type}</td>
                <td className={`td whitespace-nowrap tabular-nums ${m.quantity < 0 ? "text-danger" : "text-safe"}`}>{m.quantity > 0 ? "+" : ""}{qty(m.quantity, m.unit, lang)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
