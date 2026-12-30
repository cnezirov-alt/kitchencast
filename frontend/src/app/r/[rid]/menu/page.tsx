"use client";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { AppShell, PageTitle, useRestaurant } from "@/components/AppShell";
import { NumericInput } from "@/components/NumericInput";
import { api, errorText, type Dish, type Ingredient, type RecipeLine, type Supplier } from "@/lib/api";
import { money, numFmt, pct, qty, unitLabel } from "@/lib/format";
import { useT } from "@/lib/i18n";

export default function MenuPage() {
  const { rid } = useParams<{ rid: string }>();
  return <AppShell rid={rid}><Menu /></AppShell>;
}

const CATEGORIES = ["STARTER", "SOUP", "MAIN", "SIDE", "DESSERT", "DRINK"];
const RECIPE_UNITS = ["G", "KG", "ML", "L", "UNIT"];

function Menu() {
  const { t } = useT();
  const r = useRestaurant();
  const [tab, setTab] = useState<"dishes" | "subrecipes" | "ingredients" | "suppliers">("dishes");
  const [dishes, setDishes] = useState<Dish[]>([]);
  const [ings, setIngs] = useState<Ingredient[]>([]);
  const [sups, setSups] = useState<Supplier[]>([]);
  const [err, setErr] = useState("");

  const load = useCallback(() => {
    api.dishes(r.id).then(setDishes).catch((e) => setErr(errorText(e)));
    api.ingredients(r.id).then(setIngs).catch(() => undefined);
    api.suppliers(r.id).then(setSups).catch(() => undefined);
  }, [r.id]);
  useEffect(() => { load(); }, [load]);

  const regularDishes = dishes.filter((d) => d.category !== "PREP");
  const subDishes = dishes.filter((d) => d.category === "PREP");

  return (
    <>
      <PageTitle title={t.menuTitle}>
        <div className="flex flex-wrap overflow-hidden rounded-lg border border-line/90 bg-white/90 shadow-xs backdrop-blur-xs" role="tablist">
          {(["dishes", "subrecipes", "ingredients", "suppliers"] as const).map((k) => (
            <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
              className={`min-h-12 px-4 text-sm font-medium ${tab === k ? "bg-navy text-white" : "text-ink/75 hover:bg-paper/70 hover:text-ink"}`}>
              {k === "dishes" ? t.dishes : k === "subrecipes" ? t.subRecipes : k === "ingredients" ? t.ingredients : t.suppliers}
            </button>
          ))}
        </div>
      </PageTitle>
      {err && <p className="error mb-4">{err}</p>}
      {tab === "dishes" && <Dishes dishes={regularDishes} subDishes={subDishes} ings={ings} reload={load} canEdit={r.role === "OWNER" || r.role === "CHEF"} />}
      {tab === "subrecipes" && <SubRecipes dishes={subDishes} ings={ings} reload={load} canEdit={r.role === "OWNER" || r.role === "CHEF"} />}
      {tab === "ingredients" && <Ingredients ings={ings} sups={sups} reload={load} canEdit={r.role === "OWNER" || r.role === "PURCHASER"} />}
      {tab === "suppliers" && <Suppliers sups={sups} reload={load} canEdit={r.role === "OWNER" || r.role === "PURCHASER"} />}
    </>
  );
}

