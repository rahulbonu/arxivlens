# Retrieval evaluation — 20261209T211118Z

44 labelled questions over 10 papers, top_k=24.

## Retrieval quality (answerable questions)

| strategy | R@5 | R@10 | R@all | MRR | nDCG@10 | P@5 | R/1k tok | ans match | cited | cite ok | abstain | tokens | excerpts | ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| sentence_window | 0.502 | 0.573 | 0.604 | 0.387 | 0.491 | 0.190 | 0.173 | 0.903 | 1.000 | 0.994 | 0.949 | 3577 | 9.3 | 168 |

## By question type

| question type | n | sentence_window R@10 |
|---|---|---|
| factual | 21 | 0.722 |
| multi_hop | 6 | 0.587 |
| cross_paper | 7 | 0.164 |
| summary | 5 | 0.500 |
| unanswerable | 5 | 1.000 |

