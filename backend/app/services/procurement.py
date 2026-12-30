from __future__ import annotations

import io
import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..engine import bom
from ..models import Batch, DemandForecast, Dish, Ingredient, POLine, PurchaseOrder, Restaurant, Supplier
from . import planning, stock

Z80 = 2.563


def _period_need(db: Session, restaurant: Restaurant, days: int) -> tuple[dict, dict, dict]:
    start = stock.business_date()
    span = max(days, planning.HORIZON_DAYS)
    planning.generate(db, restaurant, start, span)
    gross = stock.gross_map(db, restaurant.id)
    by_dish = defaultdict(list)
    for (dish_id, ing_id), q in gross.items():
        by_dish[dish_id].append((ing_id, q))
    fcs = db.scalars(select(DemandForecast).join(Dish).where(
        Dish.restaurant_id == restaurant.id, DemandForecast.forecast_date >= start,
        DemandForecast.forecast_date < start + timedelta(days=span))).all()
    daily_need: dict[str, dict] = defaultdict(lambda: defaultdict(float))
    daily_var: dict[str, dict] = defaultdict(lambda: defaultdict(float))
    for f in fcs:
        e10, e50, e90 = f.effective
        sd = (e90 - e10) / Z80
        for ing_id, q in by_dish.get(f.dish_id, ()):
            daily_need[ing_id][f.forecast_date] += e50 * q
            daily_var[ing_id][f.forecast_date] += (sd * q) ** 2
    return gross, daily_need, daily_var


def _to_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _usable_stock(batches: list[Batch], daily_need: dict, start, begin: datetime, period: int) -> float:
    begin_utc = _to_utc(begin)
    period_end = begin_utc + timedelta(days=period)
    rem = [[_to_utc(b.expires_at), float(b.qty_remaining)] for b in batches if _to_utc(b.expires_at) > begin_utc]
    usable = 0.0
    for k in range(period):
        cutoff = begin_utc + timedelta(days=k)
        need_k = float(daily_need.get(start + timedelta(days=k), 0.0))
        if need_k <= 0:
            continue
        for item in rem:
            if need_k <= 0:
                break
            if item[1] > 0 and item[0] > cutoff:
                take = min(item[1], need_k)
                item[1] -= take
                need_k -= take
                usable += take
    for exp_utc, left in rem:
        if left > 0 and exp_utc > period_end:
            usable += left
    return usable


def suggestions(db: Session, restaurant: Restaurant) -> list[dict]:
    sups = db.scalars(select(Supplier).where(Supplier.restaurant_id == restaurant.id)).all()
    max_period = max([planning.HORIZON_DAYS] + [max(1, s.lead_time_days + s.review_period_days) for s in sups])
    _, daily_need, daily_var = _period_need(db, restaurant, max_period)
    start = stock.business_date()
    begin = stock.business_start(restaurant.timezone)
    open_lines = db.execute(select(POLine.ingredient_id, POLine.quantity, POLine.qty_received)
                            .join(PurchaseOrder).where(PurchaseOrder.restaurant_id == restaurant.id,
                                                       PurchaseOrder.status.in_(("APPROVED", "SENT")))).all()
    on_order = defaultdict(float)
    for ing_id, q, rec in open_lines:
        on_order[ing_id] += max(float(q) - float(rec), 0.0)
    out = []
    for ing in db.scalars(select(Ingredient).where(Ingredient.restaurant_id == restaurant.id,
                                                   Ingredient.is_active == 1).order_by(Ingredient.name)):
        sup = ing.supplier
        if sup is None:
            continue
        period = max(1, sup.lead_time_days + sup.review_period_days)
        days = [start + timedelta(days=k) for k in range(period)]
        need = sum(daily_need[ing.id].get(d, 0.0) for d in days)
        horizon = [daily_need[ing.id].get(start + timedelta(days=k), 0.0) for k in range(planning.HORIZON_DAYS)]
        d_avg = sum(horizon) / len(horizon)
        var_sum = sum(daily_var[ing.id].get(start + timedelta(days=k), 0.0) for k in range(planning.HORIZON_DAYS))
        sd_d = math.sqrt(var_sum / planning.HORIZON_DAYS) if var_sum > 0 else 0.0
        ss = bom.safety_stock(d_avg, sd_d, sup.lead_time_days, sup.lead_time_sd)
        batches = db.scalars(select(Batch).where(Batch.ingredient_id == ing.id, Batch.qty_remaining > 0)
                             .order_by(Batch.expires_at, Batch.id)).all()
        usable = _usable_stock(batches, daily_need[ing.id], start, begin, period)
        pack = float(ing.pack_size or 1.0)
        moq = float(ing.min_order_qty or 0.0)
        qty = bom.order_quantity(need, ss, usable, on_order[ing.id], d_avg, ing.shelf_life_days,
                                 pack_size=pack, min_order_qty=moq)
        qty = math.ceil(qty) if ing.unit == "UNIT" else round(qty, 3)
        packs = int(round(qty / pack)) if qty > 0 and pack > 0 else 0
        out.append({"ingredient_id": ing.id, "ingredient": ing.name, "unit": ing.unit, "supplier_id": sup.id,
                    "supplier": sup.name, "period_days": period, "need": round(need, 3), "d_avg": round(d_avg, 3),
                    "sd_d": round(sd_d, 3), "safety_stock": round(ss, 3), "on_hand": round(stock.on_hand(db, ing.id), 3),
                    "usable_stock": round(usable, 3), "on_order": round(on_order[ing.id], 3),
                    "pack_size": pack, "min_order_qty": moq, "packs": packs, "order_qty": qty,
                    "unit_cost": ing.cost_per_unit, "line_cost": round(qty * ing.cost_per_unit, 2)})
    return out


