"""Writes the archive of an invented company: contracts, amendments, letters and invoices, as PDF files.

The truth is fixed first and goes into truth.json. The PDFs are made from it, in several layouts. On
purpose some amendments start long after they were signed, some letters are only offers, and some
invoices are wrong in a way that costs money.

uv run python data/make.py
"""

import json
import random
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from fpdf import FPDF

HERE = Path(__file__).parent
dice = random.Random(41)
US = "Ostrava Kitchens Ltd"

# supplier: contract number, signed, two items with prices, payment days, notice in months, discount, bank account
S = {
    "Bergholt Steel": ("BS-2204", "2024-01-15", {"steel sheet": 48.50, "steel tube": 12.80}, 30, 3, 2),
    "Calder Glass": ("CG-1187", "2024-02-01", {"glass shelf": 23.40, "glass door": 88.00}, 14, 6, 0),
    "Dorn Logistics": ("DL-0932", "2024-03-10", {"pallet delivery": 64.00, "express delivery": 115.00}, 21, 2, 3),
    "Eastfold Paint": ("EP-3310", "2024-01-02", {"white paint": 31.20, "primer": 19.90}, 30, 3, 0),
    "Fennick Timber": ("FT-2750", "2024-04-01", {"oak board": 72.00, "pine board": 27.50}, 45, 6, 4),
    "Garrow Tools": ("GT-0615", "2024-02-20", {"drill set": 139.00, "saw blade": 17.60}, 30, 1, 0),
    "Hollin Packaging": ("HP-4402", "2024-05-06", {"large box": 2.10, "foam sheet": 0.85}, 14, 3, 5),
    "Ivers Electric": ("IE-1920", "2024-03-01", {"oven cable": 9.40, "socket": 6.70}, 30, 4, 0),
    "Jessop Cleaning": ("JC-0078", "2024-01-20", {"office cleaning": 210.00, "window cleaning": 145.00}, 10, 2, 0),
    "Kelmore Handles": ("KH-5561", "2024-06-03", {"steel handle": 4.30, "brass handle": 7.90}, 30, 3, 2),
}  # fmt: skip
# What changed later. (kind, signed, valid from, what, item, new value)
LATER = {
    "Bergholt Steel": [("amendment", "2025-02-10", "2025-04-01", "price", "steel sheet", 52.00),
                       ("offer", "2025-09-01", "2025-10-01", "price", "steel tube", 14.50)],
    "Calder Glass": [("amendment", "2025-01-20", "2025-03-01", "payment_days", "", 30),
                     ("amendment", "2025-08-15", "2026-01-01", "price", "glass door", 95.00)],
    "Dorn Logistics": [("amendment", "2025-05-05", "2025-06-01", "price", "pallet delivery", 69.00),
                       ("bank letter", "2025-07-01", "2025-07-15", "iban", "", None)],
    "Eastfold Paint": [("amendment", "2025-03-03", "2025-05-01", "price", "white paint", 33.60),
                       ("amendment", "2025-10-06", "2025-11-01", "price", "white paint", 30.00)],
    "Fennick Timber": [("amendment", "2025-06-12", "2025-07-01", "discount_percent", "", 6),
                       ("termination", "2025-09-30", "2026-03-31", "end_date", "", "2026-03-31")],
    "Garrow Tools": [("amendment", "2025-04-14", "2025-05-01", "notice_months", "", 3)],
    "Hollin Packaging": [("offer", "2025-04-20", "2025-06-01", "price", "large box", 2.45),
                         ("amendment", "2025-08-01", "2025-09-01", "price", "large box", 2.25)],
    "Ivers Electric": [("bank letter", "2025-05-20", "2025-06-01", "iban", "", None),
                       ("amendment", "2025-09-09", "2026-02-01", "price", "socket", 7.20)],
    "Jessop Cleaning": [("termination", "2025-06-15", "2025-08-31", "end_date", "", "2025-08-31")],
    "Kelmore Handles": [("amendment", "2025-02-25", "2025-03-15", "payment_days", "", 45),
                        ("amendment", "2025-07-07", "2025-08-01", "price", "brass handle", 8.60)],
}  # fmt: skip
NAMES = {
    "payment_days": "time for payment",
    "notice_months": "notice period",
    "discount_percent": "discount",
}


def iban(n: int) -> str:
    """A bank account with a right check number, in a country code that no bank uses."""
    body = f"{n:016d}"
    check = 98 - int(body + "3333" + "00") % 97  # XX -> 33 33
    return f"XX{check:02d}{body}"


