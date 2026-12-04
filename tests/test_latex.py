"""The LaTeX editor app (app.toml, backend.py): set up as the Browser and DocWriter are -- one per LaTeX editor started,
on a folder, its tools its attached actor's -- its panel and its routes over Galaxia's files shared live
(galaxia-fileedit, whose own tests are that library's), and each git project's preview beside the file -- the command
its Execute runs in the checkout of the file open, and what it makes -- kept as its events (each project's by its
repository, shared by the gatherer's LaTeX editors), set by the user (its panel) or an agent (its tools; from its shell,
`galaxia apps call latex_preview_<...>`), an agent's command run only once the user lets it; its runs told to its
panels, its files served on its own origin. Its backend alone against the fake Galaxia (AppTest); through a platform
with it installed (ServedTest, EditToolsTest): its panel and what it serves, its agent's tools as the gateway calls
them, a file open in its panel (its own connection: galaxia.testing's Panel) and changed as its mode says."""
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
import urllib.parse
from unittest import mock

from latexhome import APP, CHAPTER, LOG, faked, free_port, git, project

from galaxia.testing import Platform, HomeBase, Panel
from galaxia_app.links import FILE_FORM
from galaxia_app.manifest import load

from galaxia_latex import backend as B


class ManifestTest(unittest.TestCase):
    def test_it_edits_live_with_its_agent_its_sources_first_and_its_build_beside(self):
        latex = load(APP)
        self.assertEqual([t.name for t in latex.tools], ["read", "edit", "write", "open", "preview_show",
                                                         "preview_set", "preview_run", "preview_stop", "preview_clear"])
        self.assertEqual([(h.intent, h.types) for h in latex.handles], [("open-file", ("text/x-tex", "text/x-bibtex"))])
        self.assertEqual(latex.replaces, ("editor",))
        self.assertEqual((latex.access, latex.agent.offered, latex.capabilities.edit_guard), ("task", True, True))
        self.assertEqual((latex.instances, latex.on_task), ("many", "join"))   # as the Browser's, DocWriter's
        self.assertTrue(latex.capabilities.docs and latex.capabilities.message_actors and latex.capabilities.actors)
        self.assertNotIn("editor_", latex.instructions)
        self.assertIn("latex_preview_set", latex.instructions)              # its own instructions say how it is run,
        self.assertIn("galaxia apps call latex_preview_", latex.instructions)    # from the shell too
        self.assertNotIn("`ag ", latex.instructions)                              # and no command but `galaxia`
        self.assertEqual(latex.backend.command, ("python", "-m", "galaxia_latex.backend"))   # a program of its own

    def test_a_link_opens_a_file_by_its_absolute_path(self):
        m = load(APP)
        self.assertEqual([(k.form, k.paths) for k in m.links], [(FILE_FORM, False)])   # a plain file path: Files'
        self.assertEqual(m.link("file/Users/me/app/main.py")[1], {"path": "Users/me/app/main.py"})
        self.assertEqual(m.link("file//Users/me/my%20app/main.py")[1], {"path": "/Users/me/my app/main.py"})
        self.assertIsNone(m.link("file"))
        self.assertIn("Attached to more than one LaTeX Editor, add `?instance=<its id>`", m.told())


class AppBase(unittest.TestCase):
    """Its backend, in this process, against the fake Galaxia: the project in a folder of the test's own."""

    def setUp(self):
        self.tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = os.path.realpath(self.tmp)
        self.repo, self.plot = project(self.root)
        self.fake, self.latex = self.new_fake()
        self.i = self.fake.open(folder=self.repo)

    def new_fake(self, rows=None, instances=None):
        fake, latex = faked(self)
        if rows is not None:                             # what another Galaxia kept: its events, its instances
            fake.platform.rows.extend(rows)
            fake.platform.instances.update(instances or {})
        return fake, latex

    def call(self, tool, args, channel=None, fake=None):
        got = (fake or self.fake).tool(self.i, f"preview_{tool}", args, channel)
        text = "".join(c.get("text", "") for c in got["content"])
        return {"error": text} if got["isError"] else json.loads(text)


