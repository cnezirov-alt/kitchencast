"use client";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { AppShell, PageTitle, useRestaurant } from "@/components/AppShell";
import { NumericInput } from "@/components/NumericInput";
import { api, errorText, type PurchaseOrder, type Suggestion } from "@/lib/api";
import { money, numFmt, unitLabel } from "@/lib/format";
import { useT } from "@/lib/i18n";

export default function OrdersPage() {
  const { rid } = useParams<{ rid: string }>();
  return <AppShell rid={rid}><Orders /></AppShell>;
}

const STATUS_TONE: Record<string, string> = {
  DRAFT: "bg-paper text-ink", APPROVED: "bg-blue-soft text-blue", SENT: "bg-accent-soft text-accent",
  RECEIVED: "bg-safe/10 text-safe", CANCELLED: "bg-danger/10 text-danger",
};

function Orders() {
  const { t, lang } = useT();
  const r = useRestaurant();
  const owner = r.role === "OWNER";
  const purchasing = owner || r.role === "PURCHASER";
  const [sug, setSug] = useState<Suggestion[] | null>(null);
  const [orders, setOrders] = useState<PurchaseOrder[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [receivingPo, setReceivingPo] = useState<PurchaseOrder | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    Promise.all([
      api.suggestions(r.id).then(setSug),
      api.orders(r.id).then(setOrders),
    ]).catch((e) => setErr(errorText(e))).finally(() => setLoading(false));
  }, [r.id]);
  useEffect(() => { load(); }, [load]);

  async function run(fn: () => Promise<unknown>) {
    setErr(""); setBusy(true);
    try { await fn(); load(); } catch (e) { setErr(errorText(e)); } finally { setBusy(false); }
  }
  const u = (unit: string) => unitLabel(unit, lang);
  const n = (x: number, unit: string) => numFmt(x, lang, unit === "UNIT" ? 0 : 1);

  function whatsappUrl(po: PurchaseOrder) {
    const digits = (po.supplier_phone ?? "").replace(/\D/g, "");
    const lines = po.lines.map((l) => {
      const packInfo = l.pack_size > 1 ? ` (${Math.round(l.quantity / l.pack_size)} × ${n(l.pack_size, l.unit)} ${u(l.unit)})` : "";
      return `• ${l.ingredient}: ${n(l.quantity, l.unit)} ${u(l.unit)}${packInfo}`;
    }).join("\n");
    const vatPct = Math.round((po.vat_rate || 0) * 100);
    const msg = lang === "az"
      ? `Salam! ${r.name} — Sifariş PO-${po.number} (${po.order_date}):\n${lines}\n${t.subtotal}: ${po.subtotal.toFixed(2)} ${r.currency}\n${t.vat} (${vatPct}%): ${po.vat_amount.toFixed(2)} ${r.currency}\n${t.total}: ${po.total_cost.toFixed(2)} ${r.currency}`
      : `Hello! ${r.name} — Order PO-${po.number} (${po.order_date}):\n${lines}\n${t.subtotal}: ${po.subtotal.toFixed(2)} ${r.currency}\n${t.vat} (${vatPct}%): ${po.vat_amount.toFixed(2)} ${r.currency}\n${t.total}: ${po.total_cost.toFixed(2)} ${r.currency}`;
    return `https://wa.me/${digits}?text=${encodeURIComponent(msg)}`;
  }

  return (
    <>
      <PageTitle title={t.ordersTitle}>
        {purchasing && <button type="button" className="btn-accent" disabled={busy} onClick={() => run(() => api.createDrafts(r.id))}>{busy ? t.saving : t.createDrafts}</button>}
      </PageTitle>
      {err && <p className="error mb-4">{err}</p>}
      <section className="mb-8">
        <h2 className="font-semibold">{t.suggestionsTitle}</h2>
        <p className="mb-3 text-sm text-muted">{t.suggestionsHelp}</p>
        {loading && !sug ? <p className="text-muted">{t.loading}</p> : (sug && sug.length === 0) ? (
          <p className="panel p-6 text-sm text-muted">{t.emptySuggestions}</p>
        ) : sug ? (
          <div className="panel overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr>
                <th className="th">{t.ingredients}</th><th className="th">{t.supplier}</th><th className="th">{t.period}</th>
                <th className="th">{t.need}</th><th className="th">{t.safety}</th><th className="th">{t.usable}</th>
                <th className="th">{t.onOrder}</th><th className="th">{t.order}</th><th className="th">{t.value}</th>
              </tr></thead>
              <tbody>
                {sug.map((s) => (
                  <tr key={s.ingredient_id} className={s.order_qty > 0 ? "" : "text-muted"}>
                    <td className="td font-medium">{s.ingredient}</td>
                    <td className="td">{s.supplier}</td>
                    <td className="td whitespace-nowrap">{s.period_days} {t.daysShort}</td>
                    <td className="td whitespace-nowrap tabular-nums">{n(s.need, s.unit)}</td>
                    <td className="td whitespace-nowrap tabular-nums">{n(s.safety_stock, s.unit)}</td>
                    <td className="td whitespace-nowrap tabular-nums">{n(s.usable_stock, s.unit)}</td>
                    <td className="td whitespace-nowrap tabular-nums">{n(s.on_order, s.unit)}</td>
                    <td className="td whitespace-nowrap font-semibold tabular-nums">
                      {s.order_qty > 0 ? (
                        <>
                          {n(s.order_qty, s.unit)} {u(s.unit)}
                          {s.pack_size > 1 && <span className="ml-1 text-xs font-normal text-muted">({s.packs} × {n(s.pack_size, s.unit)})</span>}
                        </>
                      ) : "—"}
                    </td>
                    <td className="td whitespace-nowrap">{s.order_qty > 0 ? money(s.line_cost, r.currency, lang, 0) : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </section>
      <section className="space-y-4">
        {orders.length === 0 && <p className="text-muted">{t.noOrders}</p>}
        {orders.map((po) => (
          <article key={po.id} className="panel p-4">
            <div className="flex flex-wrap items-center gap-3">
              <h3 className="text-lg font-semibold">PO-{po.number} · {po.supplier}</h3>
              <span className={`rounded px-2 py-0.5 text-sm ${STATUS_TONE[po.status]}`}>{t.statuses[po.status]}</span>
              {po.partially_received && (
                <span className="rounded bg-warn/15 px-2 py-0.5 text-xs font-medium text-warn">{t.partiallyReceived}</span>
              )}
              {po.invoice_ref && (
                <span className="rounded bg-paper px-2 py-0.5 text-xs text-muted">{t.invoiceRef}: {po.invoice_ref}</span>
              )}
              <span className="text-sm text-muted">
                {t.subtotal}: {money(po.subtotal, r.currency, lang)} · {t.vat} ({Math.round((po.vat_rate || 0) * 100)}%): {money(po.vat_amount, r.currency, lang)} · {t.total}: <b className="text-ink">{money(po.total_cost, r.currency, lang)}</b>
              </span>
              <div className="ml-auto flex flex-wrap gap-2">
                <a className="btn-quiet min-h-10 px-3 py-1 text-sm" href={api.exportUrl(r.id, po.id, "pdf")}>PDF</a>
                <a className="btn-quiet min-h-10 px-3 py-1 text-sm" href={api.exportUrl(r.id, po.id, "xlsx")}>Excel</a>
                <a className="btn-quiet min-h-10 px-3 py-1 text-sm" href={whatsappUrl(po)} target="_blank" rel="noreferrer">{t.sendWhatsApp}</a>
                {owner && po.status === "DRAFT" && <button type="button" className="btn-primary min-h-10 py-1" disabled={busy} onClick={() => run(() => api.orderAction(r.id, po.id, "approve"))}>{t.approve}</button>}
                {owner && (po.status === "DRAFT" || po.status === "APPROVED") && <button type="button" className="btn-danger min-h-10 py-1" disabled={busy} onClick={() => run(() => api.orderAction(r.id, po.id, "cancel"))}>{t.cancelOrder}</button>}
                {purchasing && po.status === "APPROVED" && <button type="button" className="btn-primary min-h-10 py-1" disabled={busy} onClick={() => run(() => api.orderAction(r.id, po.id, "send"))}>{t.markSent}</button>}
                {purchasing && po.status === "SENT" && <button type="button" className="btn-accent min-h-10 py-1" disabled={busy} onClick={() => setReceivingPo(po)}>{t.receiveAll}</button>}
              </div>
            </div>
            <table className="mt-3 w-full text-sm">
              <tbody>
                {po.lines.map((l) => (
                  <tr key={l.id}>
                    <td className="td">{l.ingredient}</td>
                    <td className="td tabular-nums">
                      {purchasing && po.status === "DRAFT" ? (
                        <NumericInput min={0} fallback={l.quantity} commitOnEnter className="field min-h-10 w-28 py-1" value={l.quantity}
                          onCommit={(val) => {
                            if (val != null && val !== l.quantity) {
                              run(() => api.editLine(r.id, po.id, l.id, val));
                            }
                          }} />
                      ) : n(l.quantity, l.unit)} {u(l.unit)}
                      {l.pack_size > 1 && <span className="ml-1 text-xs text-muted">({Math.round(l.quantity / l.pack_size)} × {n(l.pack_size, l.unit)})</span>}
                    </td>
                    <td className="td">{money(l.unit_cost, r.currency, lang)}</td>
                    <td className="td">{money(l.quantity * l.unit_cost, r.currency, lang)}</td>
                    <td className="td text-muted">{l.qty_received > 0 && `✓ ${n(l.qty_received, l.unit)} / ${n(l.quantity, l.unit)}`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </article>
        ))}
      </section>
      {receivingPo && (
        <ReceiveModal
          po={receivingPo}
          currency={r.currency}
          onClose={() => setReceivingPo(null)}
          onSubmitted={async (quantities, unit_costs, invoice_ref) => {
            await api.receiveOrder(r.id, receivingPo.id, { quantities, unit_costs, invoice_ref });
            setReceivingPo(null);
            load();
          }}
        />
      )}
    </>
  );
}

function ReceiveModal({ po, currency, onClose, onSubmitted }: {
  po: PurchaseOrder;
  currency: string;
  onClose: () => void;
  onSubmitted: (quantities: Record<string, number>, unit_costs: Record<string, number>, invoice_ref: string | null) => Promise<void>;
}) {
  const { t, lang } = useT();
  const [qtys, setQtys] = useState<Record<string, number>>(() =>
    Object.fromEntries(po.lines.map((l) => [l.id, Math.max(0, +(l.quantity - l.qty_received).toFixed(3))]))
  );
  const [costs, setCosts] = useState<Record<string, number>>(() =>
    Object.fromEntries(po.lines.map((l) => [l.id, l.unit_cost]))
  );
  const [invoiceRef, setInvoiceRef] = useState(po.invoice_ref ?? "");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr(""); setBusy(true);
    try {
      const qOut: Record<string, number> = {};
      const cOut: Record<string, number> = {};
      for (const l of po.lines) {
        const q = qtys[l.id] ?? 0;
        const c = costs[l.id] ?? l.unit_cost;
        qOut[l.id] = Number.isFinite(q) && q >= 0 ? q : 0;
        if (Number.isFinite(c) && c >= 0) cOut[l.id] = c;
      }
      await onSubmitted(qOut, cOut, invoiceRef.trim() || null);
    } catch (e) { setErr(errorText(e)); } finally { setBusy(false); }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/45 p-4 backdrop-blur-xs" role="dialog" aria-modal="true">
      <div className="panel w-full max-w-2xl space-y-4 p-6">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">{t.receiveModalTitle} · PO-{po.number}</h2>
          <button type="button" className="text-sm text-muted hover:text-ink" onClick={onClose}>{t.close}</button>
        </div>
        <form onSubmit={submit} className="space-y-4">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr>
                <th className="th">{t.ingredients}</th><th className="th">{t.remaining}</th>
                <th className="th">{t.deliveredQty}</th><th className="th">{t.actualPrice} ({currency})</th>
              </tr></thead>
              <tbody>
                {po.lines.map((l) => {
                  const rem = Math.max(0, +(l.quantity - l.qty_received).toFixed(3));
                  return (
                    <tr key={l.id}>
                      <td className="td font-medium">{l.ingredient}</td>
                      <td className="td whitespace-nowrap tabular-nums text-muted">{numFmt(rem, lang, l.unit === "UNIT" ? 0 : 2)} {unitLabel(l.unit, lang)}</td>
                      <td className="td"><NumericInput className="field min-h-10 w-28 py-1" min={0} fallback={0} value={qtys[l.id] ?? 0} onChange={(val) => setQtys((cur) => ({ ...cur, [l.id]: val ?? 0 }))} /></td>
                      <td className="td"><NumericInput className="field min-h-10 w-28 py-1" min={0} fallback={l.unit_cost} value={costs[l.id] ?? l.unit_cost} onChange={(val) => setCosts((cur) => ({ ...cur, [l.id]: val ?? l.unit_cost }))} /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div>
            <label className="label" htmlFor="inv-ref">{t.invoiceRef}</label>
            <input id="inv-ref" className="field" maxLength={64} placeholder="EQ-2025-00142" value={invoiceRef} onChange={(e) => setInvoiceRef(e.target.value)} />
          </div>
          {err && <p className="error">{err}</p>}
          <div className="flex justify-end gap-2">
            <button type="button" className="btn-quiet" onClick={onClose}>{t.cancel}</button>
            <button className="btn-accent" disabled={busy}>{busy ? t.saving : t.confirmReceive}</button>
          </div>
        </form>
      </div>
    </div>
  );
}