def _recalc_totals(po: PurchaseOrder, vat_rate: float) -> None:
    sub = round(sum(x.quantity * x.unit_cost for x in po.lines), 2)
    vat = round(sub * vat_rate, 2)
    po.subtotal = sub
    po.vat_amount = vat
    po.total_cost = round(sub + vat, 2)


def create_drafts(db: Session, restaurant: Restaurant, user_id: str) -> list[PurchaseOrder]:
    for old in db.scalars(select(PurchaseOrder).where(PurchaseOrder.restaurant_id == restaurant.id,
                                                      PurchaseOrder.status == "DRAFT")):
        db.delete(old)
    db.flush()
    groups = defaultdict(list)
    for s in suggestions(db, restaurant):
        if s["order_qty"] > 0:
            groups[s["supplier_id"]].append(s)
    created = []
    for sup_id, lines in groups.items():
        sub = round(sum(x["line_cost"] for x in lines), 2)
        vat = round(sub * float(restaurant.vat_rate or 0), 2)
        po = PurchaseOrder(restaurant_id=restaurant.id, supplier_id=sup_id, status="DRAFT",
                           order_date=stock.business_date(), created_by=user_id,
                           subtotal=sub, vat_amount=vat, total_cost=round(sub + vat, 2))
        db.add(po)
        db.flush()
        for x in lines:
            db.add(POLine(po_id=po.id, ingredient_id=x["ingredient_id"], quantity=x["order_qty"], unit_cost=x["unit_cost"]))
        created.append(po)
    db.flush()
    return created


def _require_status(po: PurchaseOrder, *allowed: str) -> None:
    if po.status not in allowed:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"This order is {po.status}; the action needs status {' or '.join(allowed)}.")


def update_line(db: Session, po: PurchaseOrder, line_id: str, quantity: float, vat_rate: float = 0.18) -> None:
    _require_status(po, "DRAFT")
    line = next((x for x in po.lines if x.id == line_id), None)
    if line is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order line not found.")
    if quantity <= 0:
        po.lines.remove(line)
    else:
        line.quantity = round(quantity, 3)
    db.flush()
    _recalc_totals(po, vat_rate)


def approve(po: PurchaseOrder, user_id: str) -> None:
    _require_status(po, "DRAFT")
    if not po.lines:
        raise HTTPException(status.HTTP_409_CONFLICT, "An empty order cannot be approved.")
    po.status, po.approved_by, po.approved_at = "APPROVED", user_id, datetime.now(timezone.utc)


def cancel(po: PurchaseOrder) -> None:
    _require_status(po, "DRAFT", "APPROVED")
    po.status, po.cancelled_at = "CANCELLED", datetime.now(timezone.utc)


def send(po: PurchaseOrder) -> None:
    _require_status(po, "APPROVED")
    po.status, po.sent_at = "SENT", datetime.now(timezone.utc)


def receive(db: Session, po: PurchaseOrder, quantities: dict[str, float] | None, user_id: str,
            tz: str = "Asia/Baku", unit_costs: dict[str, float] | None = None,
            invoice_ref: str | None = None) -> PurchaseOrder:
    db.execute(select(PurchaseOrder.id).where(PurchaseOrder.id == po.id).with_for_update()).one()
    db.refresh(po)
    _require_status(po, "SENT")
    if invoice_ref and invoice_ref.strip():
        po.invoice_ref = invoice_ref.strip()[:64]
    for line in po.lines:
        left = max(line.quantity - line.qty_received, 0.0)
        q = left if quantities is None else min(max(float(quantities.get(line.id, 0)), 0.0), left)
        if q <= 0:
            continue
        actual_cost = float(line.unit_cost)
        if unit_costs and line.id in unit_costs and unit_costs[line.id] >= 0:
            actual_cost = round(float(unit_costs[line.id]), 2)
            if actual_cost > 0:
                line.ingredient.cost_per_unit = actual_cost
        stock.receive(db, line.ingredient, q, actual_cost, user_id, po_line_id=line.id, tz=tz)
        line.qty_received = round(line.qty_received + q, 3)
    if all(x.qty_received >= x.quantity - 1e-9 for x in po.lines):
        po.status, po.received_at = "RECEIVED", datetime.now(timezone.utc)
    db.flush()
    return po


