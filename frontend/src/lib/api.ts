export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";

export class ApiError extends Error {
  constructor(public status: number, public detail: unknown) {
    super(typeof detail === "string" ? detail : "Request failed");
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const isForm = init.body instanceof FormData;
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    credentials: "include",
    headers: isForm ? init.headers : { "Content-Type": "application/json", ...(init.headers ?? {}) },
  });
  if (res.status === 204) return undefined as T;
  const body = res.headers.get("content-type")?.includes("json") ? await res.json() : await res.text();
  if (!res.ok) throw new ApiError(res.status, (body as { detail?: unknown })?.detail ?? body);
  return body as T;
}

const get = <T>(path: string) => apiFetch<T>(path);
const post = <T>(path: string, data?: unknown) =>
  apiFetch<T>(path, { method: "POST", body: data === undefined ? undefined : JSON.stringify(data) });
const put = <T>(path: string, data: unknown) => apiFetch<T>(path, { method: "PUT", body: JSON.stringify(data) });
const patch = <T>(path: string, data: unknown) => apiFetch<T>(path, { method: "PATCH", body: JSON.stringify(data) });
const del = (path: string) => apiFetch<void>(path, { method: "DELETE" });

export function errorText(e: unknown): string {
  if (e instanceof ApiError) {
    if (typeof e.detail === "string") return e.detail;
    if (Array.isArray(e.detail)) {
      return e.detail
        .map((d: { loc?: string[]; msg?: string }) => {
          const field = (d.loc ?? []).slice(1).filter(Boolean).join(".");
          return field ? `${field}: ${d.msg ?? "invalid"}` : d.msg ?? "invalid";
        })
        .join("; ");
    }
  }
  return e instanceof Error ? e.message : "Something went wrong.";
}

export type Role = "OWNER" | "CHEF" | "PURCHASER" | "COOK";
export type Slot = "BREAKFAST" | "LUNCH" | "DINNER";
export type Weather = "SUNNY" | "CLOUDY" | "RAINY";
export type Reason = "EXPIRED" | "OVER_PREPPED" | "ERROR" | "STAFF_MEAL" | "SUPPLIER_REJECT" | "CUSTOMER_RETURN";
export type Channel = "DINE_IN" | "WOLT" | "BOLT_FOOD" | "DELIVERY" | "TAKEAWAY";
export type LocationZone = "TOURIST" | "BUSINESS" | "MALL" | "RESIDENTIAL";

