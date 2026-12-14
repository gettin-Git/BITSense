import os

import pandas as pd
from datasets import Dataset
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_huggingface import HuggingFaceEmbeddings
from ragas import evaluate
from ragas.llms import LangchainLLMWrapper
from ragas.metrics import answer_relevancy, context_precision, context_recall, faithfulness
from ragas.run_config import RunConfig

from config import EMBEDDING_MODEL, EVAL_QUESTIONS_CSV, GOOGLE_API_KEY, JUDGE_MODEL
from crew import run_query
from tools import clear_last_retrieved_metadata, get_last_retrieved_metadata

RESULTS_CSV = os.path.join(os.path.dirname(__file__), "data", "eval_results.csv")
METRICS = [context_precision, context_recall, faithfulness, answer_relevancy]

# Scored in place of real context when the assistant never searched the policies, so a
# missed search counts against the results instead of being left out of them.
NO_CONTEXT = "No policy text was retrieved."


def collect_samples(questions_df, ask=run_query):
    """Run every question through the assistant.

    Returns the answered samples and a list of (question, error) for those that failed.
    The contexts are the passages the assistant itself retrieved while answering, not the
    result of a separate search, so the scores describe what it really worked from.
    """
    samples, failures = [], []
    for row in questions_df.itertuples(index=False):
        print(f"Processing query: {row.question}")
        clear_last_retrieved_metadata()
        try:
            answer = ask(row.question)
        except Exception as e:
            print(f"  Failed: {e}")
            failures.append((row.question, str(e)))
            continue

        # Include the document name and URL, as the Policy RAG Tool does: the assistant is told
        # to cite them, and the judge would otherwise mark correct citations as made up.
        # It may also search more than once, so keep each passage once, in order.
        contexts = list(dict.fromkeys(
            f"Source Document: {item['source']}\nSource Website: {item['source_url']}\nContent: {item['content']}"
            for item in get_last_retrieved_metadata()
        ))
        samples.append({
            "question": row.question,
            "answer": answer,
            "contexts": contexts or [NO_CONTEXT],
            "ground_truth": row.ground_truth,
        })
    return samples, failures


def run_evaluation():
    if not os.path.exists(EVAL_QUESTIONS_CSV):
        print(f"Error: {EVAL_QUESTIONS_CSV} not found.")
        return

    questions_df = pd.read_csv(EVAL_QUESTIONS_CSV)

    print("Running queries through the Crew pipeline...")
    samples, failures = collect_samples(questions_df)
    if not samples:
        print("Error: every question failed, so there is nothing to score.")
        return

    print("Running Ragas evaluation...")
    judge = LangchainLLMWrapper(
        ChatGoogleGenerativeAI(model=JUDGE_MODEL, google_api_key=GOOGLE_API_KEY),
        # Answer relevancy needs several replies per prompt. Ask for them one at a time:
        # Gemini Flash-Lite rejects requests for more than one candidate.
        bypass_n=True,
    )
    result = evaluate(
        dataset=Dataset.from_list(samples),
        metrics=METRICS,
        llm=judge,
        # Same local embedding model as ingestion and the Policy RAG Tool.
        embeddings=HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL),
        # Ragas defaults to 16 parallel calls, which trips Gemini's rate limits.
        run_config=RunConfig(max_workers=4),
    )

    print("\n--- Evaluation Results ---")
    print(result)
    print(f"Questions scored: {len(samples)} of {len(questions_df)}")
    for question, error in failures:
        print(f"  Not answered: {question} ({error})")

    scores = result.to_pandas()
    # Ragas leaves a score blank when a judge call fails and averages the rest.
    missing = int(scores[[metric.name for metric in METRICS]].isna().sum().sum())
    if missing:
        print(f"Warning: {missing} individual scores are missing because the judge call failed.")

    scores.to_csv(RESULTS_CSV, index=False)
    print(f"Results saved to {RESULTS_CSV}")


if __name__ == "__main__":
    run_evaluation()
