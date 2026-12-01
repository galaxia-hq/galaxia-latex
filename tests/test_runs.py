"""The LaTeX editor's preview, its run logic alone (runs.py, texlog.py, tex.py): a project's place (its repository, its
checkout), a command run in the checkout and what it makes, SyncTeX between a source line and the PDF, and a LaTeX
build's problems read from its log."""
import json
import os
import queue
import shutil
import subprocess
import tempfile
import time
import unittest
import urllib.request
from unittest import mock

from latexhome import CHAPTER, LOG, free_port, git, project  # noqa: F401 - (Galaxia's first)

from galaxia_latex import runs as R
from galaxia_latex import texlog as T


class RunsBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.realpath(self.tmp.name)
        self.repo, self.plot = project(self.root)
        self.told = queue.Queue()
        self.runs = R.Runs(lambda run, name, value: self.told.put((name, value)), env=lambda: dict(os.environ))
        self.addCleanup(self.runs.close)

    def run_now(self, command, show="", file=None, by="", wait=20):
        r = self.runs.start(self.repo, self.repo, command, show, file, by)
        self.runs.wait(r, wait)
        return r

    def tex(self, rel, text):
        p = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as fh:
            fh.write(text)
        return p


class PlaceTest(RunsBase):
    def test_a_worktree_shares_its_repository_and_runs_in_its_own_checkout(self):
        self.assertEqual(R.place(self.plot), (self.repo, self.repo))
        wt = os.path.join(self.root, "proj-worktrees", "b")
        git(self.repo, "worktree", "add", "-q", "-b", "b", wt)
        self.assertEqual(R.place(os.path.join(wt, "src", "plot.py")), (self.repo, wt))
        plain = os.path.join(self.root, "plain")
        os.makedirs(plain)
        self.assertEqual(R.place(plain), (plain, plain))
        with self.assertRaises(R.PreviewError):
            R.place(os.path.join(plain, "nowhere", "x.py"))

    def test_the_file_open_is_named_in_the_checkout_quoted_for_the_shell(self):
        spaced = os.path.join(self.repo, "my file.py")
        self.assertEqual(R.expand("python3 {file} > {stem}.txt", spaced, self.repo, quote=True),
                         "python3 'my file.py' > 'my file'.txt")
        self.assertEqual(R.expand("{dir}/{name} {stem}.pdf", self.plot, self.repo), "src/plot.py src/plot.pdf")
        self.assertEqual(R.expand("make", None, self.repo), "make")
        with self.assertRaisesRegex(R.PreviewError, "open a file first"):
            R.expand("python3 {file}", None, self.repo)
        with self.assertRaises(R.PreviewError):
            R.expand("{file}", "/etc/hosts", self.repo)

    def test_a_guess_by_the_file_open_else_by_the_project(self):
        self.assertEqual(R.guess(self.plot, self.repo), {"command": "python3 {file}", "show": ""})
        paper = self.tex("paper/paper.tex", "\\documentclass{article}\n\\begin{document}\nHi\n\\end{document}\n")
        self.assertEqual(R.guess(paper, self.repo), {"command": "latexmk -pdf -synctex=1 -cd -file-line-error "
                                                                "-interaction=nonstopmode "
                                                                "paper/paper.tex", "show": "paper/paper.pdf"})
        self.assertEqual(R.guess("/x/index.html", self.repo), {"command": "", "show": "{file}"})
        with open(os.path.join(self.repo, "package.json"), "w") as fh:
            json.dump({"scripts": {"dev": "vite"}}, fh)
        self.assertEqual(R.guess("/x/App.jsx", self.repo), {"command": "npm run dev", "show": "http://localhost:5173"})
        self.assertEqual(R.guess(None, os.path.join(self.repo, "src")), {"command": "", "show": ""})

    def test_latex_s_guess_builds_the_document_s_main_file_whichever_of_its_files_is_open(self):
        doc = "\\documentclass{article}\n\\begin{document}\n%s\n\\end{document}\n"
        main = self.tex("paper/main.tex", doc % "\\input{intro}\n\\include{sections/method}")
        intro = self.tex("paper/intro.tex", "\\section{Intro}\n% \\documentclass in a comment is not one\n")
        method = self.tex("paper/sections/method.tex", "\\section{Method}\n")
        notes = self.tex("paper/notes.tex", "Loose notes, in no document.\n")
        for f in (main, intro, method, notes):
            self.assertEqual(R.tex_main(f, self.repo), main, f)
        want = {"command": "latexmk -pdf -synctex=1 -cd -file-line-error -interaction=nonstopmode paper/main.tex",
                "show": "paper/main.pdf"}
        self.assertEqual(R.guess(method, self.repo), want)
        self.assertEqual(R.guess(None, self.repo, os.path.join(self.repo, "paper")), want)
        slides = self.tex("paper/slides.tex", doc % "\\input{talk}")
        talk = self.tex("paper/talk.tex", "\\begin{frame}Hi\\end{frame}\n")
        self.assertEqual(R.tex_main(slides, self.repo), slides)
        self.assertEqual(R.tex_main(talk, self.repo), slides)
        fig = self.tex("paper/figs/plot.tex", "% !TeX root = ../slides.tex\n\\begin{tikzpicture}\\end{tikzpicture}\n")
        self.assertEqual(R.tex_main(fig, self.repo), slides)
        self.tex("paper/figs/plot.tex", "%!TEX root=/etc/hosts\n")
        self.assertEqual(R.tex_main(fig, self.repo), main)
        lone = self.tex("other/lone.tex", "\\section{Alone}\n")
        self.assertIsNone(R.tex_main(lone, self.repo))
        spaced = self.tex("my paper/a b.tex", doc % "Hi")
        self.assertEqual(R.guess(spaced, self.repo)["command"].split(" ", 6)[-1], "'my paper/a b.tex'")