class AppTest(AppBase):
    def test_one_per_editor_started_on_a_folder_the_preview_by_repository(self):
        self.assertEqual((self.i.folder, self.i.title), (self.repo, "proj"))
        src = self.fake.open(folder=os.path.join(self.repo, "src"))
        self.assertNotEqual(src.id, self.i.id)                            # another, on its own folder
        with self.assertRaises(Exception):
            self.fake.open(folder=os.path.join(self.root, "nowhere"))
        wt = os.path.join(self.root, "proj-worktrees", "b")
        git(self.repo, "worktree", "add", "-q", "-b", "b", wt)
        self.call("set", {"path": self.repo, "command": "echo hi"})
        self.assertEqual(self.call("show", {"path": wt})["preview"]["command"], "echo hi")   # its worktrees share it
        got = self.fake.tool(src, "preview_show", {"path": self.repo})
        self.assertEqual(json.loads(got["content"][0]["text"])["preview"]["command"], "echo hi")   # and the other one

    def test_it_takes_over_an_editor_on_a_paper_s_folder_only(self):
        self.assertEqual(self.fake.takes_over(self.i), 0)                 # no LaTeX source at its top: the Files app's
        with open(os.path.join(self.repo, "main.tex"), "w") as fh:
            fh.write("\\documentclass{article}\n")
        self.assertEqual(self.fake.takes_over(self.i), 2)                 # more than the Files app wants it

    def test_the_user_sets_and_runs_it(self):
        about = self.call("show", {"path": self.plot})
        self.assertEqual((about["preview"], about["guess"]["command"]), (None, "python3 {file}"))
        self.call("set", {"path": self.plot, "command": "python3 {file}", "show": "out.svg"})
        got = self.call("run", {"path": self.plot, "file": self.plot, "wait": 20})
        self.assertEqual(got["run"]["state"], "done")
        self.assertIn("drawing", got["output"])
        self.assertFalse(got["preview"]["needs_ok"])

    def test_an_agent_s_command_runs_only_once_the_user_lets_it(self):
        self.fake.attach(self.i, "c1")
        self.call("set", {"path": self.repo, "command": "echo from-agent"}, channel="c1")
        refused = self.call("run", {"path": self.repo, "wait": 5}, channel="c1")
        self.assertIn("the user has not let this command run yet", refused["error"])
        self.assertIn("let it run first", self.call("run", {"path": self.repo, "wait": 5})["error"])       # asked first
        self.assertIn("let it run first", self.call("run", {"path": self.repo, "ok": "echo other"})["error"])
        forged = self.call("run", {"path": self.repo, "ok": "echo from-agent"}, channel="c1")    # only the user's
        self.assertIn("the user has not let this command run yet", forged["error"])
        self.assertEqual(self.call("run", {"path": self.repo, "ok": "echo from-agent", "wait": 10})["output"], "from-agent\n")
        again = self.call("run", {"path": self.repo, "wait": 10}, channel="c1")                # let run: it may now
        self.assertEqual((again["run"]["state"], again["run"]["by"]), ("done", "c1"))
        self.call("set", {"path": self.repo, "command": "echo other"}, channel="c1")
        self.assertTrue(self.call("show", {"path": self.repo})["preview"]["needs_ok"])          # another: asked again

    def test_a_latex_build_s_problems_the_user_s_whole_an_agent_told_them_as_lines(self):
        os.makedirs(os.path.join(self.repo, "paper", "chapters"))
        with open(os.path.join(self.repo, "paper", CHAPTER[2:]), "w") as fh:
            fh.write("Text\n\n\\alsobad\n")
        with open(os.path.join(self.repo, "fixture.log"), "w") as fh:
            fh.write(LOG)
        self.call("set", {"path": self.repo, "command": "cp fixture.log paper/main.log && touch paper/main.pdf && exit 1",
                          "show": "paper/main.pdf"})
        mine = self.call("run", {"path": self.repo, "wait": 20})["run"]["problems"]
        self.assertEqual(len(mine["list"]), 8)
        self.assertEqual(mine["list"][1]["rel"], "paper/" + CHAPTER[2:])
        self.assertEqual(self.call("show", {"path": self.repo})["run"]["problems"], mine)
        self.fake.attach(self.i, "c1")
        told = self.call("run", {"path": self.repo, "wait": 20}, channel="c1")["run"]["problems"]
        self.assertEqual((told["errors"], told["warnings"], told["bad_boxes"]), (3, 4, 1))
        self.assertEqual(told["list"][0], f"paper/{CHAPTER[2:]}:3: error: Undefined control sequence \\alsobad")
        self.assertEqual(self.call("show", {"path": self.repo}, channel="c1")["run"]["problems"], told)

    def test_what_it_keeps_is_its_events_read_back_by_a_new_process(self):
        self.fake.attach(self.i, "c1")
        self.call("set", {"path": self.repo, "command": "echo hi"}, channel="c1")
        self.call("run", {"path": self.repo, "ok": "echo hi", "wait": 10})
        deadline = time.time() + 10
        while time.time() < deadline and not self.fake.events("latex.preview_ran"):
            time.sleep(0.1)
        got = [r for r in self.fake.rows if r["type"].startswith("latex.preview_")]
        self.assertEqual([e["type"] for e in got], ["latex.preview_set", "latex.preview_allowed", "latex.preview_ran"])
        self.assertEqual({e["payload"]["key"] for e in got}, {self.repo})
        again, _ = self.new_fake(self.fake.rows, {self.i.id: self.i})    # its process started again, its events read
        row = self.call("show", {"path": self.repo}, fake=again)["preview"]
        self.assertEqual((row["command"], row["set_by"], row["needs_ok"]), ("echo hi", "c1", False))
        self.call("clear", {"path": self.repo}, fake=again)
        self.assertIsNone(self.call("show", {"path": self.repo}, fake=again)["preview"])

    def test_its_mode_and_how_it_takes_changes_on_disk_are_read_back_from_its_events(self):
        for route, body in (("mode", {"mode": "review"}), ("on_disk", {"on_disk": "never"})):
            r = self.fake.request(self.i, "POST", route, body=json.dumps(body).encode())
            self.assertEqual(r.status, 200, r.body)
        again, _ = self.new_fake(self.fake.rows, {self.i.id: self.i})
        self.assertEqual(json.loads(again.request(self.i, "GET", "mode").body)["mode"], "review")
        self.assertEqual(json.loads(again.request(self.i, "GET", "on_disk").body)["on_disk"], "never")

    def test_each_project_keeps_its_own(self):
        other, _ = project(os.path.join(self.root, "x"))
        self.call("set", {"path": self.repo, "command": "echo mine"})
        self.assertIsNone(self.call("show", {"path": other})["preview"])
        self.assertEqual(self.call("show", {"path": self.repo})["preview"]["command"], "echo mine")
        self.assertIn("which project", self.call("show", {})["error"])  # the user's call names its file, an agent's its cwd

    def test_its_panels_hear_each_run_and_a_server_none_shows_is_stopped(self):
        self.fake.panels[self.i.id] = 1
        self.call("set", {"path": self.repo, "command": "echo told"})
        self.call("run", {"path": self.repo, "wait": 10})
        heard = [m for i, m in self.fake.told if i == self.i.id]
        self.assertTrue(any("preview" in m for m in heard))
        self.assertTrue(any(m.get("run", {}).get("state") == "done" for m in heard))
        self.assertIn("told", "".join(m["out"]["text"] for m in heard if "out" in m))
        self.fake.panels[self.i.id] = 0                                  # no panel of it open any more
        port = free_port()
        app = self.latex
        self.call("set", {"path": self.repo, "command": f"exec python3 -m http.server {port} --bind 127.0.0.1",
                          "show": f"http://127.0.0.1:{port}/"})
        with mock.patch.object(B, "IDLE", 0.3), mock.patch.object(B, "TICK", 0.1):
            app.closed.set()                                             # its watch started again, on the short clock
            app.closed = threading.Event()
            threading.Thread(target=app._idle, daemon=True).start()
            got = self.call("run", {"path": self.repo, "wait": 20})
            r = app.runs.latest(got["checkout"])
            deadline = time.time() + 15
            while not r.over.is_set() and time.time() < deadline:
                time.sleep(0.1)
        self.assertEqual(r.state, "stopped")


