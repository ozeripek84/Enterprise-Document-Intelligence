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
    "payment_days": r"time to pay|days to pay|payment term|pay (an|the|its|their) invoice",
    "notice_months": r"notice",
    "discount_percent": r"discount|rebate",
    "iban": r"bank account|account number|iban",
    "price": r"how much (is|are|was|were|does|do|did)|price|cost",
}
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
    if want and (named := want.wish.strip().lower().replace(" ", "_")) in UNIT:
        want.what = named  # its own words name a box of the list, and sometimes it ticks another one
    elif want and want.what == "something else":
        want.what = next((what for what, words in SAYS.items() if re.search(words, question, re.I)), want.what)
    supplier = next((s for s in ledger.suppliers if want and s.lower() == want.supplier.strip().lower()), None)
    if not supplier or want.what not in UNIT:
        return result | {"answer": "I cannot find that in the contracts."}
    if role not in SECRET.get(want.what, {role}):
        return result | {"answer": "You are not allowed to see this. Please ask the finance team."}
    day = "9999-12-31" if want.what == "end_date" else day_of(question, today)
    item = want.item if want.what == "price" else ""
    asked = want.what != "price" or flat(item) in flat(question)  # the model may not choose another article
    entry = ledger.at(supplier, want.what, item, day) if asked else None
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