def nice(day: str | date) -> str:
    day = date.fromisoformat(day) if isinstance(day, str) else day
    return f"{day.day} {day:%B %Y}"


def money(x: float) -> str:
    return f"{x:,.2f} EUR"


class Page(FPDF):
    def __init__(self, font: str = "Helvetica") -> None:
        super().__init__()
        self.face = font
        self.add_page()

    def head(self, text: str, size: int = 15) -> None:
        self.set_font(self.face, "B", size)
        self.multi_cell(0, 8, text, new_x="LMARGIN", new_y="NEXT")
        self.ln(3)

    def say(self, text: str, bold: bool = False) -> None:
        self.set_font(self.face, "B" if bold else "", 11)
        self.multi_cell(0, 6, text, new_x="LMARGIN", new_y="NEXT")
        self.ln(2)


archive, truth = HERE / "archive", {"suppliers": {}, "documents": {}, "invoices": {}}
archive.mkdir(exist_ok=True)
for old in archive.glob("*.pdf"):
    old.unlink()
number = 0


def save(pdf: Page, name: str) -> str:
    pdf.set_creation_date(datetime(2026, 1, 1, tzinfo=UTC))  # so that the same file comes out every time
    pdf.output(str(archive / f"{name}.pdf"))
    return f"{name}.pdf"


for n, (name, (ref, signed, items, pay, notice, discount)) in enumerate(S.items(), start=1):
    account = iban(40_000_000 + 1_234_567 * n)
    values = [{"what": "price", "item": i, "value": p} for i, p in items.items()]
    values += [{"what": "payment_days", "item": "", "value": pay}, {"what": "notice_months", "item": "", "value": notice},
               {"what": "iban", "item": "", "value": account}]  # fmt: skip
    if discount:
        values.append({"what": "discount_percent", "item": "", "value": discount})
    timeline = [v | {"valid_from": signed, "kind": "contract"} for v in values]

    pdf = Page(["Helvetica", "Times", "Helvetica"][n % 3])
    pdf.head(["Framework Agreement", "Supply Contract", "Frame Contract for Deliveries"][n % 3])
    pdf.say(f"Contract number {ref}")
    pdf.say(
        f"between {US} (the buyer) and {name} (the supplier). Signed on {nice(signed)}. The contract is valid from the day on which it was signed."
    )
    pdf.say("1. Subject", bold=True)
    pdf.say(
        "The supplier delivers the goods or services named in section 2 whenever the buyer orders them. An order can be made by e-mail or by telephone. The supplier confirms every order within two working days."
    )
    pdf.say("2. Prices", bold=True)
    for item, p in items.items():
        pdf.say(
            [
                f"{item}: {money(p)} per unit",
                f"- {item.capitalize()} ......... {money(p)}",
                f"One unit of {item} costs {money(p)}.",
            ][n % 3]
        )
    pdf.say("All prices are net. Value added tax of 20 percent is added.")
    if discount:
        pdf.say(f"The buyer receives a discount of {discount} percent on the net amount of every invoice.")
    pdf.say("3. Invoices and payment", bold=True)
    pdf.say(
        f"Invoices are due {pay} days after the date of the invoice. The buyer pays to the account {account}."
    )
    pdf.add_page()
    pdf.say("4. Quality", bold=True)
    pdf.say(
        "The supplier replaces faulty goods within 15 days. The buyer checks every delivery within 5 days and reports visible damage without delay."
    )
    pdf.say("5. End of the contract", bold=True)
    pdf.say(
        f"Either side can end the contract in writing with a notice period of {notice} month{'s' if notice > 1 else ''} to the end of a month."
    )
    pdf.say("6. Changes", bold=True)
    pdf.say(
        "Changes are valid only if both sides have signed them. An offer or an announcement by one side does not change this contract."
    )
    pdf.say(f"Signed for {US}: M. Horak          Signed for {name}: the management")
    file = save(pdf, f"{ref}_{signed}_contract")
    truth["documents"][file] = {
        "kind": "contract",
        "supplier": name,
        "contract": ref,
        "signed": signed,
        "values": [v | {"valid_from": signed} for v in values],
    }

    for kind, day, start, what, item, value in LATER[name]:
        if what == "iban":
            value = iban(90_000_000 + 7_654_321 * n)
        before = next(
            (v["value"] for v in reversed(timeline) if (v["what"], v["item"]) == (what, item)), None
        )
        pdf = Page("Times" if n % 2 else "Helvetica")
        if kind == "amendment":
            pdf.head(f"Amendment to contract {ref}")
            pdf.say(f"{US} and {name} signed this amendment on {nice(day)}.")
            line = {"price": f"From {nice(start)} one unit of {item} costs {money(value)} instead of {money(before or 0)}.",
                    "payment_days": f"For invoices dated {nice(start)} or later, the time for payment is {value} days instead of {before} days.",
                    "notice_months": f"From {nice(start)} the notice period is {value} months instead of {before} month{'s' if before != 1 else ''}.",
                    "discount_percent": f"From {nice(start)} the discount on the net amount is {value} percent instead of {before} percent."}[what]  # fmt: skip
            pdf.say(line)
            pdf.say("All other parts of the contract stay as they are.")
            pdf.say(f"Signed for {US}: M. Horak          Signed for {name}: the management")
        elif kind == "offer":
            pdf.head(f"{name}: new prices")
            pdf.say(nice(day))
            pdf.say(
                f"Dear customer, our costs have risen. We would like to change contract {ref}: from {nice(start)} one unit of {item} should cost {money(value)}."
            )
            pdf.say(
                "Please sign the enclosed amendment and send it back to us. We thank you for your understanding."
            )
            pdf.say(f"{name}, sales department")
        elif kind == "bank letter":
            pdf.head(f"Change of bank account, contract {ref}")
            pdf.say(f"{US} and {name} signed this change on {nice(day)}.")
            pdf.say(
                f"From {nice(start)} all payments under the contract go to the account {value}. The old account {before} will be closed."
            )
            pdf.say(f"Signed for {US}: M. Horak          Signed for {name}: the management")
        else:
            pdf.head(f"Notice of termination, contract {ref}")
            pdf.say(nice(day))
            pdf.say(
                f"{US} ends the contract {ref} with {name}. The last day of the contract is {nice(start)}."
            )
            pdf.say(
                "Orders that were made before this day are still delivered and paid. Thank you for the good work."
            )
            pdf.say(f"{US}, M. Horak          Received and confirmed: {name}")
        file = save(pdf, f"{ref}_{day}_{kind.replace(' ', '-')}")
        change = {"what": what, "item": item, "value": value, "valid_from": start}
        truth["documents"][file] = {
            "kind": kind,
            "supplier": name,
            "contract": ref,
            "signed": day,
            "values": [change],
        }
        if kind != "offer":
            timeline.append(change | {"kind": kind})
    truth["suppliers"][name] = {"contract": ref, "timeline": timeline}