class ServedBase(HomeBase):
    """The LaTeX editor through a platform with it installed (its backend its own process): the project in the
    test's home's folder, an instance on it."""

    def setUp(self):
        super().setUp()
        self.root = os.path.realpath(self.tmp.name)
        self.repo, self.plot = project(self.root)
        self.d = Platform(apps=[APP]).within(self)
        self.inst = self.d.open("latex", "g", self.repo)
        self.origin = self.d.origin("latex")

    def at_app(self, path, method="GET", body=None, own=True, panel=None):
        """(status, headers, bytes) of a request to its own origin, as its panel makes it (`own`: from its origin;
        `panel`: a Panel, the request naming it, as the panel kit's galaxia.request does)."""
        port = int(self.origin.rsplit(":", 1)[1])
        status, got, headers = self.d.ask(method, path, body, port,
                                          {**({"Origin": self.origin} if own and method != "GET" else {}),
                                           **(panel.headers if panel is not None else {})})
        raw = got if isinstance(got, (bytes, bytearray)) else json.dumps(got).encode()
        return status, headers, raw

    def tool(self, name, args, actor="c1", inst=None):
        """Its tool `name` as the gateway calls it for its agent `actor` (one in its task, its folder the project's):
        its text, "error: " first if it is one."""
        short = name[len("latex_"):] if name.startswith("latex_") else name
        got = self.d.tool("latex", inst or self.inst, short, args, caller=actor, folder=self.repo)
        return ("error: " if got.get("isError") else "") + "".join(c.get("text", "") for c in got["content"])

    def user(self, tool, args):
        """Its tool `tool`, called by the user (from its panel), as its preview's buttons call it."""
        return self.d.tool("latex", self.inst, tool, args, caller=None)


