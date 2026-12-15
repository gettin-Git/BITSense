# Hybrid Institutional Intelligence Assistant

[![Tests](https://github.com/gettin-Git/BITSense/actions/workflows/tests.yml/badge.svg)](https://github.com/gettin-Git/BITSense/actions/workflows/tests.yml)

A production-grade AI assistant utilizing the CrewAI framework, LangChain, and Ragas for evaluation. This assistant is capable of answering academic policy questions using RAG (Retrieval-Augmented Generation) and analyzing tabular student records using a DuckDB SQL execution tool.

## System Architecture

The project consists of several core components working together:

1. **Institutional AI Assistant**: A single generalist agent built with CrewAI that has access to multiple tools. It analyzes user queries and directly decides which tool to use.
2. **Policy RAG Tool**: A custom RAG tool with a Parent-Child Document Retriever to search through academic policies.
3. **Student Data Analyst Tool**: A DuckDB SQL execution tool to analyze structured student data (`student_records.csv`).
4. **Course Links Tool**: Points students to a course's past papers (PYQs), handouts and unofficial grade-cutoff sheets in the ASCII Drive. It returns links only; a course's evaluation scheme is in its handout.
5. **API and UI**: A FastAPI backend with a `/chat` endpoint and a streaming `/chat_stream` endpoint, and a Streamlit chat UI that shows live progress while the agent works, the sources behind each answer, light and dark themes, and (optionally) the agent's logs. The UI sends the last few messages with each question, so follow-ups like "what about DSA?" work.
6. **Evaluation Pipeline**: Uses the `ragas` library to calculate and print scores for faithfulness, answer relevancy, context precision, and context recall.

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
The tests cover the SQL sandbox and the evaluation pipeline, and make no Gemini calls.
