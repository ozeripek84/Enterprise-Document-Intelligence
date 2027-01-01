# Enterprise Document Intelligence

A company pays its suppliers by contract. But the price in the contract was changed by a letter, the letter is valid only from April, and another letter was only an offer. This desk reads contracts, amendments and invoices as PDF files, keeps a ledger of what is in force on which day, stops invoices that do not fit, and answers questions with the document that proves the answer.

It is built with LangGraph and measured with a small open model (`qwen3.5:4b`) on free GitHub runners. Nothing here needs an API key.

```mermaid
flowchart LR
    F([PDF]) --> S[what is it?<br/><i>model</i>]
    S --> R[ask one question<br/>after the other<br/><i>model</i>]
    R --> C{check<br/>does every answer stand on the page?}
    C -->|no: ask again, once| R
    C -->|no, twice| O([a person looks])
    C -->|contract paper| P{{a person signs}}
    P --> L[(ledger<br/>value, first day, source)]
    C -->|invoice| A[audit<br/>against the ledger]
    L --> A
    A -->|fits| Y([payable])
    A -->|does not fit| H{{held until<br/>a person says yes}}
    Q([question]) --> U[what is asked?<br/><i>model</i>] --> L
    L --> W([answer with its source])
```

The model only reads. Whether an invoice is right is decided by code, and every objection names the sentence in the contract that proves it.

## Results

