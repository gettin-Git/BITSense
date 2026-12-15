"""The student SQL tool runs SQL written by an LLM, so it must only ever see student_records."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("GOOGLE_API_KEY", "not-used-by-these-tests")

import tools


class StudentDataToolTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name.replace("\\", "/")
        self.csv = f"{self.folder}/student_records.csv"
        self.secret = f"{self.folder}/secret.txt"
        with open(self.csv, "w") as f:
            f.write("id,major,last_updated\n1,CS,2026-01-01\n2,CS,2026-01-02\n3,EEE,2026-01-03\n")
        with open(self.secret, "w") as f:
            f.write("TOP-SECRET")
        patcher = mock.patch.object(tools, "STUDENT_RECORDS_CSV", self.csv)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_sql(self, sql):
        return tools.StudentDataTool()._run(sql)

    def test_normal_queries_work(self):
        self.assertIn("2", self.run_sql("SELECT COUNT(*) FROM student_records WHERE major = 'CS'"))
        self.assertIn("EEE", self.run_sql("WITH m AS (SELECT major FROM student_records) SELECT * FROM m"))

    def test_column_names_containing_keywords_are_allowed(self):
        self.assertIn("2026-01-03", self.run_sql("SELECT last_updated FROM student_records"))

    def test_cannot_read_files(self):
        for sql in (
            f"SELECT content FROM read_text('{self.secret}')",
            f"SELECT * FROM read_csv('{self.secret}', header = false)",
            f"SELECT * FROM '{self.csv}'",
            f"SELECT * FROM glob('{self.folder}/*')",
            f"SELECT * FROM student_records UNION ALL SELECT 1, content, NULL FROM read_text('{self.secret}')",
        ):
            with self.subTest(sql=sql):
                result = self.run_sql(sql)
                self.assertIn("Error", result)
                self.assertNotIn("TOP-SECRET", result)

    def test_cannot_write_files(self):
        target = f"{self.folder}/written.csv"
        self.assertIn("Error", self.run_sql(f"COPY (SELECT 1) TO '{target}'"))
        self.assertIn("Error", self.run_sql(f"ATTACH '{self.folder}/new.db'"))
        self.assertEqual(sorted(os.listdir(self.folder)), ["secret.txt", "student_records.csv"])

    def test_only_one_select_is_accepted(self):
        for sql in (
            "DROP TABLE student_records",
            "SET enable_external_access = true",
            "INSTALL httpfs",
            "SELECT 1; SELECT 2",
            f"SELECT 1; COPY (SELECT 1) TO '{self.folder}/written.csv'",
            "",
        ):
            with self.subTest(sql=sql):
                self.assertIn("Only a single SELECT", self.run_sql(sql))


if __name__ == "__main__":
    unittest.main()
