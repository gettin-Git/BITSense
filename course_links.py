"""Find ASCII Drive links for a course: its past-paper (PYQ) folder, its handouts and the
unofficial grade-cutoff sheets that list it.

The links live in data/course_links.json, a listing of the ASCII Archives Drive. They open
only for BITS Goa Google accounts. This module never fetches what is behind them: the bot
hands out links, and the handout itself is where a course's evaluation and grading are.
"""
import json
import os
import re

# Course codes look like "CS F372", "BITS F464", "MATH F211" or "CS G513". File names write
# them loosely ("CSF303_2_21-22", "CS_F211_DSA", "BITS_F 364"), so allow gaps and underscores.
CODE_RE = re.compile(r"(?<![A-Z])([A-Z]{2,5})[\s_]*([FG])[\s_]*(\d{3})(?!\d)")

# Abbreviations and other names students use for a course, with its code where it is
# unambiguous. CS F314 is left out: it has been used for two different courses.
# (full names, short forms, codes)
COURSE_ALIASES = [
    (["Operating Systems"], ["OS"], ["CS F372"]),
    (["Theory of Computation"], ["TOC"], ["CS F351"]),
    (["Computer Architecture"], ["CompArch"], ["CS F342"]),
    (["Principles of Programming Languages"], ["POPL"], ["CS F301"]),
    (["Database Systems"], ["DBMS", "DBS"], ["CS F212"]),
    (["Microprocessors and Interfacing"], ["MuP", "MPI"], ["CS F241"]),
    (["Data Structures and Algorithms"], ["DSA"], ["CS F211"]),
    (["Mathematics III", "Maths 3", "Math 3"], ["M3"], ["MATH F211"]),
    (["Object Oriented Programming"], ["OOP", "OOPS"], ["CS F213"]),
    (["Digital Design"], ["DD"], ["CS F215"]),
    (["Logic in Computer Science"], ["LCS", "LICS"], ["CS F214"]),
    (["Discrete Structures for Computer Science"], ["DISCO", "DSCS"], ["CS F222"]),
    (["Compiler Construction", "Compilers"], ["CC"], ["CS F363"]),
    (["Design and Analysis of Algorithms"], ["DAA"], ["CS F364"]),
    (["Computer Networks"], ["CN"], ["CS F303"]),
    (["Programming Languages and Compiler Construction"], ["PLCC"], ["CS F362"]),
    (["Software Engineering", "Sofware Engineering"], ["SE"], ["IS F341"]),
    (["Foundations of Data Structures and Algorithms", "Foundations of DSA"], ["FoDSA"], ["BITS F232"]),
    (["Applied Statistical Methods"], ["ASM"], ["MATH F432"]),
    (["Software Development for Portable Devices", "Software Dev for Portable Devices",
      "Software for Portable Devices"], ["SDPD"], []),
    (["Quantum Information and Computation", "Quantum Information and Computing"], ["QIC"], []),
    (["Introduction to Large Language Models", "Intro to Large Language Models"], ["LLM", "LLMs"], []),
    (["System Security", "Systems Security"], [], []),
    (["Internet of Things", "Internet of Things - Design and Developments"], ["IoT"], []),
    (["Generative Artificial Intelligence", "Generative AI"], ["GenAI"], []),
    (["Computational Neuroscience", "Computationalneuroscience"], ["CompNeuro"], []),
    (["Real Time Systems"], ["RTS"], []),
]

# Words people add around a course name ("OS pyqs", "grading for DSA") that are not part of it.
NOISE_WORDS = {
    "pyq", "pyqs", "past", "previous", "year", "years", "paper", "papers", "question", "questions",
    "exam", "exams", "midsem", "midsems", "compre", "compres", "quiz", "quizzes", "handout",
    "handouts", "grading", "grade", "grades", "cutoff", "cutoffs", "course", "courses", "link",
    "links", "evaluation", "scheme", "material", "materials", "drive", "ascii", "pdf", "notes",
    "please", "give", "show", "find", "what", "is", "are", "me",
}
# Ignored when checking whether a name contains every word of the query.
STOP_WORDS = {"and", "of", "the", "to", "in", "for", "a", "an", "intro", "introduction"}