def at(name: str, what: str, item: str, day: date):
    """The value that is in force on a day."""
    rows = [
        v
        for v in truth["suppliers"][name]["timeline"]
        if (v["what"], v["item"]) == (what, item) and v["valid_from"] <= day.isoformat()
    ]
    return max(rows, key=lambda v: v["valid_from"])["value"] if rows else None


def invoice(name: str, day: date, fault: str = "", again: dict | None = None) -> None:
    """One invoice, right or with one fault."""
    global number
    number += 1
    ref, items = S[name][0], list(S[name][2])
    lines = [
        {"item": i, "count": dice.choice([4, 10, 12, 25, 40]), "price": at(name, "price", i, day)}
        for i in items
    ]
    percent, pay, account = (
        at(name, "discount_percent", "", day) or 0,
        at(name, "payment_days", "", day),
        at(name, "iban", "", day),
    )
    bill = f"{ref[:2]}{day:%y%m}-{number:03d}"
    if fault.startswith("price"):
        item, wrong = fault.split(":")[1:]
        next(x for x in lines if x["item"] == item)["price"] = float(wrong)
    if fault == "account":
        account = iban(66_000_000 + number)
    if again:
        lines, bill, day = again["lines"], again["number"], date.fromisoformat(again["date"])
    for x in lines:
        x["total"] = round(x["count"] * x["price"], 2)
    net = round(sum(x["total"] for x in lines), 2)
    off = 0 if fault == "discount" else round(net * percent / 100, 2)
    vat = round((net - off) * 0.2, 2)
    total = round(net - off + vat + (100 if fault == "sum" else 0), 2)
    days = pay - 10 if fault == "due" and pay > 14 else pay
    due = day + timedelta(days=days)
    pdf = Page(["Helvetica", "Times"][number % 2])
    pdf.head(f"{name}", 17)
    pdf.say([f"Invoice {bill}", f"INVOICE No. {bill}", f"Invoice number: {bill}"][number % 3], bold=True)
    pdf.say(f"To {US}\nDate: {nice(day)}\nContract: {ref}")
    for x in lines:
        pdf.say([f"{x['count']} x {x['item']} at {money(x['price'])} = {money(x['total'])}",
                 f"{x['item'].capitalize()}, {x['count']} units, {money(x['price'])} each: {money(x['total'])}"][number % 2])  # fmt: skip
    pdf.say(f"Net: {money(net)}")
    if off:
        pdf.say(f"Discount {percent} percent: -{money(off)}")
    pdf.say(f"Value added tax 20 percent: {money(vat)}\nTo pay: {money(total)}")
    pdf.say(f"Please pay by {nice(due)} to the account {account}.")
    file = save(pdf, f"invoice_{number:03d}")
    truth["invoices"][file] = {"number": bill, "supplier": name, "contract": ref, "date": day.isoformat(), "lines": lines, "net": net, "discount": off,
                               "vat": vat, "total": total, "due": due.isoformat(), "iban": account,
                               "fault": "duplicate" if again else fault.split(":")[0]}  # fmt: skip


