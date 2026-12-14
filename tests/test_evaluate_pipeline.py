"""Checks how evaluation samples are collected. Makes no Gemini calls."""
import os
import unittest

os.environ.setdefault("GOOGLE_API_KEY", "not-used-by-these-tests")

import pandas as pd

import tools
from evaluate_pipeline import NO_CONTEXT, collect_samples


def retrieve(*passages):
    tools.LAST_RETRIEVED_METADATA.extend(
        {"source": "manual.pdf", "source_url": "https://example.test", "content": p} for p in passages
    )


def as_context(passage):
    return f"Source Document: manual.pdf\nSource Website: https://example.test\nContent: {passage}"


class CollectSamplesTest(unittest.TestCase):
    def collect(self, ask, *questions):
        rows = [{"question": q, "ground_truth": f"truth {q}"} for q in questions]
        return collect_samples(pd.DataFrame(rows), ask=ask)

    def test_contexts_are_what_the_assistant_retrieved(self):
        def ask(question):
            retrieve(f"{question} first", f"{question} second")
            retrieve(f"{question} first")  # a repeated search returns the same passage
            return f"answer {question}"

        samples, failures = self.collect(ask, "a", "b")
        self.assertEqual(failures, [])
        self.assertEqual(samples[0]["contexts"], [as_context("a first"), as_context("a second")])
        self.assertEqual(samples[1], {
            "question": "b",
            "answer": "answer b",
            "contexts": [as_context("b first"), as_context("b second")],
            "ground_truth": "truth b",
        })

    def test_one_failure_does_not_lose_the_other_questions(self):
        def ask(question):
            retrieve(f"{question} passage")
            if question == "bad":
                raise RuntimeError("503 UNAVAILABLE")
            return "ok"

        samples, failures = self.collect(ask, "good", "bad", "also good")
        self.assertEqual([s["question"] for s in samples], ["good", "also good"])
        self.assertEqual(samples[1]["contexts"], [as_context("also good passage")])
        self.assertEqual(failures, [("bad", "503 UNAVAILABLE")])

    def test_missed_search_is_still_scored(self):
        samples, _ = self.collect(lambda question: "a guess", "a")
        self.assertEqual(samples[0]["contexts"], [NO_CONTEXT])


if __name__ == "__main__":
    unittest.main()
