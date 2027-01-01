"""The desk with a reader that reads perfectly, and with one that makes mistakes. No language model."""

import re
from collections import Counter
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from questions import DEV, TEST, TEST2, TODAY, TRUTH, right_answer

from doc_desk.ask import Wanted, ask, asked_for
from doc_desk.desk import Sorted, build, read_pdf
from doc_desk.forms import QUESTION, Box, Head, Invoice, Prices, bare, questions_for
from doc_desk.ledger import Ledger

ARCHIVE = Path(__file__).parents[1] / "data" / "archive"
MONEY = {"price": "{:.2f}", "iban": "{}", "end_date": "{}"}


def words(day: str) -> str:
    from datetime import date

    d = date.fromisoformat(day)
    return f"{d.day} {d:%B %Y}"


def form_of(file: str) -> dict:
    """What a perfect reader would write for a document."""
    text = " ".join(read_pdf(ARCHIVE / file).split())
    if file in TRUTH["invoices"]:
        return {k: v for k, v in TRUTH["invoices"][file].items() if k != "fault"}
    doc, values = TRUTH["documents"][file], []
    for v in doc["values"]:
        value = MONEY.get(v["what"], "{:g}").format(v["value"])
        unit = {"payment_days": " days", "notice_months": " month", "discount_percent": " percent"}
        on_page = words(v["value"]) if v["what"] == "end_date" else value + unit.get(v["what"], "")
        at = text.find(on_page, text.lower().index(v["item"]))
        if at < 0 or v["what"] != "price":  # "4.40 EUR for one lamp cable", and 4 months is not in 24 months
            at = re.search(rf"(?<!\d){re.escape(on_page)}", text).start()
        quote = text[max(0, at - 40) : at + len(on_page) + 12]
        values.append(v | {"value": value, "quote": quote[quote.index(" ") + 1 :].rsplit(" ", 1)[0]})
    return {
        "supplier": doc["supplier"],
        "contract": doc["contract"],
        "signed": doc["signed"],
        "values": values,
    }


def answer_to(schema, form: dict, question: str):
    """The part of the form that answers one question."""
    if schema is Head:
        return Head(**{k: form[k] for k in ("supplier", "contract", "signed")})
    what = next(w for w, q in QUESTION.items() if q in question)
    mine = [v for v in form["values"] if v["what"] == what]
    if schema is Prices:
        return Prices(prices=mine)
    return Box(**(mine or [{"quote": "", "value": "", "valid_from": ""}])[0])


class Reader:
    """Plays the model. mistakes: {file: [changed form, ...]} are behind its first answers."""

    def __init__(self, mistakes=None):
        self.mistakes, self.file, self.seen, self.asked = mistakes or {}, "", [], Counter()

    def with_structured_output(self, schema, include_raw):
        outer = self

        class Form:
            def invoke(self, messages):
                text, file = messages[-1][1], outer.file
                outer.seen.append(text)
                if schema is Sorted:
                    known = TRUTH["documents"].get(file)
                    return {"parsed": Sorted(kind=known["kind"] if known else "invoice"), "raw": AIMessage("")}
                question = text.split("Question: ")[-1].split("\n")[0] if schema is not Invoice else ""
                wrong, n = outer.mistakes.get(file, []), outer.asked[file, question]
                outer.asked[file, question] += 1
                form = form_of(file) | (wrong[n] if n < len(wrong) else {})
                parsed = Invoice(**form) if schema is Invoice else answer_to(schema, form, question)
                return {"parsed": parsed, "raw": AIMessage("")}

        return Form()


def work(files, reader=None, ledger=None):
    reader, ledger = reader or Reader(), ledger or Ledger()
    desk, out = build(reader, ledger), {}
    for file in files:
        reader.file = file
        out[file] = desk.invoke({"file": file})
    return out, ledger


@pytest.fixture(scope="module")
def full():
    return work([*sorted(TRUTH["documents"]), *TRUTH["invoices"]])


def test_every_planted_fault_is_found_and_nothing_else(full):
    out, _ = full
    for file, bill in TRUTH["invoices"].items():
        got = {f["fault"] for f in out[file]["faults"]}
        assert got == ({bill["fault"]} if bill["fault"] else set()), file


