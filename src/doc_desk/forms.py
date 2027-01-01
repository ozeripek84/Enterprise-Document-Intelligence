"""The forms that the model fills in, and the code that checks every box against the page."""

import re
from datetime import date
from typing import Annotated, Literal, get_args

from pydantic import AfterValidator, BaseModel, Field, model_validator

from doc_desk import config

What = Literal["price", "payment_days", "notice_months", "discount_percent", "iban", "end_date"]
Kind = Literal["contract", "amendment", "bank letter", "termination", "offer", "invoice", "other"]


MONTHS = [date(2000, m, 1).strftime("%B") for m in range(1, 13)]


def iso(text: str) -> str:
    """15 January 2024 and January 15, 2024 become 2024-01-15. Anything else stays as it is."""
    names = "|".join(MONTHS)
    if m := re.fullmatch(rf"(\d{{1,2}})\.? ({names}),? (\d{{4}})", text.strip(), re.I):
        d, month, y = m.groups()
    elif m := re.fullmatch(rf"({names}) (\d{{1,2}}),? (\d{{4}})", text.strip(), re.I):
        month, d, y = m.groups()
    else:
        return text.strip()
    return f"{y}-{MONTHS.index(month.capitalize()) + 1:02d}-{int(d):02d}"


Day = Annotated[str, AfterValidator(iso)]  # the model copies, the code rewrites


NOTHING = {"", "-", "null", "none", "n/a", "not set", "not specified"}  # how models fill in a box that has no value


class Box(BaseModel):
    """One thing that a contract can settle. Empty if the document does not say it."""

    value: str = Field(description="only the value. Empty if the document does not say it")
    valid_from: Day = Field(description="first day on which it is valid, as YYYY-MM-DD. Empty if there is no value")
    quote: str = Field(description="the sentence or line it stands in, copied exactly. Empty if there is no value")


class Price(Box):
    item: str = Field(description="the name of the article, without its price")


class PaperForm(BaseModel):
    """What the model fills in: a box of its own for every thing, so that nothing can land in the wrong one."""

    supplier: str = Field(description="the company that delivers, never the buyer")
    contract: str = Field(description="contract number, for example AB-1234")
    signed: Day = Field(description="day of signature, or the date of the letter, as YYYY-MM-DD")
    prices: list[Price] = Field(description="one entry for each article whose price is set here")
    payment_days: Box = Field(description="how many days the buyer has to pay an invoice, for example 30")
    notice_months: Box = Field(description="the notice period in months, for example 3")
    discount_percent: Box = Field(description="the discount in percent, for example 2. The tax is no discount")
    iban: Box = Field(description="the bank account to which the buyer pays")
    end_date: Box = Field(description="the last day of a contract that was ended, as YYYY-MM-DD")

    def paper(self) -> "Paper":
        """The same as a list of values, without the empty boxes."""
        rows = [("price", p.item, p) for p in self.prices]
        rows += [(w, "", getattr(self, w)) for w in get_args(What) if w != "price"]
        values = [
            Value(what=what, item=item, value=box.value, valid_from=box.valid_from, quote=box.quote)
            for what, item, box in rows
            if box.value.strip().lower() not in NOTHING
        ]
        return Paper(supplier=self.supplier, contract=self.contract, signed=self.signed, values=values)


class Value(BaseModel):
    what: What
    item: str  # the article of a price, otherwise empty
    value: str
    valid_from: Day
    quote: str

    @model_validator(mode="after")
    def an_end_is_valid_from_itself(self):
        if self.what == "end_date":
            self.value = self.valid_from = iso(self.value)
        return self


class Paper(BaseModel):
    """A contract or a letter that changes one."""

    supplier: str
    contract: str
    signed: Day
    values: list[Value]


def article(text: str) -> str:
    """Only the name: '12 x drill set at 139.00 EUR' and 'Drill set, 12 units, 139.00 EUR each' are both a drill set."""
    text = re.sub(r"^\s*\d+\s*(?:x|×|units? of)\s+", "", text, flags=re.I)
    return re.split(r",|\s+at\s+\d", text)[0].strip()