An invented kitchen maker with 18 suppliers. Two suppliers were for building the desk. The first version then sat an exam with eight suppliers it had never seen. Its mistakes showed me faults, I repaired them, and the repaired desk sat a **second exam** with eight more suppliers that I wrote before it ran: 23 contract papers, 40 invoices and 36 questions. This table is the second exam, and the first one is [further down](#there-were-two-exams).

I fixed the truth first and made the PDFs from it, so the right answers are certain. The archive holds traps: amendments that start months after the signature, offers that nobody signed, a new bank account, a contract that has ended.

An invoice is judged right if exactly its fault is named, or nothing if it is fine.

<!-- main -->
| System | Invoices judged right, of 40 | 95% interval | Wrong invoices stopped, of 18 | Right invoices stopped, of 22 | Questions right, of 36 |
|---|---:|---:|---:|---:|---:|
| **The desk** | 40 | 91% to 100% | 18 | 0 | 33 |
| One prompt with all papers | 22 | 40% to 69% | 14 | 8 | 26 |
<!-- /main -->

The desk named every planted fault and let every right invoice pass. The same model with all papers of the supplier in one prompt let four wrong invoices through and stopped eight right ones. Both had the same pages and the same task.

**One clean run is not a promise.** With more chance in play (see the repeats below) the desk once stopped six right invoices. In all four runs it let no wrong invoice pass. When it failed in this exam, a person had more to read, but no wrong bill was paid.

**By fault**

<!-- faults -->
| What was wrong | **The desk** | One prompt with all papers |
|---|---:|---:|
| a price that was not agreed for that day (6) | 6 | 4 |
| the discount is missing or wrong (2) | 2 | 0 |
| the same invoice came twice (2) | 2 | 1 |
| wrong arithmetic (1) | 1 | 0 |
| another bank account (2) | 2 | 1 |
| less time to pay than agreed (3) | 3 | 1 |
| the contract had already ended (2) | 2 | 2 |
<!-- /faults -->

**Is it luck?** The run above uses temperature 0. Here are three more with temperature 0.7:

<!-- repeats -->
| System | Invoices judged right in each repeat | Wrong invoices stopped | Right invoices stopped | Questions right |
|---|---:|---:|---:|---:|
| **The desk** | 39, 31, 37 | 18, 18, 18 | 0, 6, 2 | 31, 31, 33 |
| One prompt with all papers | 15, 18, 16 | 12, 12, 12 | 12, 10, 12 | 23, 26, 25 |
<!-- /repeats -->

**Does the date matter?** <!-- reading -->
The desk read 56 of 62 values from 23 contract papers right. With the same forms, the simple rule "the newest paper wins" judges 27 of 40 invoices right and answers 12 of 36 questions.
<!-- /reading -->

The values that count as misread differ only in the name of the article, "one van delivery" for "van delivery". Price and date were right. The audit understood the name, the strict comparison did not.

<details>
<summary>Everything the desk did not get right</summary>

<!-- failures -->
| What | Right | What the desk said |
|---|---|---|
| RF-4071_2024-02-27_contract.pdf | 6 values | 4 right. 2 values that are not there, filed |
| QS-1954_2025-03-31_offer.pdf | 1 values | 0 right. supplier '' is not in the document; signed:  is not a date in the document |
| LL-7310_2025-08-18_offer.pdf | 1 values | 0 right. supplier '' is not in the document; signed:  is not a date in the document |
| MP-2046_2025-09-22_amendment.pdf | 1 values | 0 right. 1 values that are not there, filed |
| RF-4071_2025-11-03_amendment.pdf | 1 values | 0 right. 1 values that are not there, filed |
| Where do we send the money for Morven Plastics today? | XX980000000089913424 | Morven Plastics: 14 days to pay, valid since 2024-04-15 [MP-2046_2024-04-15_contract.pdf]. |
| By when do we have to pay an invoice from Narwick Tiles, in days? | 30 | I cannot find that in the contracts. |
| What does Rushford Freight want for a van delivery now? | 51.0 | I cannot find that in the contracts. |
<!-- /failures -->

</details>

All forms, objections and answers are in [`evals/results`](evals/results).

## There were two exams

The first version stopped every wrong invoice of the first exam, and a third of the right ones as well. A desk that holds everything is of no use, so I read its forms one by one. Three faults explained most of it:

- The model had to fill in one long form about the whole contract, and prices and payment terms landed in each other's boxes. Now code asks one short question after the other: which prices, how many days to pay, which account.
- A letter about a new bank account also names the old one, and the desk filed the old one as a second new account.
- The 20 percent VAT on the page was taken for the agreed discount. Now a value is accepted only if its sentence speaks about that kind of thing.

After such a repair the first exam is no longer a fair test, because I have seen its answers. So I wrote a second one. Here is the first:

<!-- first -->
| System | Invoices judged right, of 38 | In the repeats | Wrong invoices stopped, of 16 | Questions right, of 36 | In the repeats |
|---|---:|---:|---:|---:|---:|
| The desk, first version | 26 | 12, 17, 13 | 16 | 23 | 24, 20, 18 |
| The desk as it is now | 38 | 33, 30, 28 | 16 | 36 | 33, 33, 35 |
| One prompt with all papers | 22 | 20, 20, 21 | 11 | 27 | 19, 26, 29 |
<!-- /first -->

## Run it

You need [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com).

```bash
ollama pull qwen3.5:4b
uv sync
uv run python -m doc_desk data/archive/CG-1187* data/archive/invoice_00*.pdf
```

You are the person who signs: it shows you every new value and every invoice that does not fit. Afterwards you can ask questions. Invoices of suppliers whose contract you did not give are held, and that is right.

**Your own papers:** give the desk your own PDF files and set `OUR_COMPANY` to the name of the buyer. The PDFs need a text layer, scans are not supported.

`uv run pytest` runs the tests without a model. `uv run python evals/run.py --system desk --set dev` measures the development set, and `uv run python evals/report.py` fills the tables of this page.

**A hosted model instead:** set `LLM_PROVIDER`, `LLM_MODEL` and the key in the environment, see [`.env.example`](.env.example). I have not measured a hosted model.

**Learn how it works:** [`walkthrough.ipynb`](walkthrough.ipynb) builds a smaller version step by step, with every function explained in plain words.

## Decisions

**Nothing is overwritten.** Every value has its first day and its source. So the desk can say what a glass door costs today, and also what it cost in October.

**One short question at a time.** A small model answers "How many days does the buyer have to pay?" well and a form with twenty boxes badly, see [the two exams](#there-were-two-exams). Code decides which questions a page can answer and leaves out the others.

**First the sentence, then the value.** The model copies the sentence that answers the question and takes the value out of it. Code checks that the sentence is in the document and the value is in the sentence. If only the copy is bad, code looks for the sentence that proves the value. If there is none, the question is asked once more with the reason, and then it goes to a person.

**What is proved stays, what is open is asked again.** If a value cannot be proved twice, a person fills it in. Until then every invoice of this supplier waits, because a half-read contract would call right invoices wrong.

**Each value has its own small test.** A number of days must stand before the word "days", a price next to its article, and no price of a contract may be left out.

**Reading an invoice and judging it are two jobs.** The model copies the invoice with its mistakes. Code multiplies, adds, compares prices and dates, and finds the mistakes.

**An offer binds nobody.** The model says what kind of paper it is. Only contracts, signed amendments, signed bank letters and terminations may change the ledger.

**A new bank account is never accepted from an invoice.** Changing the account is a common way to steal money. The desk tells you to call the supplier.

**Some questions are refused before anything is looked up.** Bank accounts are shown only to the finance role.

## What did not work at first

- The model wrote dates as they stand in the letter, and the comparison failed. Code now rewrites them.
- It put "12 x drill set at 139.00 EUR" into the box for the article. Code now takes the name out of it.
- It was asked for the days to pay and looked up a price. Now the words of the question decide where they are clear, and the model decides only about the rest. An article that is not named in the question cannot be looked up.
- I tried a larger model (`qwen3.5:9b`) on the two development suppliers. It was not better, so the small one stayed.

## Limits

- The papers are invented and have a text layer. Scans, tables over several pages and handwriting are not covered.
- The desk knows six kinds of values: price, payment days, notice, discount, account and end date. Anything else in a contract is not read.
- The checks prove that a value stands in the document, not that the model understood the sentence.
- I wrote both the archive and the audit. In a real company there are faults that nobody planted.

## Sources

The company, the suppliers and all papers are made by [`data/make.py`](data/make.py) and are free to use under the [MIT licence](LICENSE), like the code. Model: [Qwen 3.5](https://ollama.com/library/qwen3.5).

This is an independent portfolio project. It is not the system or the data of any employer.