def _safe(value) -> object:
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def to_xlsx(po: PurchaseOrder, restaurant: Restaurant) -> bytes:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Purchase order"
    ws.append([_safe(f"Purchase order {po.id[:8].upper()}"), _safe(restaurant.name)])
    ws.append(["Supplier", _safe(po.supplier.name), "Phone", _safe(po.supplier.phone or ""), "Status", po.status])
    ws.append(["Order date", po.order_date.isoformat(), "E-Qaime / Invoice", _safe(po.invoice_ref or "")])
    ws.append([])
    ws.append(["Ingredient", "Unit", "Pack size", "Quantity", "Unit cost", "Line total", "Received"])
    for x in po.lines:
        ws.append([_safe(x.ingredient.name), x.ingredient.unit, x.ingredient.pack_size, x.quantity, x.unit_cost,
                   round(x.quantity * x.unit_cost, 2), x.qty_received])
    ws.append([])
    ws.append(["Subtotal", "", "", "", "", po.subtotal, restaurant.currency])
    ws.append([f"VAT ({round(float(restaurant.vat_rate) * 100)}%)", "", "", "", "", po.vat_amount, restaurant.currency])
    ws.append(["Total", "", "", "", "", po.total_cost, restaurant.currency])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_pdf(po: PurchaseOrder, restaurant: Restaurant) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    font_reg, font_bold = "Helvetica", "Helvetica-Bold"
    fonts_dir = Path(__file__).resolve().parent.parent / "fonts"
    reg_path = fonts_dir / "NotoSans-Regular.ttf"
    bold_path = fonts_dir / "NotoSans-Bold.ttf"
    if reg_path.exists() and bold_path.exists():
        if "NotoSans" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("NotoSans", str(reg_path)))
            pdfmetrics.registerFont(TTFont("NotoSans-Bold", str(bold_path)))
        font_reg, font_bold = "NotoSans", "NotoSans-Bold"

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=f"Purchase order {po.id[:8].upper()}")
    st = getSampleStyleSheet()
    st["Title"].fontName = font_bold
    st["Normal"].fontName = font_reg
    rows = [["Ingredient", "Unit", "Quantity", "Unit cost", "Line total"]]
    for x in po.lines:
        q_str = f"{x.quantity:,.0f}" if x.ingredient.unit == "UNIT" else f"{x.quantity:,.3f}"
        rows.append([x.ingredient.name, x.ingredient.unit, q_str, f"{x.unit_cost:,.2f}",
                     f"{x.quantity * x.unit_cost:,.2f}"])
    vat_pct = round(float(restaurant.vat_rate or 0) * 100)
    rows.append(["", "", "", "Subtotal", f"{po.subtotal:,.2f} {restaurant.currency}"])
    rows.append(["", "", "", f"VAT ({vat_pct}%)", f"{po.vat_amount:,.2f} {restaurant.currency}"])
    rows.append(["", "", "", "Total", f"{po.total_cost:,.2f} {restaurant.currency}"])
    t = Table(rows, colWidths=[180, 50, 80, 80, 100])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#123c34")),
                           ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("FONTNAME", (0, 0), (-1, -1), font_reg),
                           ("FONTNAME", (0, 0), (-1, 0), font_bold),
                           ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                           ("GRID", (0, 0), (-1, -4), 0.25, colors.grey),
                           ("FONTNAME", (0, -1), (-1, -1), font_bold)]))
    contact = escape(po.supplier.phone or po.supplier.email or "no contact")
    inv_line = f" &middot; E-Qaimə: {escape(po.invoice_ref)}" if po.invoice_ref else ""
    story = [Paragraph(f"Purchase order {po.id[:8].upper()}", st["Title"]),
             Paragraph(f"{escape(restaurant.name)} &rarr; {escape(po.supplier.name)} ({contact})", st["Normal"]),
             Paragraph(f"Order date {po.order_date.isoformat()} &middot; status {escape(po.status)}{inv_line}", st["Normal"]),
             Spacer(1, 12), t]
    doc.build(story)
    return buf.getvalue()