def test_the_ledger_answers_every_question(full):
    for question in DEV + TEST + TEST2:
        _, _, supplier, what, item, day = question
        if what:
            day = "9999-12-31" if what == "end_date" else day
            assert full[1].at(supplier, what, item, day).value == right_answer(question), question


def test_an_offer_changes_nothing(full):
    out, ledger = full
    offers = [f for f, d in TRUTH["documents"].items() if d["kind"] == "offer"]
    assert offers and all(out[f]["status"] == "not binding" for f in offers)
    assert ledger.at("Bergholt Steel", "price", "steel tube", TODAY).value == 12.80


def test_a_misread_form_goes_back_with_the_reason():
    file = "BS-2204_2025-02-10_amendment.pdf"
    wrong = form_of(file)["values"][0]
    for change in (
        {"value": "53.00"},
        {"valid_from": "2025-04-11", "quote": "costs 52.00 EUR instead of 48.50 EUR"},
        {"quote": "steel sheet costs 99.00 EUR", "value": "99.00"},
        {"item": "gold"},
    ):
        reader = Reader({file: [{"values": [wrong | change]}]})
        out, ledger = work([file], reader)
        assert out[file]["tries"] == 2 and out[file]["status"] == "filed", change
        assert "Your last answer was refused" in reader.seen[-1]
        assert ledger.at("Bergholt Steel", "price", "steel sheet", TODAY).value == 52.0


def test_twice_misread_goes_to_a_person_and_changes_nothing():
    file = "BS-2204_2025-02-10_amendment.pdf"
    bad = {"supplier": "Somebody else"}
    out, ledger = work([file], Reader({file: [dict(bad), dict(bad)]}))
    assert out[file]["status"] == "needs a person" and ledger.suppliers == {}


def test_a_person_decides_about_new_values_and_held_invoices():
    contract, bad = "JC-0078_2024-01-20_contract.pdf", "invoice_001.pdf"
    for answer, filed in ((False, False), ("yes", False), (True, True)):
        reader, ledger = Reader(), Ledger()
        desk = build(reader, ledger, ask_person=True, saver=InMemorySaver())
        reader.file, thread = contract, {"configurable": {"thread_id": str(answer)}}
        assert desk.invoke({"file": contract}, thread)["__interrupt__"] and not ledger.suppliers
        desk.invoke(Command(resume=answer), thread)
        assert bool(ledger.suppliers) is filed
        reader.file, thread = bad, {"configurable": {"thread_id": f"bill-{answer}"}}
        assert desk.invoke({"file": bad}, thread)["__interrupt__"]  # no contract with this supplier is known
        assert desk.invoke(Command(resume=answer), thread)["status"] == ("payable" if answer is True else "held")


def test_only_finance_sees_bank_accounts(full):
    class Understands:
        def with_structured_output(self, schema, include_raw):
            return self

        def invoke(self, messages):
            want = Wanted(wish="", supplier="Dorn Logistics", what="iban", item="")
            return {"parsed": want, "raw": AIMessage("")}

    _, ledger = full
    assert ask("?", ledger, Understands(), TODAY, role="buyer")["value"] is None
    assert ask("?", ledger, Understands(), TODAY, role="finance")["value"].startswith("XX")


def test_the_grader_reads_free_text_as_a_person_would():
    from run import says

    assert says("The notice period was one month.", 1)
    assert says("It ended on 31 May 2025.", "2025-05-31")
    assert says("It costs 1,250.00 EUR [NOT FOUND]", 1250.0)
    assert says("NOT FOUND", None)
    assert not says("It costs 52.00 EUR.", 48.5)
    assert not says("It costs 148.5 EUR.", 48.5)


def test_code_rewrites_what_a_model_likes_to_write_differently():
    from doc_desk.ask import day_of
    from doc_desk.forms import Value, iso

    assert iso("15 January 2024") == iso("January 15, 2024") == iso("2024-01-15") == "2024-01-15"
    assert iso("some day") == "some day"
    value = {"what": "payment_days", "item": "", "value": "30", "valid_from": "1 May 2025", "quote": "30 days"}
    end = {"what": "end_date", "item": "", "value": "31 May 2025", "valid_from": "1 May 2025", "quote": "31 May 2025"}
    assert [(v.what, v.value, v.valid_from) for v in (Value(**value), Value(**end))] == [
        ("payment_days", "30", "2025-05-01"),
        ("end_date", "2025-05-31", "2025-05-31"),
    ]
    bill = {"number": "1", "supplier": "A", "contract": "A-1", "date": "1 May 2025", "lines": [], "net": 10,
            "discount": -1, "vat": 1, "total": 10, "due": "2025-06-01", "iban": "X"}  # fmt: skip
    assert Invoice(**bill).discount == 1
    assert day_of("What did it cost on 15 March 2025?", TODAY) == "2025-03-15"
    assert day_of("What did it cost in February 2025?", TODAY) == "2025-02-01"
    assert day_of("What does it cost?", TODAY) == TODAY


