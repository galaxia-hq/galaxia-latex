"""The LaTeX editor's Overleaf part (overleaf.py): who changed a paper's lines on Overleaf -- a diff's pieces placed on
the file as it is here, the user's own Dropbox's left out; the sign-in kept, and found lapsed; a Dropbox-synced folder's
project found by its name; and the panel's routes (overleaf, overleaf/link, overleaf/changes, overleaf/files: its
backend in this process, against the fake Galaxia) -- against a stand-in for Overleaf's site, here, that answers as its
History panel's endpoints do."""
import http.server
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.parse

from latexhome import APP, project

from galaxia_app.testing import FakeGalaxia  # noqa: E402

import backend as B  # noqa: E402
import overleaf as O  # noqa: E402

ME, CO = "a" * 24, "b" * 24
NOW = time.time()


def meta(user, at, origin=None, last="Lee"):
    u = {"id": user, "first_name": "Pat" if user == CO else "Sam", "last_name": last, "email": f"{user[:3]}@x.edu"}
    return {"users": [u], "start_ts": at * 1000 - 5000, "end_ts": at * 1000, **({"origin": {"kind": origin}} if origin else {})}


class AttributeTest(unittest.TestCase):
    """A diff's pieces, on the file's lines here."""

    def test_others_pieces_are_on_their_lines_here_and_the_user_s_own_dropbox_s_are_not(self):
        diff = [{"u": "\\section{One}\n"},
                {"i": "A new sentence.\n", "meta": meta(CO, NOW - 60)},                       # a co-author, on Overleaf
                {"u": "Some text "}, {"d": "old", "meta": meta(CO, NOW - 30, "dropbox")},     # theirs, from their Dropbox
                {"i": "new", "meta": meta(CO, NOW - 30, "dropbox")}, {"u": " here.\n"},
                {"i": "Mine, from this machine.\n", "meta": meta(ME, NOW - 20, "dropbox")},   # the user's own Dropbox: left
                {"i": "Mine, on overleaf.com.\n", "meta": meta(ME, NOW - 10)},                # the user on the site: kept
                {"i": "Long ago.\n", "meta": meta(CO, NOW - 9000)}]                           # before the window
        here = "% a line added here first\n\\section{One}\nA new sentence.\nSome text new here.\n" \
               "Mine, from this machine.\nMine, on overleaf.com.\nLong ago.\n"
        got = O.attribute(diff, here, ME, NOW - 3600)
        self.assertEqual([(l["line"], l["who"][0]["name"], l["inserted"], l["deleted"]) for l in got], [
            (3, "Pat Lee", ["A new sentence."], []),
            (4, "Pat Lee", ["new"], ["old"]),
            (6, "Sam Lee", ["Mine, on overleaf.com."], [])])
        self.assertEqual(got[1]["text"], "Some text new here.")
        self.assertAlmostEqual(got[1]["at"], NOW - 30, places=2)

    def test_a_line_not_as_overleaf_has_it_is_left_out(self):
        diff = [{"u": "one\n"}, {"i": "two\n", "meta": meta(CO, NOW)}, {"u": "three\n"}]
        self.assertEqual(O.attribute(diff, "one\nthree\n", ME, 0), [])                  # not synced here yet
        self.assertEqual(O.attribute(diff, "one\ntwo, then typed here\nthree\n", ME, 0), [])   # changed here since
        self.assertEqual([l["line"] for l in O.attribute(diff, "one\ntwo\nthree\n", ME, 0)], [2])

    def test_a_line_alike_only_by_chance_is_not_taken_for_the_one_changed(self):
        # Overleaf moved on: a new table, its `\centering` the co-author's; here, an older table's `\centering` alone
        diff = [{"u": "\\section{Results}\nWe ran it.\n"},
                {"i": "\\begin{table}\n  \\centering\n  \\caption{New}\n\\end{table}\n", "meta": meta(CO, NOW)},
                {"u": "Done.\n"}]
        here = "\\section{Results}\nWe ran it.\n\\begin{figure}\n  \\centering\n  \\caption{Old}\n\\end{figure}\nDone.\n"
        self.assertEqual(O.attribute(diff, here, ME, 0), [])
        synced = "\\section{Results}\nWe ran it.\n\\begin{table}\n  \\centering\n  \\caption{New}\n\\end{table}\nDone.\n"
        self.assertEqual([l["line"] for l in O.attribute(diff, synced, ME, 0)], [3, 4, 5, 6])   # synced: all four

    def test_the_folder_of_a_dropbox_synced_project(self):
        top = tempfile.mkdtemp()
        paper = os.path.join(top, "Dropbox", "Apps", "Overleaf", "my paper")
        os.makedirs(os.path.join(paper, "sec"))
        self.assertEqual(O.project_root(os.path.join(paper, "sec", "a.tex")), (os.path.realpath(paper), "my paper"))
        self.assertIsNone(O.project_root(top))


