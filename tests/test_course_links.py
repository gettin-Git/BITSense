import json
import os
import tempfile
import unittest
from unittest import mock

from course_links import CourseLinks, find_codes, load_course_links

FOLDERS = {"pyqs": "https://drive/pyqs", "handouts": "https://drive/handouts", "grade_cutoffs": "https://drive/cutoffs"}

CATALOG = {
    "folders": FOLDERS,
    "pyq_folders": [
        {"section": "3-1 CDCs", "title": "OS", "url": "https://drive/os"},
        {"section": "3-2 CDCs", "title": "CC", "url": "https://drive/cc"},
        {"section": "3-2 CDCs", "title": "CN", "url": "https://drive/cn"},
        {"section": "Electives", "title": "Cloud Computing (CC)", "url": "https://drive/cloud"},
        {"section": "Electives", "title": "Machine Learning (ML)", "url": "https://drive/ml"},
        {"section": "ME CDC", "title": "Advanced Operating Systems CS G623", "url": "https://drive/aos"},
    ],
    "handouts": [
        {"semester": "Sem 1 25-26", "title": "CS F372 - Operating Systems - [A Prof].pdf", "url": "https://drive/os-25-1"},
        {"semester": "Sem 1 26-27", "title": "CS F372 - Operating Systems - [B Prof].pdf", "url": "https://drive/os-26-1"},
        {"semester": "Sem 2 25-26", "title": "CS F372 - Operating Systems - [C Prof].pdf", "url": "https://drive/os-25-2"},
        {"semester": "Sem 2 25-26", "title": "CS F363 - Compiler Construction - [D Prof].pdf", "url": "https://drive/cc-h"},
        {"semester": "Sem 2 24-25", "title": "CS G527 - Cloud Computing - [E Prof].pdf", "url": "https://drive/cloud-h"},
        {"semester": "Sem 2 25-26", "title": "CS F303 - Computer Networks - [F Prof].pdf", "url": "https://drive/cn-new"},
        {"semester": "Sem 2 21-22", "title": "CSF303_2_21-22.pdf", "url": "https://drive/cn-old"},
        {"semester": "Sem 1 26-27", "title": "BITS F464 - Machine Learning - [G Prof].pdf", "url": "https://drive/ml-h"},
        {"semester": "Sem 1 26-27", "title": "BITS F445 - Neural Networks and Applications - [H Prof].pdf", "url": "https://drive/nna"},
        {"semester": "Sem 2 25-26", "title": "BITS F312 - Neural Networks and Fuzzy Logic - [H Prof].pdf", "url": "https://drive/nnfl"},
    ],
    "grade_cutoffs": [
        {"semester": "Sem 1 25-26", "title": "Grade Cutoffs Semester 1 2025-26", "url": "https://drive/cut-25-1",
         "courses": ["Operating Systems", "Theory of Computation"]},
        {"semester": "Sem 2 25-26", "title": "Grade Cutoffs Semester 2 2025-26", "url": "https://drive/cut-25-2",
         "courses": ["Compiler Construction", "Computer Networks"]},
    ],
}


class CourseLinksTest(unittest.TestCase):
    def setUp(self):
        self.links = CourseLinks(CATALOG)

    def test_abbreviation_finds_folder_handouts_and_cutoffs(self):
        answer = self.links.answer("OS")
        for url in ("https://drive/os", "https://drive/os-26-1", "https://drive/os-25-2", "https://drive/os-25-1",
                    "https://drive/cut-25-1"):
            self.assertIn(url, answer)
        # "Operating Systems" must not drag in Advanced Operating Systems.
        self.assertNotIn("https://drive/aos", answer)
        self.assertNotIn("closest matches", answer)

    def test_code_and_full_name_and_noise_words_find_the_same_course(self):
        expected = self.links.answer("OS").split("\n", 1)[1]
        for query in ("CS F372", "csf372", "Operating Systems", "operating systems pyqs", "grading for OS"):
            self.assertEqual(self.links.answer(query).split("\n", 1)[1], expected, query)

    def test_handouts_are_newest_first(self):
        answer = self.links.answer("OS")
        positions = [answer.index(u) for u in ("https://drive/os-26-1", "https://drive/os-25-2", "https://drive/os-25-1")]
        self.assertEqual(positions, sorted(positions))

    def test_full_name_does_not_pull_in_another_course_with_the_same_abbreviation(self):
        answer = self.links.answer("compiler construction")
        self.assertIn("https://drive/cc", answer)
        self.assertIn("https://drive/cc-h", answer)
        self.assertNotIn("https://drive/cloud", answer)
        answer = self.links.answer("cloud computing")
        self.assertIn("https://drive/cloud", answer)
        self.assertNotIn("https://drive/cc\n", answer + "\n")
        self.assertNotIn("https://drive/cc-h", answer)

    def test_ambiguous_abbreviation_returns_every_course_it_names(self):
        answer = self.links.answer("CC")
        for url in ("https://drive/cc", "https://drive/cc-h", "https://drive/cloud", "https://drive/cloud-h"):
            self.assertIn(url, answer)

    def test_elective_abbreviation_from_folder_title_finds_handouts(self):
        answer = self.links.answer("ML")
        self.assertIn("https://drive/ml", answer)
        self.assertIn("https://drive/ml-h", answer)

    def test_handout_with_a_messy_file_name_is_found_by_its_code(self):
        answer = self.links.answer("computer networks")
        self.assertIn("https://drive/cn-old", answer)
        self.assertIn("https://drive/cn", answer)

    def test_partial_match_is_labelled(self):
        answer = self.links.answer("neural networks")
        self.assertIn("closest matches", answer)
        self.assertIn("https://drive/nna", answer)
        self.assertIn("https://drive/nnfl", answer)

    def test_no_match_lists_the_root_folders(self):
        answer = self.links.answer("underwater basket weaving")
        self.assertIn("No course", answer)
        for url in FOLDERS.values():
            self.assertIn(url, answer)

    def test_find_codes_reads_loose_spellings(self):
        self.assertEqual(find_codes("CSF303_2_21-22.pdf"), {"CS F303"})
        self.assertEqual(find_codes("HCI_Course_Handout_BITS_F 364_2021-22.pdf"), {"BITS F364"})
        self.assertEqual(find_codes("NetProg_IS_F462 .pdf"), {"IS F462"})
        self.assertEqual(find_codes("CS G523 CS F424 COURSE HANDOUT.pdf"), {"CS G523", "CS F424"})
        self.assertEqual(find_codes("QIC-2022-Handout.pdf"), set())


class LoadAndToolTest(unittest.TestCase):
    def test_reloads_when_the_file_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "links.json")
            with open(path, "w", encoding="utf8") as f:
                json.dump({"folders": FOLDERS, "pyq_folders": [], "handouts": [], "grade_cutoffs": []}, f)
            self.assertIn("No course", load_course_links(path).answer("OS"))
            with open(path, "w", encoding="utf8") as f:
                json.dump(CATALOG, f)
            os.utime(path, (os.path.getmtime(path) + 5,) * 2)
            self.assertIn("https://drive/os", load_course_links(path).answer("OS"))

    def test_tool_reports_a_missing_file(self):
        import tools
        with mock.patch.object(tools, "COURSE_LINKS_JSON", os.path.join(tempfile.gettempdir(), "missing-links.json")):
            self.assertIn("missing", tools.CourseLinksTool()._run(course="OS"))


if __name__ == "__main__":
    unittest.main()
