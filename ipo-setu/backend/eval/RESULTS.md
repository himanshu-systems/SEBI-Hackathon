# Search quality: what was measured, and how far to trust it

Measured on 27 December 2026. Results marked "unseen" are from 25 December, before those sets were used for tuning. "With the model" is the search as it ships: words, a glossary in ten Indian languages, an index of plain
questions, and a small language model that compares meanings on the server. "Words only" is the same without that
model, which is what a very small server falls back to. No AI service takes part in any of these numbers.

GitHub Actions runs every set below on each push, in both modes, and fails when a result falls under a floor
(`.github/workflows/checks.yml`, job `search`).

## The number to quote

**Questions other people wrote** (`eval/asks_faq.jsonl`: 123 questions from public question pages of SEBI and of sites
that explain SME IPOs, 25 of them translated into ten Indian languages by us). A question the law covers passes when it
is answered and the right provision is among the first three results.

| | Covered by the law (101) | Not covered, declined (22) |
|---|---|---|
| **First run, before anything was changed for them**, with the model | **52%** | **23%** |
| … words only | 46% | 50% |
| Now, with the model | 89% | 36% |
| Now, words only | 77% | 55% |

The first row is the honest measure of how the search did on questions it had never seen. The misses were then studied:
the circulars and the notes on the process were almost never found, and everyday wordings were missing. Both were
mended, so the last two rows are flattering: the set is no longer new to the search.

