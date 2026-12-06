"""Invoices, expenses, transactions and payment records."""
from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api import serializers as S
from app.api.schemas import ExpenseUpdateIn, InvoiceUpdateIn, PaymentIn, TransactionIn
from app.database import get_db
from app.deps import BusinessContext, get_business_context
from app.models import Expense, Invoice, Payment, Transaction
from app.services.audit import audit
from app.services.categorization import CATEGORIES
from app.services.finance import payment_status_for
from app.services.invoice_parser import InvoiceFields, validate_fields

router = APIRouter(tags=["records"])


def _invoice(db: Session, ctx: BusinessContext, invoice_id: str) -> Invoice:
    inv = db.scalars(select(Invoice).where(Invoice.id == invoice_id, Invoice.business_id == ctx.business_id)
                     .options(selectinload(Invoice.items), selectinload(Invoice.payments))).first()
    if not inv:
        raise HTTPException(404, "Invoice not found")
    return inv


@router.get("/invoices")
def list_invoices(duplicate_status: str | None = None, ctx: BusinessContext = Depends(get_business_context),
                  db: Session = Depends(get_db)):
    q = select(Invoice).where(Invoice.business_id == ctx.business_id)
    if duplicate_status:
        q = q.where(Invoice.duplicate_status == duplicate_status)
    return [S.invoice(i) for i in db.scalars(q.order_by(Invoice.invoice_date.desc(), Invoice.created_at.desc())).all()]


@router.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: str, ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    inv = _invoice(db, ctx, invoice_id)
    exp = db.scalars(select(Expense).where(Expense.invoice_id == inv.id)).first()
    return {**S.invoice(inv, detail=True), "expense": S.expense(exp) if exp else None}


@router.patch("/invoices/{invoice_id}")
def correct_invoice(invoice_id: str, body: InvoiceUpdateIn, ctx: BusinessContext = Depends(get_business_context),
                    db: Session = Depends(get_db)):
    """Owner correction of extracted fields. Recomputes validation and ledger amounts."""
    inv = _invoice(db, ctx, invoice_id)
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(422, "No fields to update")
    before = {k: S._v(getattr(inv, k)) for k in changes}
    for k, v in changes.items():
        setattr(inv, k, v)
    if {"cgst_amount", "sgst_amount", "igst_amount"} & changes.keys():
        parts = [inv.cgst_amount, inv.sgst_amount, inv.igst_amount]
        inv.gst_amount = sum((p for p in parts if p is not None), Decimal("0.00"))
    fields = InvoiceFields(**{f: getattr(inv, f) for f in S.INVOICE_FIELDS if f != "buyer_gstin"},
                           line_items=[{"description": i.description, "quantity": i.quantity,
                                        "unit_price": i.unit_price, "amount": i.amount} for i in inv.items],
                           field_confidence=dict(inv.field_confidence or {}))
    for k in changes:
        fields.field_confidence[k] = 1.0
    fields = validate_fields(fields)
    inv.field_confidence, inv.missing_fields, inv.validation_issues = (
        fields.field_confidence, fields.missing_fields, fields.validation_issues)
    inv.review_status = "corrected"
    exp = db.scalars(select(Expense).where(Expense.invoice_id == inv.id)).first()
    excluded = inv.duplicate_status == "confirmed"
    if exp:
        exp.amount = inv.total_amount or exp.amount
        exp.expense_date = inv.invoice_date
        exp.is_excluded = excluded
        exp.exclusion_reason = "Confirmed duplicate by owner" if excluded else None
    for t in db.scalars(select(Transaction).where(Transaction.invoice_id == inv.id)).all():
        t.amount = inv.total_amount or t.amount
        t.txn_date = inv.invoice_date or t.txn_date
        t.is_excluded = excluded
    inv.payment_status = payment_status_for(inv)
    audit(db, "invoice_corrected", ctx.actor, f"Corrected {', '.join(changes)}", business_id=ctx.business_id,
          user_id=ctx.user.id, entity_type="invoice", entity_id=inv.id,
          details={"before": before, "after": {k: S._v(getattr(inv, k)) for k in changes}})
    db.commit()
    return S.invoice(inv, detail=True)