class ServedTest(ServedBase):
    """Its panel and its own routes on its origin, and its preview's tools as an agent's shell calls them."""

    def test_its_panel_s_routes_on_its_own_origin(self):
        q = f"gatherer=g&instance={self.inst.id}"
        self.user("preview_set", {"path": self.repo, "command": "python3 {file}", "show": "out.svg"})
        self.user("preview_run", {"path": self.plot, "file": self.plot, "wait": 20})
        status, _, raw = self.at_app(f"/api/preview/about?path={urllib.parse.quote(self.plot)}&{q}")
        about = json.loads(raw)
        self.assertEqual((status, about["run"]["state"]), (200, "done"))
        self.assertIn("drawing", about["output"])
        status, headers, raw = self.at_app(f"/api/preview/files/{about['token']}/out.svg?{q}")
        self.assertEqual(status, 200)
        self.assertTrue(raw.startswith(b"<svg"))
        csp = " ".join(v for k, v in headers.items() if k.lower() == "content-security-policy")
        self.assertIn("sandbox", csp)                                      # a page it shows: no script of the panel's
        self.assertIn("frame-ancestors 'self'", csp)
        self.assertEqual(self.at_app(f"/api/preview/files/{about['token']}/..%2F..%2Fhome%2Fgalaxia.db?{q}")[0], 403)
        self.assertEqual(self.at_app(f"/api/preview/files/{'0' * 16}/out.svg?{q}")[0], 404)

    def test_its_panel_its_page_s_helpers_and_the_editor_bundle(self):
        def kind(headers):
            return next(v for k, v in headers.items() if k.lower() == "content-type").split(";")[0]
        status, _, raw = self.at_app("/")
        self.assertEqual(status, 200)
        for script in (b'src="/_galaxia/galaxia.js"', b'<script type="module" src="latex.js">'):   # its module, after
            self.assertIn(script, raw)                                                            # the kit
        self.assertNotIn(b"/_ag/", raw)                                   # nothing of the platform's old paths
        for lib, says in (("marked.min.js", b"marked"), ("purify.min.js", b"DOMPurify")):   # its own: a preview's Markdown
            self.assertIn(f'src="vendor/{lib}"'.encode(), raw)
            status, _, got = self.at_app(f"/vendor/{lib}")
            self.assertEqual(status, 200)
            self.assertIn(says, got)
        status, headers, raw = self.at_app("/latex.js")                  # which imports its own and fileedit's
        self.assertEqual(status, 200)
        self.assertIn(kind(headers), ("text/javascript", "application/javascript"))   # a module: run only if JavaScript
        for module in (b'"./preview.js"', b'"/api/fileedit/editor.js"', b'"/api/fileedit/start.js"'):
            self.assertIn(module, raw)
        self.assertEqual(self.at_app("/preview.js")[0], 200)
        for lib in ("page.js", "editor.js", "start.js", "editor.css"):  # galaxia-fileedit's, its backend's on its origin
            status, headers, _ = self.at_app(f"/api/fileedit/{lib}")
            self.assertEqual(status, 200)
            if lib.endswith(".js"):
                self.assertEqual(kind(headers), "text/javascript")
        for path in ("pdfjs/web/viewer.html", "pdfjs/build/pdf.mjs"):    # the PDF viewer, with it
            self.assertEqual(self.at_app(f"/api/fileedit/{path}")[0], 200, path)
        status, _, raw = self.at_app("/api/fileedit/vendor/editor.js")
        self.assertEqual(status, 200)
        self.assertIn(b"agEditor", raw)
        self.assertIn(b"hlLines", raw)                                    # the platform's highlighter, in its bundle

    def test_an_agent_sets_shows_and_runs_it(self):
        """As its agent calls its tools (the gateway's call; from its shell, `galaxia apps call latex_preview_<op>`, the
        same): an agent's command waits for the user to let it run; its run's problems as lines."""
        self.d.in_task(self.inst, "c1")                          # its LaTeX editor's actor
        show = lambda: json.loads(self.tool("latex_preview_show", {"path": self.repo}))   # noqa: E731
        self.assertIsNone(show()["preview"])
        got = json.loads(self.tool("latex_preview_set", {"path": self.repo, "command": "python3 {file}", "show": "out.svg"}))
        self.assertEqual((got["preview"]["command"], got["preview"]["set_by"]), ("python3 {file}", "c1"))
        self.assertTrue(got["preview"]["needs_ok"])                       # the user has not let it run yet
        said = self.tool("latex_preview_run", {"path": self.repo, "file": self.plot})
        self.assertIn("the user has not let this command run yet", said)
        self.user("preview_run", {"path": self.repo, "ok": "python3 {file}", "file": self.plot,
                                  "wait": 20})                                              # the user lets it run
        got = json.loads(self.tool("latex_preview_run", {"path": self.repo, "file": self.plot, "wait": 20}))
        self.assertEqual(got["run"]["state"], "done")
        self.assertEqual(got["run"]["shows"]["path"], os.path.join(self.repo, "out.svg"))
        self.assertIn("drawing []", got["output"])
        self.assertIsNone(json.loads(self.tool("latex_preview_clear", {"path": self.repo}))["preview"])
        with open(os.path.join(self.repo, "fixture.log"), "w") as fh:
            fh.write(LOG)
        self.user("preview_set", {"path": self.repo, "show": "main.pdf",
                                  "command": "cp fixture.log main.log && touch main.pdf && exit 1"})
        problems = json.loads(self.tool("latex_preview_run", {"path": self.repo, "wait": 20}))["run"]["problems"]
        self.assertEqual((problems["log"], problems["errors"], problems["warnings"], problems["bad_boxes"]),
                         ("main.log", 3, 4, 1))
        self.assertIn("main.tex:7: error: There's no line here to end.", problems["list"])   # main.tex: as the log says