MAX_HANDOUTS = 5


def normalize(text):
    text = text.lower().replace("&", " and ")
    return " ".join(re.findall(r"[a-z0-9]+", text))


def find_codes(text):
    return {f"{dept} {kind}{num}" for dept, kind, num in CODE_RE.findall(text.upper())}


def semester_key(label):
    """'Sem 1 26-27' -> (26, 1), so newer semesters sort higher."""
    match = re.search(r"Sem\s*(\d)\s*(\d{2})-\d{2}", label)
    return (int(match.group(2)), int(match.group(1))) if match else (0, 0)


def display_title(title):
    return re.sub(r"\.(pdf|docx?|txt)$", "", title.strip(), flags=re.IGNORECASE)


class _Group:
    def __init__(self, names, short, codes):
        self.names = {normalize(n) for n in names}
        self.short = {normalize(s) for s in short}
        self.codes = set(codes)


MANUAL_GROUPS = [_Group(*g) for g in COURSE_ALIASES]


class _Entry:
    """One link, with every name and code it should answer to."""

    def __init__(self, kind, label, url, names, codes=(), short=(), semester="", extra=None):
        self.kind, self.label, self.url, self.semester = kind, label, url, semester
        self.extra = extra or {}
        self.names = {n for n in (normalize(x) for x in names) if n}
        self.short = {n for n in (normalize(x) for x in short) if n}
        self.codes = set(codes)
        for group in MANUAL_GROUPS:
            # Match the entry's own name against a group's short forms (a folder may just be
            # called "OS"), but not the entry's short form: "Cloud Computing (CC)" is no
            # Compiler Construction.
            if group.names & self.names or group.short & self.names or group.codes & self.codes:
                self.names |= group.names
                self.short |= group.short
                self.codes |= group.codes

    def all_names(self):
        return self.names | self.short


def _contains_phrase(tokens, phrase):
    n = len(phrase)
    return any(tokens[i:i + n] == phrase for i in range(len(tokens) - n + 1))


def _name_from_groups(title):
    """For handouts whose file name has no usable course name, look for a known name in it."""
    tokens = normalize(title).split()
    for group in MANUAL_GROUPS:
        for name in sorted(group.names | group.short, key=len, reverse=True):
            if _contains_phrase(tokens, name.split()):
                return name
    return None


def _split_folder_title(title):
    """'Machine Learning (ML)' -> ('Machine Learning', ['ML'], set());
    'Network Security CS G513' -> ('Network Security', [], {'CS G513'})."""
    codes = find_codes(title)
    name = CODE_RE.sub("", title).strip()
    short = []
    match = re.match(r"^(.*?)\s*\(([^)]*)\)\s*$", name)
    if match:
        name = match.group(1).strip()
        short = [match.group(2).split("-")[0].strip()]
    return name, short, codes


