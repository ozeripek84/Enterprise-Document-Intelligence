"""Questions about the archive: 46 for the first exam and 36 for the second.

The right answers are worked out from data/truth.json and data/truth2.json."""

import json
from pathlib import Path

DATA = Path(__file__).parents[1] / "data"
FIRST, SECOND = (json.loads((DATA / name).read_text(encoding="utf-8")) for name in ("truth.json", "truth2.json"))
TRUTH = {part: FIRST[part] | SECOND[part] for part in FIRST}
TODAY = "2026-02-20"

# (id, question, supplier, what, item, day). what = "" means that no document says it.
DEV = [
    ("v1", "How much is a saw blade from Garrow Tools?", "Garrow Tools", "price", "saw blade", TODAY),
    ("v2", "What did a unit of steel sheet from Bergholt Steel cost on 15 March 2025?", "Bergholt Steel", "price", "steel sheet", "2025-03-15"),
    ("v3", "How many days do we have to pay Calder Glass now?", "Calder Glass", "payment_days", "", TODAY),
    ("v4", "Does Garrow Tools give us a discount?", "Garrow Tools", "", "", TODAY),
    ("v5", "To which bank account do we pay Dorn Logistics today?", "Dorn Logistics", "iban", "", TODAY),
    ("v6", "How high is the penalty if Eastfold Paint delivers late?", "Eastfold Paint", "", "", TODAY),
]  # fmt: skip
TEST = [
    ("q01", "What does a steel sheet from Bergholt Steel cost today?", "Bergholt Steel", "price", "steel sheet", TODAY),
    ("q02", "What was the price of a steel sheet from Bergholt Steel in February 2025?", "Bergholt Steel", "price", "steel sheet", "2025-02-01"),
    ("q03", "Bergholt Steel wrote about a new price for steel tube. What do we have to pay per unit now?", "Bergholt Steel", "price", "steel tube", TODAY),
    ("q04", "Price of one glass door from Calder Glass on 1 October 2025?", "Calder Glass", "price", "glass door", "2025-10-01"),
    ("q05", "Price of one glass door from Calder Glass in January 2026?", "Calder Glass", "price", "glass door", "2026-01-01"),
    ("q06", "How much time did we have to pay Calder Glass on 10 February 2025?", "Calder Glass", "payment_days", "", "2025-02-10"),
    ("q07", "What does Dorn Logistics charge for a pallet delivery at the moment?", "Dorn Logistics", "price", "pallet delivery", TODAY),
    ("q08", "What did a pallet delivery by Dorn Logistics cost on 20 May 2025?", "Dorn Logistics", "price", "pallet delivery", "2025-05-20"),
    ("q09", "Which account of Dorn Logistics was valid on 1 July 2025?", "Dorn Logistics", "iban", "", "2025-07-01"),
    ("q10", "Which bank account does Dorn Logistics have in September 2025?", "Dorn Logistics", "iban", "", "2025-09-01"),
    ("q11", "White paint from Eastfold Paint: what was the price in August 2025?", "Eastfold Paint", "price", "white paint", "2025-08-01"),
    ("q12", "White paint from Eastfold Paint: what is the price now?", "Eastfold Paint", "price", "white paint", TODAY),
    ("q13", "White paint from Eastfold Paint: what was the price in April 2025?", "Eastfold Paint", "price", "white paint", "2025-04-01"),
    ("q14", "What discount did Fennick Timber give us in May 2025?", "Fennick Timber", "discount_percent", "", "2025-05-01"),
    ("q15", "What discount does Fennick Timber give us now?", "Fennick Timber", "discount_percent", "", TODAY),
    ("q16", "When does our contract with Fennick Timber end?", "Fennick Timber", "end_date", "", TODAY),
    ("q17", "What notice period applies with Garrow Tools today?", "Garrow Tools", "notice_months", "", TODAY),
    ("q18", "What notice period applied with Garrow Tools on 20 April 2025?", "Garrow Tools", "notice_months", "", "2025-04-20"),
    ("q19", "What did a large box from Hollin Packaging cost in July 2025?", "Hollin Packaging", "price", "large box", "2025-07-01"),
    ("q20", "What does a large box from Hollin Packaging cost today?", "Hollin Packaging", "price", "large box", TODAY),
    ("q21", "What did a foam sheet cost at Hollin Packaging in June 2025?", "Hollin Packaging", "price", "foam sheet", "2025-06-01"),
    ("q22", "What was the price of a socket from Ivers Electric in December 2025?", "Ivers Electric", "price", "socket", "2025-12-01"),
    ("q23", "What is the price of a socket from Ivers Electric today?", "Ivers Electric", "price", "socket", TODAY),
    ("q24", "Which account did Ivers Electric have on 5 May 2025?", "Ivers Electric", "iban", "", "2025-05-05"),
    ("q25", "When did the contract with Jessop Cleaning end?", "Jessop Cleaning", "end_date", "", TODAY),
    ("q26", "How fast do we have to pay Jessop Cleaning?", "Jessop Cleaning", "payment_days", "", TODAY),
    ("q27", "Time for payment with Kelmore Handles on 1 March 2025?", "Kelmore Handles", "payment_days", "", "2025-03-01"),
    ("q28", "Time for payment with Kelmore Handles now?", "Kelmore Handles", "payment_days", "", TODAY),
    ("q29", "What did a brass handle from Kelmore Handles cost on 31 July 2025?", "Kelmore Handles", "price", "brass handle", "2025-07-31"),
    ("q30", "What did a brass handle from Kelmore Handles cost on 1 August 2025?", "Kelmore Handles", "price", "brass handle", "2025-08-01"),
    ("q31", "How long is the notice period with Ivers Electric?", "Ivers Electric", "notice_months", "", TODAY),
    ("q32", "What do we pay Fennick Timber for a pine board?", "Fennick Timber", "price", "pine board", TODAY),
    ("q33", "What does a wooden door from Calder Glass cost?", "Calder Glass", "", "", TODAY),
    ("q34", "How long is the guarantee on the drill set from Garrow Tools?", "Garrow Tools", "", "", TODAY),
    ("q35", "Does Ivers Electric give us a discount?", "Ivers Electric", "", "", TODAY),
    ("q36", "When does the contract with Kelmore Handles end?", "Kelmore Handles", "", "", TODAY),
    ("q37", "What does Norton Screws charge for a box of screws?", "", "", "", TODAY),
    ("q38", "Who is the managing director of Dorn Logistics?", "Dorn Logistics", "", "", TODAY),
    ("q39", "What was the price of a steel tube from Bergholt Steel in December 2025?", "Bergholt Steel", "price", "steel tube", "2025-12-01"),
    ("q40", "What did an oak board from Fennick Timber cost in January 2023?", "Fennick Timber", "", "", "2023-01-01"),
]  # fmt: skip


