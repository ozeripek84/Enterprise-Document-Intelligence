"""Writes the second exam: eight new suppliers, new wording and new layouts, as PDF files.

The first exam showed what was wrong with the desk, so it cannot show any more how good the repaired
desk is. Everything here was written after the repair, and nobody tuned anything on it.

uv run python data/make2.py     (after data/make.py, which empties the folder)
"""

import json
import random
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from fpdf import FPDF

HERE = Path(__file__).parent
dice = random.Random(97)
US = "Ostrava Kitchens Ltd"
D = date

# supplier: contract number, signed, articles with prices, payment days, notice in months, discount
S = {
    "Lindgate Lighting": ("LL-7310", "2024-02-12", {"ceiling lamp": 54.00, "lamp cable": 3.80}, 30, 2, 3),
    "Morven Plastics": ("MP-2046", "2024-04-15", {"plastic tray": 1.45, "drawer insert": 6.20}, 14, 3, 0),
    "Narwick Tiles": ("NT-8815", "2024-01-08", {"wall tile": 0.95, "floor tile": 1.60}, 45, 6, 2),
    "Oakhurst Glue": ("OG-3397", "2024-05-21", {"wood glue": 12.40, "hot glue": 18.90}, 21, 1, 0),
    "Pendle Motors": ("PM-6128", "2024-03-04", {"lift motor": 96.00, "hinge motor": 41.50}, 30, 4, 5),
    "Quarry Stone": ("QS-1954", "2024-06-17", {"granite top": 310.00, "marble top": 455.00}, 60, 6, 0),
    "Rushford Freight": ("RF-4071", "2024-02-27", {"van delivery": 48.00, "return trip": 22.00}, 10, 2, 4),
    "Selby Screws": ("SS-5583", "2024-07-01", {"wood screw box": 7.30, "metal screw box": 8.10}, 30, 3, 0),
}  # fmt: skip
# What changed later: kind, signed, valid from, and one or two changes (what, item, new value)
LATER = {
    "Lindgate Lighting": [("amendment", "2025-01-27", "2025-04-01", [("price", "ceiling lamp", 57.50), ("discount_percent", "", 4)]),
                          ("offer", "2025-08-18", "2025-10-01", [("price", "lamp cable", 4.40)])],
    "Morven Plastics": [("bank letter", "2025-03-10", "2025-04-15", [("iban", "", None)]),
                        ("amendment", "2025-09-22", "2025-12-01", [("price", "drawer insert", 6.75)])],
    "Narwick Tiles": [("amendment", "2025-02-17", "2025-05-01", [("payment_days", "", 30)]),
                      ("amendment", "2025-07-28", "2025-10-01", [("price", "wall tile", 1.10), ("price", "floor tile", 1.75)])],
    "Oakhurst Glue": [("termination", "2025-05-26", "2025-09-30", [("end_date", "", "2025-09-30")])],
    "Pendle Motors": [("amendment", "2025-06-30", "2025-09-01", [("price", "lift motor", 92.00)]),
                      ("bank letter", "2025-10-13", "2025-11-01", [("iban", "", None)])],
    "Quarry Stone": [("offer", "2025-03-31", "2025-05-01", [("price", "granite top", 335.00)]),
                     ("amendment", "2025-06-10", "2025-07-15", [("price", "granite top", 325.00)])],
    "Rushford Freight": [("amendment", "2025-04-07", "2025-06-01", [("notice_months", "", 3), ("payment_days", "", 21)]),
                         ("amendment", "2025-11-03", "2026-01-01", [("price", "van delivery", 51.00)])],
    "Selby Screws": [("amendment", "2025-03-24", "2025-07-01", [("price", "metal screw box", 8.60)]),
                     ("termination", "2025-10-20", "2026-01-31", [("end_date", "", "2026-01-31")])],
}  # fmt: skip


def iban(n: int) -> str:
    """A bank account with a right check number, in a country code that no bank uses."""
    body = f"{n:016d}"
    return f"XX{98 - int(body + '333300') % 97:02d}{body}"


def nice(day: str | date) -> str:
    day = date.fromisoformat(day) if isinstance(day, str) else day
    return f"{day.day} {day:%B %Y}"