def test_an_article_is_only_its_name_and_an_empty_entry_is_dropped():
    from doc_desk.forms import article

    for text in ("12 x drill set at 139.00 EUR", "drill set, 12 units, 139.00 EUR each", "one unit of drill set"):
        assert article(text) == "drill set"
    file = "JC-0078_2024-01-20_contract.pdf"
    form = form_of(file)
    empty = next(v for v in form["values"] if v["what"] == "price") | {"item": "gold", "value": "null"}
    out, _ = work([file], Reader({file: [{"values": [*form["values"], empty]}]}))
    assert out[file]["tries"] == 1 and len(out[file]["form"]["values"]) == len(form["values"])


def test_the_model_may_not_answer_about_another_article(full):
    class Mixes:
        def with_structured_output(self, schema, include_raw):
            return self

        def invoke(self, messages):
            want = Wanted(wish="price", supplier="Bergholt Steel", what="price", item="steel sheet")
            return {"parsed": want, "raw": AIMessage("")}

    assert ask("How much is a steel tube?", full[1], Mixes(), TODAY)["value"] == 12.8
    assert ask("How much is a steel door?", full[1], Mixes(), TODAY)["value"] is None
    assert ask("How much is a steel sheet?", full[1], Mixes(), TODAY)["value"] == 52.0


def test_the_buyer_is_never_the_supplier():
    file = "GT-0615_2025-04-14_amendment.pdf"
    out, _ = work([file], Reader({file: [{"supplier": "Ostrava Kitchens Ltd"}]}))
    assert out[file]["tries"] == 2 and out[file]["status"] == "filed"
    assert out[file]["form"]["supplier"] == "Garrow Tools"


def test_a_wrong_tick_is_corrected_by_the_words_of_the_question(full):
    class Ticks:
        def with_structured_output(self, schema, include_raw):
            return self

        def invoke(self, messages):
            want = Wanted(wish="price", supplier="Garrow Tools", what="something else", item="saw blade")
            return {"parsed": want, "raw": AIMessage("")}

    assert ask("What does a saw blade cost?", full[1], Ticks(), TODAY)["value"] == 17.6
    assert asked_for("How much is a saw blade from Garrow Tools?", "something else") == "price"
    assert asked_for("How long is the guarantee on the drill set?", "something else") == "something else"
    assert asked_for("Does the price change if we give notice?", "price") == "price"  # two boxes fit: the model decides


def test_an_empty_box_for_the_signature_is_filled_from_the_page():
    for file in ("JC-0078_2025-06-15_termination.pdf", "CG-1187_2024-02-01_contract.pdf"):
        out, _ = work([file], Reader({file: [{"signed": ""}]}))
        assert out[file]["tries"] == 1 and out[file]["form"]["signed"] == file.split("_")[1]


TAX = {"what": "discount_percent", "item": "", "value": "20", "quote": "Value added tax of 20 percent is added."}


def test_the_tax_is_never_filed_as_a_discount():
    for file, tries in (("JC-0078_2024-01-20_contract.pdf", 1), ("BS-2204_2024-01-15_contract.pdf", 2)):
        form = form_of(file)  # the page of the first one never speaks about a discount, so no second look is needed
        rest = [v for v in form["values"] if v["what"] != "discount_percent"]
        out, _ = work([file], Reader({file: [{"values": [*rest, TAX | {"valid_from": form["signed"]}]}]}))
        assert out[file]["tries"] == tries and out[file]["status"] == "filed"
        found = [float(v["value"]) for v in out[file]["form"]["values"] if v["what"] == "discount_percent"]
        assert found == ([] if tries == 1 else [2.0])


