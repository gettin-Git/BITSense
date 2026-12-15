# BITSense

[![Tests](https://github.com/gettin-Git/BITSense/actions/workflows/tests.yml/badge.svg)](https://github.com/gettin-Git/BITSense/actions/workflows/tests.yml)

A campus assistant for BITS Pilani, K K Birla Goa Campus. Students ask questions in plain English, and an LLM agent decides where to look for the answer:

| Ask | What it does |
|---|---|
| "When is the night canteen open?" | Searches the hostel manual and SWD policy documents, and shows the passages it used |
| "Give me past papers for OS" | Finds the course's past-paper folder in the student-run ASCII Drive |
| "How is DSA graded?" | Links the newest course handouts (which hold the evaluation scheme) and the unofficial grade-cutoff sheets |
| "How many students are in each major?" | Writes SQL and runs it against the student records |

Follow-up questions work too: after "how is OS graded?", "what about DSA?" looks up DSA.

## How it works

```
Streamlit chat UI ──(question + recent messages)──▶ FastAPI (/chat_stream, NDJSON stream)
                                                        │
                                              CrewAI agent on Gemini
                       ┌────────────────────────────────┼────────────────────────────────┐
              Policy RAG Tool                  Student Data Tool                  Course Links Tool
   Chroma + parent-document retrieval      DuckDB, one SELECT only,        catalog of the ASCII Drive:
   over SWD policy PDFs, local             in-memory copy, no file          67 PYQ folders, 200 handouts,
   all-MiniLM-L6-v2 embeddings             access                           4 grade-cutoff sheets
```

1. **Agent**: a single CrewAI agent that reads the question (and the last few messages, so it can resolve follow-ups) and picks a tool.
2. **Policy RAG Tool**: matches small chunks of the policy documents and returns the larger passages around them (a parent-document retriever), so answers have enough context. A scraper collects the documents from the SWD portal, with screenshots showing where each one lives.
3. **Student Data Tool**: the agent writes SQL, which is treated as untrusted. It is parsed with DuckDB's own parser, only a single `SELECT` is accepted, and it runs on an in-memory copy of the data with external file access turned off.
4. **Course Links Tool**: matches course names, abbreviations and codes ("OS", "Operating Systems" and "CS F372" are the same course) against a catalog of the ASCII Drive. It returns links only: grading rules differ by semester and instructor, so the bot points to the handout instead of paraphrasing it.
5. **API and UI**: the FastAPI backend streams the agent's progress, which the Streamlit UI shows live ("Searching the hostel manual…"). Each answer has a Sources panel, the UI has light and dark themes, and a Developer details toggle shows timings and agent logs.
6. **Evaluation**: a Ragas pipeline scores faithfulness, answer relevancy, context precision and context recall, using Gemini as the judge, on the passages the agent actually retrieved.

## Results

- **Speed**: loading the embedding model once per process instead of on every request cut a typical answer from about 11 s to 4.4 s.
- **Quality**: Ragas scores of 0.90–1.00 across the four metrics on the current evaluation set. The set is only 5 hostel questions, so growing it is the next step.
- **Tests**: 28 unit tests run on every pull request, covering the SQL sandbox, course-link matching, conversation history and the evaluation pipeline.

## Setup Instructions

### Step 1: Prepare Your Data

Before running the code, you need to provide your authentic data files in the `data/` directory:
1. **Policies:** Place your policy `.pdf` files inside the `data/policies/` folder.
2. **Student Data:** Place your student records CSV file exactly at `data/student_records.csv`. *(Note: For privacy and security, no actual student records are populated or provided in this repository. You must create and provide your own dataset).*
3. **Evaluation Data (Optional):** If you want to use the Ragas evaluator, place your questions at `data/eval_questions.csv`. It must have `question` and `ground_truth` columns.

### Step 2: Set up a Virtual Environment and Install Dependencies

It is highly recommended to use a virtual environment to keep your project dependencies isolated. Open a terminal in the project directory and run:

**Windows:**
```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

**macOS/Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Step 3: Configure Environment

Ensure you have a `.env` file in the root of the project with your API keys and preferred models:
```
GOOGLE_API_KEY=your_google_api_key_here
LLM_MODEL=gemini-1.5-pro
JUDGE_MODEL=gemini-1.5-pro
EMBEDDING_MODEL=all-MiniLM-L6-v2
```
`EMBEDDING_MODEL` must be a HuggingFace sentence-transformers model. If you change it, clear the database and ingest the policies again.

### Step 4: Scavenge the Policies (Optional)

If you need to fetch the latest academic policies from the BITS Pilani domains, you can run the scraper.

```bash
python scavenge_docs.py
```

By default, the script will interactively ask if you want to auto-approve the documents. You can bypass this with flags:
- `python scavenge_docs.py --stage`: Downloads PDFs into `data/staging/` so you can manually review and approve them using the Admin UI (`streamlit run admin_ui.py`).
- `python scavenge_docs.py --auto-approve`: Downloads directly into `data/policies/` for immediate ingestion.

### Step 5: Ingest the Policies

Run the ingestion script. This will read your PDFs, split them into parent/child chunks, and save them to a local vector database (ChromaDB + LocalFileStore). You only need to run this once, or whenever you add/modify PDFs in `data/policies/`.
```bash
python ingest_policies.py
```

### Step 6: Course Links (Optional)

The Course Links Tool reads `data/course_links.json`, a listing of the ASCII Archives Drive: the course folders under "PYQs & Material (CS)", every file under "Handouts - All Semesters", and the sheets in "Grade Stats (UNOFFICIAL)" with the courses each one covers. The links open only with a BITS Goa Google account, so the file is not committed. Course abbreviations such as OS, DSA or M3 are mapped to names and codes in `COURSE_ALIASES` in `course_links.py`. The file is reloaded whenever it changes, so refreshing it needs no restart.

## Running the Application

The application is split into a backend API and a frontend UI. It is best to open **two separate terminals** in your project folder to run them.

**Terminal 1 (Start the Backend API):**
This starts the FastAPI server that executes the CrewAI agents.
```bash
uvicorn main:app --reload
```

**Terminal 2 (Start the Frontend UI):**
This starts the Streamlit user interface.
```bash
streamlit run app.py
```
A browser window will automatically open (usually at `http://localhost:8501`) where you can start chatting with your AI assistant!

## Evaluating the Pipeline

If you provided the `eval_questions.csv` and want to test the accuracy of the bot using Ragas, run:
```bash
python evaluate_pipeline.py
```
The script will output the Ragas metrics (`faithfulness`, `answer_relevancy`, `context_precision`, `context_recall`) to the console and save them in `data/eval_results.csv`. Each answer is scored against the passages the assistant actually retrieved for it. `data/eval_questions.csv` contains a few starter questions about the hostel manual.

## Running the Tests

```bash
python -m unittest discover -s tests -t .
```
The tests cover the SQL sandbox, course-link matching, conversation history and the evaluation pipeline, and make no Gemini calls. GitHub Actions runs them on every pull request.