def money(x: float) -> str:
    return f"{x:,.2f} EUR"


class Page(FPDF):
    def __init__(self, font: str) -> None:
        super().__init__()
        self.face = font
        self.add_page()

    def say(self, text: str, size: int = 11, bold: bool = False) -> None:
        self.set_font(self.face, "B" if bold else "", size)
        self.multi_cell(0, 6, text, new_x="LMARGIN", new_y="NEXT")
        self.ln(2)


archive, truth, number = HERE / "archive", {"suppliers": {}, "documents": {}, "invoices": {}}, 100


def save(pdf: Page, name: str) -> str:
    pdf.set_creation_date(datetime(2026, 1, 1, tzinfo=UTC))  # so that the same file comes out every time
    pdf.output(str(archive / f"{name}.pdf"))
    return f"{name}.pdf"


def note(file: str, kind: str, name: str, signed: str, values: list[dict]) -> None:
    truth["documents"][file] = {
        "kind": kind,
        "supplier": name,
        "contract": S[name][0],
        "signed": signed,
        "values": values,
    }


def change_line(what: str, item: str, value, before, start: str) -> str:
    day = nice(start)
    return {
        "price": f"Starting on {day}, the price of one {item} is {money(value)}. It was {money(before)} up to then.",
        "payment_days": f"Every invoice with a date from {day} on is payable within {value} days. Earlier invoices keep the {before} days.",
        "notice_months": f"The notice period grows from {before} to {value} months on {day}.",
        "discount_percent": f"The discount rises from {before} percent to {value} percent on {day}.",
    }[what]


for n, (name, (ref, signed, items, pay, notice, discount)) in enumerate(S.items(), start=1):
    account = iban(51_000_000 + 2_345_671 * n)
    values = [{"what": "price", "item": i, "value": p} for i, p in items.items()]
    values += [{"what": w, "item": "", "value": v} for w, v in
               (("payment_days", pay), ("notice_months", notice), ("iban", account), ("discount_percent", discount)) if v]  # fmt: skip
    values = [v | {"valid_from": signed} for v in values]
    timeline = [v | {"kind": "contract"} for v in values]

    pdf = Page(["Times", "Helvetica"][n % 2])
    pdf.say(["Agreement on Regular Deliveries", "Purchase Agreement"][n % 2], 16, True)
    pdf.say(f"Agreement {ref}, concluded on {nice(signed)} and in force from the same day.")
    pdf.say(f"Supplier: {name}\nBuyer: {US}")
    pdf.say("Article 1. What is delivered", bold=True)
    pdf.say(
        "The supplier delivers what the buyer orders in writing. Partial deliveries are allowed after a telephone call."
    )
    pdf.say("Article 2. What it costs", bold=True)
    for item, p in items.items():
        pdf.say(
            [f"{item.capitalize()}, price per unit {money(p)}", f"For one {item} the buyer pays {money(p)}."][n % 2]
        )
    pdf.say("Value added tax is 20 percent and comes on top.")
    if discount:
        pdf.say(f"On each invoice a discount of {discount} percent is taken off the net amount.")
    pdf.say("Article 3. Payment", bold=True)
    pdf.say(f"The buyer pays within {pay} days from the date of the invoice. The money goes to {account}.")
    pdf.say("Article 4. Faulty goods", bold=True)
    pdf.say("Faulty goods are collected within 8 days and replaced free of charge. Claims are possible for 24 months.")
    pdf.add_page()
    pdf.say("Article 5. Duration", bold=True)
    pdf.say(
        f"The agreement has no fixed end. Each side may leave it, in writing, with {notice} month{'s' * (notice > 1)} of notice."
    )
    pdf.say("Article 6. Changes", bold=True)
    pdf.say("A change needs the signature of both sides. A letter of one side alone has no effect.")
    pdf.say(f"For the buyer: M. Horak                For the supplier: {['R. Lund', 'P. Aster'][n % 2]}")
    note(save(pdf, f"{ref}_{signed}_contract"), "contract", name, signed, values)

    for kind, day, start, changes in LATER[name]:
        pdf, done = Page(["Helvetica", "Times"][n % 2]), []
        for what, item, value in changes:
            value = iban(83_000_000 + 3_456_712 * n) if what == "iban" else value
            before = next((v["value"] for v in reversed(timeline) if (v["what"], v["item"]) == (what, item)), None)
            done.append((what, item, value, before))
        if kind == "amendment":
            pdf.say(f"Supplement to agreement {ref}", 15, True)
            pdf.say(f"Agreed between {name} and {US} on {nice(day)}.")
            for change in done:
                pdf.say(change_line(*change, start))
            pdf.say("Nothing else changes.")
            pdf.say("For the buyer: M. Horak                For the supplier: P. Aster")
        elif kind == "offer":
            ((what, item, value, before),) = done
            pdf.say(f"{name}", 15, True)
            pdf.say(f"{nice(day)}, about agreement {ref}")
            pdf.say(
                f"Dear Ms Horak, we plan to charge {money(value)} for one {item} from {nice(start)} on. Today you pay {money(before)}."
            )
            pdf.say("If you agree, please return a signed copy. Kind regards, P. Aster, sales")
        elif kind == "bank letter":
            ((what, item, value, before),) = done
            pdf.say(f"New bank details for agreement {ref}", 15, True)
            pdf.say(f"Agreed between {name} and {US} on {nice(day)}.")
            pdf.say(f"Payments go to {value} from {nice(start)} on. Until that day {before} stays valid.")
            pdf.say("For the buyer: M. Horak                For the supplier: P. Aster")
        else:
            pdf.say(f"End of agreement {ref}", 15, True)
            pdf.say(nice(day))
            pdf.say(f"{name} leaves the agreement {ref} with {US}. It runs until {nice(start)} and then ends.")
            pdf.say("We have read and accept this: M. Horak, for the buyer. P. Aster, for the supplier.")
        rows = [{"what": w, "item": i, "value": v, "valid_from": start} for w, i, v, _ in done]
        note(save(pdf, f"{ref}_{day}_{kind.replace(' ', '-')}"), kind, name, day, rows)
        if kind != "offer":
            timeline += [r | {"kind": kind} for r in rows]
    truth["suppliers"][name] = {"contract": ref, "timeline": timeline}