class RunTest(RunsBase):
    def test_a_command_runs_in_the_checkout_and_shows_the_file_it_made(self):
        r = self.run_now("python3 {file} --fast", "out.svg", self.plot)
        self.assertEqual((r.state, r.code), ("done", 0))
        self.assertIn("drawing ['--fast']", r.text())
        shows = r.view()["shows"]
        self.assertEqual((shows["rel"], shows["kind"], shows["exists"]), ("out.svg", "svg", True))
        seen = []
        while not seen or seen[-1][0] != "ended":                       # told a moment after it is over
            seen.append(self.told.get(timeout=10))
        self.assertEqual(seen[0][0], "run")
        self.assertEqual(seen[-1], ("ended", r.view()))
        self.assertIn("drawing", "".join(v["text"] for n, v in seen if n == "out"))
        body, kind = self.runs.file(self.runs.token(self.repo), "out.svg")
        self.assertEqual(kind, "image/svg+xml; charset=utf-8")
        with self.assertRaises(PermissionError):
            self.runs.file(self.runs.token(self.repo), "../elsewhere/secret.txt")
        with self.assertRaises(FileNotFoundError):
            self.runs.file("0" * 16, "out.svg")

    def test_a_failure_says_its_exit_code(self):
        r = self.run_now("echo half; exit 3")
        self.assertEqual((r.state, r.code, r.text()), ("failed", 3, "half\n"))

    def test_a_run_is_told_the_file_open_and_its_checkout(self):
        r = self.run_now('echo "$GALAXIA_PREVIEW_FILE|$GALAXIA_PREVIEW_CHECKOUT"', file=self.plot)
        self.assertEqual((r.state, r.text()), ("done", f"{self.plot}|{self.repo}\n"))

    def test_closed_it_waits_for_a_run_s_end_to_be_told(self):
        """A run over, its `ended` may still be being told -- a host writes it in the home -- when the Editor is closed:
        `close` waits for it, so nothing of a run comes after (a test's home removed, the platform stopped)."""
        heard = []

        def tell(run, name, value):
            if name == "ended":
                time.sleep(0.5)
                heard.append(name)
        runs = R.Runs(tell, env=lambda: dict(os.environ))
        r = runs.start(self.repo, self.repo, "true", "", None, "")
        runs.wait(r, 20)                                    # over: its end not told yet
        runs.close()
        self.assertEqual(heard, ["ended"])

    def test_a_long_command_is_stopped_and_a_new_run_stops_the_one_before(self):
        with mock.patch.object(R, "TIMEOUT", 0.5):
            r = self.run_now("sleep 30", wait=8)
        self.assertEqual(r.state, "timed out")
        first = self.runs.start(self.repo, self.repo, "sleep 30", "", None, "")
        second = self.run_now("echo next")
        self.assertEqual((first.state, second.state), ("stopped", "done"))

    def test_a_server_is_ready_once_its_url_answers_and_is_stopped_with_what_it_started(self):
        port = free_port()
        r = self.runs.start(self.repo, self.repo, f"sh -c 'sleep 0.5; exec python3 -m http.server {port} --bind 127.0.0.1'",
                            f"http://127.0.0.1:{port}/", None, "")
        self.runs.wait(r, 20)
        self.assertEqual(r.state, "ready")
        self.assertTrue(r.view()["server"])
        self.assertEqual([x.id for x in self.runs.servers()], [r.id])
        self.runs.end(self.repo, "stopped")
        self.assertEqual(r.state, "stopped")
        with self.assertRaises(OSError):
            urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2).close()

    def test_nothing_to_run_shows_what_it_shows_as_it_is(self):
        r = self.run_now("", "src/plot.py")
        self.assertEqual((r.state, r.view()["shows"]["kind"]), ("done", "text"))
        with self.assertRaises(R.PreviewError):
            self.runs.start(self.repo, self.repo, "", "../elsewhere.html", None, "")

    def test_a_run_is_not_given_the_agent_session_it_was_started_from(self):
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "x", "GALAXIA_AGENT": "y",
                                          "GALAXIA_PLATFORM": "http://127.0.0.1:1", "KEEP_ME": "1",
                                          "ANTHROPIC_BASE_URL": "http://127.0.0.1:4122/h/live"}):
            env = R.run_env()
        self.assertNotIn("CLAUDE_CODE_SESSION_ID", env)
        self.assertNotIn("GALAXIA_AGENT", env)                 # an agent's
        self.assertNotIn("GALAXIA_PLATFORM", env)
        self.assertNotIn("ANTHROPIC_BASE_URL", env)
        self.assertEqual(env["KEEP_ME"], "1")


