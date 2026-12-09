# ArxivLens — Chat With Research Papers

ArxivLens is a website where you can **ask questions about a research paper and
get answers taken from that paper**, with a pointer back to the exact sentences
the answer came from.

Research papers are long, dense, and written for experts. Instead of reading
twenty pages to find one number, you type *"What optimizer did they use?"* and
get:

> The model was trained using the Adam optimizer with β₁ = 0.9, β₂ = 0.98, and
> ε = 10⁻⁹ **[Chunk 2]**.

That `[Chunk 2]` is a citation. You can click to see the exact text from the
paper it came from, so you can check the answer yourself. The AI is not allowed
to answer from memory — only from the paper.

**Everything in this README is explained from scratch.** If you have never
heard of an embedding or a vector database, keep reading; each idea is
introduced when it is first needed.

---

## Table of contents

1. [What problem this solves](#1-what-problem-this-solves)
2. [How it works, in plain English](#2-how-it-works-in-plain-english)
3. [The ideas you need](#3-the-ideas-you-need)
4. [The interesting part: how we find the right text](#4-the-interesting-part-how-we-find-the-right-text)
5. [How we know it actually works](#5-how-we-know-it-actually-works)
6. [Every file, and what it does](#6-every-file-and-what-it-does)
7. [Setting it up on your computer](#7-setting-it-up-on-your-computer)
8. [Using it](#8-using-it)
9. [Running the tests and the evaluation](#9-running-the-tests-and-the-evaluation)
10. [Putting it on the internet](#10-putting-it-on-the-internet)
11. [When something breaks](#11-when-something-breaks)
12. [What is still weak](#12-what-is-still-weak)
13. [Glossary](#13-glossary)

---

## 1. What problem this solves

If you paste a paper into a general chatbot, two things go wrong:

1. **It makes things up.** If the paper does not say what you asked, a chatbot
   will often invent a confident, wrong answer. This is called a
   *hallucination*.
2. **It cannot hold the whole paper.** An AI model can only read so much text
   at once. A long paper plus a question can exceed that limit.

ArxivLens fixes both. It stores the paper in a searchable form, finds only the
few passages relevant to your question, and hands *just those* to the AI with a
strict instruction: answer from this text, cite it, and if the answer is not
here, say so.

It also ships with **ten famous AI papers already loaded** — the Transformer
paper, BERT, GPT-3, LoRA, Chain-of-Thought, and others — so you can try it
immediately.

---

## 2. How it works, in plain English

There are two programs that run at the same time:

- The **frontend** is the website you look at — the chat box, the list of
  papers, the upload button. It runs in your browser.
- The **backend** is the program that does the thinking. It stores the papers,
  searches them, and talks to the AI. It has no visible screen; the frontend
  sends it messages over the internet.

They talk to each other through an **API** — a set of web addresses the backend
listens on, like `/api/query` for "here is a question, please answer it."

### Stage one: adding a paper (happens once per paper)

```
  PDF file
     |
     v
  1. Read the text out of the PDF            pdf_parser.py
     |
     v
  2. Throw away the bibliography             pdf_parser.py
     |
     v
  3. Split into sentences                    text_splitter.py
     |
     v
  4. Group sentences into chunks             pdf_parser.py
     |
     v
  5. Turn every sentence and chunk into      embedder.py
     a list of numbers (an "embedding")
     |
     v
  6. Save the numbers in a database          vector_store.py
```

### Stage two: answering a question (happens every time you ask)

```
  Your question: "What optimizer did they use?"
     |
     v
  1. Turn the question into numbers too      embedder.py
     |
     v
  2. Find the sentences whose numbers are    retrievers.py
     closest to the question's numbers
     |
     v
  3. Grab the neighbouring sentences so      retrievers.py
     the passage makes sense on its own
     |
     v
  4. Send those passages + your question     llm.py
     to an AI model, with strict rules
     |
     v
  5. Return the answer plus the passages     routes/query.py
     it used, so you can check it
```

This whole pattern — *search first, then let the AI write using what you found*
— is called **RAG**, short for Retrieval-Augmented Generation. "Retrieval"
means searching. "Generation" means the AI writing text. "Augmented" means the
AI's answer is strengthened by the search results.

---

## 3. The ideas you need

### Tokens

AI models do not read letters or words. They read **tokens**, which are word
pieces. "Optimizer" might be one token; "beta_2" might be three. Roughly, 100
words of normal English is about 130 tokens, but mathematical notation is much
heavier — a line of equations can be hundreds of tokens.

Tokens matter because every model has a **limit**. Go over it and the extra
text is silently thrown away.

### Embeddings, and what "similar" means to a computer

An **embedding** is a list of numbers that represents the meaning of a piece of
text. In this project each sentence becomes a list of **384 numbers**.

The useful property: sentences with similar meanings get similar lists. So
"What optimizer was used?" and "We used the Adam optimizer" end up with nearby
lists, *even though they share almost no words*. That is why this search works
better than searching for keywords.

To measure "nearby" we use **cosine similarity**, a number from -1 to 1 where 1
means "pointing the same direction" (very similar) and 0 means unrelated.

The model that makes these embeddings is called `all-MiniLM-L6-v2`. It is small
(about 90 MB), free, and runs on your own computer — no internet needed for
this step.

### Chunks, and why size is a trap

A paper is too long to embed as one lump, so it is cut into **chunks**.

Choosing the chunk size is a genuine trap, and getting it wrong is the first
real bug this project had:

- **Chunks too big** → the embedding model hits its token limit and ignores the
  rest. The database then contains a description of only the first part of each
  chunk.
- **Chunks too small** → each chunk is embedded perfectly, but a single
  sentence is often not enough context for the AI to write a good answer.

> ### The bug that started everything
>
> This project originally used chunks of **800 words**. Measured in tokens,
> those chunks averaged **1,152 tokens** — but the embedding model stops at
> **256**.
>
> **About 78% of every chunk was never actually looked at** when building the
> search index. The search was running over roughly a fifth of the text, and
> nobody could tell, because the code printed no error.
>
> The fix was to stop counting words and count tokens instead. See
> [`backend/services/pdf_parser.py`](backend/services/pdf_parser.py).

---

## 4. The interesting part: how we find the right text

### Two levels of the same paper

Instead of picking one chunk size, ArxivLens stores the paper **twice**:

| level | what it is | what it is for |
|---|---|---|
| **sentences** | one sentence each, 8,301 of them | *searching* — small and precise, so its embedding is about one idea |
| **chunks** | runs of whole sentences, up to 230 tokens, 1,282 of them | *reading* — big enough for the AI to understand the context |

Every sentence records which chunk it belongs to, and every chunk records which
sentences it contains. That link is what the search strategies below use.

Chunks never cut a sentence in half, and they never overlap. Both of those
would have made the two levels disagree with each other.

### Four ways to search

The project implements four strategies and lets you switch between them. This
is unusual — most projects implement one and hope.

**1. `baseline`** — search the chunks directly. One chunk is used both for
searching and for reading. Simple, and the thing to beat.

**2. `sentence_window`** — search the *sentences*, then expand each hit to
include the 3 sentences before and after it. You get precise searching *and*
readable context. If two hits are near each other, their windows are merged so
the same text is never sent twice.

*Analogy:* you find the right line in a textbook using the index, then read the
whole paragraph around it rather than just that line.

**3. `auto_merging`** — like sentence_window, but if 3 or more sentences from
the *same* chunk all match, it returns that whole chunk instead of three
separate windows. The idea: when a question is answered by one dense paragraph,
give the AI that paragraph intact.

**4. `parent`** — return the full containing chunk for every sentence hit. Kept
mainly as a comparison point.

All four live in [`backend/services/retrievers.py`](backend/services/retrievers.py).

---

## 5. How we know it actually works

This is the part that separates a project from a demo. **We measure it.**

In `backend/eval/` there is a set of **44 questions** written by hand about the
ten loaded papers. For each question we also recorded **which exact sentences
contain the answer** — 131 sentences in total. Those are the "right answers",
called **gold labels**.

Then we can ask: *when the system searches, does it actually find those
sentences?*

### The headline result

**recall@5** means: of the sentences that hold the answer, what fraction showed
up in the top 5 results? Higher is better.

| strategy | recall@5 | recall@10 | passages returned | time |
|---|---|---|---|---|
| `baseline` | 0.295 | 0.439 | 19.1 | 90 ms |
| **`sentence_window`** | **0.502** | 0.573 | 9.3 | **23 ms** |
| `auto_merging` | 0.494 | **0.600** | 10.8 | 30 ms |
| `parent` | 0.399 | 0.488 | 17.5 | 23 ms |

Searching sentences instead of chunks found **70% more** of the right text,
while sending the AI **half as many** passages, and running **about 4× faster**.
It is faster because searching tiny sentences is cheap, and the surrounding
context is fetched by its ID rather than searched for.

### Proving *why* it works

It would be easy to assume the gain came from embedding sentences. It did not —
it came from the *window*. Setting the window to zero sentences:

| setup | recall@5 |
|---|---|
| 800-word chunks | — (78% of text never embedded) |
| token-sized chunks (`baseline`) | 0.295 |
| sentence search, **no** window | 0.323 |
| sentence search **+ 3-sentence window** | **0.502** |

### Does the AI write good answers?

| what we measure | score |
|---|---|
| required facts present in the answer | 0.931 |
| answers that cite their sources | 0.977 |
| citations pointing at a real passage | 0.992 |
| **made-up answers to questions the papers cannot answer** | **0 out of 5** |

Five of the 44 questions are deliberately unanswerable — "What is the capital
of France?" asked of the Transformer paper. A good system must *refuse*. This
one refused all five.

### Three bugs the evaluation found in itself

Worth reading, because it is the most honest part of this project:

1. The refusal detector looked for the phrase "does not mention" but not "do
   not mention", so three *correct* refusals were scored as hallucinations.
2. The fact-checker compared text exactly, so an answer saying "4,000" failed a
   test expecting "4000", and "$W_q$" failed a test expecting "Wq".
3. The citation counter could not recognise `[Chunk 2, Chunk 7]` — the very
   format the AI is told to use — so it reported citation coverage as 0.636
   when the true figure was 0.818.

Each time, **the measurement was broken, not the system**. All three are now
locked down by tests, because a measuring tool that lies is worse than no
measuring tool. Details in
[`backend/eval/README.md`](backend/eval/README.md).

---

## 6. Every file, and what it does

### The project at a glance

```
arxivlens/
├── backend/        the thinking part   (Python)
├── frontend/       the website         (TypeScript + React)
├── .github/        automatic checks that run when you push code
├── README.md       this file
└── DEPLOY.md       how to put it on the internet
```

### Root

| file | purpose |
|---|---|
| `README.md` | This file. |
| `DEPLOY.md` | Step-by-step instructions for hosting the project online. |
| `.gitignore` | A list of files Git should ignore — secret keys, the 1.2 GB `venv` folder, the database, and temporary results. |
| `.github/workflows/eval.yml` | Instructions for GitHub: every time code is pushed, run the tests and the evaluation automatically, and fail if search quality dropped. |

### `backend/` — the main program

| file | purpose |
|---|---|
| `main.py` | The starting point. Creates the web server, decides which websites are allowed to talk to it (CORS), connects all the routes, and provides `/api/health`. |
| `requirements.txt` | The list of Python libraries the program needs to run. |
| `requirements-dev.txt` | Extra libraries needed only for testing, kept separate so they are not installed on the server. |
| `.env.example` | A template showing which secret settings are needed. Copy it to `.env` and fill in your API key. **`.env` itself is never shared.** |
| `seed_papers.py` | Downloads the ten famous papers from arXiv and loads them in. Run once at setup. |
| `reindex.py` | Rebuilds the whole database. Needed whenever the chunking rules change, because the old numbers were calculated with the old rules. |
| `Dockerfile` | A recipe for packaging the backend into a self-contained box (a "container") that runs the same anywhere. |
| `.dockerignore` | Files to leave out of that box. Without it, the 1.2 GB `venv` folder would be copied in. |
| `start.sh` | The command that runs inside the container: pick the right port, build the database if it is missing, start the server. |
| `pytest.ini` | Settings for the test runner. |

### `backend/services/` — the pieces that do the work

| file | purpose |
|---|---|
| `pdf_parser.py` | Pulls text out of a PDF, deletes the bibliography, and builds the two levels (sentences and chunks) using a **token** budget rather than a word count. |
| `text_splitter.py` | Splits text into sentences. Harder than it sounds: a full stop does not always end a sentence. "et al.", "Fig. 3", "e.g.", "1.5B" and author initials like "J. Devlin" all have to be recognised. Written from scratch to avoid a heavy extra library. |
| `embedder.py` | Turns text into lists of numbers using `all-MiniLM-L6-v2`, and reports how many tokens a piece of text uses. |
| `vector_store.py` | Talks to the database (ChromaDB). Saves and searches the two levels, lists the papers, deletes papers, and fetches a paper's abstract. |
| `retrievers.py` | The four search strategies. Also makes sure overlapping passages are merged, so no sentence is sent to the AI twice, and caps the total size of what is sent. |
| `llm.py` | Talks to the AI model (Google Gemini or Anthropic Claude). Holds the **instructions** that force the AI to answer only from the passages and to cite them. |
| `arxiv.py` | Downloads a paper's PDF and title from arXiv given its ID, e.g. `1706.03762`. |

### `backend/routes/` — the web addresses

| file | web address | purpose |
|---|---|---|
| `query.py` | `POST /api/query` | The main one: take a question, search, ask the AI, return the answer with its sources. Also `GET /api/retrievers` to list the strategies. |
| `upload.py` | `POST /api/upload` | Accept a PDF the user uploaded and add it to the database. |
| `ingest.py` | `POST /api/ingest-arxiv` | Fetch a paper from arXiv by ID and add it. |
| `papers.py` | `GET /api/papers`, `DELETE /api/papers/{id}` | List the papers in the library, or remove one. |

### `backend/eval/` — the measuring tools

| file | purpose |
|---|---|
| `questions.json` | The 44 test questions, their types, and the exact sentences holding each answer. |
| `build_gold.py` | Works out which sentences hold each answer and writes them into `questions.json`, so scoring later uses a fixed list rather than re-searching. Rejects a question whose search pattern is too vague. |
| `metrics.py` | The scoring maths: recall, precision, MRR, nDCG, plus checks on whether the answer contained the needed facts and cited real passages. |
| `run_eval.py` | Runs every strategy over every question and prints the comparison table. Can also re-score saved results for free after fixing a scoring bug. |
| `judge.py` | Optional: asks an AI to rate how well an answer is supported by its sources. Off by default, since it costs money and is less reliable than the exact checks. |
| `README.md` | Why the evaluation is designed this way, and what it cannot tell you. |
| `results/` | Saved scores. `baseline.json` is the reference the automatic check compares against. |

### `backend/tests/` — 60 automatic checks

| file | purpose |
|---|---|
| `test_retrieval.py` | Checks the rules that must always hold: every chunk fits the embedding limit, the sentence/chunk structure lines up exactly, no passage repeats a sentence, and the scoring maths is right. |
| `test_app.py` | Checks the deployment details: which websites are allowed to connect, and that `/api/health` admits it when the database is empty. |

### `frontend/` — the website

| file | purpose |
|---|---|
| `src/app/page.tsx` | The main page. Holds the state: which papers exist, which one is selected. |
| `src/app/layout.tsx` | The shared wrapper around every page — fonts, page title. |
| `src/app/globals.css` | Styling that applies everywhere. |
| `src/components/ChatWindow.tsx` | The chat: message list, the input box, and the expandable "source excerpts" panel under each answer. |
| `src/components/PaperSidebar.tsx` | The list of papers on the left, with delete buttons. |
| `src/components/UploadModal.tsx` | The pop-up for uploading a PDF or pasting an arXiv link. |
| `src/lib/api.ts` | The only file that talks to the backend. Every network call lives here. |
| `package.json` | The list of JavaScript libraries, and the commands like `npm run dev`. |
| `next.config.ts`, `tsconfig.json`, `postcss.config.mjs`, `eslint.config.mjs` | Configuration for the website framework, the type checker, the styling tool, and the code linter. |
| `AGENTS.md`, `CLAUDE.md` | Notes for AI coding assistants working in this folder. Not used by the running app. |
| `public/` | Images served as-is. |

---

## 7. Setting it up on your computer

You need **Python 3.11+**, **Node.js 18+**, and a free **Google Gemini API
key** from [aistudio.google.com/apikey](https://aistudio.google.com/apikey).
An API key is a password that lets your program use the AI service.

### Step 1 — Get the code

```bash
git clone https://github.com/rahulbonu/arxivlens.git
cd arxivlens
```

### Step 2 — Set up the backend

```bash
cd backend
python3 -m venv venv              # a private folder for this project's libraries
source venv/bin/activate          # on Windows: venv\Scripts\activate
pip install -r requirements-dev.txt
```

This downloads a lot (about 1.2 GB) because the AI libraries are large. Expect
a few minutes.

### Step 3 — Add your API key

```bash
cp .env.example .env
```

Open `.env` and put your key after `GEMINI_API_KEY=`. Never commit this file;
`.gitignore` already blocks it.

### Step 4 — Load the papers

```bash
python seed_papers.py
```

This downloads ten papers and turns them into about 8,300 sentence embeddings.
It takes roughly a minute.

### Step 5 — Start the backend

```bash
python -m uvicorn main:app --reload
```

Leave this window open. It should say it is running on `http://127.0.0.1:8000`.

> **Why `python -m uvicorn` and not just `uvicorn`?** If the project folder is
> ever moved, the shortcut commands inside `venv` break and you get
> `uvicorn: command not found`. Going through `python -m` always works.

### Step 6 — Start the frontend

In a **new** terminal window:

```bash
cd frontend
npm install
npm run dev
```

### Step 7 — Open it

Go to **http://localhost:3000**.

---

## 8. Using it

- **Ask about one paper:** click a paper in the left sidebar, then type a
  question.
- **Ask across all papers:** leave "All papers" selected. Good for comparisons,
  though this is the system's weakest mode (see section 12).
- **Add a paper from arXiv:** click Upload, paste a link like
  `https://arxiv.org/abs/1706.03762` or just the ID `1706.03762`.
- **Upload your own PDF:** click Upload and choose a file.
- **Check an answer:** click "source excerpts" under any answer to read the
  exact text it used.

Good questions are specific: *"What learning rate schedule was used?"* beats
*"tell me about training"*.

---

## 9. Running the tests and the evaluation

```bash
cd backend && source venv/bin/activate

python -m pytest -q                 # 60 correctness checks, ~5 seconds

python -m eval.run_eval             # compare all 4 search strategies, ~8 seconds
python -m eval.run_eval --generate  # also write answers (uses your API key)
python -m eval.build_gold           # rebuild the "right answer" labels
```

The plain `run_eval` makes **no AI calls at all** — it only does local
searching and maths — so it is free and fast enough to run constantly.

---

## 10. Putting it on the internet

Full instructions are in [DEPLOY.md](DEPLOY.md). The short version:

- The **frontend** goes on Vercel for free.
- The **backend** needs a paid container host with **at least 1 GB of memory**.
  It uses about 500 MB just to hold the AI libraries and the embedding model,
  so the common 512 MB free tiers will crash it.

The backend has been packaged and **tested locally in Docker**: the container
builds, starts, reports a healthy index of 10 papers, and answers questions
correctly using 477 MB of memory. It has **not yet been pushed to a hosting
provider** — that is the remaining step.

---

## 11. When something breaks

| What you see | What is wrong |
|---|---|
| `uvicorn: command not found` | Use `python -m uvicorn main:app --reload` instead. |
| `Error: Failed to fetch` in the browser | The backend is not running, or it is not allowing your website's address. Check `ALLOWED_ORIGINS`. |
| The paper list is empty | You have not run `python seed_papers.py` yet. |
| `GEMINI_API_KEY is not set` | Your `.env` is missing or the key line is blank. |
| Answers say "I couldn't find that" for everything | The database may have been built with old settings. Run `python reindex.py`. |
| The first question is slow (~10 seconds) | Normal. The embedding model is loading into memory. |
| `npm install` fails | Node.js is too old; you need 18 or newer. |

---

## 12. What is still weak

Stated plainly, because pretending otherwise would be dishonest:

- **Questions spanning several papers do badly.** recall@10 is only **0.164**,
  against 0.722 for single-paper questions. Searching once across a mixed
  library finds passages about the right *topic* but rarely the right
  *comparison*. Fixing this properly means breaking the question into parts and
  searching per paper.
- **Keyword-style questions can miss.** Asking "What normalization function
  does LLaMA use?" returned passages about *likelihood normalization* instead
  of the answer, RMSNorm. Meaning-based search is weak at exact terms; adding
  classic keyword search alongside it is the standard fix.
- **44 questions is a small test set.** Differences of one or two points are
  noise, not progress.
- **Only text is read.** Figures, tables and equation images are ignored, and
  papers keep a lot of their results in tables.
- **Uploaded PDFs are lost on restart** unless the host provides permanent
  storage.

---

## 13. Glossary

| term | meaning |
|---|---|
| **API** | A set of web addresses one program offers so other programs can ask it to do things. |
| **backend / frontend** | The invisible program that does the work / the website you see. |
| **chunk** | A piece of a paper, here a run of whole sentences up to 230 tokens. |
| **CORS** | A browser rule that blocks a website from calling a server unless that server says the website is allowed. |
| **cosine similarity** | A score for how similar two embeddings are; 1 is identical in direction, 0 is unrelated. |
| **Docker / container** | A way to package a program with everything it needs so it runs identically anywhere. |
| **embedding** | A list of numbers representing the meaning of text. Here, 384 numbers. |
| **gold label** | The known-correct answer used to score the system. |
| **hallucination** | When an AI states something confidently that is not true. |
| **LLM** | Large Language Model — the AI that writes the answers, such as Gemini or Claude. |
| **RAG** | Retrieval-Augmented Generation: search first, then let the AI write using what was found. |
| **recall@k** | Of the text that holds the answer, how much appeared in the top k results. |
| **token** | A word piece. AI models read tokens and have a hard limit on how many they accept. |
| **vector database** | A database that stores embeddings and can quickly find the closest ones. Here, ChromaDB. |

---

## Technology used

**Backend:** Python, FastAPI (web server), ChromaDB (vector database),
sentence-transformers (embeddings), pypdf (reading PDFs), Google Gemini or
Anthropic Claude (writing answers), pytest (tests).

**Frontend:** Next.js, React, TypeScript, Tailwind CSS.

## License

MIT.