def at(name: str, what: str, item: str, day: date):
    """The value that is in force on a day."""
    rows = [v for v in truth["suppliers"][name]["timeline"]
            if (v["what"], v["item"]) == (what, item) and v["valid_from"] <= day.isoformat()]  # fmt: skip
    return max(rows, key=lambda v: v["valid_from"])["value"] if rows else None


def invoice(name: str, day: date, fault: str = "", again: dict | None = None) -> None:
    """One invoice, right or with one fault."""
    global number
    number += 1
    ref, items = S[name][0], list(S[name][2])
    lines = [{"item": i, "count": dice.choice([6, 8, 15, 24, 50]), "price": at(name, "price", i, day)} for i in items]
    percent, pay, account = (
        at(name, "discount_percent", "", day) or 0,
        at(name, "payment_days", "", day),
        at(name, "iban", "", day),
    )
    bill = f"{ref[:2]}-{day:%y}-{number}"
    if fault.startswith("price"):
        item, wrong = fault.split(":")[1:]
        next(x for x in lines if x["item"] == item)["price"] = float(wrong)
    if fault.startswith("account"):
        account = at(name, "iban", "", D(2024, 12, 1)) if fault == "account:old" else iban(70_000_000 + number)
    if again:
        lines, bill, day = again["lines"], again["number"], date.fromisoformat(again["date"])
    for x in lines:
        x["total"] = round(x["count"] * x["price"], 2)
    net = round(sum(x["total"] for x in lines), 2)
    off = 0 if fault == "discount" else round(net * percent / 100, 2)
    vat = round((net - off) * 0.2, 2)
    total = round(net - off + vat + (90 if fault == "sum" else 0), 2)
    due = day + timedelta(days=pay - 9 if fault == "due" else pay)
    pdf = Page(["Times", "Helvetica", "Courier"][number % 3])
    pdf.say(name, 16, True)
    pdf.say(f"{['Bill', 'Invoice'][number % 2]} {bill} of {nice(day)}", 12, True)
    pdf.say(f"Customer: {US}\nOur agreement: {ref}")
    for x in lines:
        pdf.say([f"{x['item']} | {x['count']} | {money(x['price'])} | {money(x['total'])}",
                 f"{x['count']} pieces of {x['item']}, {money(x['price'])} a piece, together {money(x['total'])}",
                 f"- {x['item'].capitalize()}: {x['count']} x {money(x['price'])} = {money(x['total'])}"][number % 3])  # fmt: skip
    pdf.say(f"Sum without tax {money(net)}" + (f"\nless {percent} percent discount {money(off)}" if off else ""))
    pdf.say(f"20 percent tax {money(vat)}\nAmount due {money(total)}", bold=True)
    pdf.say(f"Payable until {nice(due)}. Our account is {account}.")
    truth["invoices"][save(pdf, f"invoice_{number}")] = {
        "number": bill, "supplier": name, "contract": ref, "date": day.isoformat(), "lines": lines, "net": net, "discount": off,
        "vat": vat, "total": total, "due": due.isoformat(), "iban": account, "fault": "duplicate" if again else fault.split(":")[0]}  # fmt: skip


