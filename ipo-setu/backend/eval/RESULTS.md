# Search quality: what was measured, and how far to trust it

## Searching the regulations

Each question has the regulation(s) that answer it. "First" means the right provision was the
top result; "top 5" means it was among the first five. Run it yourself with `python eval/run.py`.

| Question set | First | Top 3 | Top 5 | Off-topic declined |
|---|---|---|---|---|
| **Held-out** (67 + 10 off-topic), 23 Dec 2026 | **79%** | **96%** | **100%** | 10 of 10 |
| … questions not in English (32) | 75% | 94% | 100% | |
| … without the language model (keywords, glossary, topics) | 72% | 93% | 93% | 10 of 10 |
| Development (59 + 6) — tuned on, so flattering | 97% | 98% | 100% | 6 of 6 |

Two of the 67 held-out questions were found but wrongly declined as "not covered".

What a plain setup scores on the development questions, for comparison:

| | First | Top 5 |
|---|---|---|
| Keyword search alone | 11% | 28% |
| Multilingual embeddings alone | 32% | 44% |
| Both, the usual "hybrid RAG" | 25% | 49% |

## Searching a company's own documents

Asked of one real 504-page draft prospectus (`eval/filing.jsonl`). A question counts as answered
only if a returned passage contains the actual fact, such as the figure or the name.
Run it with `python eval/filing.py`, or `--held` for the held-out questions.

| Question set | First | Top 3 | Top 5 |
|---|---|---|---|
| **Held-out** (12), 23 Dec 2026 | **75%** | **83%** | **83%** |
| Development (25) — tuned on, so flattering | 60% | 88% | 96% |
| Development, before the re-ranking step | 36% | 76% | 84% |

* 12 questions is very few: one question moves the held-out score by 8 points.
* The first held-out attempt stopped at a badly written pattern in the question file. The pattern was
  corrected and the run repeated with no change to the search.
* One held-out miss ("GST notices issued against the company") did return the right page. The notice's
  number sits in the heading, which the check does not read. It is still counted as a miss.
* It is one filing, in English. Results on scanned or regional-language files will differ.

## Read this before quoting a number

* The held-out questions were run **once**, after tuning ended. If they are used to improve the
  search, they stop being held out: write new ones and say so here.
* They are **not blind**. The same author wrote the questions, the topic index and the glossary.
  Questions from working merchant bankers and issuers would be a fairer test.
* 77 questions is a small set. One question is worth about 1.5 points.
* The score is about *finding* the provision. It says nothing about whether a person reads it correctly.