class Line(BaseModel):
    item: Annotated[str, AfterValidator(article)] = Field(
        description="only the name of the article, without count and price"
    )
    count: float
    price: float
    total: float


class Invoice(BaseModel):
    number: str
    supplier: str
    contract: str
    date: Day = Field(description="YYYY-MM-DD")
    lines: list[Line]
    net: float
    discount: float = Field(description="the discount in EUR as a positive number, 0 if there is none")
    vat: float
    total: float = Field(description="the amount to pay")
    due: Day = Field(description="YYYY-MM-DD")
    iban: str

    @model_validator(mode="after")
    def a_discount_is_written_without_a_minus(self):
        self.discount = abs(self.discount)
        return self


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


ABOUT = {  # a quote about this thing has one of these words in it
    "price": ("eur",),
    "payment_days": ("day",),
    "notice_months": ("month",),
    "discount_percent": ("discount", "rebate"),
}


def old_value(value: str, quote: str) -> bool:
    """52.00 in "55.00 EUR instead of 52.00 EUR" is the value that is not valid any more."""
    return bool(re.search(rf"(instead of|old account) {re.escape(flat(value))}", flat(quote)))


def check_paper(paper: Paper, text: str) -> list[str]:
    """Every box must stand on the page. A model that reads badly is caught here, not at the bank."""
    page, days, problems = flat(text), dates_in(text), []
    if flat(paper.supplier) not in page or not paper.supplier.strip():
        problems.append(f"supplier '{paper.supplier}' is not in the document")
    elif flat(paper.supplier) == flat(config.US):
        problems.append(f"supplier: {config.US} is the buyer. The supplier is the other company")
    if flat(paper.contract) not in page or not re.search(r"\d", paper.contract):
        problems.append(f"contract number '{paper.contract}' is not in the document")
    if paper.signed not in days:
        problems.append(f"signed: {paper.signed} is not a date in the document")
    for v in paper.values:
        name, value = f"{v.what} {v.item}".strip(), as_value(v.what, v.value)
        if value is None:
            problems.append(f"{name}: '{v.value}' is not a value")
        elif len(flat(v.quote)) < 6 or flat(v.quote) not in page:
            problems.append(f"{name}: the quote is not in the document")
        elif isinstance(value, float) and value not in numbers_in(v.quote):
            problems.append(f"{name}: {v.value} is not in its quote")
        elif not any(word in flat(v.quote) for word in ABOUT.get(v.what, ("",))):
            problems.append(
                f"{name}: its quote is about something else. If the document does not say it, leave the box empty"
            )
        elif old_value(v.value.split()[0], v.quote):
            problems.append(f"{name}: {v.value} is the old value. Write the new one")
        elif v.what == "iban" and value.lower() not in page.replace(" ", ""):
            problems.append(f"{name}: the account is not in the document")
        elif v.what == "end_date" and value not in days:
            problems.append(
                f"{name}: {value} is not a date in the document. If nobody ended the contract, leave it empty"
            )
        elif v.what == "price" and (not v.item.strip() or flat(v.item) not in page):
            problems.append(f"price: the article '{v.item}' is not in the document")
        if v.valid_from not in days:
            problems.append(f"{name}: valid_from {v.valid_from} is not a date in the document")
    return problems


def check_invoice(bill: Invoice, text: str) -> list[str]:
    """Was the invoice read correctly? Whether the invoice itself is right is another question."""
    # 20 percent is a rate, 20 March is a day and AB2512-020 is a number on a folder. None of them is an amount
    no_amount = rf"\d+(?:\.\d+)?\s*(?:%|percent)|\d+\s+(?:{'|'.join(MONTHS)})\s+\d+|\b(?!EUR)[A-Za-z]+-?\d[\w-]*"
    amounts = re.sub(no_amount, "", text)
    page, days, numbers, problems = flat(text), dates_in(text), numbers_in(amounts), []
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
            f"{line.item}: {n} is not in the document" for n in (line.count, line.price, line.total) if n not in numbers
        ]
    return problems