class SyncTeXTest(RunsBase):
    def test_a_line_to_its_place_in_the_pdf_and_back(self):
        if not (shutil.which("pdflatex") and shutil.which("synctex")):
            self.skipTest("no pdflatex and synctex here")
        tex = os.path.join(self.repo, "paper.tex")
        with open(tex, "w") as fh:
            fh.write("\\documentclass{article}\n\\begin{document}\nFirst page.\n\\newpage\nSecond page, its own line.\n\\end{document}\n")
        subprocess.run(["pdflatex", "-synctex=1", "-interaction=nonstopmode", "paper.tex"], cwd=self.repo,
                       capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
        there = R.synctex(self.repo, {"pdf": "paper.pdf", "mode": "forward", "file": tex, "line": 5})
        self.assertTrue(there["ok"], there)
        self.assertEqual(there["page"], 2)
        back = R.synctex(self.repo, {"pdf": "paper.pdf", "page": 2, "x": there["h"] + 5, "y": there["v"] - 2})
        self.assertEqual((back["ok"], back["file"], back["line"]), (True, "paper.tex", 5))
        os.remove(os.path.join(self.repo, "paper.synctex.gz"))
        self.assertEqual(R.synctex(self.repo, {"pdf": "paper.pdf", "page": 1, "x": 100, "y": 100}),
                         {"ok": False, "reason": "no-synctex"})
        with self.assertRaises(R.PreviewError):
            R.synctex(self.repo, {"pdf": "../elsewhere.pdf", "page": 1, "x": 1, "y": 1})


class TexLogTest(unittest.TestCase):
    def test_each_problem_at_its_file_and_line_cut_lines_joined_the_files_open_followed(self):
        got = [(p["level"], p["file"], p["line"], p["message"], p["token"]) for p in T.parse(LOG.encode())]
        chapter = CHAPTER
        self.assertIn(f"\n({CHAPTER[:78]}\n{CHAPTER[78:]}\n", LOG)              # its name cut, as TeX does
        self.assertIn("on input li\nne 9.\n", LOG)
        self.assertEqual(got, [
            ("warning", "./main.tex", 4, "Citation `nobody' on page 1 undefined", "nobody"),
            ("error", chapter, 3, "Undefined control sequence \\alsobad", "\\alsobad"),
            ("error", "./main.tex", 7, "There's no line here to end.", None),
            ("warning", "./main.tex", 9, "natbib: Citation `li2024agents' on page 1 undefined", "li2024agents"),
            ("warning", "./main.tex", None, "rerunfilecheck: File `main.out' has changed. Rerun to get outlines right "
                                            "or use package `bookmark'.", None),
            ("box", "./main.tex", 11, "Overfull \\hbox (191.0915pt too wide)", None),
            ("warning", "./main.tex", None, "There were undefined references.", None),
            ("error", "./main.tex", None, "Emergency stop.", None),
        ])
        error = T.parse(LOG.encode())[1]
        self.assertEqual(error["log"][:2], ["! Undefined control sequence.", "l.3 \\alsobad"])
        self.assertEqual(error["log"][-1], "and I'll forget about whatever was undefined.")

    def test_file_line_error_s_form_and_a_log_not_cut(self):
        log = ("This is pdfTeX\n(./main.tex (./sec/one.tex\n./sec/one.tex:2: Undefined control sequence.\nl.2 \\foo\n"
               "         \n\n) " + "x" * 120 + "\n./main.tex:9: LaTeX Error: Environment tabularx undefined.\n\n"
               "See the LaTeX manual or LaTeX Companion for explanation.\nl.9 \\begin{tabularx}\n\n)\n")
        got = [(p["file"], p["line"], p["message"]) for p in T.parse(log.encode())]
        self.assertEqual(got, [("./sec/one.tex", 2, "Undefined control sequence \\foo"),
                               ("./main.tex", 9, "Environment tabularx undefined.")])


class ProblemsTest(RunsBase):
    """A run showing a PDF reads TeX's log beside it: its problems, each file found in the checkout."""

    def build(self, code=1, log=LOG):
        self.tex("paper/" + CHAPTER[2:], "Text\n\n\\alsobad\n")
        main = self.tex("paper/main.tex", "\\documentclass{article}\n")
        self.tex("fixture.log", log)
        return self.run_now(f"cp fixture.log paper/main.log && touch paper/main.pdf && exit {code}", "paper/main.pdf", main)

    def test_a_build_s_problems_with_their_files_in_the_checkout(self):
        r = self.build()
        p = r.view()["problems"]
        self.assertEqual((p["log"], p["fresh"]), ("paper/main.log", True))
        first = {x["message"]: x for x in p["list"]}["Undefined control sequence \\alsobad"]
        self.assertEqual(first["rel"], "paper/" + CHAPTER[2:])
        self.assertEqual(first["path"], os.path.join(self.repo, first["rel"]))
        said = R.said_problems(p)
        self.assertEqual((said["errors"], said["warnings"], said["bad_boxes"]), (3, 4, 1))
        self.assertEqual(said["list"][0], f"{first['rel']}:3: error: Undefined control sequence \\alsobad")
        self.assertIn("paper/main.tex:9: warning: natbib: Citation `li2024agents' on page 1 undefined", said["list"])

    def test_no_log_none_of_tex_s_and_a_failed_run_s_old_log(self):
        self.assertNotIn("problems", self.run_now("touch out.pdf", "out.pdf").view())
        self.assertNotIn("problems", self.build(log="not a TeX log\n").view())
        self.build()
        os.utime(os.path.join(self.repo, "paper", "main.log"), (time.time() - 60, time.time() - 60))
        r = self.run_now("exit 127", "paper/main.pdf")                   # its command did not run TeX: not its log
        self.assertNotIn("problems", r.view())
        r = self.run_now("latexmk() { exit 12; }; latexmk", "paper/main.pdf")   # latexmk with nothing to rebuild
        self.assertEqual(r.view()["problems"]["fresh"], False)

    def test_a_real_build_of_a_broken_document(self):
        if not shutil.which("latexmk"):
            self.skipTest("no latexmk here")
        main = self.tex("paper/main.tex", "\\documentclass{article}\n\\begin{document}\nHi \\cite{x}.\n"
                                          "\\input{sec/one}\n\\badmacro\n\\end{document}\n")
        self.tex("paper/sec/one.tex", "\\section{One}\n\\alsobad\n")
        command = R.guess(main, self.repo)["command"]
        r = self.run_now(command, "paper/main.pdf", main, wait=120)
        self.assertEqual(r.state, "failed")
        got = [(x["level"], x["rel"], x["line"], x["message"]) for x in r.view()["problems"]["list"]]
        self.assertIn(("error", "paper/sec/one.tex", 2, "Undefined control sequence \\alsobad"), got)
        self.assertIn(("error", "paper/main.tex", 5, "Undefined control sequence \\badmacro"), got)
        self.assertIn(("warning", "paper/main.tex", 3, "Citation `x' on page 1 undefined"), got)


if __name__ == "__main__":
    unittest.main()
