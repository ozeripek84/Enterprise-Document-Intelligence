"""What is in force on which day. Nothing is overwritten: every value keeps its first day and its source."""

from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

from doc_desk.forms import Invoice, Paper, as_value

BINDING = {"contract", "amendment", "bank letter", "termination"}  # an offer binds nobody
VAT = 0.2


@dataclass(frozen=True)
class Entry:
    what: str
    item: str
    value: float | str
    valid_from: str
    file: str
    quote: str


@dataclass
class Ledger:
    suppliers: dict[str, list[Entry]] = field(default_factory=dict)
    contracts: dict[str, str] = field(default_factory=dict)  # contract number -> supplier
    bills: dict[str, str] = field(default_factory=dict)  # invoice number -> file
    open: dict[str, str] = field(default_factory=dict)  # supplier -> a paper that a person has to finish

    def add(self, kind: str, paper: Paper, file: str) -> None:
        if kind not in BINDING:
            return
        rows = self.suppliers.setdefault(paper.supplier, [])
        self.contracts[paper.contract.upper()] = paper.supplier
        for v in paper.values:
            item = self.known(paper.supplier, v.item)
            rows.append(Entry(v.what, item, as_value(v.what, v.value), v.valid_from, file, v.quote))

    def known(self, supplier: str, item: str) -> str:
        """'One unit of steel sheet' is the steel sheet of the contract, if only one article fits."""
        item, names = item.strip().lower(), self.items(supplier)
        fits = [n for n in names if n in item or (item and item in n)]
        return fits[0] if item not in names and len(fits) == 1 else item

    def history(self, supplier: str, what: str, item: str = "") -> list[Entry]:
        item = self.known(supplier, item)
        rows = [e for e in self.suppliers.get(supplier, []) if e.what == what and e.item == item]
        return sorted(rows, key=lambda e: e.valid_from)

    def at(self, supplier: str, what: str, item: str, day: str) -> Entry | None:
        """The entry in force on a day: the last one that had started by then."""
        rows = [e for e in self.history(supplier, what, item) if e.valid_from <= day]
        return rows[-1] if rows else None

    def items(self, supplier: str) -> list[str]:
        return sorted({e.item for e in self.suppliers.get(supplier, []) if e.what == "price"})

    def dump(self) -> dict:
        return {s: [asdict(e) for e in rows] for s, rows in self.suppliers.items()}


def _close(a: float, b: float) -> bool:
    return abs(a - b) < 0.015


def audit(bill: Invoice, file: str, ledger: Ledger) -> list[dict]:
    """Everything that is wrong with an invoice, with the document that proves it. No model is asked."""
    out: list[dict] = []

    def wrong(fault: str, text: str, proof: Entry | None = None) -> None:
        out.append(
            {
                "fault": fault,
                "text": text,
                "file": proof.file if proof else "",
                "quote": proof.quote if proof else "",
            }
        )

    first = ledger.bills.get(bill.number)
    if first and first != file:
        wrong("duplicate", f"Invoice {bill.number} was already received as {first}.")
    supplier = ledger.contracts.get(bill.contract.upper())
    if not supplier or supplier.lower() != bill.supplier.lower():
        wrong("contract", f"There is no contract {bill.contract} with {bill.supplier}.")
        return out

    end = ledger.at(supplier, "end_date", "", "9999-12-31")
    if end and bill.date > str(end.value):
        wrong("ended", f"The contract ended on {end.value}, the invoice is from {bill.date}.", end)
    for line in bill.lines:
        agreed = ledger.at(supplier, "price", line.item, bill.date)
        if not agreed:
            wrong("price", f"There is no agreed price for {line.item}.")
        elif not _close(float(agreed.value), line.price):
            paid, price = f"{line.price:.2f}", f"{agreed.value:.2f}"
            wrong(
                "price",
                f"{line.item}: {paid} was charged, {price} is agreed since {agreed.valid_from}.",
                agreed,
            )
        if not _close(line.count * line.price, line.total):
            wrong("sum", f"{line.item}: {line.count:g} x {line.price:.2f} is not {line.total:.2f}.")
    net = sum(line.total for line in bill.lines)
    if not _close(net, bill.net):
        wrong("sum", f"The lines add up to {net:.2f}, not {bill.net:.2f}.")
    percent = ledger.at(supplier, "discount_percent", "", bill.date)
    off = round(bill.net * float(percent.value) / 100, 2) if percent else 0.0
    if not _close(off, bill.discount):
        wrong("discount", f"The discount should be {off:.2f}, it is {bill.discount:.2f}.", percent)
    if not _close((bill.net - bill.discount) * VAT, bill.vat):
        wrong("sum", f"The tax should be {(bill.net - bill.discount) * VAT:.2f}, it is {bill.vat:.2f}.")
    right = bill.net - bill.discount + bill.vat
    if not _close(right, bill.total):
        wrong("sum", f"The amount to pay should be {right:.2f}, it is {bill.total:.2f}.")
    days = ledger.at(supplier, "payment_days", "", bill.date)
    if days:
        due = (date.fromisoformat(bill.date) + timedelta(days=int(days.value))).isoformat()
        if bill.due < due:
            wrong("due", f"It is due on {due}, the invoice says {bill.due}.", days)
    account = ledger.at(supplier, "iban", "", bill.date)
    if account and account.value != bill.iban.replace(" ", ""):
        text = f"{bill.iban} is not the agreed account {account.value}. Call the supplier before paying."
        wrong("account", text, account)
    return out
