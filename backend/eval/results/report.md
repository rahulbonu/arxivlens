# Retrieval evaluation — 20261209T203356Z

44 labelled questions over 10 papers, top_k=24.

## Retrieval quality (answerable questions)

| strategy | R@5 | R@10 | R@all | MRR | nDCG@10 | P@5 | R/1k tok | tokens | excerpts | ms |
|---|---|---|---|---|---|---|---|---|---|---|
| baseline | 0.295 | 0.439 | 0.554 | 0.300 | 0.349 | 0.113 | 0.151 | 3729 | 19.1 | 90 |
| sentence_window | 0.502 | 0.573 | 0.604 | 0.387 | 0.491 | 0.190 | 0.173 | 3577 | 9.3 | 23 |
| auto_merging | 0.494 | 0.600 | 0.634 | 0.405 | 0.503 | 0.208 | 0.176 | 3668 | 10.8 | 30 |
| parent | 0.399 | 0.488 | 0.634 | 0.345 | 0.406 | 0.154 | 0.189 | 3538 | 17.5 | 23 |

## By question type

| question type | n | baseline R@10 | sentence_window R@10 | auto_merging R@10 | parent R@10 |
|---|---|---|---|---|---|
| factual | 21 | 0.582 | 0.722 | 0.748 | 0.634 |
| multi_hop | 6 | 0.400 | 0.587 | 0.587 | 0.379 |
| cross_paper | 7 | 0.143 | 0.164 | 0.235 | 0.135 |
| summary | 5 | 0.300 | 0.500 | 0.500 | 0.500 |
| unanswerable | 5 | -- | -- | -- | -- |

