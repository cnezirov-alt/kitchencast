"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AppShell, PageTitle, Stat } from "@/components/AppShell";
import { api, errorText, type HqOverview, type HqPendingOrder } from "@/lib/api";
import { dayLabel, money, numFmt, pct } from "@/lib/format";
import { useT } from "@/lib/i18n";

export default function HqPage() {
  return <AppShell><HqDashboard /></AppShell>;
}

function waHref(po: HqPendingOrder, lang: "en" | "az") {
  const digits = (po.supplier_phone ?? "").replace(/\D/g, "");
  const msg = lang === "az"
    ? `Salam! ${po.restaurant_name} adından PO-${po.number} sifarişi (${po.lines_count} sətir, cəmi ${po.total_cost.toFixed(2)} ${po.currency}, ƏDV daxil).`
    : `Hello! Purchase order PO-${po.number} from ${po.restaurant_name} (${po.lines_count} lines, total ${po.total_cost.toFixed(2)} ${po.currency} incl. VAT).`;
  return `https://wa.me/${digits}?text=${encodeURIComponent(msg)}`;
}

function HqDashboard() {
  const { t, lang } = useT();
  const [data, setData] = useState<HqOverview | null>(null);
  const [err, setErr] = useState("");
  const [busyId, setBusyId] = useState("");

  const load = useCallback(() => {
    setErr("");
    api.hq().then(setData).catch((e) => setErr(errorText(e)));
  }, []);
  useEffect(() => { load(); }, [load]);

  async function approvePo(po: HqPendingOrder) {
    setBusyId(po.id); setErr("");
    try {
      await api.orderAction(po.restaurant_id, po.id, "approve");
      load();
    } catch (e) { setErr(errorText(e)); } finally { setBusyId(""); }
  }

  return (
    <>
      <PageTitle title={t.hqTitle}>
        <Link href="/restaurants" className="btn-quiet">{t.restaurants}</Link>
      </PageTitle>
      <p className="mb-5 max-w-3xl text-muted">{t.hqIntro}</p>
      {err && <p className="error mb-4">{err}</p>}
      {!data ? <p className="text-muted">{t.loading}</p> : (
        <>
          <div className="mb-8 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <Stat label={t.branches} value={numFmt(data.branch_count, lang)} />
            <Stat label={t.totalStock} value={money(data.total_stock_value, "AZN", lang)} />
            <Stat label={t.totalWaste} value={money(data.total_waste_value, "AZN", lang)} tone={data.total_waste_value > 0 ? "warn" : undefined} />
            <Stat label={t.expiryAlerts} value={numFmt(data.total_alerts, lang)} tone={data.red_alerts > 0 ? "danger" : data.total_alerts > 0 ? "warn" : "safe"} />
            <Stat label={t.pendingOrders} value={numFmt(data.pending_pos_count, lang)} tone={data.pending_pos_count > 0 ? "warn" : "safe"} />
          </div>

          <section className="mb-8">
            <h2 className="mb-3 text-lg font-semibold">{t.pendingOrders}</h2>
            {data.pending_orders.length === 0 ? (
              <p className="panel p-6 text-sm text-muted">{t.noPendingOrders}</p>
            ) : (
              <div className="panel overflow-x-auto">
                <table className="w-full text-sm">
                  <thead><tr>
                    <th className="th">{t.branches}</th><th className="th">PO</th><th className="th">{t.supplier}</th>
                    <th className="th">{t.businessDate}</th><th className="th">{t.subtotal}</th><th className="th">{t.vat}</th>
                    <th className="th">{t.total}</th><th className="th" />
                  </tr></thead>
                  <tbody>
                    {data.pending_orders.map((po) => (
                      <tr key={po.id}>
                        <td className="td font-medium"><Link href={`/r/${po.restaurant_id}/orders`} className="text-blue hover:underline">{po.restaurant_name}</Link></td>
                        <td className="td whitespace-nowrap">PO-{po.number}</td>
                        <td className="td">{po.supplier}</td>
                        <td className="td whitespace-nowrap">{dayLabel(po.order_date, lang)}</td>
                        <td className="td whitespace-nowrap tabular-nums">{money(po.subtotal, po.currency, lang)}</td>
                        <td className="td whitespace-nowrap tabular-nums">{money(po.vat_amount, po.currency, lang)}</td>
                        <td className="td whitespace-nowrap font-semibold tabular-nums">{money(po.total_cost, po.currency, lang)}</td>
                        <td className="td text-right">
                          <div className="flex justify-end gap-2">
                            <a className="btn-quiet min-h-10 px-3 py-1 text-sm" href={api.exportUrl(po.restaurant_id, po.id, "pdf")}>PDF</a>
                            <a className="btn-quiet min-h-10 px-3 py-1 text-sm" href={waHref(po, lang)} target="_blank" rel="noreferrer">{t.sendWhatsApp}</a>
                            {po.can_approve && (
                              <button type="button" className="btn-primary min-h-10 px-3 py-1 text-sm" disabled={busyId === po.id} onClick={() => approvePo(po)}>
                                {busyId === po.id ? t.saving : t.approve}
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section>
            <h2 className="mb-3 text-lg font-semibold">{t.branches}</h2>
            <div className="panel overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr>
                  <th className="th">{t.name}</th><th className="th">{t.city}</th><th className="th">{t.planCol}</th>
                  <th className="th">{t.stockTitle}</th><th className="th">{t.nav.waste}</th><th className="th">{t.expiryAlerts}</th>
                  <th className="th">{t.wmape}</th><th className="th">{t.pendingOrders}</th><th className="th" />
                </tr></thead>
                <tbody>
                  {data.branches.length === 0 ? (
                    <tr><td colSpan={9} className="td text-muted">{t.noRestaurants}</td></tr>
                  ) : data.branches.map((b) => (
                    <tr key={b.id}>
                      <td className="td font-medium">{b.name}</td>
                      <td className="td">
                        {b.city} · {t.restaurantTypes[b.restaurant_type] ?? b.restaurant_type}
                        {b.location_zone && <span className="ml-2 rounded bg-accent-soft px-1.5 py-0.5 text-xs text-accent">{t.zones[b.location_zone] ?? b.location_zone}</span>}
                      </td>
                      <td className="td">{t.planTiers[b.plan_tier] ?? b.plan_tier}</td>
                      <td className="td whitespace-nowrap tabular-nums">{money(b.stock_value, b.currency, lang)}</td>
                      <td className="td whitespace-nowrap tabular-nums">{money(b.waste_value, b.currency, lang)}</td>
                      <td className={`td tabular-nums ${b.red_alerts > 0 ? "font-semibold text-danger" : ""}`}>{b.alert_count}</td>
                      <td className="td whitespace-nowrap tabular-nums">{pct(b.wmape, 1, lang)}</td>
                      <td className="td tabular-nums">{b.pending_pos}</td>
                      <td className="td text-right"><Link href={`/r/${b.id}`} className="btn-quiet min-h-10 px-3 py-1 text-sm">{t.openBranch}</Link></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </>
  );
}
