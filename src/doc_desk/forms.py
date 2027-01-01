"""The forms that the model fills in, and the code that checks every box against the page."""

import re
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, model_validator

from doc_desk import config

What = Literal["price", "payment_days", "notice_months", "discount_percent", "iban", "end_date"]
Kind = Literal["contract", "amendment", "bank letter", "termination", "offer", "invoice", "other"]


MONTHS = [date(2000, m, 1).strftime("%B") for m in range(1, 13)]


def iso(text: str) -> str:
    """15 January 2024, January 15, 2024 and 15-01-2024 become 2024-01-15. Anything else stays as it is."""
    names = "|".join(MONTHS)
    if m := re.fullmatch(r"(\d{1,2})[-./](\d{1,2})[-./](\d{4})", text.strip()):
        return f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}"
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
    """The answer to one question about a contract paper. First the proof, then the value."""

    quote: str = Field(
        description="the sentence or line that answers the question, copied exactly. Empty if there is none"
    )
    value: str = Field(description="only the value itself. Empty if the document does not say it")
    valid_from: Day = Field(description="first day on which it is valid, as YYYY-MM-DD. Empty if there is no value")


def article(text: str) -> str:
    """Only the name: '12 x drill set at 139.00 EUR' and 'Drill set, 12 units, 139.00 EUR each' are both a drill set."""
    text = re.sub(
        r"^\s*(?:(?:\d+|one|an?)\s*(?:x|×)|(?:(?:\d+|one|an?)\s+)?(?:units?|pieces?) of)\s+", "", text, flags=re.I
    )
    return re.split(r",|\s+at\s+\d", text)[0].strip()


class Price(Box):
    item: Annotated[str, AfterValidator(article)] = Field(description="the name of the article, without its price")


class Prices(BaseModel):
    prices: list[Price] = Field(description="one entry for each article whose price is set here")


class Head(BaseModel):
    supplier: str = Field(description="the company that delivers, never the buyer")
    contract: str = Field(description="contract number, for example AB-1234")
    signed: Day = Field(description="day of signature, or the date of the letter, as YYYY-MM-DD")


QUESTION = {
    "price": "Which price does each article have?",
    "payment_days": "How many days does the buyer have to pay an invoice?",
    "notice_months": "How many months is the notice period?",
    "discount_percent": "How many percent discount does the buyer get? The tax is no discount.",
    "iban": "To which bank account does the buyer pay?",
    "end_date": "What is the last day of the contract?",
}
CUE = {  # a page that does not show this says nothing about the question
    "price": r"\d eur",
    "payment_days": r"\d days?\b",
    "notice_months": r"\d months?\b",
    "discount_percent": r"discount|rebate",
    "iban": r"\b[a-z]{2}\d{2}[\d ]{10,}",
}
ALWAYS = {  # what a paper of this kind settles
    "contract": ["price", "payment_days", "notice_months", "iban"],
    "termination": ["end_date"],
    "bank letter": ["iban"],
}


def questions_for(kind: str, text: str) -> list[str]:
    """Code decides what the model is asked: one question at a time, and none that the page cannot answer."""
    if kind in ("termination", "bank letter"):
        return ALWAYS[kind]
    return [what for what in QUESTION if what in ALWAYS.get(kind, []) or re.search(CUE.get(what, "$^"), flat(text))]


def bare(what: str, value: str) -> str:
    """Only the value: 'XX12 3456 ... .' is an account with a full stop behind it."""
    if what == "iban" and (found := re.search(r"[A-Z]{2}\d{2}[\d ]{9,}\d", value)):
        return found[0]
    return value.strip().rstrip(".,;")


def values_of(what: str, answer: Box | Prices | None) -> list[dict]:
    """The answer to one question as entries for the ledger, without the empty ones."""
    boxes = answer.prices if isinstance(answer, Prices) else [answer] if answer else []
    return [
        box.model_dump() | {"what": what, "item": getattr(box, "item", ""), "value": bare(what, box.value)}
        for box in boxes
        if box.value.strip().lower() not in NOTHING
    ]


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


UNIT = {"payment_days": "day", "notice_months": "month", "discount_percent": "percent"}
NUMBER = r"\b[A-Z]{2,}-\d{3,}\b"  # what a contract number looks like


def old_value(value: str, quote: str) -> bool:
    """52.00 in "55.00 EUR instead of 52.00 EUR" is the value that is not valid any more."""
    return bool(re.search(rf"(instead of|old account) {re.escape(flat(value))}", flat(quote)))


def signed_on(text: str) -> set[str]:
    """The day after the words "signed on", or the date that has a line of its own, as in a letter."""
    return dates_in(" ".join(re.findall(r"signed on (.{8,20})", " ".join(text.split()), re.I))) or {
        day for line in text.splitlines() if len(line.split()) == 3 for day in dates_in(line)
    }


def mend_invoice(bill: Invoice, text: str) -> Invoice:
    """If the rate of the tax landed in the box for its amount, code copies the amount that is printed behind it."""
    printed = re.findall(rf"\b{bill.vat:g}\s*(?:%|percent)\D{{0,5}}(\d[\d,]*\.\d\d)", text)
    return bill.model_copy(update={"vat": float(printed[0].replace(",", ""))}) if len(printed) == 1 else bill


