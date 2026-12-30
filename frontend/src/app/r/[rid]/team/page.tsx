"use client";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { AppShell, PageTitle, useRestaurant } from "@/components/AppShell";
import { api, errorText, type Member, type Role } from "@/lib/api";
import { useT } from "@/lib/i18n";

export default function TeamPage() {
  const { rid } = useParams<{ rid: string }>();
  return <AppShell rid={rid} wide={false}><Team /></AppShell>;
}

const ROLES: Role[] = ["OWNER", "CHEF", "PURCHASER", "COOK"];

function Team() {
  const { t } = useT();
  const r = useRestaurant();
  const owner = r.role === "OWNER";
  const [rows, setRows] = useState<Member[]>([]);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("COOK");
  const [err, setErr] = useState("");

  const load = useCallback(() => { api.members(r.id).then(setRows).catch((e) => setErr(errorText(e))); }, [r.id]);
  useEffect(() => { load(); }, [load]);

  async function run(fn: () => Promise<unknown>): Promise<boolean> {
    setErr("");
    try { await fn(); load(); return true; } catch (e) { setErr(errorText(e)); return false; }
  }

  return (
    <>
      <PageTitle title={t.teamTitle}>
        {r.tier_info && (
          <span className="rounded bg-paper px-2.5 py-1 text-xs text-muted">
            {t.planTiers[r.plan_tier] ?? r.plan_tier}: {r.tier_info.member_count}
            {r.tier_info.max_members < 9999 ? ` / ${r.tier_info.max_members}` : ""}
          </span>
        )}
      </PageTitle>
      {err && <p className="error mb-4">{err}</p>}
      <div className="panel overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr><th className="th">{t.fullName}</th><th className="th">{t.email}</th><th className="th">{t.role}</th><th className="th" /></tr></thead>
          <tbody>
            {rows.map((m) => (
              <tr key={m.id}>
                <td className="td font-medium">{m.full_name}</td>
                <td className="td">{m.email}</td>
                <td className="td">
                  {owner ? (
                    <select className="field min-h-10 py-1" value={m.role} onChange={(e) => run(() => api.setRole(r.id, m.id, e.target.value as Role))}>
                      {ROLES.map((x) => <option key={x} value={x}>{t.roles[x]}</option>)}
                    </select>
                  ) : t.roles[m.role]}
                </td>
                <td className="td text-right">{owner && <button type="button" className="btn-danger min-h-10 px-3 py-1" onClick={() => run(() => api.removeMember(r.id, m.id))}>{t.remove}</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {owner && (
        <form className="panel mt-4 grid gap-2 p-4 sm:grid-cols-[2fr_1fr_auto] sm:items-end"
          onSubmit={async (e) => { e.preventDefault(); if (await run(() => api.addMember(r.id, email, role))) setEmail(""); }}>
          <div><label className="label">{t.addMember} · {t.email}</label><input className="field" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></div>
          <div><label className="label">{t.role}</label><select className="field" value={role} onChange={(e) => setRole(e.target.value as Role)}>{ROLES.map((x) => <option key={x} value={x}>{t.roles[x]}</option>)}</select></div>
          <button className="btn-primary">{t.add}</button>
        </form>
      )}
      {owner && <p className="mt-3 text-sm text-muted">{t.lastOwner}</p>}
    </>
  );
}