export interface User { id: string; email: string; full_name: string; is_admin: boolean }
export interface TierInfo {
  tier: string; price_azn: number; max_dishes: number; max_members: number;
  active_dishes: number; member_count: number; sub_recipes: boolean; hq: boolean;
}
export interface Restaurant {
  id: string; name: string; city: string | null; restaurant_type: string; currency: string; vat_rate: number;
  plan_tier: string; location_zone: LocationZone; latitude: number | null; longitude: number | null;
  timezone: string; role: Role; business_date: string; tier_info?: TierInfo;
}
export interface Member { id: string; user_id: string; email: string; full_name: string; role: Role; joined_at: string }
export interface PlanItem {
  forecast_id: string; dish_id: string; dish: string; category: string; signature: boolean;
  min: number; target: number; max: number; model: [number, number, number]; overridden: boolean; actual: number | null;
  cold_start?: boolean;
}
export interface Inputs {
  weather: Weather; special_event: boolean; is_promotion: boolean; confirmed_covers: number;
  is_manual?: boolean; temp_max_c?: number | null; precip_mm?: number | null;
  auto_reason?: string | null; event_label_en?: string | null; event_label_az?: string | null;
  event_kind?: "HOLIDAY" | "PAYDAY" | "MOURNING" | null; zone_mult?: number;
}
export interface Alert { batch_id: string; ingredient: string; unit: string; quantity: number; hours_left: number; level: string }
export interface Plan {
  date: string; stored: boolean; location_zone?: LocationZone; model: { version: string; wmape: number | null; coverage: number | null };
  slots: { slot: Slot; items: PlanItem[]; inputs: Inputs | null }[]; alerts: Alert[]; duration_ms: number;
}
export interface RecipeLine {
  id?: string; kind?: "ingredient" | "sub_dish"; ingredient_id: string | null; sub_dish_id?: string | null;
  ingredient?: string; base_unit?: string; qty_per_portion: number; recipe_unit: string; yield_pct: number;
  gross_per_portion?: number | null; line_cost?: number | null;
}
export interface Dish {
  id: string; name: string; category: string; menu_price: number; is_signature: boolean; is_active: boolean;
  recipe: RecipeLine[]; cost_per_portion: number; cost_ratio: number | null; cost_warning: boolean; problems: string[];
}
export interface Ingredient {
  id: string; name: string; unit: string; unit_weight_g: number | null; density_g_per_ml: number | null;
  cost_per_unit: number; shelf_life_days: number; pack_size: number; min_order_qty: number;
  supplier_id: string | null; supplier: string | null; is_active: boolean; on_hand: number;
}
export interface Supplier {
  id: string; name: string; email: string | null; phone: string | null;
  lead_time_days: number; lead_time_sd: number; review_period_days: number;
}
export interface StockRow { ingredient_id: string; name: string; unit: string; on_hand: number; value: number; next_expiry: string | null; supplier: string | null }
export interface Movement { id: string; ingredient: string; unit: string; type: string; quantity: number; unit_cost: number; business_date: string; created_at: string }
export interface Suggestion {
  ingredient_id: string; ingredient: string; unit: string; supplier: string; period_days: number; need: number;
  d_avg: number; sd_d: number; safety_stock: number; on_hand: number; usable_stock: number; on_order: number;
  pack_size: number; min_order_qty: number; packs: number; order_qty: number; unit_cost: number; line_cost: number;
}
export interface POLine {
  id: string; ingredient: string; unit: string; pack_size: number; quantity: number; unit_cost: number; qty_received: number;
}
export interface PurchaseOrder {
  id: string; number: string; supplier: string; supplier_email: string | null; supplier_phone: string | null;
  status: string; partially_received: boolean; order_date: string;
  subtotal: number; vat_rate: number; vat_amount: number; total_cost: number; invoice_ref: string | null;
  approved_at: string | null; sent_at: string | null; received_at: string | null; lines: POLine[];
}
export interface InputRow extends Inputs { target_date: string; meal_slot: Slot; notes: string | null }
export interface ForecastRow { id: string; date: string; slot: Slot; dish: string; effective: number[]; model: number[]; actual: number | null }
export interface ModelRow {
  id: string; version: string; status: string; active: boolean; wmape: number | null; coverage: number | null;
  train_rows: number; trained_at: string; metrics: Record<string, unknown> | null;
}
export interface ChannelRow { channel: string; portions: number; revenue: number }
export interface Accuracy {
  overall: { rows: number; wmape: number | null; coverage: number } | null;
  days: { date: string; rows: number; actual: number; forecast: number; wmape: number | null; coverage: number | null }[];
  channels: ChannelRow[];
  models: ModelRow[];
}
export interface HqBranch {
  id: string; name: string; city: string | null; restaurant_type: string; location_zone?: LocationZone;
  plan_tier: string; currency: string; role: Role; stock_value: number; waste_value: number;
  alert_count: number; red_alerts: number; pending_pos: number; wmape: number | null;
  coverage: number | null; channels: ChannelRow[];
}
export interface SyncReport {
  synced_days: number; weather_source: string; latitude: number; longitude: number;
  events: { date: string; code: string; kind: string; name_en: string; name_az: string }[];
}
export interface HqPendingOrder {
  id: string; number: string; restaurant_id: string; restaurant_name: string; currency: string;
  supplier: string; supplier_phone: string | null; subtotal: number; vat_amount: number; total_cost: number;
  order_date: string; can_approve: boolean; lines_count: number;
}
export interface HqOverview {
  branch_count: number; total_stock_value: number; total_waste_value: number; total_alerts: number;
  red_alerts: number; pending_pos_count: number; branches: HqBranch[]; pending_orders: HqPendingOrder[];
}
export interface WasteEntry { id: string; type: string; item: string; kind: string; quantity: number; reason: Reason; value: number; occurred_at: string; reversed: boolean }
export interface WasteReport { total: number; by_reason: Record<string, number>; by_item: Record<string, number>; entries: WasteEntry[] }
export interface ImportReport { imported: number; updated: number; skipped_other_restaurants: number; rejected_count: number; rejected: { line: number; reason: string }[] }
export interface ReceiveBody {
  quantities?: Record<string, number>;
  unit_costs?: Record<string, number>;
  invoice_ref?: string | null;
}

