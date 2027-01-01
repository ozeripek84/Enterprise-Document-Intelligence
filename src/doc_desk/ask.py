"""Questions about the archive: the model finds out what is asked, the ledger answers."""

import re
from typing import Literal

from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field

from doc_desk.forms import MONTHS, dates_in, flat
from doc_desk.ledger import Ledger


class Wanted(BaseModel):
    wish: str = Field(description="what the question wants to know, in two or three words")
    supplier: str = Field(description="one name from the list, or empty")
    what: Literal[
        "price",
        "payment_days",
        "notice_months",
        "discount_percent",
        "iban",
        "end_date",
        "something else",
    ]
    item: str = Field(description="for a price: the article, copied from the list. Otherwise empty")


UNDERSTAND = """Find out what this question about supplier contracts asks for. Do not answer it.

Suppliers and their articles
{suppliers}

what
price             how much an article is, what it costs or what we pay for it, now or earlier
payment_days      how much time we have to pay an invoice
notice_months     the notice period
discount_percent  the discount that we get
iban              the bank account
end_date          when the contract ends or ended
something else    none of these, even if the question names an article: a guarantee, a penalty, a person"""


def day_of(question: str, today: str) -> str:
    """The day a question is about. Code finds it: 15 March 2025, March 2025 (its first day), or today."""
    if found := sorted(dates_in(question)):
        return found[0]
    month = re.search(rf"({'|'.join(MONTHS)}) (\d{{4}})", question)
    return f"{month[2]}-{MONTHS.index(month[1]) + 1:02d}-01" if month else today


UNIT = {
    "price": "{:.2f} EUR per unit",
    "payment_days": "{:g} days to pay",
    "notice_months": "{:g} months of notice",
    "discount_percent": "{:g} percent discount",
    "iban": "account {}",
    "end_date": "ends on {}",
}
SAYS = {  # words of a question that leave no doubt
    "payment_days": r"\b(days?|time|fast|soon|long)\b.*\b(pay|payment)\b|payment term",
    "notice_months": r"\bnotice\b",
    "discount_percent": r"discount|rebate",
    "iban": r"\baccount\b|\biban\b",
    "end_date": r"contract\b.*\b(end|ends|ended|expires?|expired)\b",
    "price": r"\b(price|costs?|charges?)\b|how much (is|are|was|were)\b",
}


def asked_for(question: str, told: str) -> str:
    """What the question is about: its own words if they leave no doubt, otherwise what the model says."""
    sure = [what for what, words in SAYS.items() if re.search(words, question, re.I)]
    return sure[0] if len(sure) == 1 else told


SECRET = {"iban": {"finance"}}  # who may see what; everybody else gets a refusal before anything is looked up


def ask(question: str, ledger: Ledger, model: BaseChatModel, today: str, role: str = "finance") -> dict:
    names = "\n".join(f"- {s}: {', '.join(ledger.items(s))}" for s in sorted(ledger.suppliers))
    out = model.with_structured_output(Wanted, include_raw=True).invoke(
        [("system", UNDERSTAND.format(suppliers=names)), ("user", question)]
    )
    used = (getattr(out["raw"], "usage_metadata", None) or {}).get("total_tokens", 0)
    want: Wanted | None = out["parsed"]
    result = {
        "wanted": want.model_dump() if want else {},
        "tokens": used,
        "value": None,
        "source": "",
        "history": [],
    }
    if want:
        want.what = asked_for(question, want.what)
    supplier = next((s for s in ledger.suppliers if want and s.lower() == want.supplier.strip().lower()), None)
    if not supplier or want.what not in UNIT:
        return result | {"answer": "I cannot find that in the contracts."}
    if role not in SECRET.get(want.what, {role}):
        return result | {"answer": "You are not allowed to see this. Please ask the finance team."}
    day = "9999-12-31" if want.what == "end_date" else day_of(question, today)
    # the article has to stand in the question: nobody may answer about another one
    named = [i for i in ledger.items(supplier) if flat(i) in flat(question)]
    item = max(named, key=len, default="no such article") if want.what == "price" else ""
    entry = ledger.at(supplier, want.what, item, day)
    if not entry:
        text = "No end date has been agreed." if want.what == "end_date" else "I cannot find that in the contracts."
        return result | {"answer": text}
    rows = ledger.history(supplier, want.what, item)
    told = UNIT[want.what].format(entry.value)
    if day != today and want.what != "end_date":
        told = f"on {day} {told}"  # says which day was understood
    return result | {
        "answer": f"{supplier}: {told}, valid since {entry.valid_from} [{entry.file}].",
        "value": entry.value,
        "source": entry.file,
        "history": [(e.valid_from, e.value, e.file) for e in rows],
    }
