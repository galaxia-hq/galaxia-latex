"""What the LaTeX editor's tests share: the app's folder (its app.toml), its backend against the fake Galaxia (`faked`),
a git project to open, and a LaTeX build's log to read. Galaxia's own, and its galaxia_app, imported first; its own
modules by their package's name (galaxia_latex): run from the app's folder (`python -m unittest discover -s tests`)
with Galaxia installed, or anywhere after `pip install -e .`."""
import os
import socket
import subprocess

import application_layer.testing  # noqa: F401 - Galaxia's (and its galaxia_app) first
from galaxia_app.testing import FakeGalaxia

from galaxia_latex.backend import setup

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # its app.toml: what it may call


def faked(test, **kw):
    """Its backend's setup(galaxia) given a fake Galaxia's object, as its program gives it connect()'s -- the fake closed,
    then its Latex, as the test ends -> (the fake, its Latex: what setup made)."""
    made = []
    fake = FakeGalaxia(lambda galaxia: made.append(setup(galaxia)), folder=APP, **kw)
    test.addCleanup(made[0].close)
    test.addCleanup(fake.close)
    return fake, made[0]


GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}


def git(cwd, *args):
    subprocess.run(["git", "-C", cwd, *args], check=True, capture_output=True, env={**os.environ, **GIT_ENV})


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def project(root: str) -> tuple:
    """A git project at root/proj, with src/plot.py (which writes out.svg) committed: (repo, plot)."""
    repo = os.path.join(root, "proj")
    os.makedirs(os.path.join(repo, "src"))
    plot = os.path.join(repo, "src", "plot.py")
    with open(plot, "w") as fh:
        fh.write("import sys\nprint('drawing', sys.argv[1:])\nopen('out.svg', 'w').write('<svg xmlns=\"http://www.w3.org/2000/svg\"/>')\n")
    git(repo, "init", "-q")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "init")
    return repo, plot


def tex_cut(log: str) -> str:
    """A log's lines cut at 79 bytes, as TeX writes them (max_print_line) -- but its first, which it writes whole."""
    head, *rest = log.split("\n")
    return "\n".join([head] + [ln[i:i + 79] for ln in rest for i in range(0, max(len(ln), 1), 79)])


#: A LaTeX log as pdfTeX writes one (cut at 79 bytes): files opened "(" and closed ")", a "(" that is no file's, an
#: error in an \input file whose name is cut in two, LaTeX's own error, warnings (one cut), a bad box showing a "(" of
#: its text, an emergency stop.
CHAPTER = "./chapters/a-chapter-with-a-name-long-enough-that-tex-has-to-cut-it-in-two-places.tex"
LOG = tex_cut("""This is pdfTeX, Version 3.141592653-2.6-1.40.26 (TeX Live 2025) (preloaded format=pdflatex)
**main.tex
(./main.tex
LaTeX2e <2024-11-01> patch level 2
(/usr/local/texlive/2025/texmf-dist/tex/latex/base/article.cls
Document Class: article 2024/06/29 v1.4n Standard LaTeX document class
(/usr/local/texlive/2025/texmf-dist/tex/latex/base/size10.clo))
LaTeX Font Info:    External font `cmex10' loaded for size
(Font)              <7> on input line 4.

LaTeX Warning: Citation `nobody' on page 1 undefined on input line 4.

(CHAPTER
! Undefined control sequence.
l.3 \\alsobad
            
The control sequence at the end of the top line
of your error message was never \\def'ed. If you have
misspelled it (e.g., `\\hobx'), type `I' and the correct
spelling (e.g., `I\\hbox'). Otherwise just continue,
and I'll forget about whatever was undefined.

)

! LaTeX Error: There's no line here to end.

See the LaTeX manual or LaTeX Companion for explanation.
Type  H <return>  for immediate help.
 ...                                              
                                                  
l.7 \\caption{Two}\\\\
                    
Your command was ignored.

Package natbib Warning: Citation `li2024agents' on page 1 undefined on input line 9.


Package rerunfilecheck Warning: File `main.out' has changed.
(rerunfilecheck)                Rerun to get outlines right
(rerunfilecheck)                or use package `bookmark'.

Overfull \\hbox (191.0915pt too wide) in paragraph at lines 11--12
\\OT1/cmr/m/n/10 This line is far too wide (so it overflows
 []


LaTeX Warning: There were undefined references.

! Emergency stop.
<*> main.tex
            
*** (job aborted, no legal \\end found)
""".replace("CHAPTER", CHAPTER))