const R = (rid: string) => `/api/restaurants/${rid}`;

export const api = {
  login: (email: string, password: string, totp_code?: string) => post<User>("/api/auth/login", { email, password, totp_code }),
  register: (email: string, password: string, full_name: string) => post<User>("/api/auth/register", { email, password, full_name }),
  logout: () => post<void>("/api/auth/logout").catch(() => undefined),
  me: () => get<User>("/api/auth/me"),
  changePassword: (current_password: string, new_password: string) =>
    post<void>("/api/auth/change-password", { current_password, new_password }),

  restaurants: () => get<Restaurant[]>("/api/restaurants"),
  hq: () => get<HqOverview>("/api/restaurants/hq"),
  restaurant: (rid: string) => get<Restaurant>(R(rid)),
  createRestaurant: (body: Partial<Restaurant>) => post<Restaurant>("/api/restaurants", body),
  updateRestaurant: (rid: string, body: Partial<Restaurant>) => put<Restaurant>(R(rid), body),
  members: (rid: string) => get<Member[]>(`${R(rid)}/members`),
  addMember: (rid: string, email: string, role: Role) => post(`${R(rid)}/members`, { email, role }),
  setRole: (rid: string, mid: string, role: Role) => put(`${R(rid)}/members/${mid}`, { role }),
  removeMember: (rid: string, mid: string) => del(`${R(rid)}/members/${mid}`),

  plan: (rid: string, day?: string) => get<Plan>(`${R(rid)}/plan${day ? `?day=${day}` : ""}`),
  override: (rid: string, fid: string, v: { min: number | null; target: number | null; max: number | null }) =>
    put<{ effective: number[] }>(`${R(rid)}/forecasts/${fid}/override`, v),
  alerts: (rid: string) => get<Alert[]>(`${R(rid)}/alerts`),
  inputs: (rid: string) => get<InputRow[]>(`${R(rid)}/inputs`),
  syncInputs: (rid: string, overwriteManual = false) => post<SyncReport>(`${R(rid)}/inputs/sync?overwrite_manual=${overwriteManual}`),
  saveInput: (rid: string, row: { target_date: string; meal_slot: Slot; weather: Weather; special_event: boolean; is_promotion: boolean; confirmed_covers: number; notes?: string | null }) =>
    put(`${R(rid)}/inputs`, row),
  forecasts: (rid: string) => get<ForecastRow[]>(`${R(rid)}/forecasts`),
  accuracy: (rid: string) => get<Accuracy>(`${R(rid)}/accuracy`),
  retrain: (rid: string) => post<{ version: string; activated: boolean; metrics: Record<string, number>; reason: string | null }>(`${R(rid)}/models/retrain`),
  importSales: (rid: string, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return apiFetch<ImportReport>(`${R(rid)}/sales/import`, { method: "POST", body: fd });
  },
  eod: (rid: string, day?: string) => post<{ date: string; sales_rows: number; ingredients: number; shortfalls: { ingredient: string; unit: string; shortfall: number }[] }>(`${R(rid)}/eod`, { day }),

  dishes: (rid: string) => get<Dish[]>(`${R(rid)}/dishes`),
  saveDish: (rid: string, body: Partial<Dish>, did?: string) =>
    did ? put<Dish>(`${R(rid)}/dishes/${did}`, body) : post<Dish>(`${R(rid)}/dishes`, body),
  setRecipe: (rid: string, did: string, lines: RecipeLine[]) => put<Dish>(`${R(rid)}/dishes/${did}/recipe`, lines),
  ingredients: (rid: string) => get<Ingredient[]>(`${R(rid)}/ingredients`),
  saveIngredient: (rid: string, body: Partial<Ingredient>, iid?: string) =>
    iid ? put<Ingredient>(`${R(rid)}/ingredients/${iid}`, body) : post<Ingredient>(`${R(rid)}/ingredients`, body),
  suppliers: (rid: string) => get<Supplier[]>(`${R(rid)}/suppliers`),
  saveSupplier: (rid: string, body: Partial<Supplier>, sid?: string) =>
    sid ? put<Supplier>(`${R(rid)}/suppliers/${sid}`, body) : post<Supplier>(`${R(rid)}/suppliers`, body),

  stock: (rid: string) => get<StockRow[]>(`${R(rid)}/stock`),
  receive: (rid: string, ingredient_id: string, quantity: number) => post(`${R(rid)}/stock/receive`, { ingredient_id, quantity }),
  count: (rid: string, ingredient_id: string, counted: number) =>
    post<{ difference: number; on_hand: number }>(`${R(rid)}/stock/count`, { ingredient_id, counted }),
  movements: (rid: string) => get<Movement[]>(`${R(rid)}/stock/movements`),

  suggestions: (rid: string) => get<Suggestion[]>(`${R(rid)}/orders/suggestions`),
  createDrafts: (rid: string) => post<PurchaseOrder[]>(`${R(rid)}/orders/drafts`),
  orders: (rid: string) => get<PurchaseOrder[]>(`${R(rid)}/orders`),
  orderAction: (rid: string, pid: string, action: "approve" | "cancel" | "send") => post<PurchaseOrder>(`${R(rid)}/orders/${pid}/${action}`),
  receiveOrder: (rid: string, pid: string, body: ReceiveBody = {}) => post<PurchaseOrder>(`${R(rid)}/orders/${pid}/receive`, body),
  editLine: (rid: string, pid: string, lid: string, quantity: number) => put<PurchaseOrder>(`${R(rid)}/orders/${pid}/lines/${lid}`, { quantity }),
  exportUrl: (rid: string, pid: string, fmt: "pdf" | "xlsx") => `${API_URL}${R(rid)}/orders/${pid}/export.${fmt}`,

  logWaste: (rid: string, body: { client_event_id: string; dish_id?: string; ingredient_id?: string; quantity: number; reason: Reason }) =>
    post<{ id: string; value: number; duplicate: boolean }>(`${R(rid)}/waste`, body),
  reverseWaste: (rid: string, wid: string) => post(`${R(rid)}/waste/${wid}/reverse`),
  wasteReport: (rid: string) => get<WasteReport>(`${R(rid)}/waste/report`),
  wasteExportUrl: (rid: string, fmt: "csv" | "xlsx") => `${API_URL}${R(rid)}/waste/export.${fmt}`,

  adminUsers: () => get<(User & { is_active: boolean })[]>("/api/admin/users"),
  adminSetActive: (uid: string, is_active: boolean) => patch(`/api/admin/users/${uid}`, { is_active }),
  adminDelete: (uid: string) => del(`/api/admin/users/${uid}`),
  adminRestaurants: () => get<{ id: string; name: string; city: string; currency: string; plan_tier: string; members: number; dishes: number; waste_value: number; wmape: number | null }[]>("/api/admin/restaurants"),
  adminHealth: () => get<{
    db_ping_ms: number; tables: Record<string, number>; forecasts_last_24h: number; avg_forecast_ms: number | null;
    active_models: { restaurant: string; version: string; wmape: number; coverage: number }[];
    purge_job: { state: string; next_run: string } | null;
  }>("/api/admin/health"),
  adminAudit: () => get<{ id: number; created_at: string; user: string; action: string; entity: string; details: unknown }[]>("/api/admin/audit?limit=200"),
};

export const newEventId = () =>
  typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID().replace(/-/g, "")
    : `${Date.now().toString(16)}${Math.random().toString(16).slice(2, 14)}`;
