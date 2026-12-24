# Search quality: what was measured, and how far to trust it

## Searching the regulations

Each question has the regulation(s) that answer it. "First" means the right provision was the
top result; "top 5" means it was among the first five. Run it yourself with `python eval/run.py`.

| Question set | First | Top 3 | Top 5 | Off-topic declined |
|---|---|---|---|---|
| **Held-out** (67 + 10 off-topic), 24 Dec 2026 | **81%** | **94%** | **99%** | 10 of 10 |
| … questions not in English (32) | 72% | 94% | 100% | |
| … without the language model (keywords, glossary, topics) | 70% | 91% | 93% | 10 of 10 |
| Development (59 + 6) — tuned on, so flattering | 97% | 100% | 100% | 6 of 6 |

Two of the 67 held-out questions were found but wrongly declined as "not covered". On 23 December, before the
regulations were cut into clauses anew, the held-out figures were 79%, 96% and 100%: the difference is one question.

What a plain setup scores on the development questions, for comparison:

| | First | Top 5 |
|---|---|---|
| Keyword search alone | 11% | 28% |
| Multilingual embeddings alone | 32% | 44% |
| Both, the usual "hybrid RAG" | 25% | 49% |

## Questions as people type them

Misspelt, half in Hindi, about what a term means, naming a provision, or about something the library does not cover.
A question the law covers passes when it is answered and the provision is among the first three results; one that asks
what a term means, when the definition comes first. The others pass when they are declined. `python eval/asks.py`.

| Question set | Covered by the law | About something else, declined |
|---|---|---|
| **Held-out** (50 + 60), 24 Dec 2026, one attempt | **84%** | **60 of 60** |
| … the version before, on the same questions | 42% | 56 of 60 |
| … without the language model | 82% | 57 of 60 |
| Development (45 + 50) — tuned on, so flattering | 100% | 50 of 50 |

The questions about something else were written in the same hour as `data/law/everyday.txt`, the list of everyday
questions the search compares with. The words differ, but the same person thought of both, so 60 of 60 is optimistic.

## Searching a company's own documents

Asked of one real 504-page draft prospectus (`eval/filing.jsonl`). A question counts as answered
only if a returned passage contains the actual fact, such as the figure or the name.
Run it with `python eval/filing.py`, or `--held` for the held-out questions.

| Question set | First | Top 3 | Top 5 |
|---|---|---|---|
| **Held-out** (12), 24 Dec 2026 | **75%** | **83%** | **92%** |
| … without the language model | 83% | 83% | 83% |
| Development (25) — tuned on, so flattering | 80% | 100% | 100% |
| Development, before the re-ranking step | 36% | 76% | 84% |

* 12 questions is very few: one question moves the held-out score by 8 points.
* The first held-out attempt stopped at a badly written pattern in the question file. The pattern was
  corrected and the run repeated with no change to the search.
* One held-out miss ("GST notices issued against the company") did return the right page. The notice's
  number sits in the heading, which the check does not read. It is still counted as a miss.
* It is one filing, in English. Results on scanned or regional-language files will differ.

## Read this before quoting a number

* The held-out questions are run after tuning ended, and by GitHub Actions on every push, where only a fall below
  a floor counts. If a miss among them is ever used to improve the search, they stop being held out: write new ones
  and say so here.
* They are **not blind**. The same author wrote the questions, the topic index and the glossary.
  Questions from working merchant bankers and issuers would be a fairer test.
* These are small sets. One question is worth 1.5 points of the first table and 2 of the second.
* The score is about *finding* the provision. It says nothing about whether a person reads it correctly.
