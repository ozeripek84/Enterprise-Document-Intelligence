"""Lets one system read the archive, check the invoices and answer the questions.

uv run python evals/run.py --system desk --set test --seed 0
"""

import argparse
import json
import re
import time
from pathlib import Path

from questions import DEV, TEST, TODAY, TRIAL, TRUTH, right_answer

from doc_desk import baseline, config
from doc_desk.ask import ask
from doc_desk.desk import build, read_pdf
from doc_desk.forms import MONTHS, Invoice, Paper, as_value
from doc_desk.ledger import Ledger, audit
from doc_desk.llm import model

RESULTS = Path(__file__).parent / "results"
WORDS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]
REPEAT_TEMPERATURE = 0.7  # seed 0 is the real setting, temperature 0; other seeds are repeats with dice


def same_values(got: list[dict], want: list[dict]) -> dict:
    """Which values of a contract paper were read right: what, article, value and first day."""
    a = {
        (v["what"], v["item"].strip().lower(), as_value(v["what"], v["value"]), v["valid_from"])
        for v in got
    }
    b = {(v["what"], v["item"], v["value"] if isinstance(v["value"], str) else float(v["value"]), v["valid_from"]) for v in want}  # fmt: skip
    return {"right": len(a & b), "wanted": len(b), "extra": len(a - b)}


def says(text: str, value: float | str | None) -> bool:
    """Does a free text give this value? A day may be written in both ways."""
    if value is None:
        return "NOT FOUND" in text.upper()
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", value):
        y, m, d = value.split("-")
        month = MONTHS[int(m) - 1]
        return value in text or f"{int(d)} {month} {y}" in text or f"{month} {int(d)}, {y}" in text
    if isinstance(value, str):
        return value in text.replace(" ", "")
    for n, word in enumerate(WORDS, start=1):
        text = re.sub(rf"\b{word}\b", str(n), text, flags=re.I)
    return any(
        abs(float(n.replace(",", "")) - value) < 1e-6 for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)
    )


def desk(llm, papers: list[str], bills: list[str], questions: list[tuple]) -> dict:
    ledger, newest = Ledger(), Ledger()  # newest: the simple rule "the newest paper wins", for comparison
    graph, out = build(llm, ledger), {"papers": [], "invoices": [], "questions": []}
    for file in papers:
        want, started = TRUTH["documents"][file], time.perf_counter()
        got = graph.invoke({"file": file})
        score = same_values(got["form"].get("values", []), want["values"])
        out["papers"].append({
            "file": file, "kind": want["kind"], "kind_read": got["kind"], "status": got["status"], "tries": got["tries"],
            "problems": got["problems"], "form": got["form"], **score, "tokens": got["tokens"],
            "seconds": round(time.perf_counter() - started, 1)})  # fmt: skip
        if got["form"] and not got["problems"]:
            form = Paper(**got["form"])
            for v in form.values:
                v.valid_from = form.signed
            newest.add("contract", form, file)
        print(file, got["kind"], got["status"], score, got["problems"], flush=True)
    for file in bills:
        want, started = TRUTH["invoices"][file], time.perf_counter()
        got = graph.invoke({"file": file})
        simple = []
        if got["form"] and not got["problems"]:
            bill = Invoice(**got["form"])
            simple = sorted({f["fault"] for f in audit(bill, file, newest)})
            newest.bills.setdefault(bill.number, file)
        out["invoices"].append({
            "file": file, "fault": want["fault"], "status": got["status"], "kind_read": got["kind"],
            "faults": sorted({f["fault"] for f in got["faults"]}), "why": [f["text"] for f in got["faults"]],
            "newest_wins": simple, "problems": got["problems"], "form": got["form"], "tokens": got["tokens"],
            "seconds": round(time.perf_counter() - started, 1)})  # fmt: skip
        print(
            file,
            want["fault"] or "right",
            "->",
            got["status"],
            out["invoices"][-1]["faults"],
            got["problems"],
            flush=True,
        )
    for q in questions:
        want, got = right_answer(q), ask(q[1], ledger, llm, TODAY)
        w = got["wanted"]
        entry = (
            newest.at(q[2], w["what"], w["item"], "9999-12-31") if w and got["value"] is not None else None
        )
        out["questions"].append({
            "id": q[0], "question": q[1], "want": want, "ok": got["value"] == want, "answer": got["answer"],
            "wanted": w, "source": got["source"], "newest_wins": entry.value if entry else None, "tokens": got["tokens"]})  # fmt: skip
        print(
            q[0], "ok  " if got["value"] == want else "FAIL", got["answer"], "| right:", want, w, flush=True
        )
    return out


