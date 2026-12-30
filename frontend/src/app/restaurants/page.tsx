"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell, PageTitle } from "@/components/AppShell";
import { api, errorText, type LocationZone, type Restaurant } from "@/lib/api";
import { useT } from "@/lib/i18n";

const TYPES = ["Cafe", "Casual Dining", "Fine Dining", "Food Stall", "Tea House"];
const TIERS = ["STARTER", "PRO", "CHAIN"] as const;
const ZONES: LocationZone[] = ["TOURIST", "BUSINESS", "MALL", "RESIDENTIAL"];

export default function RestaurantsPage() {
  return <AppShell wide={false}><List /></AppShell>;
}

function List() {
  const { t } = useT();
  const [rows, setRows] = useState<Restaurant[] | null>(null);
  const [err, setErr] = useState("");
  const [form, setForm] = useState({ name: "", city: "Baku", restaurant_type: "Casual Dining", plan_tier: "STARTER", location_zone: "TOURIST" as LocationZone });
  const [open, setOpen] = useState(false);

  const load = () => api.restaurants().then(setRows).catch((e) => setErr(errorText(e)));
  useEffect(() => { load(); }, []);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setErr("");
    try {
      await api.createRestaurant(form);
      setOpen(false);
      setForm({ name: "", city: "Baku", restaurant_type: "Casual Dining", plan_tier: "STARTER", location_zone: "TOURIST" });
      load();
    } catch (error) { setErr(errorText(error)); }
  }

  const canHq = Boolean(rows?.some((r) => r.role === "OWNER" || r.role === "CHEF"));

  return (
    <>
      <PageTitle title={t.restaurants}>
        {canHq && <Link href="/hq" className="btn-accent">{t.hqTitle}</Link>}
        <button type="button" className="btn-primary" onClick={() => setOpen((v) => !v)}>{t.newRestaurant}</button>
      </PageTitle>
      {err && <p className="error mb-4">{err}</p>}
      {open && (
        <form onSubmit={create} className="panel mb-6 grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-[2fr_1fr_1fr_1fr_1fr_auto] sm:items-end">
          <div><label className="label" htmlFor="rn">{t.name}</label>
            <input id="rn" className="field" required maxLength={120} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
          <div><label className="label" htmlFor="rc">{t.city}</label>
            <input id="rc" className="field" maxLength={60} value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} /></div>
          <div><label className="label" htmlFor="rt">{t.type}</label>
            <select id="rt" className="field" value={form.restaurant_type} onChange={(e) => setForm({ ...form, restaurant_type: e.target.value })}>
              {TYPES.map((x) => <option key={x} value={x}>{t.restaurantTypes[x] ?? x}</option>)}
            </select></div>
          <div><label className="label" htmlFor="rz">{t.zoneLabel}</label>
            <select id="rz" className="field" value={form.location_zone} onChange={(e) => setForm({ ...form, location_zone: e.target.value as LocationZone })}>
              {ZONES.map((x) => <option key={x} value={x}>{t.zones[x] ?? x}</option>)}
            </select></div>
          <div><label className="label" htmlFor="rp">{t.planCol}</label>
            <select id="rp" className="field" value={form.plan_tier} onChange={(e) => setForm({ ...form, plan_tier: e.target.value })}>
              {TIERS.map((x) => <option key={x} value={x}>{t.planTiers[x] ?? x}</option>)}
            </select></div>
          <button className="btn-primary">{t.create}</button>
        </form>
      )}
      {rows === null ? <p className="text-muted">{t.loading}</p> : rows.length === 0 ? (
        <p className="panel p-6 text-muted">{t.noRestaurants}</p>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2">
          {rows.map((r) => (
            <li key={r.id}>
              <Link href={`/r/${r.id}`} className="panel enter-once group relative block overflow-hidden p-5 transition-all duration-200 hover:-translate-y-0.5 hover:border-blue/45 hover:shadow-[0_18px_36px_-18px_rgba(15,54,47,0.24)]">
                <div className="absolute inset-x-0 top-0 h-[3px] bg-gradient-to-r from-navy via-blue to-accent opacity-80 transition-opacity group-hover:opacity-100" aria-hidden="true" />
                <div className="flex items-start justify-between gap-2">
                  <div className="text-lg font-bold tracking-tight text-ink group-hover:text-navy">{r.name}</div>
                  {r.tier_info && (
                    <span className="shrink-0 whitespace-nowrap rounded-md bg-paper/90 px-2.5 py-0.5 text-xs font-medium text-muted">
                      {r.tier_info.price_azn} AZN{t.perMonth}
                    </span>
                  )}
                </div>
                <div className="mt-1 text-sm text-muted">
                  {[r.city, t.restaurantTypes[r.restaurant_type] ?? r.restaurant_type, t.planTiers[r.plan_tier] ?? r.plan_tier].filter(Boolean).join(" · ")}
                </div>
                <div className="mt-3.5 flex flex-wrap items-center gap-2">
                  <span className="inline-block rounded-md bg-blue-soft px-2.5 py-0.5 text-xs font-semibold text-blue">{t.roles[r.role]}</span>
                  <span className="inline-block rounded-md bg-accent-soft px-2.5 py-0.5 text-xs font-semibold text-accent">{t.zones[r.location_zone] ?? r.location_zone}</span>
                  {r.tier_info && (
                    <span className="ml-auto text-xs font-medium text-muted">
                      {t.dishes}: {r.tier_info.active_dishes}{r.tier_info.max_dishes < 9999 ? ` / ${r.tier_info.max_dishes}` : ""}
                    </span>
                  )}
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
