"""Questions about the archive: the model finds out what is asked, the ledger answers."""

from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field

from doc_desk.forms import is_day
from doc_desk.ledger import Ledger


class Wanted(BaseModel):
    supplier: str = Field(description="one name from the list, or empty")
    what: str = Field(description="one word from the list")
    item: str = Field(description="for a price: one article of that supplier, otherwise empty")
    day: str = Field(description="the day the question is about, as YYYY-MM-DD")


UNDERSTAND = """Find out what this question about supplier contracts asks for. Do not answer it.

Suppliers and their articles
{suppliers}

what: price | payment_days (time to pay) | notice_months | discount_percent | iban (bank account) |
end_date (when the contract ends) | something else (anything that is not in this list)
day: the day the question is about. For a month take its first day. Without a day take today, {today}."""

UNIT = {
    "price": "{:.2f} EUR per unit",
    "payment_days": "{:g} days to pay",
    "notice_months": "{:g} months of notice",
    "discount_percent": "{:g} percent discount",
    "iban": "account {}",
    "end_date": "ends on {}",
}
SECRET = {
    "iban": {"finance"}
}  # who may see what; everybody else gets a refusal before anything is looked up


def ask(question: str, ledger: Ledger, model: BaseChatModel, today: str, role: str = "finance") -> dict:
    names = "\n".join(f"- {s}: {', '.join(ledger.items(s))}" for s in sorted(ledger.suppliers))
    out = model.with_structured_output(Wanted, include_raw=True).invoke(
        [("system", UNDERSTAND.format(suppliers=names, today=today)), ("user", question)]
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
    supplier = next(
        (s for s in ledger.suppliers if want and s.lower() == want.supplier.strip().lower()), None
    )
    if not supplier or want.what not in UNIT or not is_day(want.day):
        return result | {"answer": "I cannot find that in the contracts."}
    if role not in SECRET.get(want.what, {role}):
        return result | {"answer": "You are not allowed to see this. Please ask the finance team."}
    day = "9999-12-31" if want.what == "end_date" else want.day
    entry = ledger.at(supplier, want.what, want.item, day)
    if not entry:
        text = (
            "No end date has been agreed."
            if want.what == "end_date"
            else "I cannot find that in the contracts."
        )
        return result | {"answer": text}
    rows = ledger.history(supplier, want.what, want.item)
    told = UNIT[want.what].format(entry.value)
    return result | {
        "answer": f"{supplier}: {told}, valid since {entry.valid_from} [{entry.file}].",
        "value": entry.value,
        "source": entry.file,
        "history": [(e.valid_from, e.value, e.file) for e in rows],
    }