class _Overleaf(http.server.BaseHTTPRequestHandler):
    """Overleaf's endpoints, as the History panel reads them: a session that is the user's, or a visitor's."""
    updates = []
    diffs = {}
    asked = []

    def do_GET(self):                                # noqa: N802
        url = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(url.query))
        _Overleaf.asked.append(url.path)
        if "overleaf_session2=good" not in (self.headers.get("Cookie") or ""):
            if url.path == "/project":               # a visitor: sent to sign in
                self.send_response(302)
                self.send_header("Location", "/login")
                self.end_headers()
                return
            return self.reply(403, {"message": "restricted"})
        if url.path == "/login":
            return self.reply(200, "<html>sign in</html>", "text/html")
        if url.path == "/project":
            return self.reply(200, f'<meta name="ol-user_id" content="{ME}"><meta name="ol-usersEmail" content="me@x.edu">',
                              "text/html")
        if url.path == "/user/projects":
            return self.reply(200, {"projects": [{"_id": "c" * 24, "name": "paper"}, {"_id": "d" * 24, "name": "other"}]})
        if url.path.endswith("/updates"):
            return self.reply(200, {"updates": _Overleaf.updates})
        if url.path.endswith("/diff"):
            return self.reply(200, {"diff": _Overleaf.diffs[(q["pathname"], int(q["from"]), int(q["to"]))]})
        self.reply(404, {})

    def reply(self, status, body, kind="application/json"):
        raw = (json.dumps(body) if kind == "application/json" else body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *a):
        pass


class SiteBase:
    def site(self, module=O):
        """The stand-in, serving; `module` (overleaf.py, as the host loaded it for the backend, or as imported here)
        asking it in place of Overleaf."""
        self.ol = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Overleaf)
        threading.Thread(target=self.ol.serve_forever, daemon=True).start()
        self.addCleanup(self.ol.shutdown)
        was = module.SITE
        module.SITE = f"http://127.0.0.1:{self.ol.server_port}"
        self.addCleanup(setattr, module, "SITE", was)
        _Overleaf.asked = []
        _Overleaf.updates = [{"fromV": 7, "toV": 9, "pathnames": ["sec/a.tex"], "meta": meta(CO, NOW - 60)},
                             {"fromV": 5, "toV": 7, "pathnames": ["sec/a.tex"], "meta": meta(ME, NOW - 120, "dropbox")}]
        _Overleaf.diffs = {("sec/a.tex", 7, 9): [{"u": "one\n"}, {"i": "two\n", "meta": meta(CO, NOW - 60)},
                                                 {"u": "three\n"}]}


class AccountTest(SiteBase, unittest.TestCase):
    def setUp(self):
        self.site()
        self.account = O.Account(tempfile.mkdtemp())

    def test_the_sign_in_is_kept_once_the_session_is_a_user_s_and_found_lapsed(self):
        self.assertIsNone(self.account._signed_in([{"name": "overleaf_session2", "value": "visitor"}]))
        self.assertIsNone(self.account.kept())
        who = self.account._signed_in([{"name": "overleaf_session2", "value": "good"}])
        self.assertEqual(who, {"user_id": ME, "email": "me@x.edu"})
        self.assertEqual(self.account.view()["signed_in"], {"email": "me@x.edu", "user_id": ME})
        self.assertEqual(os.stat(self.account.path).st_mode & 0o777, 0o600)       # the user's alone
        self.assertEqual(self.account.find("paper")["id"], "c" * 24)
        self.assertEqual(self.account.find("Paper")["id"], "c" * 24)
        self.assertIsNone(self.account.find("none"))
        with open(self.account.path, "w") as fh:     # it lapsed
            json.dump({"cookie": "stale"}, fh)
        self.account._projects = (0.0, [])
        with self.assertRaises(O.SignedOut):
            self.account.projects()
        self.account.sign_out()
        self.assertIsNone(self.account.view()["signed_in"])

    def test_a_file_s_lines_credited_through_the_history(self):
        self.account._signed_in([{"name": "overleaf_session2", "value": "good"}])
        h = O.History(self.account)
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, "sec"))
        got = O.changes(h, "c" * 24, root, os.path.join(root, "sec", "a.tex"), "one\ntwo\nthree\n", ME, NOW - 3600)
        self.assertEqual([(l["line"], l["who"][0]["name"]) for l in got["lines"]], [(2, "Pat Lee")])
        self.assertEqual([(p["name"], p["lines"]) for p in got["people"]], [("Pat Lee", 1)])
        self.assertEqual(got["version"], 9)
        n = len(_Overleaf.asked)
        O.changes(h, "c" * 24, root, os.path.join(root, "sec", "a.tex"), "one\ntwo\nthree\n", ME, NOW - 3600)
        self.assertEqual(len(_Overleaf.asked), n)    # kept a few seconds: not asked again
        self.assertEqual(O.changes(h, "c" * 24, root, os.path.join(root, "b.tex"), "x\n", ME, NOW - 3600)["lines"], [])