def test_what_is_proved_is_kept_and_the_rest_waits_for_a_person():
    file, bill = "BS-2204_2024-01-15_contract.pdf", "invoice_001.pdf"
    form = form_of(file)
    days = [v for v in form["values"] if v["what"] == "payment_days"]
    rest = [v for v in form["values"] if v["what"] != "payment_days"]
    out, _ = work([file], Reader({file: [{"values": rest}, {"values": days}]}))  # each form brings a part
    assert out[file]["status"] == "filed" and len(out[file]["form"]["values"]) == len(form["values"])

    out, ledger = work([file, bill], Reader({file: [{"values": rest}, {"values": rest}]}))
    assert out[file]["status"] == "filed in part" and out[file]["problems"]
    assert ledger.at("Bergholt Steel", "price", "steel sheet", "2025-01-01").value == 48.5
    assert out[bill]["faults"] == [] and out[bill]["status"] == "held" and out[bill]["waiting"] == file


def test_an_unreadable_letter_stops_the_invoices_of_its_supplier():
    contract, letter, bill = "BS-2204_2024-01-15_contract.pdf", "BS-2204_2025-02-10_amendment.pdf", "invoice_001.pdf"
    bad = {"contract": "BS-9999"}
    out, _ = work([contract, letter, bill], Reader({letter: [dict(bad), dict(bad)]}))
    assert out[letter]["status"] == "needs a person" and out[bill]["status"] == "held"


def test_a_contract_without_a_notice_period_is_not_finished():
    file = "GT-0615_2024-02-20_contract.pdf"
    rest = [v for v in form_of(file)["values"] if v["what"] != "notice_months"]
    reader = Reader({file: [{"values": rest}]})
    out, _ = work([file], reader)
    assert out[file]["tries"] == 2 and "notice_months: you left it empty" in reader.seen[-1]


def test_the_old_value_is_not_the_new_one():
    file = "BS-2204_2025-02-10_amendment.pdf"
    old = form_of(file)["values"][0] | {"value": "48.50", "quote": "costs 52.00 EUR instead of 48.50 EUR."}
    out, ledger = work([file], Reader({file: [{"values": [old]}]}))
    assert out[file]["tries"] == 2 and ledger.at("Bergholt Steel", "price", "steel sheet", TODAY).value == 52.0


def test_a_rate_is_not_an_amount():
    for file in ("invoice_020.pdf", "invoice_001.pdf"):  # the second one is dated 20 March
        out, _ = work([file], Reader({file: [{"vat": 20.0}]}))
        assert out[file]["tries"] == 1 and not out[file]["problems"]  # code copies the amount behind the rate


def test_a_longer_name_means_the_article_of_the_contract():
    ledger = work(["BS-2204_2024-01-15_contract.pdf"])[1]
    assert ledger.at("Bergholt Steel", "price", "the new steel sheet", TODAY).value == 48.5
    assert ledger.at("Bergholt Steel", "price", "steel", TODAY) is None  # two articles fit, so it is not clear


def test_only_questions_that_the_page_can_answer_are_asked():
    page = "From 1 May 2025 the notice period is 3 months instead of 1 month."
    assert questions_for("amendment", page) == ["notice_months"]
    assert questions_for("termination", page) == ["end_date"]
    assert {"price", "payment_days", "notice_months", "iban"} <= set(questions_for("contract", ""))


def test_the_second_time_only_what_is_open_is_asked():
    file = "BS-2204_2024-01-15_contract.pdf"
    rest = [v for v in form_of(file)["values"] if v["what"] != "payment_days"]
    reader = Reader({file: [{"values": rest}]})
    work([file], reader)
    assert [q for (_, q), n in reader.asked.items() if n == 2] == [QUESTION["payment_days"]]


def test_code_finds_the_proof_that_was_copied_badly():
    file = "BS-2204_2025-02-10_amendment.pdf"
    wrong = form_of(file)["values"][0]
    out, _ = work([file], Reader({file: [{"values": [wrong | {"quote": "one unit", "value": "52.00 EUR."}]}]}))
    assert out[file]["tries"] == 1 and "52.00" in out[file]["form"]["values"][0]["quote"]
    out, _ = work([file], Reader({file: [{"values": [wrong | {"quote": "one unit", "value": "48.50"}]}]}))
    assert out[file]["tries"] == 2  # the old price has no proof, however long you look


def test_an_account_is_only_the_account():
    assert bare("iban", "The account is XX920000000041234567.") == "XX920000000041234567"
    assert bare("payment_days", "30 days.") == "30 days"