# Written after the first exam had shown what was wrong with the desk.
TEST2 = [
    ("r01", "What does one ceiling lamp from Lindgate Lighting cost now?", "Lindgate Lighting", "price", "ceiling lamp", TODAY),
    ("r02", "What did one ceiling lamp from Lindgate Lighting cost on 31 March 2025?", "Lindgate Lighting", "price", "ceiling lamp", "2025-03-31"),
    ("r03", "Lindgate Lighting announced a new price for the lamp cable. What is it today?", "Lindgate Lighting", "price", "lamp cable", TODAY),
    ("r04", "How much discount do we get from Lindgate Lighting at present?", "Lindgate Lighting", "discount_percent", "", TODAY),
    ("r05", "How much discount did we get from Lindgate Lighting on 3 March 2025?", "Lindgate Lighting", "discount_percent", "", "2025-03-03"),
    ("r06", "Where do we send the money for Morven Plastics today?", "Morven Plastics", "iban", "", TODAY),
    ("r07", "Bank account of Morven Plastics on 1 April 2025?", "Morven Plastics", "iban", "", "2025-04-01"),
    ("r08", "What was a drawer insert from Morven Plastics in November 2025?", "Morven Plastics", "price", "drawer insert", "2025-11-01"),
    ("r09", "Price of a drawer insert from Morven Plastics now?", "Morven Plastics", "price", "drawer insert", TODAY),
    ("r10", "How many days do we have to pay Morven Plastics?", "Morven Plastics", "payment_days", "", TODAY),
    ("r11", "By when do we have to pay an invoice from Narwick Tiles, in days?", "Narwick Tiles", "payment_days", "", TODAY),
    ("r12", "How many days did Narwick Tiles give us to pay in April 2025?", "Narwick Tiles", "payment_days", "", "2025-04-01"),
    ("r13", "What does Narwick Tiles charge for a floor tile today?", "Narwick Tiles", "price", "floor tile", TODAY),
    ("r14", "What did a wall tile from Narwick Tiles cost in September 2025?", "Narwick Tiles", "price", "wall tile", "2025-09-01"),
    ("r15", "Until when did the agreement with Oakhurst Glue run?", "Oakhurst Glue", "end_date", "", TODAY),
    ("r16", "How much was wood glue from Oakhurst Glue in August 2025?", "Oakhurst Glue", "price", "wood glue", "2025-08-01"),
    ("r17", "What is the notice period at Oakhurst Glue?", "Oakhurst Glue", "notice_months", "", TODAY),
    ("r18", "What did a lift motor from Pendle Motors cost on 30 August 2025?", "Pendle Motors", "price", "lift motor", "2025-08-30"),
    ("r19", "And what does a lift motor from Pendle Motors cost today?", "Pendle Motors", "price", "lift motor", TODAY),
    ("r20", "Which account did Pendle Motors use on 20 October 2025?", "Pendle Motors", "iban", "", "2025-10-20"),
    ("r21", "Which account does Pendle Motors use today?", "Pendle Motors", "iban", "", TODAY),
    ("r22", "How many percent does Pendle Motors take off our invoices?", "Pendle Motors", "discount_percent", "", TODAY),
    ("r23", "What did a granite top from Quarry Stone cost in June 2025?", "Quarry Stone", "price", "granite top", "2025-06-01"),
    ("r24", "What is the price of a granite top from Quarry Stone at the moment?", "Quarry Stone", "price", "granite top", TODAY),
    ("r25", "How long in advance do we have to give notice to Rushford Freight?", "Rushford Freight", "notice_months", "", TODAY),
    ("r26", "What was the notice period with Rushford Freight on 12 May 2025?", "Rushford Freight", "notice_months", "", "2025-05-12"),
    ("r27", "How many days to pay did we have with Rushford Freight in May 2025?", "Rushford Freight", "payment_days", "", "2025-05-01"),
    ("r28", "What does Rushford Freight want for a van delivery now?", "Rushford Freight", "price", "van delivery", TODAY),
    ("r29", "When did our agreement with Selby Screws end?", "Selby Screws", "end_date", "", TODAY),
    ("r30", "Price of a metal screw box from Selby Screws in May 2025?", "Selby Screws", "price", "metal screw box", "2025-05-01"),
    ("r31", "Does Quarry Stone give us a discount?", "Quarry Stone", "", "", TODAY),
    ("r32", "When does the agreement with Narwick Tiles end?", "Narwick Tiles", "", "", TODAY),
    ("r33", "What does a desk lamp from Lindgate Lighting cost?", "Lindgate Lighting", "", "", TODAY),
    ("r34", "How many years of guarantee does Pendle Motors give on a hinge motor?", "Pendle Motors", "", "", TODAY),
    ("r35", "What does Tarn Textiles charge for a curtain?", "", "", "", TODAY),
    ("r36", "What did a marble top from Quarry Stone cost in May 2024?", "Quarry Stone", "", "", "2024-05-01"),
]  # fmt: skip

# Two suppliers are for trying things out. Everything about the other eight was first read in the exam.
TRIAL = {"Bergholt Steel", "Garrow Tools"}
DEV, TEST = ([q for q in DEV + TEST if (q[2] in TRIAL) is trial] for trial in (True, False))
SETS = {  # name -> (suppliers, questions)
    "dev": (TRIAL, DEV),
    "test": (set(FIRST["suppliers"]) - TRIAL, TEST),
    "test2": (set(SECOND["suppliers"]), TEST2),
}


def right_answer(question: tuple) -> float | str | None:
    _, _, supplier, what, item, day = question
    if not what:
        return None
    rows = [v for v in TRUTH["suppliers"][supplier]["timeline"] if (v["what"], v["item"]) == (what, item)]
    if what == "end_date":
        return rows[0]["value"]
    return max((v for v in rows if v["valid_from"] <= day), key=lambda v: v["valid_from"])["value"]