What still goes wrong most: questions near the subject that the library does not answer ("How do companies benefit from
an SME IPO?") are often answered with the nearest rule instead of being declined.

*The labels.* They were set from the text of the law before the search was run, for 126 questions, and corrected after
that run because we had overlooked SEBI's Master Circular. 18 questions marked "not covered" are answered there or in
our notes on the process; 17 others got a further provision that also answers them; 3 were too unclear to judge and
were left out. With the labels as first written, the first run scored 64% and 26% with the model, 54% and 53% by words
only.

*What is judged.* The first run judged the search. The step behind it, which decides whether a found rule is given as
the answer, was stricter still, so a person would have seen fewer answers than the first row says. Until this was
mended it declined 20 of the 306 covered questions of `eval/asks.py` (35 by words only) although their rule had been
found.
All figures under "now" are what a person sees.

## Searching the regulations

Each question has the provision that answers it. `python eval/run.py`, `--set test` for the second set.

| Question set | | First | Top 3 | Top 5 | About something else, declined |
|---|---|---|---|---|---|
| Written by us, used while building (59 + 6) | with the model | 98% | 100% | 100% | 6 of 6 |
| | words only | 100% | 100% | 100% | 6 of 6 |
| Written by us and kept apart (67 + 10) | with the model | 88% | 96% | 100% | 10 of 10 |
| | words only | 81% | 96% | 96% | 10 of 10 |
| … the same set, **the last time it was still unseen** | with the model | **79%** | **96%** | **100%** | 10 of 10 |
| | words only | 73% | 93% | 93% | 10 of 10 |

## Questions as people type them

Misspelt, half in Hindi, in everyday words of ten Indian languages, about what a term means, naming a provision, or
about something else. `python eval/asks.py`, `--set test`, `--set faq`.

| Question set | | Covered by the law | About something else, declined |
|---|---|---|---|
| Written by us, used while building (111 + 83) | with the model | 100% | 83 of 83 |
| | words only | 99% | 83 of 83 |
| Written by us and kept apart (94 + 82) | with the model | 97% | 82 of 82 |
| | words only | 82% | 79 of 82 |
| … the same set, **the last time it was still unseen** | with the model | **72%** | 77 of 82 |
| | words only | 70% | 73 of 82 |

The weakest part of that last run was questions in everyday Indian words, where only half were right: words such as
"gift", "school" or "water" were unknown in all ten languages.

## What SEBI has decided to change

Whether a question about the reforms of 22 December 2026 is answered with the right one of the 16 decided changes, with
all of them, or with the words on when they apply, and whether a question about today's rules is not answered with them.
`python eval/changes.py`, `--set test`.

| Question set | | Right |
|---|---|---|
| Used while building (42) | with the model, and words only | 42 of 42 |
| **Written with it and kept apart (42), first run** | with the model, and words only | **35 of 42 (83%)** |
| … the same set now | with the model, and words only | 42 of 42 |

The seven misses of the first run were studied: weaker signs of a question about change ("What is new?", "after the
change", "SEBI decided"), and grammar words that the lists of nine languages lacked. So the last row is flattering.

## Searching a company's own papers

Asked of one real 504-page draft prospectus. A question counts as found only if a returned passage holds the actual
fact, such as the figure or the name. `python eval/filing.py`, `--held` for the second set.

| Question set | | First | Top 3 | Top 5 | About something else, declined | Not in this filing, declined |
|---|---|---|---|---|---|---|
| Used while building (43 + 20 + 15) | with the model | 70% | 95% | 95% | 20 of 20 | 14 of 15 |
| | words only | 72% | 95% | 95% | 19 of 20 | 13 of 15 |
| **Kept apart** (30 + 15 + 10) | with the model | **80%** | **90%** | **90%** | 14 of 15 | 8 of 10 |
| | words only | 73% | 80% | 87% | 14 of 15 | 9 of 10 |

No word of the filing is lost when it is cut into passages: the same script counts the lines that have a word in no
passage, and there are none.

## The law and the company's papers together

The same questions with both searched at once, as a person does on the ask page. `python eval/together.py`, `--held`.

| | | About the law: led by the law | About the company: led by its papers | … and the right passage is listed | Answered by neither: declined |
|---|---|---|---|---|---|
| Used while building | with the model | 59 of 59 | 40 of 43 | 41 of 43 | 34 of 35 |
| | words only | 59 of 59 | 39 of 43 | 40 of 43 | 32 of 35 |
| **Kept apart** | with the model | 60 of 67 | 21 of 30 | 26 of 30 | 22 of 25 |
| | words only | 57 of 67 | 20 of 30 | 22 of 30 | 23 of 25 |

Telling whether a short question is about the rule or about the company is the weakest point. When it goes wrong, the
passage from the other side is usually still listed below.

## What each part adds

First and top 5 on the 59 questions used while building, with the same word handling throughout, as it was on 25 December:

| | First | Top 5 |
|---|---|---|
| Words only, without the index of plain questions | 81% | 92% |
| Meaning only | 78% | 93% |
| Both, without the index | 81% | 98% |
| All of it | 98% | 100% |

A plain setup with none of our word handling (no glossary, no merging of spellings, no clause-by-clause cutting) scored
11% and 28% by keywords, 32% and 44% by embeddings, and 25% and 49% with both, when it was measured at the start.

## Read this before quoting any other number

* **We wrote most of the questions, the index and the glossary ourselves.** Only the first table rests on questions of
  other people. Questions from working merchant bankers and issuers would be a fairer test still.
* A set stops being unseen the moment its misses are used to improve the search. That has happened to every set here
  except the filing questions marked "kept apart", which have been run several times but never looked into. If you use
  them, write new ones and say so here. (Tuning on the other sets can still hurt them: in the search over both, the
  company's papers led for 24 of these 30 questions in the morning and lead for 21 now.)
* For three of the filing questions the accepted answer was widened after a run, because the passage found was right
  and worded differently.
* The sets are small. One question is worth about 1 point of the first table and 3 of the "kept apart" filing questions.
* It is one filing, in English. Scans and papers in other languages will do worse.
* No native speaker has reviewed the word lists or the translated questions yet.
* The scores are about *finding* the provision. They say nothing about whether a person reads it correctly.
* The questions about something else were written together with `data/law/everyday.txt`, the list of everyday questions
  the search compares with. The words differ, but the same person thought of both.

Sources of the first set: SEBI, *FAQs on the ICDR Regulations* (15 May 2025); indiafilings.com (NSE Emerge); chittorgarh.com
(SME IPO questions and eligibility); calcguru.in; 5paisa.com; support.zerodha.com. Each question names its page.
