# ArxivLens — Chat With Research Papers

Have you ever tried reading a research paper and felt lost? ArxivLens solves that.

ArxivLens is a web application that lets you **have a conversation with any research paper**. Instead of reading through dense, technical writing, you simply type a question — like *"What is the main idea of this paper?"* or *"What experiments did they run?"* — and get a clear, direct answer pulled straight from the paper itself.

No PhD required.

---

## What Can You Do With It?

- **Upload any research paper** as a PDF file, or paste an arXiv link (arXiv is a free website where researchers share papers).
- **Ask questions in plain English** and get answers grounded in the paper's actual content.
- **Build a personal library** of papers you've added, and switch between them at any time.
- **Understand complex ideas faster** — great for students, researchers, and curious people alike.

---

## How Does It Work? (Simple Explanation)

Think of ArxivLens like a very smart reading assistant:

1. When you add a paper, the app reads and memorises it in chunks.
2. When you ask a question, the app finds the most relevant chunks from the paper.
3. It then hands those chunks to an AI (Claude, made by Anthropic) and asks it to answer your question using only what the paper says.
4. You get a focused, cited answer — not a hallucinated guess.

This approach is called **RAG (Retrieval-Augmented Generation)** — but all you need to know is that the AI is always answering from the paper, not making things up.

---

## Before You Start — What You Need

You will need three things installed on your computer before you can run ArxivLens:

| Tool | What it is | How to get it |
|------|-----------|---------------|
| **Python 3.11+** | Runs the backend server | [python.org/downloads](https://www.python.org/downloads/) |
| **Node.js 18+** | Runs the frontend website | [nodejs.org](https://nodejs.org/) |
| **An Anthropic API key** | Gives the app access to Claude AI | [console.anthropic.com](https://console.anthropic.com/) |

> **What is an API key?** It is a password-like code that lets the app talk to the Claude AI service. You create one for free at console.anthropic.com, then add a small amount of credits (a few dollars goes a long way for personal use).

---

## Setup Guide — Step by Step

### Step 1 — Download the project

If you have Git installed, open your Terminal (Mac/Linux) or Command Prompt (Windows) and run:

```
git clone https://github.com/rahulbonu/arxivlens.git
cd arxivlens
```

Or download the ZIP from GitHub and unzip it somewhere on your computer.

---

### Step 2 — Set up the Backend (the brain of the app)

Open a terminal and navigate into the `backend` folder:

```
cd backend
```

Create a virtual environment (an isolated space for the app's dependencies):

```
python3 -m venv venv
```

Activate it:

- **Mac / Linux:**
  ```
  source venv/bin/activate
  ```
- **Windows:**
  ```
  venv\Scripts\activate
  ```

Install all required packages:

```
pip install -r requirements.txt
```

> This may take a few minutes the first time — it is downloading the AI tools the app needs.

---

### Step 3 — Add your API key

Inside the `backend` folder, create a file called `.env` (note the dot at the start). You can copy the example:

```
cp .env.example .env
```

Open `.env` in any text editor and replace `your_anthropic_api_key_here` with your actual key:

```
ANTHROPIC_API_KEY=sk-ant-api03-xxxxxxxxxxxxxxxx
```

Save the file.

---

### Step 4 — Start the Backend server

Still inside the `backend` folder (with your virtual environment active), run:

```
uvicorn main:app --reload
```

You should see something like `Uvicorn running on http://127.0.0.1:8000`. Leave this terminal open.

---

### Step 5 — Set up the Frontend (the website you see)

Open a **new** terminal window and navigate to the `frontend` folder:

```
cd frontend
```

Install the frontend packages:

```
npm install
```

Start the website:

```
npm run dev
```

You should see `Local: http://localhost:3000`.

---

### Step 6 — Open ArxivLens

Open your web browser and go to:

```
http://localhost:3000
```

You should see the ArxivLens interface. You are ready to go!

---

## How to Use It

### Adding a paper from arXiv

1. Click **"Upload PDF"** in the top-left.
2. Paste an arXiv paper URL (e.g. `https://arxiv.org/abs/1706.03762`) or an arXiv ID (e.g. `1706.03762`).
3. Click **Ingest** — the app will fetch and process the paper automatically.

### Uploading your own PDF

1. Click **"Upload PDF"**.
2. Choose a PDF file from your computer.
3. The paper will appear in your library on the left.

### Asking questions

1. Click on any paper in the left sidebar to open it.
2. Type your question in the box at the bottom (e.g. *"What problem does this paper solve?"*).
3. Hit Enter or click the send button.
4. The AI will answer using only what is written in that paper.

---

## Troubleshooting

| Problem | Likely cause | Fix |
|---------|-------------|-----|
| `Error: Failed to fetch` | API key missing or no credits | Check your `.env` file; add credits at console.anthropic.com |
| Backend won't start | Virtual environment not active | Run `source venv/bin/activate` first |
| `npm install` fails | Wrong Node.js version | Make sure you have Node.js 18 or newer |
| Paper won't load | arXiv ID is wrong | Double-check the ID — it looks like `2201.11903` |

---

## Project Structure (For the Curious)

```
arxivlens/
├── backend/               # Python server
│   ├── main.py            # Entry point
│   ├── routes/            # API endpoints (upload, query, papers)
│   ├── services/          # Core logic
│   │   ├── arxiv.py       # Fetches papers from arXiv
│   │   ├── pdf_parser.py  # Reads and splits PDFs into chunks
│   │   ├── embedder.py    # Converts text to numbers for search
│   │   ├── vector_store.py# Stores and searches those numbers
│   │   └── llm.py         # Talks to Claude AI
│   └── requirements.txt   # Python dependencies
└── frontend/              # Next.js website
    └── src/               # React components and pages
```

---

## Technology Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| Frontend | Next.js + React | The website interface |
| Backend | FastAPI (Python) | The server that handles requests |
| AI Model | Claude (Anthropic) | Answers questions |
| Embeddings | sentence-transformers | Understands meaning of text |
| Vector DB | ChromaDB | Finds relevant paper chunks |
| PDF Parsing | pypdf | Reads PDF files |

---

## License

MIT — free to use and modify.