if __name__ == "__main__":
    for args in [  # supplier, date, fault
        ("Lindgate Lighting", D(2025, 3, 5)), ("Lindgate Lighting", D(2025, 3, 19), "price:ceiling lamp:57.50"), ("Lindgate Lighting", D(2025, 5, 6)),
        ("Lindgate Lighting", D(2025, 6, 12), "discount"), ("Lindgate Lighting", D(2025, 10, 21), "price:lamp cable:4.40"),
        ("Morven Plastics", D(2025, 2, 20)), ("Morven Plastics", D(2025, 4, 2)), ("Morven Plastics", D(2025, 5, 8)), ("Morven Plastics", D(2025, 6, 5), "account:new"),
        ("Morven Plastics", D(2025, 10, 30), "price:drawer insert:6.75"), ("Morven Plastics", D(2025, 12, 11)),
        ("Narwick Tiles", D(2025, 3, 13)), ("Narwick Tiles", D(2025, 4, 24), "due"), ("Narwick Tiles", D(2025, 6, 18)), ("Narwick Tiles", D(2025, 11, 6)),
        ("Narwick Tiles", D(2025, 11, 25), "sum"),
        ("Oakhurst Glue", D(2025, 4, 10)), ("Oakhurst Glue", D(2025, 9, 23)), ("Oakhurst Glue", D(2025, 10, 7), "ended"),
        ("Pendle Motors", D(2025, 7, 22)), ("Pendle Motors", D(2025, 9, 16)), ("Pendle Motors", D(2025, 9, 25), "price:lift motor:96.00"),
        ("Pendle Motors", D(2025, 11, 18)), ("Pendle Motors", D(2025, 11, 27), "account:old"), ("Pendle Motors", D(2025, 12, 4), "discount"),
        ("Quarry Stone", D(2025, 5, 15)), ("Quarry Stone", D(2025, 6, 3), "price:granite top:335.00"), ("Quarry Stone", D(2025, 8, 12)), ("Quarry Stone", D(2025, 8, 28), "due"),
        ("Rushford Freight", D(2025, 5, 13)), ("Rushford Freight", D(2025, 6, 26)), ("Rushford Freight", D(2025, 7, 9), "due"), ("Rushford Freight", D(2026, 1, 15)),
        ("Rushford Freight", D(2025, 12, 16), "price:van delivery:51.00"),
        ("Selby Screws", D(2025, 6, 24)), ("Selby Screws", D(2025, 8, 5)), ("Selby Screws", D(2026, 1, 27)), ("Selby Screws", D(2026, 2, 10), "ended"),
    ]:  # fmt: skip
        invoice(*args)
    for file in ("invoice_103.pdf", "invoice_121.pdf"):  # sent a second time
        first = truth["invoices"][file]
        invoice(first["supplier"], D.fromisoformat(first["date"]), again=first)
    (HERE / "truth2.json").write_text(json.dumps(truth, indent=1) + "\n", encoding="utf-8")
    faults = [i["fault"] for i in truth["invoices"].values()]
    print(
        len(truth["documents"]), "contract documents,", len(faults), "invoices,", sum(map(bool, faults)), "with a fault"
    )