class CourseLinks:
    def __init__(self, catalog):
        self.folders = catalog.get("folders", {})
        self.updated = catalog.get("updated", "")
        self.entries = []
        self.auto_groups = []  # from elective folder titles like "Machine Learning (ML)"

        for folder in catalog.get("pyq_folders", []):
            name, short, codes = _split_folder_title(folder["title"])
            if short:
                self.auto_groups.append(_Group([name], short, []))
            self.entries.append(_Entry("pyq", f"{folder['section']} / {folder['title']}", folder["url"],
                                       [name], codes, short))

        handouts = []
        names_by_code = {}
        for handout in catalog.get("handouts", []):
            title = display_title(handout["title"])
            codes = find_codes(title)
            parts = [p.strip() for p in title.split(" - ")]
            name = None
            if len(parts) >= 2 and find_codes(parts[0]):
                name = re.sub(r"\s*\[.*$", "", parts[1]).strip() or None
            instructor = re.search(r"\[([^\]]+)\]", title)
            handouts.append((handout, title, codes, name, instructor.group(1) if instructor else ""))
            if name:
                for code in codes:
                    names_by_code.setdefault(code, set()).add(normalize(name))

        for handout, title, codes, name, instructor in handouts:
            if not name:
                known = {n for code in codes for n in names_by_code.get(code, set())}
                name = known.pop() if len(known) == 1 else _name_from_groups(title)
            self.entries.append(_Entry("handout", title, handout["url"], [name] if name else [], codes,
                                       semester=handout["semester"], extra={"instructor": instructor}))

        for sheet in catalog.get("grade_cutoffs", []):
            for course in sheet.get("courses", []):
                self.entries.append(_Entry("cutoffs", sheet["title"], sheet["url"], [course],
                                           semester=sheet["semester"], extra={"course": course}))

    def _expand_query(self, query):
        codes = find_codes(query)
        text = CODE_RE.sub(" ", query.upper())
        words = [w for w in normalize(text).split() if w not in NOISE_WORDS]
        text = " ".join(words)
        phrases = {text} if text else set()
        for group in MANUAL_GROUPS + self.auto_groups:
            if text and (text in group.names or text in group.short):
                # Add full names and codes, not other short forms: "compiler construction" must
                # not pull in everything else that is also called "CC".
                phrases |= group.names
                codes |= group.codes
        return phrases, codes

    def search(self, query):
        phrases, codes = self._expand_query(query)
        exact, partial = [], []
        for entry in self.entries:
            names = entry.all_names()
            if codes & entry.codes or phrases & names:
                exact.append(entry)
                continue
            for phrase in phrases:
                words = set(phrase.split()) - STOP_WORDS
                if words and any(words <= set(name.split()) for name in names):
                    partial.append(entry)
                    break
        return (exact or partial), bool(exact)

    def answer(self, query):
        matches, exact = self.search(query)
        if not matches:
            return (f"No course in the ASCII Drive matched '{query}'. Try the course code (e.g. CS F372) "
                    "or its full name. You can also browse the folders directly:\n"
                    + self._root_links())

        lines = [f"ASCII Drive links for '{query}'" + ("" if exact else " (closest matches)") + ":"]
        pyqs = sorted({(e.label, e.url) for e in matches if e.kind == "pyq"})
        if pyqs:
            lines.append("\nPast papers (PYQ folders, organised by semester and instructor):")
            lines += [f"- {label}: {url}" for label, url in pyqs]

        handouts = sorted((e for e in matches if e.kind == "handout"),
                          key=lambda e: (semester_key(e.semester), e.label), reverse=True)
        if handouts:
            lines.append("\nCourse handouts, newest first (the handout lists the evaluation components, "
                         "their weightage and the grading policy):")
            lines += [f"- {e.semester}: {e.label}: {e.url}" for e in handouts[:MAX_HANDOUTS]]
            if len(handouts) > MAX_HANDOUTS:
                lines.append(f"- {len(handouts) - MAX_HANDOUTS} older handouts: {self.folders.get('handouts', '')}")

        cutoffs = sorted({(e.semester, e.label, e.url, e.extra["course"]) for e in matches if e.kind == "cutoffs"},
                         key=lambda c: semester_key(c[0]), reverse=True)
        if cutoffs:
            lines.append("\nGrade cutoffs (UNOFFICIAL, collected from students):")
            lines += [f"- {label} (lists {course}): {url}" for _, label, url, course in cutoffs]

        lines.append("\nThese links open only with a BITS Goa Google account.")
        return "\n".join(lines)

    def _root_links(self):
        labels = {"pyqs": "Past papers (PYQs)", "handouts": "Handouts, all semesters",
                  "grade_cutoffs": "Grade cutoffs (unofficial)"}
        return "\n".join(f"- {labels.get(k, k)}: {url}" for k, url in self.folders.items())


_cache = {}


def load_course_links(path):
    """Load the catalog, reloading it when the file changes."""
    mtime = os.path.getmtime(path)
    if _cache.get("key") != (path, mtime):
        with open(path, encoding="utf8") as f:
            _cache["value"] = CourseLinks(json.load(f))
        _cache["key"] = (path, mtime)
    return _cache["value"]