def one_prompt(llm, papers: list[str], bills: list[str], questions: list[tuple]) -> dict:
    out, texts = {"papers": [], "invoices": [], "questions": []}, {}
    for file in papers:
        texts.setdefault(TRUTH["documents"][file]["supplier"], []).append(read_pdf(config.ARCHIVE / file))
    seen: dict[str, list[str]] = {}
    for file in bills:
        want, started = TRUTH["invoices"][file], time.perf_counter()
        known = seen.setdefault(want["supplier"], [])
        got = baseline.check_invoice(texts[want["supplier"]], read_pdf(config.ARCHIVE / file), known, llm)
        known.append(want["number"])
        out["invoices"].append({"file": file, "fault": want["fault"], "status": "held" if got["faults"] else "payable", **got,
                                "seconds": round(time.perf_counter() - started, 1)})  # fmt: skip
        print(file, want["fault"] or "right", "->", got["faults"], got["reason"][:200], flush=True)
    for q in questions:
        want = right_answer(q)
        got = baseline.answer(texts.get(q[2], []), q[1], TODAY, llm)
        ok = says(got["answer"], want)
        out["questions"].append({"id": q[0], "question": q[1], "want": want, "ok": ok, **got})
        print(q[0], "ok  " if ok else "FAIL", got["answer"][:200], "| right:", want, flush=True)
    return out


def main() -> None:
    args = argparse.ArgumentParser()
    args.add_argument("--system", choices=("desk", "one_prompt"), required=True)
    args.add_argument("--set", choices=("dev", "test"), default="dev")
    args.add_argument("--seed", type=int, default=0)
    args = args.parse_args()
    temperature = REPEAT_TEMPERATURE if args.seed else 0
    mine = (
        (lambda d: d["supplier"] in TRIAL) if args.set == "dev" else (lambda d: d["supplier"] not in TRIAL)
    )
    papers = sorted(
        (f for f, d in TRUTH["documents"].items() if mine(d)), key=lambda f: TRUTH["documents"][f]["signed"]
    )
    bills = [f for f, d in TRUTH["invoices"].items() if mine(d)]
    system = desk if args.system == "desk" else one_prompt
    out = system(model(args.seed, temperature), papers, bills, DEV if args.set == "dev" else TEST)
    good = sum(set(i["faults"]) == ({i["fault"]} if i["fault"] else set()) for i in out["invoices"])
    print(f"{args.system}: invoices {good} of {len(bills)}, "
          f"questions {sum(q['ok'] for q in out['questions'])} of {len(out['questions'])}, "
          f"values {sum(p['right'] for p in out['papers'])} of {sum(p['wanted'] for p in out['papers'])}")  # fmt: skip
    folder = RESULTS / args.set
    folder.mkdir(parents=True, exist_ok=True)
    doc = {
        "system": args.system,
        "model": config.LLM_MODEL,
        "seed": args.seed,
        "temperature": temperature,
    } | out
    (folder / f"{args.system}__{args.seed}.json").write_text(
        json.dumps(doc, indent=1, ensure_ascii=False) + "\n"
    )


if __name__ == "__main__":
    main()
