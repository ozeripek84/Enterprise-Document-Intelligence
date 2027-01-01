"""The forms that the model fills in, and the code that checks every box against the page."""

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

What = Literal["price", "payment_days", "notice_months", "discount_percent", "iban", "end_date"]
Kind = Literal["contract", "amendment", "bank letter", "termination", "offer", "invoice", "other"]


class Value(BaseModel):
    what: What
    item: str = Field(
        description="for a price: the name of the article, without its price. Otherwise empty"
    )
    value: str = Field(description="only the value, for example 52.00 or 30 or XX12... or 2026-03-31")
    valid_from: str = Field(description="first day on which it is valid, as YYYY-MM-DD")
    quote: str = Field(description="the sentence or line it stands in, copied exactly")


class Paper(BaseModel):
    """A contract or a letter that changes one."""

    supplier: str
    contract: str = Field(description="contract number, for example AB-1234")
    signed: str = Field(description="day of signature, or the date of the letter, as YYYY-MM-DD")
    values: list[Value]


class Line(BaseModel):
    item: str
    count: float
    price: float
    total: float


class Invoice(BaseModel):
    number: str
    supplier: str
    contract: str
    date: str = Field(description="YYYY-MM-DD")
    lines: list[Line]
    net: float
    discount: float = Field(description="the discount in EUR as a positive number, 0 if there is none")
    vat: float
    total: float = Field(description="the amount to pay")
    due: str = Field(description="YYYY-MM-DD")
    iban: str


MONTHS = [date(2000, m, 1).strftime("%B") for m in range(1, 13)]


def flat(text: str) -> str:
    return " ".join(text.split()).lower()


def dates_in(text: str) -> set[str]:
    found = re.findall(rf"(\d{{1,2}}) ({'|'.join(MONTHS)}) (\d{{4}})", " ".join(text.split()))
    return {f"{y}-{MONTHS.index(m) + 1:02d}-{int(d):02d}" for d, m, y in found}


def numbers_in(text: str) -> set[float]:
    return {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text) if n.strip(",")}


def is_day(text: str) -> bool:
    try:
        return bool(date.fromisoformat(text))
    except ValueError:
        return False


def as_value(what: str, text: str) -> float | str | None:
    """The value as a number, an account or a day. None if it is none of these."""
    text = text.strip()
    if what == "iban":
        return text.replace(" ", "")
    if what == "end_date":
        return text if is_day(text) else None
    found = re.search(r"\d[\d,]*(?:\.\d+)?", text)
    return float(found[0].replace(",", "")) if found else None


def check_paper(paper: Paper, text: str) -> list[str]:
    """Every box must stand on the page. A model that reads badly is caught here, not at the bank."""
    page, days, problems = flat(text), dates_in(text), []
    if flat(paper.supplier) not in page or not paper.supplier.strip():
        problems.append(f"supplier '{paper.supplier}' is not in the document")
    if flat(paper.contract) not in page or not re.search(r"\d", paper.contract):
        problems.append(f"contract number '{paper.contract}' is not in the document")
    if paper.signed not in days:
        problems.append(f"signed: {paper.signed} is not a date in the document")
    for v in paper.values:
        name, value = f"{v.what} {v.item}".strip(), as_value(v.what, v.value)
        if value is None:
            problems.append(f"{name}: '{v.value}' is not a value")
        elif len(flat(v.quote)) < 8 or flat(v.quote) not in page:
            problems.append(f"{name}: the quote is not in the document")
        elif isinstance(value, float) and value not in numbers_in(v.quote):
            problems.append(f"{name}: {v.value} is not in its quote")
        elif v.what == "iban" and value.lower() not in page.replace(" ", ""):
            problems.append(f"{name}: the account is not in the document")
        elif v.what == "end_date" and value not in days:
            problems.append(f"{name}: {value} is not a date in the document")
        elif v.what == "price" and (not v.item.strip() or flat(v.item) not in page):
            problems.append(f"price: the article '{v.item}' is not in the document")
        if v.valid_from not in days:
            problems.append(f"{name}: valid_from {v.valid_from} is not a date in the document")
    return problems


def check_invoice(bill: Invoice, text: str) -> list[str]:
    """Was the invoice read correctly? Whether the invoice itself is right is another question."""
    page, days, numbers, problems = flat(text), dates_in(text), numbers_in(text), []
    for name in ("number", "supplier", "contract", "iban"):
        value = getattr(bill, name)
        if not value.strip() or flat(value).replace(" ", "") not in page.replace(" ", ""):
            problems.append(f"{name}: '{value}' is not in the document")
    for name in ("date", "due"):
        if getattr(bill, name) not in days:
            problems.append(f"{name}: {getattr(bill, name)} is not a date in the document")
    for name in ("net", "discount", "vat", "total"):
        value = getattr(bill, name)
        if value not in numbers and not (name == "discount" and value == 0 and "discount" not in page):
            problems.append(f"{name}: {value} is not in the document")
    if not bill.lines:
        problems.append("there are no lines")
    for line in bill.lines:
        if flat(line.item) not in page:
            problems.append(f"article '{line.item}' is not in the document")
        problems += [
            f"{line.item}: {n} is not in the document"
            for n in (line.count, line.price, line.total)
            if n not in numbers
        ]
    return problems