D = date
for args in [  # supplier, date, fault
    ("Bergholt Steel", D(2025, 3, 20)), ("Bergholt Steel", D(2025, 3, 25), "price:steel sheet:52.00"), ("Bergholt Steel", D(2025, 4, 8)),
    ("Bergholt Steel", D(2025, 11, 4), "price:steel tube:14.50"), ("Bergholt Steel", D(2025, 11, 20)),
    ("Calder Glass", D(2025, 2, 11)), ("Calder Glass", D(2025, 4, 2)), ("Calder Glass", D(2025, 9, 18), "price:glass door:95.00"),
    ("Calder Glass", D(2026, 1, 12)), ("Calder Glass", D(2026, 1, 20), "sum"),
    ("Dorn Logistics", D(2025, 5, 20)), ("Dorn Logistics", D(2025, 6, 10)), ("Dorn Logistics", D(2025, 8, 5)),
    ("Dorn Logistics", D(2025, 8, 21), "account"), ("Dorn Logistics", D(2025, 9, 2), "discount"),
    ("Eastfold Paint", D(2025, 4, 3)), ("Eastfold Paint", D(2025, 6, 17)), ("Eastfold Paint", D(2025, 12, 1), "price:white paint:33.60"),
    ("Eastfold Paint", D(2025, 12, 9)), ("Eastfold Paint", D(2025, 12, 18), "due"),
    ("Fennick Timber", D(2025, 5, 14)), ("Fennick Timber", D(2025, 8, 7)), ("Fennick Timber", D(2025, 8, 19), "discount"),
    ("Fennick Timber", D(2026, 2, 3)), ("Fennick Timber", D(2026, 4, 22), "ended"),
    ("Garrow Tools", D(2025, 3, 6)), ("Garrow Tools", D(2025, 6, 24), "sum"), ("Garrow Tools", D(2025, 7, 15)), ("Garrow Tools", D(2025, 10, 9), "account"),
    ("Hollin Packaging", D(2025, 5, 28)), ("Hollin Packaging", D(2025, 6, 26), "price:large box:2.45"), ("Hollin Packaging", D(2025, 9, 16)),
    ("Hollin Packaging", D(2025, 10, 2), "discount"),
    ("Ivers Electric", D(2025, 4, 16)), ("Ivers Electric", D(2025, 7, 3)), ("Ivers Electric", D(2025, 10, 23), "price:socket:7.20"), ("Ivers Electric", D(2026, 2, 17)),
    ("Jessop Cleaning", D(2025, 4, 30)), ("Jessop Cleaning", D(2025, 7, 31)), ("Jessop Cleaning", D(2025, 10, 15), "ended"),
    ("Kelmore Handles", D(2025, 2, 27)), ("Kelmore Handles", D(2025, 5, 9)), ("Kelmore Handles", D(2025, 6, 3), "due"), ("Kelmore Handles", D(2025, 9, 11)),
    ("Kelmore Handles", D(2025, 11, 27), "price:brass handle:9.10"),
]:  # fmt: skip
    invoice(*args)
for file in ("invoice_003.pdf", "invoice_012.pdf", "invoice_022.pdf"):  # sent a second time, weeks later
    first = truth["invoices"][file]
    invoice(first["supplier"], D.fromisoformat(first["date"]), again=first)

(HERE / "truth.json").write_text(json.dumps(truth, indent=1) + "\n", encoding="utf-8")
faults = [i["fault"] for i in truth["invoices"].values()]
print(
    len(truth["documents"]),
    "contract documents,",
    len(faults),
    "invoices,",
    sum(map(bool, faults)),
    "with a fault",
)