class WhoChangedTest(SiteBase, unittest.TestCase):
    """Who changed which file, from the updates alone."""

    def test_each_person_s_files_and_latest_the_user_s_own_dropbox_left_out(self):
        self.site()
        both = meta(CO, NOW - 30, "dropbox")
        both["users"].append({"id": ME, "first_name": "Sam", "last_name": "Lee", "email": "me@x.edu"})
        _Overleaf.updates = [
            {"fromV": 9, "toV": 10, "pathnames": ["main.tex", "sec/b.tex"], "meta": both},        # both, from Dropbox
            {"fromV": 8, "toV": 9, "pathnames": ["sec/a.tex"], "meta": meta(ME, NOW - 40)},       # the user, on the site
            {"fromV": 7, "toV": 8, "pathnames": ["sec/a.tex"], "meta": meta(CO, NOW - 60)},
            {"fromV": 5, "toV": 7, "pathnames": ["sec/c.tex"], "meta": meta(ME, NOW - 120, "dropbox")},   # from here
            {"fromV": 4, "toV": 5, "pathnames": ["old.tex"], "meta": meta(CO, NOW - 9000)}]               # long ago
        account = O.Account(tempfile.mkdtemp())
        account._signed_in([{"name": "overleaf_session2", "value": "good"}])
        got = O.who_changed(O.History(account), "c" * 24, "/p", ME, NOW - 3600)
        self.assertEqual({path: [p["name"] for p in people] for path, people in got["files"].items()}, {
            "/p/main.tex": ["Pat Lee"], "/p/sec/b.tex": ["Pat Lee"], "/p/sec/a.tex": ["Sam Lee", "Pat Lee"]})
        self.assertEqual([(p["name"], p["path"], p["files"]) for p in got["people"]],
                         [("Pat Lee", "/p/main.tex", 3), ("Sam Lee", "/p/sec/a.tex", 1)])


class RoutesTest(SiteBase, unittest.TestCase):
    """The panel's routes, of its backend in this process against the fake Galaxia."""

    def setUp(self):
        self.site()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo, _ = project(os.path.realpath(tmp.name))
        self.fake = FakeGalaxia(B.LatexApp, folder=APP)
        self.addCleanup(self.fake.close)
        self.inst = self.fake.open(folder=self.repo)

    def ask(self, path, body=None, query=None):
        r = self.fake.request(self.inst, "POST" if body is not None else "GET", path, query or {},
                              json.dumps(body).encode() if body is not None else b"")
        return r.status, json.loads(r.body)

    def ok(self, path, body=None, query=None):
        status, got = self.ask(path, body, query)
        self.assertEqual(status, 200, got)
        return got

    def test_signed_out_then_a_project_linked_and_a_file_s_lines_credited(self):
        got = self.ok("overleaf")
        self.assertEqual((got["signed_in"], got["project"], got["synced"]), (None, None, None))
        app = self.fake.app
        app.overleaf._signed_in([{"name": "overleaf_session2", "value": "good"}])
        status, got = self.ask("overleaf/link", {"url": "https://example.com/x"})
        self.assertEqual(status, 400)
        self.assertIn("isn't an Overleaf project", got["error"])
        got = self.ok("overleaf/link", {"url": f"https://www.overleaf.com/project/{'c' * 24}"})
        self.assertEqual((got["project"]["name"], got["project"]["how"]), ("paper", "set"))
        self.assertEqual(self.fake.events("latex.overleaf")[-1]["project"], "c" * 24)   # kept: its event
        os.makedirs(os.path.join(self.repo, "sec"), exist_ok=True)
        path = os.path.join(self.repo, "sec", "a.tex")
        with open(path, "w") as fh:
            fh.write("one\ntwo\nthree\n")
        got = self.ok("overleaf/changes", query={"path": path, "since": str(NOW - 3600)})   # not open live: as on disk
        self.assertEqual([(l["line"], l["text"], l["who"][0]["name"]) for l in got["lines"]], [(2, "two", "Pat Lee")])
        got = self.ok("overleaf/files", query={"since": str(NOW - 3600)})
        self.assertEqual(list(got["files"]), [os.path.join(os.path.realpath(self.repo), "sec", "a.tex")])
        self.assertEqual([p["name"] for p in got["people"]], ["Pat Lee"])
        self.assertEqual(self.ok("overleaf/link", {"url": ""})["project"], None)    # back to the folder's own: none
        app.overleaf.sign_out()
        got = self.ok("overleaf/changes", query={"path": path, "since": "0"})
        self.assertEqual(got["lines"], [])


if __name__ == "__main__":
    unittest.main()