function Dishes({ dishes, subDishes, ings, reload, canEdit }: { dishes: Dish[]; subDishes: Dish[]; ings: Ingredient[]; reload: () => void; canEdit: boolean }) {
  const { t, lang } = useT();
  const r = useRestaurant();
  const [sel, setSel] = useState<string | null>(null);
  const dish = dishes.find((d) => d.id === sel) ?? null;
  const [newDish, setNewDish] = useState({ name: "", category: "MAIN", menu_price: 10 });
  const [err, setErr] = useState("");

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setErr("");
    try {
      const d = await api.saveDish(r.id, newDish);
      setSel(d.id);
      setNewDish({ name: "", category: "MAIN", menu_price: 10 });
      reload();
    } catch (x) { setErr(errorText(x)); }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_1.3fr]">
      <div>
        {r.tier_info && (
          <p className="mb-2 text-xs text-muted">
            {t.planTiers[r.plan_tier] ?? r.plan_tier}: {r.tier_info.active_dishes}
            {r.tier_info.max_dishes < 9999 ? ` / ${r.tier_info.max_dishes}` : ""} {t.dishes.toLowerCase()}
          </p>
        )}
        <div className="panel overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr><th className="th">{t.name}</th><th className="th">{t.price}</th><th className="th">{t.costPerPortion}</th></tr></thead>
            <tbody>
              {dishes.length === 0 ? (
                <tr><td colSpan={3} className="td text-muted">{t.emptyDishes}</td></tr>
              ) : dishes.map((d) => (
                <tr key={d.id} onClick={() => setSel(d.id)} className={`cursor-pointer ${sel === d.id ? "bg-blue-soft" : "hover:bg-paper"} ${d.is_active ? "" : "text-muted line-through"}`}>
                  <td className="td font-medium">{d.name}{d.is_signature && <span className="ml-2 text-xs text-blue">★</span>}</td>
                  <td className="td">{money(d.menu_price, r.currency, lang)}</td>
                  <td className={`td ${d.cost_warning ? "font-semibold text-danger" : ""}`}>{money(d.cost_per_portion, r.currency, lang)} ({pct(d.cost_ratio, 0, lang)})</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {canEdit && (
          <form onSubmit={create} className="panel mt-4 grid gap-2 p-4 sm:grid-cols-[2fr_1fr_1fr_auto] sm:items-end">
            <div><label className="label">{t.newDish}</label><input className="field" required value={newDish.name} onChange={(e) => setNewDish({ ...newDish, name: e.target.value })} /></div>
            <div><label className="label">{t.category}</label><select className="field" value={newDish.category} onChange={(e) => setNewDish({ ...newDish, category: e.target.value })}>{CATEGORIES.map((c) => <option key={c} value={c}>{t.categories[c] ?? c}</option>)}</select></div>
            <div><label className="label">{t.price}</label><NumericInput min={0} fallback={0} value={newDish.menu_price} onChange={(val) => setNewDish((cur) => ({ ...cur, menu_price: val ?? 0 }))} /></div>
            <button className="btn-primary">{t.add}</button>
          </form>
        )}
        {err && <p className="error mt-2">{err}</p>}
      </div>
      {dish && <RecipeEditor key={dish.id} dish={dish} subDishes={subDishes} ings={ings} reload={reload} canEdit={canEdit} isPrep={false} />}
    </div>
  );
}

function SubRecipes({ dishes, ings, reload, canEdit }: { dishes: Dish[]; ings: Ingredient[]; reload: () => void; canEdit: boolean }) {
  const { t, lang } = useT();
  const r = useRestaurant();
  const [sel, setSel] = useState<string | null>(null);
  const dish = dishes.find((d) => d.id === sel) ?? null;
  const [name, setName] = useState("");
  const [err, setErr] = useState("");

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setErr("");
    try {
      const d = await api.saveDish(r.id, { name, category: "PREP", menu_price: 0, is_signature: false });
      setSel(d.id);
      setName("");
      reload();
    } catch (x) { setErr(errorText(x)); }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_1.3fr]">
      <div>
        <div className="panel overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr><th className="th">{t.name}</th><th className="th">{t.costPerPortion}</th></tr></thead>
            <tbody>
              {dishes.length === 0 ? (
                <tr><td colSpan={2} className="td text-muted">{t.emptySubRecipes}</td></tr>
              ) : dishes.map((d) => (
                <tr key={d.id} onClick={() => setSel(d.id)} className={`cursor-pointer ${sel === d.id ? "bg-blue-soft" : "hover:bg-paper"} ${d.is_active ? "" : "text-muted line-through"}`}>
                  <td className="td font-medium">{d.name}</td>
                  <td className="td">{money(d.cost_per_portion, r.currency, lang)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {canEdit && (
          <form onSubmit={create} className="panel mt-4 grid gap-2 p-4 sm:grid-cols-[1fr_auto] sm:items-end">
            <div><label className="label">{t.newSubRecipe}</label><input className="field" required value={name} onChange={(e) => setName(e.target.value)} /></div>
            <button className="btn-primary">{t.add}</button>
          </form>
        )}
        {err && <p className="error mt-2">{err}</p>}
      </div>
      {dish && <RecipeEditor key={dish.id} dish={dish} subDishes={dishes} ings={ings} reload={reload} canEdit={canEdit} isPrep={true} />}
    </div>
  );
}

function RecipeEditor({ dish, subDishes, ings, reload, canEdit, isPrep }: {
  dish: Dish; subDishes: Dish[]; ings: Ingredient[]; reload: () => void; canEdit: boolean; isPrep: boolean;
}) {
  const { t, lang } = useT();
  const r = useRestaurant();
  const [lines, setLines] = useState<RecipeLine[]>(dish.recipe);
  const [meta, setMeta] = useState({ name: dish.name, category: dish.category, menu_price: dish.menu_price, is_signature: dish.is_signature, is_active: dish.is_active });
  const [err, setErr] = useState("");
  const [ok, setOk] = useState("");

  useEffect(() => {
    setLines(dish.recipe);
  }, [dish.recipe]);

  const availableSubs = subDishes.filter((s) => s.id !== dish.id && s.is_active);

  async function save() {
    setErr(""); setOk("");
    try {
      await api.saveDish(r.id, isPrep ? { ...meta, category: "PREP", menu_price: 0, is_signature: false } : meta, dish.id);
      await api.setRecipe(r.id, dish.id, lines.map((l) => (
        l.sub_dish_id
          ? { ingredient_id: null, sub_dish_id: l.sub_dish_id, qty_per_portion: l.qty_per_portion, recipe_unit: "UNIT", yield_pct: l.yield_pct }
          : { ingredient_id: l.ingredient_id, sub_dish_id: null, qty_per_portion: l.qty_per_portion, recipe_unit: l.recipe_unit, yield_pct: l.yield_pct }
      )));
      setOk("✓"); reload();
    } catch (e) { setErr(errorText(e)); }
  }
  const set = (i: number, p: Partial<RecipeLine>) => setLines(lines.map((l, k) => (k === i ? { ...l, ...p } : l)));

  return (
    <section className="panel p-4">
      <div className={`mb-3 grid gap-2 ${isPrep ? "sm:grid-cols-1" : "sm:grid-cols-[2fr_1fr_1fr]"}`}>
        <input className="field text-lg font-semibold" disabled={!canEdit} value={meta.name} onChange={(e) => setMeta({ ...meta, name: e.target.value })} />
        {!isPrep && (
          <>
            <select className="field" disabled={!canEdit} value={meta.category} onChange={(e) => setMeta({ ...meta, category: e.target.value })}>{CATEGORIES.map((c) => <option key={c} value={c}>{t.categories[c] ?? c}</option>)}</select>
            <NumericInput min={0} fallback={0} disabled={!canEdit} value={meta.menu_price} onChange={(val) => setMeta((cur) => ({ ...cur, menu_price: val ?? 0 }))} />
          </>
        )}
      </div>
      <div className="mb-3 flex flex-wrap gap-4 text-sm">
        {!isPrep && (
          <label className="flex items-center gap-2"><input type="checkbox" className="size-5" disabled={!canEdit} checked={meta.is_signature} onChange={(e) => setMeta({ ...meta, is_signature: e.target.checked })} />{t.signature}</label>
        )}
        <label className="flex items-center gap-2"><input type="checkbox" className="size-5" disabled={!canEdit} checked={meta.is_active} onChange={(e) => setMeta({ ...meta, is_active: e.target.checked })} />{t.active}</label>
        <span className={dish.cost_warning ? "font-semibold text-danger" : "text-muted"}>
          {t.costPerPortion}: {money(dish.cost_per_portion, r.currency, lang)} {dish.cost_warning && `· ${t.costWarning}`}
        </span>
      </div>
      <h3 className="mb-2 font-semibold">{t.recipe} ({t.perPortion})</h3>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr><th className="th">{t.ingredients}</th><th className="th">{t.quantity}</th><th className="th">{t.unit}</th><th className="th">{t.yield}</th><th className="th">{t.gross}</th><th className="th" /></tr></thead>
          <tbody>
            {lines.map((l, i) => {
              const isSub = Boolean(l.sub_dish_id);
              return (
                <tr key={i}>
                  <td className="td">
                    {isSub ? (
                      <div className="flex items-center gap-1.5">
                        <span className="rounded bg-accent-soft px-1.5 py-0.5 text-xs text-accent">{t.subRecipeTag}</span>
                        <select className="field min-h-10 py-1" disabled={!canEdit} value={l.sub_dish_id ?? ""} onChange={(e) => set(i, { sub_dish_id: e.target.value })}>
                          {subDishes.filter((s) => s.id !== dish.id).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
                        </select>
                      </div>
                    ) : (
                      <select className="field min-h-10 py-1" disabled={!canEdit} value={l.ingredient_id ?? ""} onChange={(e) => set(i, { ingredient_id: e.target.value })}>
                        {ings.map((x) => <option key={x.id} value={x.id}>{x.name} ({unitLabel(x.unit, lang)})</option>)}
                      </select>
                    )}
                  </td>
                  <td className="td"><NumericInput className="field min-h-10 w-24 py-1" min={0.001} fallback={1} disabled={!canEdit} value={l.qty_per_portion} onChange={(val) => set(i, { qty_per_portion: val ?? 0 })} /></td>
                  <td className="td">
                    {isSub ? (
                      <span className="text-muted">{unitLabel("UNIT", lang)}</span>
                    ) : (
                      <select className="field min-h-10 py-1" disabled={!canEdit} value={l.recipe_unit} onChange={(e) => set(i, { recipe_unit: e.target.value })}>{RECIPE_UNITS.map((u) => <option key={u} value={u}>{unitLabel(u, lang)}</option>)}</select>
                    )}
                  </td>
                  <td className="td"><NumericInput className="field min-h-10 w-20 py-1" min={0.1} max={3} fallback={1} disabled={!canEdit} value={l.yield_pct} onChange={(val) => set(i, { yield_pct: val ?? 1 })} /></td>
                  <td className="td whitespace-nowrap text-muted">{l.gross_per_portion != null ? `${numFmt(l.gross_per_portion, lang, l.base_unit === "UNIT" ? 2 : 4)} ${unitLabel(l.base_unit ?? "UNIT", lang)}` : "—"}</td>
                  <td className="td">{canEdit && <button type="button" className="btn-danger min-h-10 px-2" onClick={() => setLines(lines.filter((_, k) => k !== i))}>✕</button>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {dish.problems.map((p) => <p key={p} className="error mt-2">{p}</p>)}
      {err && <p className="error mt-2">{err}</p>}
      {canEdit && (
        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" className="btn-quiet" disabled={ings.length === 0} onClick={() => setLines([...lines, { kind: "ingredient", ingredient_id: ings[0].id, sub_dish_id: null, qty_per_portion: 100, recipe_unit: "G", yield_pct: 1 }])}>{t.addLine}</button>
          {availableSubs.length > 0 && (
            <button type="button" className="btn-quiet" onClick={() => setLines([...lines, { kind: "sub_dish", ingredient_id: null, sub_dish_id: availableSubs[0].id, qty_per_portion: 1, recipe_unit: "UNIT", yield_pct: 1 }])}>{t.addSubRecipe}</button>
          )}
          <button type="button" className="btn-primary" onClick={save}>{t.saveRecipe}</button>
          {ok && <span className="self-center text-safe">{ok}</span>}
        </div>
      )}
    </section>
  );
}

function Ingredients({ ings, sups, reload, canEdit }: { ings: Ingredient[]; sups: Supplier[]; reload: () => void; canEdit: boolean }) {
  const { t, lang } = useT();
  const r = useRestaurant();
  const blank = {
    name: "", unit: "KG", unit_weight_g: null as number | null, density_g_per_ml: null as number | null,
    cost_per_unit: 1, shelf_life_days: 7, pack_size: 1, min_order_qty: 0,
    supplier_id: (sups[0]?.id ?? null) as string | null, is_active: true,
  };
  const [form, setForm] = useState<typeof blank & { id?: string }>(blank);
  const [err, setErr] = useState("");

  async function save(e: React.FormEvent) {
    e.preventDefault(); setErr("");
    try { await api.saveIngredient(r.id, form, form.id); setForm(blank); reload(); } catch (x) { setErr(errorText(x)); }
  }

  return (
    <>
      <div className="panel overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr>
            <th className="th">{t.name}</th><th className="th">{t.unit}</th><th className="th">{t.costPerUnit}</th>
            <th className="th">{t.shelfLife}</th><th className="th">{t.packSize}</th><th className="th">{t.minOrderQty}</th>
            <th className="th">{t.supplier}</th><th className="th">{t.onHand}</th><th className="th" />
          </tr></thead>
          <tbody>
            {ings.length === 0 ? (
              <tr><td colSpan={9} className="td text-muted">{t.emptyIngredients}</td></tr>
            ) : ings.map((i) => (
              <tr key={i.id}>
                <td className="td font-medium">{i.name}</td>
                <td className="td">{unitLabel(i.unit, lang)}{i.unit_weight_g ? ` · ${i.unit_weight_g} g` : ""}{i.density_g_per_ml ? ` · ${i.density_g_per_ml} g/ml` : ""}</td>
                <td className="td">{money(i.cost_per_unit, r.currency, lang)}</td>
                <td className="td">{i.shelf_life_days}</td>
                <td className="td whitespace-nowrap tabular-nums">{qty(i.pack_size, i.unit, lang)}</td>
                <td className="td whitespace-nowrap tabular-nums">{i.min_order_qty > 0 ? qty(i.min_order_qty, i.unit, lang) : "—"}</td>
                <td className="td">{i.supplier ?? "—"}</td>
                <td className="td tabular-nums">{qty(i.on_hand, i.unit, lang)}</td>
                <td className="td">{canEdit && <button type="button" className="btn-quiet min-h-10 px-3 py-1 text-sm" onClick={() => setForm({ ...i })}>{t.edit}</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {canEdit && (
        <form onSubmit={save} className="panel mt-4 grid gap-2 p-4 sm:grid-cols-4 lg:grid-cols-5 lg:items-end">
          <div className="sm:col-span-2"><label className="label">{form.id ? t.edit : t.newIngredient}</label><input className="field" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
          <div><label className="label">{t.unit}</label><select className="field" value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })}>{["KG", "L", "UNIT"].map((u) => <option key={u} value={u}>{unitLabel(u, lang)}</option>)}</select></div>
          <div><label className="label">{t.unitWeight}</label><NumericInput nullable min={0} value={form.unit_weight_g} onChange={(val) => setForm((cur) => ({ ...cur, unit_weight_g: val }))} /></div>
          <div><label className="label">{t.density}</label><NumericInput nullable min={0} value={form.density_g_per_ml} onChange={(val) => setForm((cur) => ({ ...cur, density_g_per_ml: val }))} /></div>
          <div><label className="label">{t.costPerUnit}</label><NumericInput min={0} fallback={0} value={form.cost_per_unit} onChange={(val) => setForm((cur) => ({ ...cur, cost_per_unit: val ?? 0 }))} /></div>
          <div><label className="label">{t.shelfLife}</label><NumericInput integer min={1} max={3650} fallback={7} value={form.shelf_life_days} onChange={(val) => setForm((cur) => ({ ...cur, shelf_life_days: val ?? 1 }))} /></div>
          <div><label className="label">{t.packSize}</label><NumericInput min={0.001} fallback={1} value={form.pack_size} onChange={(val) => setForm((cur) => ({ ...cur, pack_size: val ?? 1 }))} /></div>
          <div><label className="label">{t.minOrderQty}</label><NumericInput min={0} fallback={0} value={form.min_order_qty} onChange={(val) => setForm((cur) => ({ ...cur, min_order_qty: val ?? 0 }))} /></div>
          <div><label className="label">{t.supplier}</label><select className="field" value={form.supplier_id ?? ""} onChange={(e) => setForm({ ...form, supplier_id: e.target.value || null })}>
            <option value="">—</option>{sups.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></div>
          <div className="flex gap-2 sm:col-span-4 lg:col-span-5">
            <button className="btn-primary">{t.save}</button>
            {form.id && <button type="button" className="btn-quiet" onClick={() => setForm(blank)}>{t.cancel}</button>}
          </div>
          {err && <p className="error sm:col-span-4 lg:col-span-5">{err}</p>}
        </form>
      )}
    </>
  );
}

function Suppliers({ sups, reload, canEdit }: { sups: Supplier[]; reload: () => void; canEdit: boolean }) {
  const { t } = useT();
  const r = useRestaurant();
  const blank = { name: "", email: "", phone: "", lead_time_days: 2, lead_time_sd: 0.5, review_period_days: 2 };
  const [form, setForm] = useState<typeof blank & { id?: string }>(blank);
  const [err, setErr] = useState("");

  async function save(e: React.FormEvent) {
    e.preventDefault(); setErr("");
    try { await api.saveSupplier(r.id, form, form.id); setForm(blank); reload(); } catch (x) { setErr(errorText(x)); }
  }

  return (
    <>
      <div className="panel overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr><th className="th">{t.name}</th><th className="th">{t.phone}</th><th className="th">{t.email}</th><th className="th">{t.leadTime}</th><th className="th">{t.leadSd}</th><th className="th">{t.review}</th><th className="th" /></tr></thead>
          <tbody>
            {sups.length === 0 ? (
              <tr><td colSpan={7} className="td text-muted">{t.emptySuppliers}</td></tr>
            ) : sups.map((s) => (
              <tr key={s.id}>
                <td className="td font-medium">{s.name}</td><td className="td whitespace-nowrap">{s.phone ?? "—"}</td><td className="td">{s.email ?? "—"}</td>
                <td className="td">{s.lead_time_days}</td><td className="td">{s.lead_time_sd}</td><td className="td">{s.review_period_days}</td>
                <td className="td">{canEdit && <button type="button" className="btn-quiet min-h-10 px-3 py-1 text-sm" onClick={() => setForm({ ...s, email: s.email ?? "", phone: s.phone ?? "" })}>{t.edit}</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {canEdit && (
        <form onSubmit={save} className="panel mt-4 grid gap-2 p-4 sm:grid-cols-6 sm:items-end">
          <div className="sm:col-span-2"><label className="label">{form.id ? t.edit : t.newSupplier}</label><input className="field" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
          <div><label className="label">{t.phone}</label><input className="field" placeholder="+99450..." value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></div>
          <div><label className="label">{t.email}</label><input className="field" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
          <div><label className="label">{t.leadTime}</label><NumericInput integer min={0} max={60} fallback={0} value={form.lead_time_days} onChange={(val) => setForm((cur) => ({ ...cur, lead_time_days: val ?? 0 }))} /></div>
          <div><label className="label">{t.leadSd}</label><NumericInput min={0} max={30} fallback={0} value={form.lead_time_sd} onChange={(val) => setForm((cur) => ({ ...cur, lead_time_sd: val ?? 0 }))} /></div>
          <div><label className="label">{t.review}</label><NumericInput integer min={1} max={14} fallback={1} value={form.review_period_days} onChange={(val) => setForm((cur) => ({ ...cur, review_period_days: val ?? 1 }))} /></div>
          <div className="flex gap-2 sm:col-span-6"><button className="btn-primary">{t.save}</button>{form.id && <button type="button" className="btn-quiet" onClick={() => setForm(blank)}>{t.cancel}</button>}</div>
          {err && <p className="error sm:col-span-6">{err}</p>}
        </form>
      )}
    </>
  );
}