def mend(paper: Paper, text: str) -> Paper:
    """Repairs what a small model gets wrong although the page leaves no doubt. Every repair reads the page."""
    page, days, values = flat(text), dates_in(text), []
    told = set(re.findall(NUMBER, text))
    if not re.search(r"\d", paper.contract) and len(told) == 1:
        paper = paper.model_copy(update={"contract": told.pop()})  # the title of the paper landed in this box
    if paper.signed not in days and len(found := signed_on(text)) == 1:
        paper = paper.model_copy(update={"signed": found.pop()})  # the model left the box empty
    for v in paper.values:
        if not any(word in page for word in ABOUT.get(v.what, ("",))):
            continue  # the page never speaks about a discount, so this box is the tax or an invention
        if v.what == "end_date" and v.value not in dates_in(v.quote):
            continue  # a contract ends on a day that is written down
        if v.valid_from not in days:
            told = dates_in(v.quote) or days  # the date in its own sentence, or the only one of the whole page
            v.valid_from = next(iter(told)) if len(told) == 1 else v.valid_from
        values.append(with_proof(v, text))
    return paper.model_copy(update={"values": values})


def problem_of(v: Value, text: str) -> str:
    """Why a value cannot be filed, or an empty text."""
    page, days = flat(text), dates_in(text)
    name, value = f"{v.what} {v.item}".strip(), as_value(v.what, v.value)
    if value is None:
        return f"{name}: '{v.value}' is not a value"
    if len(flat(v.quote)) < 6 or flat(v.quote) not in page:
        return f"{name}: the quote is not in the document"
    if isinstance(value, float) and value not in numbers_in(v.quote):
        return f"{name}: {v.value} is not in its quote"
    if not any(word in flat(v.quote) for word in ABOUT.get(v.what, ("",))):
        return f"{name}: its quote is about something else. If the document does not say it, leave the box empty"
    if v.what in UNIT and not re.search(rf"(?<![\d.]){value:g}[\s-]+{UNIT[v.what]}", flat(v.quote)):
        return f"{name}: in the quote {value:g} is not a number of {UNIT[v.what]}s"
    if old_value(v.value.split()[0], v.quote):
        return f"{name}: {v.value} is the old value. Write the new one"
    if v.what == "iban" and value.lower() not in page.replace(" ", ""):
        return f"{name}: the account is not in the document"
    if v.what == "end_date" and value not in days:
        return f"{name}: {value} is not a date in the document. If nobody ended the contract, leave it empty"
    if v.what == "price" and (not v.item.strip() or flat(v.item) not in page):
        return f"price: the article '{v.item}' is not in the document"
    if v.what == "price":  # the article stands next to its price, with no other number between them
        item, near = re.escape(flat(v.item)), re.escape(f"{value:,.2f}")
        if not re.search(rf"{item}\D*{near}|{near}\D*{item}", flat(v.quote)):
            return f"price: the quote does not say that {v.item} costs {value:.2f} EUR"
    if v.valid_from not in days:
        return f"{name}: valid_from {v.valid_from} is not a date in the document"
    return ""


def with_proof(v: Value, text: str) -> Value:
    """If the model copied its proof badly, code looks for the sentence or the line that does prove the value."""
    if problem_of(v, text):
        places = text.splitlines() + re.split(r"(?<=\.)\s+(?=[A-Z])", " ".join(text.split()))
        for place in sorted(places, key=len):
            if not problem_of(better := v.model_copy(update={"quote": place.strip()}), text):
                return better
    return v


def check_head(paper: Paper, text: str) -> list[str]:
    """Without the right supplier, contract number and date nothing can be filed."""
    page, problems = flat(text), []
    if flat(paper.supplier) not in page or not paper.supplier.strip():
        problems.append(f"supplier '{paper.supplier}' is not in the document")
    elif flat(paper.supplier) == flat(config.US):
        problems.append(f"supplier: {config.US} is the buyer. The supplier is the other company")
    if flat(paper.contract) not in page or not re.search(r"\d", paper.contract):
        problems.append(f"contract number '{paper.contract}' is not in the document")
    if paper.signed not in dates_in(text):
        problems.append(f"signed: {paper.signed} is not a date in the document")
    return problems


def missing(kind: str, paper: Paper, text: str) -> list[str]:
    """What the page must still say: a contract settles at least four things, every other paper changes one."""
    there = {v.what for v in paper.values}
    if kind == "contract":
        asked = questions_for(kind, text)
        gaps = [f"{what}: you left it empty, but the contract says it" for what in asked if what not in there]
        filled = {as_value("price", v.value) for v in paper.values if v.what == "price"}
        sums = {float(n.replace(",", "")) for n in re.findall(r"(\d[\d,]*(?:\.\d+)?) EUR", text)}
        return gaps + [
            f"price: {n:.2f} EUR stands in the contract, but you did not write it down" for n in sorted(sums - filled)
        ]
    needed = {"termination": ("end_date", "the last day"), "bank letter": ("iban", "the new account")}
    if kind in needed and needed[kind][0] not in there:
        return [f"{needed[kind][0]}: you left it empty, but this paper says {needed[kind][1]}"]
    return [] if there else ["no value was filled in, but this paper changes at least one thing"]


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
            rate = name == "vat" and re.search(rf"\b{value:g}(\.0+)?\s*(%|percent)", text)
            hint = (
                f"{value:g} percent is the rate. Write the amount in EUR" if rate else f"{value} is not in the document"
            )
            problems.append(f"{name}: {hint}")
    if not bill.lines:
        problems.append("there are no lines")
    for line in bill.lines:
        if flat(line.item) not in page:
            problems.append(f"article '{line.item}' is not in the document")
        problems += [
            f"{line.item}: {n} is not in the document" for n in (line.count, line.price, line.total) if n not in numbers
        ]
    return problems