@router.post("/invoices/{invoice_id}/payments", status_code=201)
def record_payment(invoice_id: str, body: PaymentIn, ctx: BusinessContext = Depends(get_business_context),
                   db: Session = Depends(get_db)):
    """Record a payment the owner has already made or received. No money is moved."""
    inv = _invoice(db, ctx, invoice_id)
    if inv.total_amount is None:
        raise HTTPException(422, "Invoice total is missing; correct the invoice first")
    paid = sum((p.amount for p in inv.payments), Decimal("0.00"))
    if paid + body.amount > inv.total_amount:
        raise HTTPException(422, f"Payment exceeds the outstanding amount ({inv.total_amount - paid})")
    p = Payment(business_id=ctx.business_id, invoice_id=inv.id, amount=body.amount, paid_on=body.paid_on,
                method=body.method, reference=body.reference, recorded_by=ctx.user.id)
    inv.payments.append(p)
    db.flush()
    inv.payment_status = payment_status_for(inv)
    audit(db, "payment_recorded", ctx.actor, f"Recorded payment of INR {body.amount} (record only)",
          business_id=ctx.business_id, user_id=ctx.user.id, entity_type="invoice", entity_id=inv.id)
    db.commit()
    return S.invoice(inv, detail=True)


@router.get("/expenses")
def list_expenses(ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    rows = db.scalars(select(Expense).where(Expense.business_id == ctx.business_id)
                      .order_by(Expense.expense_date.desc())).all()
    return {"categories": CATEGORIES, "items": [S.expense(e) for e in rows]}


@router.patch("/expenses/{expense_id}")
def recategorize(expense_id: str, body: ExpenseUpdateIn, ctx: BusinessContext = Depends(get_business_context),
                 db: Session = Depends(get_db)):
    if body.category not in CATEGORIES:
        raise HTTPException(422, "Unknown category")
    exp = db.scalars(select(Expense).where(Expense.id == expense_id, Expense.business_id == ctx.business_id)).first()
    if not exp:
        raise HTTPException(404, "Expense not found")
    old = exp.category
    exp.category, exp.needs_review, exp.confidence, exp.categorized_by = body.category, False, 1.0, ctx.actor
    for t in db.scalars(select(Transaction).where(Transaction.expense_id == exp.id)).all():
        t.category = body.category
    audit(db, "expense_recategorized", ctx.actor, f"{old} -> {body.category}", business_id=ctx.business_id,
          user_id=ctx.user.id, entity_type="expense", entity_id=exp.id)
    db.commit()
    return S.expense(exp)


@router.get("/transactions")
def list_transactions(limit: int = Query(200, ge=1, le=1000), ctx: BusinessContext = Depends(get_business_context),
                      db: Session = Depends(get_db)):
    rows = db.scalars(select(Transaction).where(Transaction.business_id == ctx.business_id)
                      .order_by(Transaction.txn_date.desc()).limit(limit)).all()
    return [S.transaction(t) for t in rows]


@router.post("/transactions", status_code=201)
def create_transaction(body: TransactionIn, ctx: BusinessContext = Depends(get_business_context),
                       db: Session = Depends(get_db)):
    if body.category and body.txn_type == "expense" and body.category not in CATEGORIES:
        raise HTTPException(422, "Unknown category")
    t = Transaction(business_id=ctx.business_id, txn_type=body.txn_type, amount=body.amount, txn_date=body.txn_date,
                    description=body.description.strip(), category=body.category or ("sales" if body.txn_type == "income" else "other"),
                    source="manual", created_by=ctx.user.id)
    db.add(t)
    db.flush()
    if body.txn_type == "expense":
        e = Expense(business_id=ctx.business_id, category=t.category, description=t.description, amount=t.amount,
                    expense_date=t.txn_date, rationale="Entered manually by the owner", categorized_by=ctx.actor)
        db.add(e)
        db.flush()
        t.expense_id = e.id
    audit(db, "transaction_created", ctx.actor, f"Manual {body.txn_type} INR {body.amount}",
          business_id=ctx.business_id, user_id=ctx.user.id, entity_type="transaction", entity_id=t.id)
    db.commit()
    return S.transaction(t)


@router.delete("/transactions/{txn_id}", status_code=204)
def delete_transaction(txn_id: str, ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    t = db.scalars(select(Transaction).where(Transaction.id == txn_id, Transaction.business_id == ctx.business_id)).first()
    if not t:
        raise HTTPException(404, "Transaction not found")
    if t.source != "manual":
        raise HTTPException(409, "Invoice-linked transactions are removed by deleting the source document")
    expense_id = t.expense_id
    db.delete(t)
    db.flush()
    if expense_id:
        e = db.get(Expense, expense_id)
        if e:
            db.delete(e)
    audit(db, "transaction_deleted", ctx.actor, "Manual transaction deleted", business_id=ctx.business_id,
          user_id=ctx.user.id, entity_type="transaction", entity_id=txn_id)
    db.commit()
