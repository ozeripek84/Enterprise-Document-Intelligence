"""Fills the tables in README.md from evals/results. With --check it only says whether they are current.

uv run python evals/report.py
"""

import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
README = HERE.parent / "README.md"
NAMES = {"desk": "**The desk**", "one_prompt": "One prompt with all papers"}
FIRST = {
    "desk_v1": "The desk, first version",
    "desk": "The desk as it is now",
    "one_prompt": "One prompt with all papers",
}
REPEATS = (1, 2, 3)
FAULTS = {
    "price": "a price that was not agreed for that day",
    "discount": "the discount is missing or wrong",
    "duplicate": "the same invoice came twice",
    "sum": "wrong arithmetic",
    "account": "another bank account",
    "due": "less time to pay than agreed",
    "ended": "the contract had already ended",
}


def load(system: str, seed: int, exam: str = "exam2") -> dict | None:
    path = HERE / "results" / exam / f"{system}__{seed}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def good(bill: dict) -> bool:
    """Exactly the planted fault was named, or nothing at all for a right invoice."""
    return set(bill["faults"]) == ({bill["fault"]} if bill["fault"] else set())


def caught(run: dict) -> int:
    return sum(bool(b["fault"]) and b["status"] != "payable" for b in run["invoices"])


def stopped(run: dict) -> int:
    return sum(not b["fault"] and b["status"] != "payable" for b in run["invoices"])


def interval(right: int, n: int) -> tuple[float, float]:
    """95 percent Wilson interval of a share. It stays honest when everything was right."""
    z, p = 1.96, right / n
    middle, width = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (middle - width) / (1 + z * z / n), (middle + width) / (1 + z * z / n)


def main_table() -> str:
    some = next(run for s in NAMES if (run := load(s, 0)))
    bills, asked = some["invoices"], some["questions"]
    faulty = sum(bool(b["fault"]) for b in bills)
    out = [
        f"| System | Invoices judged right, of {len(bills)} | 95% interval | Wrong invoices stopped, of {faulty} "
        f"| Right invoices stopped, of {len(bills) - faulty} | Questions right, of {len(asked)} |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for system, name in NAMES.items():
        if run := load(system, 0):
            low, high = interval(sum(map(good, run["invoices"])), len(bills))
            out.append(
                f"| {name} | {sum(map(good, run['invoices']))} | {low:.0%} to {high:.0%} | {caught(run)} "
                f"| {stopped(run)} | {sum(q['ok'] for q in run['questions'])} |"
            )
    return "\n".join(out)


def repeat_table() -> str:
    out = [
        "| System | Invoices judged right in each repeat | Wrong invoices stopped | Right invoices stopped | Questions right |",
        "|---|---:|---:|---:|---:|",
    ]
    for system, name in NAMES.items():
        runs = [load(system, s) for s in REPEATS]
        if all(runs):
            cells = [
                [sum(map(good, r["invoices"])) for r in runs],
                [caught(r) for r in runs],
                [stopped(r) for r in runs],
                [sum(q["ok"] for q in r["questions"]) for r in runs],
            ]
            out.append(f"| {name} | " + " | ".join(", ".join(map(str, c)) for c in cells) + " |")
    return "\n".join(out)


def fault_table() -> str:
    runs = {name: run for s, name in NAMES.items() if (run := load(s, 0))}
    out = [f"| What was wrong | {' | '.join(runs)} |", "|---|" + "---:|" * len(runs)]
    for fault, text in FAULTS.items():
        each = [[b for b in run["invoices"] if b["fault"] == fault] for run in runs.values()]
        cells = [str(sum(fault in b["faults"] for b in e)) for e in each]
        out.append(f"| {text} ({len(each[0])}) | " + " | ".join(cells) + " |")
    return "\n".join(out)


def reading() -> str:
    """How well the papers were read, and what the rule "the newest paper wins" would have done with the same forms."""
    run = load("desk", 0)
    papers, bills, asked = run["papers"], run["invoices"], run["questions"]
    simple = sum(set(b["newest_wins"]) == ({b["fault"]} if b["fault"] else set()) for b in bills)
    answers = sum(q["newest_wins"] == q["want"] for q in asked)
    return (
        f"The desk read {sum(p['right'] for p in papers)} of {sum(p['wanted'] for p in papers)} values "
        f'from {len(papers)} contract papers right. With the same forms, the simple rule "the newest paper wins" '
        f"judges {simple} of {len(bills)} invoices right and answers {answers} of {len(asked)} questions."
    )


def first_table() -> str:
    """The exam that showed the faults of the first version."""
    some = load("desk_v1", 0, "exam1")
    bills, asked = some["invoices"], some["questions"]
    out = [
        f"| System | Invoices judged right, of {len(bills)} | In the repeats | Wrong invoices stopped, of "
        f"{sum(bool(b['fault']) for b in bills)} | Questions right, of {len(asked)} | In the repeats |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for system, name in FIRST.items():
        if run := load(system, 0, "exam1"):
            again = [x for s in REPEATS if (x := load(system, s, "exam1"))]
            judged = ", ".join(str(sum(map(good, x["invoices"]))) for x in again) or "not run"
            answered = ", ".join(str(sum(q["ok"] for q in x["questions"])) for x in again) or "not run"
            out.append(
                f"| {name} | {sum(map(good, run['invoices']))} | {judged} | {caught(run)} "
                f"| {sum(q['ok'] for q in run['questions'])} | {answered} |"
            )
    return "\n".join(out)


def failures() -> str:
    run, out = load("desk", 0), ["| What | Right | What the desk said |", "|---|---|---|"]
    for p in run["papers"]:
        if p["right"] < p["wanted"] or p["extra"]:
            said = "; ".join(p["problems"]) or f"{p['extra']} values that are not there, {p['status']}"
            out.append(f"| {p['file']} | {p['wanted']} values | {p['right']} right. {said} |")
    for b in run["invoices"]:
        if not good(b):
            said = "; ".join(b["why"] or b["problems"]) or b["status"]
            out.append(f"| {b['file']} | {b['fault'] or 'nothing is wrong'} | {said} |")
    for q in run["questions"]:
        if not q["ok"]:
            want = "not in the papers" if q["want"] is None else q["want"]
            out.append(f"| {q['question']} | {want} | {q['answer']} |")
    return "\n".join(out) if len(out) > 2 else "None."


def main() -> None:
    text = old = README.read_text(encoding="utf-8")
    blocks = {
        "main": main_table,
        "repeats": repeat_table,
        "faults": fault_table,
        "reading": reading,
        "failures": failures,
        "first": first_table,
    }
    for name, make in blocks.items():
        text = re.sub(
            rf"(<!-- {name} -->\n).*?(<!-- /{name} -->)", lambda m, f=make: f"{m[1]}{f()}\n{m[2]}", text, flags=re.S
        )
    if "--check" in sys.argv:
        sys.exit("README.md is out of date: run uv run python evals/report.py" if text != old else 0)
    README.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
