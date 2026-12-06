"""Request body schemas with validation."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.services.invoice_parser import GSTIN_RE


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    business_name: str = Field(min_length=2, max_length=160)
    industry: str | None = Field(default=None, max_length=120)

    @field_validator("password")
    @classmethod
    def strong(cls, v: str) -> str:
        if not (re.search(r"[A-Za-z]", v) and re.search(r"\d", v)):
            raise ValueError("Password must contain letters and numbers")
        return v

    @field_validator("full_name", "business_name")
    @classmethod
    def strip(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Too short")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class WorkflowIn(BaseModel):
    instruction: str = Field(min_length=3, max_length=1000)
    document_ids: list[str] | None = Field(default=None, max_length=100)

    @field_validator("instruction")
    @classmethod
    def clean(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 3:
            raise ValueError("Instruction is too short")
        return v


class DecisionIn(BaseModel):
    decision: Literal["approved", "rejected"]
    comment: str | None = Field(default=None, max_length=1000)
    category: str | None = Field(default=None, max_length=40)


class InvoiceUpdateIn(BaseModel):
    invoice_number: str | None = Field(default=None, max_length=80)
    vendor_name: str | None = Field(default=None, max_length=200)
    vendor_gstin: str | None = Field(default=None, max_length=15)
    invoice_date: date | None = None
    due_date: date | None = None
    taxable_amount: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    cgst_amount: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    sgst_amount: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    igst_amount: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    total_amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)

    @field_validator("vendor_gstin")
    @classmethod
    def gstin(cls, v: str | None) -> str | None:
        if v and not GSTIN_RE.fullmatch(v.upper()):
            raise ValueError("Invalid GSTIN format")
        return v.upper() if v else v


class PaymentIn(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    paid_on: date
    method: str | None = Field(default=None, max_length=40)
    reference: str | None = Field(default=None, max_length=120)


class TransactionIn(BaseModel):
    txn_type: Literal["income", "expense"]
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    txn_date: date
    description: str = Field(min_length=2, max_length=300)
    category: str | None = Field(default=None, max_length=40)


class ExpenseUpdateIn(BaseModel):
    category: str = Field(max_length=40)


class Deadline(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    day_of_month: int = Field(ge=1, le=31)
    description: str | None = Field(default=None, max_length=200)


class BusinessUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    industry: str | None = Field(default=None, max_length=120)
    gstin: str | None = Field(default=None, max_length=15)
    large_transaction_threshold: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    compliance_deadlines: list[Deadline] | None = Field(default=None, max_length=20)
    disabled_agents: list[str] | None = None

    @field_validator("gstin")
    @classmethod
    def gstin(cls, v: str | None) -> str | None:
        if v and not GSTIN_RE.fullmatch(v.upper()):
            raise ValueError("Invalid GSTIN format")
        return v.upper() if v else v


class ReportIn(BaseModel):
    period_start: date | None = None
    period_end: date | None = None
