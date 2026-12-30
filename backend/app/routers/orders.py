from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import PurchaseOrder, Restaurant, User
from ..security import current_user
from ..services import procurement
from ..services.access import MANAGERS, OWNER_ONLY, PURCHASING, require_guid, require_member

router = APIRouter(prefix="/api/restaurants/{rid}", tags=["orders"])


class LineIn(BaseModel):
    quantity: float = Field(ge=0, le=1_000_000, allow_inf_nan=False)


class ReceiveIn(BaseModel):
    quantities: dict[str, float] | None = None
    unit_costs: dict[str, float] | None = None
    invoice_ref: str | None = Field(default=None, max_length=64)


def po_out(po: PurchaseOrder, r: Restaurant) -> dict:
    partial = po.status == "SENT" and any(x.qty_received > 0 for x in po.lines)
    return {"id": po.id, "number": po.id[:8].upper(), "supplier": po.supplier.name,
            "supplier_email": po.supplier.email, "supplier_phone": po.supplier.phone,
            "status": po.status, "partially_received": partial, "order_date": po.order_date.isoformat(),
            "subtotal": float(po.subtotal), "vat_rate": float(r.vat_rate),
            "vat_amount": float(po.vat_amount), "total_cost": float(po.total_cost),
            "invoice_ref": po.invoice_ref,
            "created_at": po.created_at.isoformat() if po.created_at else None,
            "approved_at": po.approved_at.isoformat() if po.approved_at else None,
            "sent_at": po.sent_at.isoformat() if po.sent_at else None,
            "received_at": po.received_at.isoformat() if po.received_at else None,
            "lines": [{"id": x.id, "ingredient": x.ingredient.name, "unit": x.ingredient.unit,
                       "pack_size": float(x.ingredient.pack_size or 1.0), "quantity": x.quantity,
                       "unit_cost": x.unit_cost, "qty_received": x.qty_received} for x in po.lines]}


def _ctx(db: Session, user: User, rid: str, roles) -> Restaurant:
    m = require_member(db, user, rid, roles)
    return db.get(Restaurant, m.restaurant_id)


def _po(db: Session, r: Restaurant, pid: str) -> PurchaseOrder:
    po = db.get(PurchaseOrder, require_guid(pid))
    if po is None or po.restaurant_id != r.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found.")
    return po


@router.get("/orders/suggestions")
def suggestions(rid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _ctx(db, user, rid, MANAGERS)
    out = procurement.suggestions(db, r)
    db.commit()
    return out


@router.post("/orders/drafts", status_code=status.HTTP_201_CREATED)
def drafts(rid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _ctx(db, user, rid, PURCHASING)
    created = procurement.create_drafts(db, r, user.id)
    db.commit()
    return [po_out(p, r) for p in created]


@router.get("/orders")
def orders(rid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _ctx(db, user, rid, MANAGERS)
    rows = db.scalars(select(PurchaseOrder).where(PurchaseOrder.restaurant_id == r.id)
                      .order_by(PurchaseOrder.created_at.desc())).all()
    return [po_out(p, r) for p in rows]


@router.get("/orders/{pid}")
def get(rid: str, pid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _ctx(db, user, rid, MANAGERS)
    return po_out(_po(db, r, pid), r)


@router.put("/orders/{pid}/lines/{lid}")
def edit_line(rid: str, pid: str, lid: str, body: LineIn, user: User = Depends(current_user),
              db: Session = Depends(get_session)):
    r = _ctx(db, user, rid, PURCHASING)
    po = _po(db, r, pid)
    procurement.update_line(db, po, require_guid(lid), body.quantity, vat_rate=float(r.vat_rate))
    db.commit()
    return po_out(po, r)


@router.post("/orders/{pid}/approve")
def approve(rid: str, pid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _ctx(db, user, rid, OWNER_ONLY)
    po = _po(db, r, pid)
    procurement.approve(po, user.id)
    db.commit()
    return po_out(po, r)


@router.post("/orders/{pid}/cancel")
def cancel(rid: str, pid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _ctx(db, user, rid, OWNER_ONLY)
    po = _po(db, r, pid)
    procurement.cancel(po)
    db.commit()
    return po_out(po, r)


@router.post("/orders/{pid}/send")
def send(rid: str, pid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _ctx(db, user, rid, PURCHASING)
    po = _po(db, r, pid)
    procurement.send(po)
    db.commit()
    return po_out(po, r)


@router.post("/orders/{pid}/receive")
def receive(rid: str, pid: str, body: ReceiveIn, user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _ctx(db, user, rid, PURCHASING)
    po = _po(db, r, pid)
    procurement.receive(db, po, body.quantities, user.id, tz=r.timezone,
                        unit_costs=body.unit_costs, invoice_ref=body.invoice_ref)
    db.commit()
    return po_out(po, r)


@router.get("/orders/{pid}/export.{fmt}")
def export(rid: str, pid: str, fmt: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _ctx(db, user, rid, MANAGERS)
    po = _po(db, r, pid)
    name = f"PO-{po.id[:8].upper()}"
    if fmt == "pdf":
        return Response(procurement.to_pdf(po, r), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
    if fmt == "xlsx":
        return Response(procurement.to_xlsx(po, r),
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown format; use pdf or xlsx.")
