import json
import unittest
from unittest import mock

from fastapi.testclient import TestClient

import main
from tasks import MAX_HISTORY_MESSAGES, MAX_MESSAGE_CHARS, describe_query, format_history


class DescribeQueryTest(unittest.TestCase):
    def test_without_history_the_prompt_is_unchanged(self):
        description = describe_query("what are the mess timings?")
        self.assertTrue(description.startswith('Address the following user query comprehensively:\n"what are the mess timings?"'))
        self.assertNotIn("conversation", description)
        self.assertIn("1. Analyze the query", description)

    def test_follow_up_gets_the_conversation_and_is_told_to_resolve_it(self):
        history = [{"role": "user", "content": "how is OS graded?"},
                   {"role": "assistant", "content": "See the newest OS handout:\nhttps://drive/os"}]
        description = describe_query("what about DSA?", history)
        self.assertIn("User: how is OS graded?\nAssistant: See the newest OS handout: https://drive/os", description)
        self.assertIn('Address the user\'s new message comprehensively:\n"what about DSA?"', description)
        self.assertIn("1. If the new message refers back to the conversation", description)
        self.assertIn("2. Analyze the query", description)

    def test_only_the_latest_messages_are_kept(self):
        history = [{"role": "user", "content": f"message {i}"} for i in range(10)]
        lines = format_history(history).splitlines()
        self.assertEqual(len(lines), MAX_HISTORY_MESSAGES)
        self.assertEqual(lines[-1], "User: message 9")
        self.assertNotIn("message 3", format_history(history))

    def test_long_messages_are_cut_and_empty_ones_dropped(self):
        history = [{"role": "assistant", "content": "x" * (MAX_MESSAGE_CHARS + 500)},
                   {"role": "user", "content": "   "}]
        lines = format_history(history).splitlines()
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].endswith("x …"))
        self.assertEqual(len(lines[0]), len("Assistant: ") + MAX_MESSAGE_CHARS + 2)


class ApiHistoryTest(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def fake_run_query(query, history=None):
            self.calls.append((query, history))
            return "answer"

        patcher = mock.patch.object(main, "run_query", fake_run_query)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(main.app)

    def test_chat_passes_history_through(self):
        history = [{"role": "user", "content": "how is OS graded?"}, {"role": "assistant", "content": "handout"}]
        response = self.client.post("/chat", json={"query": "what about DSA?", "history": history})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.calls, [("what about DSA?", history)])

    def test_history_is_optional(self):
        self.assertEqual(self.client.post("/chat", json={"query": "hi"}).status_code, 200)
        self.assertEqual(self.calls, [("hi", [])])

    def test_stream_passes_history_through(self):
        history = [{"role": "user", "content": "night canteen timings?"}]
        response = self.client.post("/chat_stream", json={"query": "and the mess?", "history": history})
        events = [json.loads(line) for line in response.text.splitlines() if line]
        self.assertEqual(events[-1]["type"], "result")
        self.assertEqual(self.calls, [("and the mess?", history)])

    def test_unknown_roles_are_rejected(self):
        response = self.client.post("/chat", json={"query": "hi", "history": [{"role": "system", "content": "x"}]})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
