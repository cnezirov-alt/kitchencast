"use client";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AppShell, PageTitle, Stat, useRestaurant } from "@/components/AppShell";
import { HBars, PairBars } from "@/components/Charts";
import { api, errorText, type Accuracy, type WasteReport } from "@/lib/api";
import { money, numFmt, pct, shortDayLabel } from "@/lib/format";
import { useT } from "@/lib/i18n";

export default function ReportsPage() {
  const { rid } = useParams<{ rid: string }>();
  return <AppShell rid={rid}><Reports /></AppShell>;
}

function Reports() {
  const { t, lang } = useT();
  const r = useRestaurant();
  const [acc, setAcc] = useState<Accuracy | null>(null);
  const [waste, setWaste] = useState<WasteReport | null>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    api.accuracy(r.id).then(setAcc).catch((e) => setErr(errorText(e)));
    api.wasteReport(r.id).then(setWaste).catch(() => undefined);
  }, [r.id]);

  const active = acc?.models.find((m) => m.active);
  type RestMetrics = { rows?: number; wmape?: number; coverage?: number };
  return (
    <>
      <PageTitle title={t.reportsTitle} />
      {err && <p className="error mb-4">{err}</p>}
      <section className="mb-10">
        <h2 className="text-lg font-semibold">{t.accuracyTitle}</h2>
        <p className="mb-3 text-sm text-muted">{t.accuracyHelp}</p>
        {acc && (
          <>
            <div className="mb-4 grid gap-3 sm:grid-cols-4">
              <Stat label={`${t.wmape} · ${r.name}`} value={pct(acc.overall?.wmape, 1, lang)} />
              <Stat label={`${t.coverage} · ${r.name}`} value={pct(acc.overall?.coverage, 0, lang)}
                tone={(acc.overall?.coverage ?? 0) >= 0.75 ? "safe" : "warn"} />
              <Stat label={`${t.wmape} · ${t.model} ${active?.version ?? ""}`} value={pct(active?.wmape, 1, lang)} />
              <Stat label={`${t.coverage} · ${t.model} ${active?.version ?? ""}`} value={pct(active?.coverage, 0, lang)}
                tone={(active?.coverage ?? 0) >= 0.75 ? "safe" : "warn"} />
            </div>
            {acc.days.length === 0 ? (
              <p className="panel p-6 text-sm text-muted">{t.emptyAccuracy}</p>
            ) : (
              <div className="panel p-4">
                <PairBars labels={[t.actual, t.forecast]}
                  data={acc.days.map((d) => ({ label: shortDayLabel(d.date, lang), a: d.actual, b: d.forecast }))} />
              </div>
            )}
            <h3 className="mt-6 mb-2 font-semibold">{t.models}</h3>
            <div className="panel overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr><th className="th">{t.model}</th><th className="th">{t.status}</th><th className="th">{t.wmape}</th><th className="th">{t.coverage}</th><th className="th">{t.trainRows}</th><th className="th">{r.name}</th></tr></thead>
                <tbody>
                  {acc.models.length === 0 ? (
                    <tr><td colSpan={6} className="td text-muted">{t.emptyModels}</td></tr>
                  ) : acc.models.map((m) => {
                    const mr = (m.metrics?.restaurant ?? {}) as RestMetrics;
                    return (
                      <tr key={m.id} className={m.active ? "font-medium" : "text-muted"}>
                        <td className="td">{m.version}</td><td className="td">{t.modelStatuses[m.status] ?? m.status}</td>
                        <td className="td">{pct(m.wmape, 1, lang)}</td><td className="td">{pct(m.coverage, 0, lang)}</td>
                        <td className="td">{numFmt(m.train_rows, lang)}</td>
                        <td className="td">{mr.rows ? `${pct(mr.wmape, 1, lang)} / ${pct(mr.coverage, 0, lang)} (${mr.rows} ${t.rows})` : "—"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>
      {acc && (
        <section className="mb-10">
          <h2 className="mb-3 text-lg font-semibold">{t.salesByChannel}</h2>
          <div className="panel p-4">
            <HBars
              empty={t.emptyChannelData}
              format={(v) => money(v, r.currency, lang, 0)}
              data={acc.channels.map((c) => ({
                label: `${t.channels[c.channel] ?? c.channel} (${numFmt(c.portions, lang)})`,
                value: c.revenue,
              }))}
            />
          </div>
        </section>
      )}
      <section>
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold">{t.wasteReport}</h2>
          {waste && <span className="text-muted">{t.total}: <b className="text-ink">{money(waste.total, r.currency, lang)}</b></span>}
          <div className="ml-auto flex gap-2">
            <a className="btn-quiet min-h-10 px-3 py-1 text-sm" href={api.wasteExportUrl(r.id, "csv")}>{t.exportCsv}</a>
            <a className="btn-quiet min-h-10 px-3 py-1 text-sm" href={api.wasteExportUrl(r.id, "xlsx")}>{t.exportXlsx}</a>
          </div>
        </div>
        {waste && (
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="panel p-4">
              <HBars format={(v) => money(v, r.currency, lang)} empty={t.emptyWasteData}
                data={Object.entries(waste.by_reason).map(([k, v]) => ({ label: t.reasons[k] ?? k, value: v }))} />
            </div>
            <div className="panel p-4">
              <h3 className="mb-2 font-semibold">{t.wasteByItem}</h3>
              <HBars format={(v) => money(v, r.currency, lang)} empty={t.emptyWasteData}
                data={Object.entries(waste.by_item).slice(0, 10).map(([k, v]) => ({ label: k, value: v }))} />
            </div>
          </div>
        )}
      </section>
    </>
  );
}