@unittest.skipUnless(shutil.which("python3"), "no python3")
class EditToolsTest(ServedBase):
    """Its agents' tools -- latex_read, latex_edit, latex_write, latex_open -- on files open in it and not, as its mode
    says (live, review, handsoff); the guard on their own edit tools; the agent told what the user chose; how it takes
    changes made on disk around its tools."""

    def setUp(self):
        super().setUp()
        self.d.in_task(self.inst, "c1")
        self.panel = None
        self.q = f"gatherer=g&instance={self.inst.id}"

    @property
    def told(self):
        """What it told its agent c1 (context_stream events in c1's channel), as (event, channel), oldest first -- not
        Galaxia's own word to c1 on what it may use (its stream "Apps")."""
        return [(e, "c1") for e in self.d.events("latex", self.inst, ["context_stream"], channel="c1")
                if e["payload"].get("stream") != "Apps"]

    def state(self):
        """The open file's state as its streams send it (its backend's edit/state: galaxia-fileedit's live
        documents)."""
        where = urllib.parse.urlencode({"path": self.plot, "root": self.repo})
        status, _, raw = self.at_app(f"/api/edit/state?{self.q}&{where}")
        got = json.loads(raw)
        self.assertEqual(status, 200, got)
        return got

    def view(self):
        """The open file's text (its backend's edit/view)."""
        where = urllib.parse.urlencode({"path": self.plot, "root": self.repo})
        status, _, raw = self.at_app(f"/api/edit/view?{self.q}&{where}")
        got = json.loads(raw)
        self.assertEqual(status, 200, got)
        return got["text"]

    def post(self, path, body, panel=None):
        status, _, raw = self.at_app(f"/api/{path}?{self.q}", "POST", body, panel=panel)
        got = json.loads(raw)
        self.assertEqual(status, 200, got)
        return got

    def disk(self):
        with open(self.plot) as fh:
            return fh.read()

    def opened(self):
        """The file open in its panel: its stream from its backend (edit/open, over the panel's own connection:
        requests.stream), and its backend told (edit/opened), as its panel does -- the panel kept open till the test
        ends."""
        panel = Panel(self.d, "latex", self.inst)
        self.addCleanup(panel.close)
        stream = panel.call("requests.stream", {"path": "edit/open", "query": {
            "path": self.plot, "root": self.repo, "client": 1, "hold": "zone"}})["stream"]
        while (panel.item(stream).get("head") or {}).get("name") != "init":   # its frames {head: {name, value}, data}
            pass
        self.post("edit/opened", {"path": self.plot, "root": self.repo}, panel=panel)   # the panel its request names
        self.panel = panel
        return panel

    def test_a_file_no_editor_has_open_is_read_and_written_on_disk(self):
        new = os.path.join(self.repo, "notes", "a.md")
        self.assertIn("Made", self.tool("latex_write", {"path": "notes/a.md", "content": "one\ntwo\n"}))   # its folder's
        with open(new) as fh:
            self.assertEqual(fh.read(), "one\ntwo\n")
        self.assertIn("Wrote", self.tool("latex_edit", {"path": new, "old_string": "two", "new_string": "three"}))
        self.assertEqual(self.tool("latex_read", {"path": new}), "     1\tone\n     2\tthree")
        self.assertIn("is in", self.tool("latex_edit", {"path": self.plot, "old_string": "'", "new_string": '"'}))   # twice
        self.assertIn("not in", self.tool("latex_edit", {"path": new, "old_string": "nine", "new_string": "ten"}))
        self.assertIsNone(self.d.guard("g", "c1", new))                   # its own tools may change it

    def test_live_its_edit_lands_in_the_open_file_and_on_disk_and_its_own_edit_tool_is_pointed_there(self):
        self.opened()
        self.assertIn("latex_edit", self.d.guard("g", "c1", self.plot))
        said = self.tool("latex_edit", {"path": self.plot, "old_string": "print('drawing'", "new_string": "print('drew'"})
        self.assertIn("shows as it lands", said)
        self.assertIn("print('drew'", self.disk())
        self.assertIn("Open in the user's LaTeX editor (Live)", self.tool("latex_read", {"path": self.plot}))
        self.assertIsNone(self.d.guard("g", "c2", self.plot))             # an actor not attached: its own tools

    def test_review_its_edit_is_a_proposal_and_it_is_told_what_the_user_chose(self):
        self.opened()
        self.post("mode", {"mode": "handsoff"})
        self.assertFalse(self.told)                  # an agent that has not used its tools: told by them, not now
        self.tool("latex_read", {"path": self.plot})
        self.assertEqual(self.post("mode", {"mode": "review"})["mode"], "review")
        self.assertIn("set the LaTeX editor to Review", self.told[-1][0]["payload"]["text"])
        self.assertEqual(self.told[-1][1], "c1")
        was = self.disk()
        said = self.tool("latex_edit", {"path": self.plot, "old_string": "import sys", "new_string": "import os, sys"})
        self.assertIn("Proposed", said)
        self.assertIn("Do not wait for the user: carry on with your task", said)   # proposed, and on it goes
        self.assertEqual(self.disk(), was)                                # until the user accepts
        self.assertIn("import os, sys", self.tool("latex_read", {"path": self.plot}))   # its own, in
        self.assertIn("Review", self.d.guard("g", "c1", self.plot))
        state = self.post("edit/settle_all", {"path": self.plot, "root": self.repo, "take": "theirs", "channel": "c1"})
        self.assertFalse(state["conflicts"])
        self.assertTrue(self.disk().startswith("import os, sys\n"))
        self.assertIn("The user accepted the change you proposed", self.told[-1][0]["payload"]["text"])
        self.tool("latex_edit", {"path": self.plot, "old_string": "import os, sys", "new_string": "import sys"})
        (c,) = [c for c in self.state()["conflicts"]]
        self.post("edit/settle", {"path": self.plot, "root": self.repo, "conflict": c["id"], "take": "mine"})
        self.assertTrue(self.disk().startswith("import os, sys\n"))
        self.assertIn("rejected", self.told[-1][0]["payload"]["text"])
        status, _, raw = self.at_app(f"/api/mode?{self.q}")
        self.assertEqual(json.loads(raw)["mode"], "review")                # kept: its event (read back: AppTest)
        self.assertEqual([e["payload"]["mode"] for e in self.d.events("latex", self.inst, ["latex.mode"])],
                         ["handsoff", "review"])

    def test_review_covers_every_file_of_its_folder_open_or_not(self):
        self.post("mode", {"mode": "review"})                            # the file not open anywhere
        was = self.disk()
        self.tool("latex_read", {"path": self.plot})
        said = self.tool("latex_edit", {"path": self.plot, "old_string": "import sys", "new_string": "import os, sys"})
        self.assertIn("Proposed", said)
        self.assertIn("in the folder of the user's LaTeX editor", said)
        self.assertEqual(self.disk(), was)                                # until the user accepts
        read = self.tool("latex_read", {"path": self.plot})
        self.assertIn("In the folder of the user's LaTeX editor (Review)", read)
        self.assertIn("import os, sys", read)                             # its own, in
        self.assertIn("Review", self.d.guard("g", "c1", self.plot))      # its own Edit: pointed at latex_edit
        self.assertIn("latex_edit", self.d.guard("g", "c1", self.plot))
        self.assertIsNone(self.d.guard("g", "c2", self.plot))             # an actor not attached: its own tools
        src = os.path.dirname(self.plot)
        listed = self.at_json(f"edit/list?{urllib.parse.urlencode({'dir': src, 'root': self.repo})}")
        (entry,) = [e for e in listed["entries"] if e["name"] == os.path.basename(self.plot)]
        self.assertEqual(entry["proposed"], 1)
        top = self.at_json(f"edit/list?{urllib.parse.urlencode({'dir': self.repo, 'root': self.repo})}")
        self.assertEqual([e["proposed"] for e in top["entries"] if e["name"] == "src"], [1])   # its folder's too
        found = lambda: self.at_json(f"edit/proposals?{urllib.parse.urlencode({'root': self.repo})}")["files"]   # noqa: E731
        self.assertEqual([(f["path"], f["n"]) for f in found()], [(self.plot, 1)])
        self.post("edit/settle_all", {"path": self.plot, "root": self.repo, "take": "theirs", "channel": "c1"})
        self.assertTrue(self.disk().startswith("import os, sys\n"))       # accepted: on disk
        self.assertIn("The user accepted the change you proposed", self.told[-1][0]["payload"]["text"])
        self.assertEqual(found(), [])
        made = os.path.join(self.repo, "notes.md")                        # a new file: made at once
        self.assertIn("made at once", self.tool("latex_write", {"path": made, "content": "hi\n"}))
        with open(made) as fh:
            self.assertEqual(fh.read(), "hi\n")

    def test_hands_off_refuses_a_file_of_its_folder_not_open(self):
        self.post("mode", {"mode": "handsoff"})
        self.assertIn("Ask them first", self.tool("latex_edit", {"path": self.plot, "old_string": "import sys",
                                                                  "new_string": "import os"}))
        self.assertIn("Hands off", self.d.guard("g", "c1", self.plot))
        self.post("mode", {"mode": "live"})                               # live: a file open nowhere, on disk
        self.assertIsNone(self.d.guard("g", "c1", self.plot))
        self.assertIn("written on disk", self.tool("latex_edit", {"path": self.plot, "old_string": "import sys",
                                                                   "new_string": "import os"}))

    def at_json(self, path):
        status, _, raw = self.at_app(f"/api/{path}&{self.q}")
        self.assertEqual(status, 200, raw)
        return json.loads(raw)

    def test_hands_off_it_is_refused_and_a_write_around_it_is_merged_in(self):
        self.opened()
        self.post("mode", {"mode": "handsoff"})
        self.assertIn("ask the user first", self.d.guard("g", "c1", self.plot))
        self.assertIn("Ask them first", self.tool("latex_edit", {"path": self.plot, "old_string": "import sys",
                                                                  "new_string": "import os"}))
        self.around("# appended\n")

    def test_review_a_write_around_its_tools_is_merged_in_not_asked_about(self):
        self.opened()
        self.post("mode", {"mode": "review"})
        self.around("# synced\n")

    def test_on_disk_always_ask_asks_about_a_write_around_the_tools_and_never_takes_it_whatever_the_mode(self):
        panel = self.opened()
        status, _, raw = self.at_app(f"/api/on_disk?{self.q}")
        self.assertEqual((status, json.loads(raw)["on_disk"]), (200, "zone"))   # the default
        self.assertEqual(self.post("on_disk", {"on_disk": "ask"})["on_disk"], "ask")
        # its panels told (ui.on_message), each holding its files so -- as its panel does on the message
        self.post("edit/hold", {"path": self.plot, "root": self.repo, "how": "ask"}, panel=panel)
        self.assertTrue(self.state()["asking"])
        with open(self.plot, "a") as fh:            # a shell's write, around the tools -- Live, the mode
            fh.write("# appended\n")
        deadline = time.time() + 10
        while time.time() < deadline and not self.state()["conflicts"]:
            time.sleep(0.05)
        (c,) = self.state()["conflicts"]
        self.assertEqual((c["asked"], c["theirs"]), (True, "# appended\n"))
        self.post("edit/settle", {"path": self.plot, "root": self.repo, "conflict": c["id"], "take": "mine"})
        self.assertNotIn("# appended", self.disk())                      # put back
        self.post("on_disk", {"on_disk": "never"})
        self.post("edit/hold", {"path": self.plot, "root": self.repo, "how": "never"}, panel=panel)
        self.assertEqual(self.state()["hold"], "never")
        self.assertEqual([e["payload"]["on_disk"] for e in self.d.events("latex", self.inst, ["latex.on_disk"])],
                         ["ask", "never"])                               # kept: its events
        self.assertEqual(self.at_app(f"/api/on_disk?{self.q}", "POST", {"on_disk": "sometimes"})[0], 400)

    def around(self, line):
        """A write to the file around the tools (a shell's, a sync's): merged into the open file, not asked about."""
        self.assertFalse(self.state()["asking"])
        with open(self.plot, "a") as fh:
            fh.write(line)
        deadline = time.time() + 10
        while time.time() < deadline and not self.view().endswith(line):
            time.sleep(0.05)
        self.assertTrue(self.view().endswith(line))
        self.assertFalse(self.state()["conflicts"])
        self.assertTrue(self.disk().endswith(line))

    def test_open_shows_the_file_in_its_panel(self):
        self.assertIn("not open now", self.tool("latex_open", {"path": self.plot, "line": 2}))
        with Panel(self.d, "latex", self.inst) as panel:                       # a panel open: what it is told
            told = panel.call("ui.on_message")["stream"]
            self.assertIn("Shown", self.tool("latex_open", {"path": self.plot, "line": 2}))
            got = panel.item(told)
            while "show" not in got:
                got = panel.item(told)
        self.assertEqual(got, {"show": {"path": self.plot, "line": 2}})


if __name__ == "__main__":
    unittest.main()
