// ------------------------------------------------------------------ who changed the paper on Overleaf
// For a folder synced with an Overleaf project (Overleaf's Dropbox sync, or a project the reader names): the file open's
// lines that someone changed on Overleaf -- a co-author typing there or in their own Dropbox copy, or the reader on
// overleaf.com -- marked as an actor's change is (recent.js): a bar in the person's colour, their initials after the
// first line, who and when on hover. Its backend reads Overleaf's history as the reader (overleaf.py), once they have
// signed in from here: a Chrome window of its own opens on Overleaf's sign-in, and closes once they are in.
//
// Who changed the project there in the window (recent.js's: the last 30 min, …), each by their initials, as actors are
// shown by their avatars: in the header, beside the actors' (everyone who changed any of its files), and on the tree's
// rows (a file they changed, a closed folder with one in it). Their initials pressed: their latest change -- in the
// project, the file or the folder -- opened, its lines selected. The header's "Overleaf" button, pressed: its menu --
// sign in (or again, once it lapsed), sign out, the project (the folder's own, or one linked by its link). Who changed
// which file, and the open file's lines, are asked for every OL_EVERY ms while a project is known, and at once when the
// Changes window is picked again.
import { ago, el, galaxia, get, HUE_MAIN, paneNote, post } from "/api/fileedit/page.js";
import { ed, edHead, edKeep, edRel, edShowFile, edUnder } from "/api/fileedit/editor.js";
import { edTree } from "/api/fileedit/editor-tree.js";
import { edSince, edWindowSaid } from "/api/fileedit/recent.js";

const OL_EVERY = 5000;           // ms between asks for the file open's lines, while it is open
const OL_SIGNING_EVERY = 1500;   // ms between looks at the sign-in, while its window is open

ed.ol = { view: null, lines: [], people: [], path: "", err: "", pop: null, timer: 0,
  files: {}, everyone: [], filesSig: "", goto: null,      // who changed which file (overleaf/files); a latest change to go to
  asked: 0, askedFiles: 0 };                             // the latest ask of each: an earlier one's answer, come late, dropped

const hues = Object.values(HUE_MAIN);
// A person's colour: always the same one for them.
function olColor(p) {
  let h = 0;
  for (const c of String(p.id || p.name || "")) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return hues[h % hues.length];
}
const olInitials = (p) => (String(p.name || "?").match(/\b\p{L}/gu) || ["?"]).slice(0, 2).join("").toUpperCase();
const olNames = (who) => who.map((p) => p.name).join(" and ");

// What the backend says of the sign-in and the project (GET overleaf): asked as the panel starts, after each change from
// the menu, and while a sign-in's window is open.
async function olLoad() {
  try { ed.ol.view = await get("overleaf"); ed.ol.err = ""; }
  catch (e) { ed.ol.err = e.message; }
  const v = ed.ol.view;
  clearTimeout(ed.ol.signing);
  if (v && v.signing && v.signing.state === "open") ed.ol.signing = setTimeout(olLoad, OL_SIGNING_EVERY);
  edHead(); olDrawPop(); olAsk(true); olFiles();
}

// Who changed which of the project's files in the window (GET overleaf/files): the tree and the header drawn again
// when it changed.
async function olFiles() {
  const v = ed.ol.view, turn = ++ed.ol.askedFiles;
  let got = { files: {}, people: [] };
  if (v && v.project) {
    try { got = await get("overleaf/files", { since: String(edSince()) }); }
    catch (e) { ed.ol.err = e.message; return; }
  }
  if (turn !== ed.ol.askedFiles) return;
  const sig = JSON.stringify([got.files, got.people.map((p) => [p.id, p.at])]);
  if (sig === ed.ol.filesSig) return;
  ed.ol.filesSig = sig; ed.ol.files = got.files || {}; ed.ol.everyone = got.people || [];
  ed.treeSig = ""; edTree(); edHead(); olRedrawPop();
}

// The file open's lines changed on Overleaf (GET overleaf/changes), marked.
async function olAsk(force = false) {
  const s = ed.s, v = ed.ol.view;
  if (!s || !s.view || !s.ol || !v || !v.project) { if (s && s.ol && (!v || !v.project)) olMark(s, []); return; }
  if (!force && document.hidden) return;
  const turn = ++ed.ol.asked;
  try {
    const got = await get("overleaf/changes", { path: s.path, root: s.root, since: String(edSince()) });
    if (ed.s !== s || turn !== ed.ol.asked) return;
    if (got.signed_out) { ed.ol.view = { ...v, signed_in: null, project: null, signed_out: got.signed_out }; ed.ol.lines = []; ed.ol.people = []; }
    else { ed.ol.lines = got.lines || []; ed.ol.people = got.people || []; }
    ed.ol.err = got.error || ""; ed.ol.path = s.path;
    olMark(s, ed.ol.lines);
    olGoDue(s);
    edHead(); olRedrawPop();
  } catch (e) { ed.ol.err = e.message; }
}

// The marks: each line the backend credits, found where it is now (the line it names, else the nearest with its text --
// edits made since moved it; not found, left out).
function olMark(s, lines) {
  const v = s.view, A = s.A;
  if (!v || !s.ol) return;
  const doc = v.state.doc, found = [];
  for (const l of lines) {
    let n = 0;
    for (let d = 0; d <= 40 && !n; d++) {
      for (const k of d ? [l.line - d, l.line + d] : [l.line]) if (k >= 1 && k <= doc.lines && doc.line(k).text === l.text) { n = k; break; }
    }
    if (n) found.push([n, l]);
  }
  found.sort((a, b) => a[0] - b[0]);
  s.ol.found = found;
  const sig = JSON.stringify(found.map(([n, l]) => [n, l.at, l.who.map((p) => p.id || p.name)]));
  if (sig === s.ol.sig) return;
  s.ol.sig = sig;
  const out = [];
  let prev = null;
  for (const [n, l] of found) {
    const line = doc.line(n), who = l.who[0], key = l.who.map((p) => p.id || p.name).join(",");
    const what = [olPieces("added", l.inserted), olPieces("removed", l.deleted)].filter(Boolean).join("; ");
    out.push(A.Decoration.line({ class: "ed-ol", attributes: { style: `--who: ${olColor(who)}`,
      title: `Changed by ${olNames(l.who)} on Overleaf, ${ago(l.at)}${what ? ` · ${what}` : ""}` } }).range(line.from));
    if (!prev || prev.key !== key || prev.n !== n - 1) out.push(A.Decoration.widget({ widget: new (olChipWidget(A))(l.who, l.at, what), side: 1 }).range(line.to));
    prev = { key, n };
  }
  v.dispatch({ effects: s.ol.set.of(A.Decoration.set(out, true)) });
}
// ---- a person's latest change, gone to
const olKey = (p) => p.id || p.name;
// Their latest change under `under` (a file, a folder; null: the whole project): its file opened, and -- once its lines
// are in (olAsk) -- the first line of it selected.
function olGoTo(p, under = null) {
  let best = null;
  for (const [path, by] of Object.entries(ed.ol.files)) {
    if (under && !edUnder(path, under)) continue;
    const mine = by.find((x) => olKey(x) === olKey(p));
    if (mine && (!best || mine.at > best.at)) best = { path, at: mine.at };
  }
  if (!best) { paneNote(`${p.name} changed nothing here on Overleaf in the last ${edWindowSaid()}`); return; }
  ed.ol.goto = { path: best.path, key: olKey(p), name: p.name };
  if (ed.s && ed.s.path === best.path && ed.ol.path === best.path) olGoDue(ed.s);
  else edShowFile(best.path);                      // its lines asked for as it opens (olParts' viewed)
}
// The change to go to, if its file's lines are in: the first line of their latest one, selected.
function olGoDue(s) {
  const g = ed.ol.goto;
  if (!g || !s || s.path !== g.path || !s.ol || ed.ol.path !== g.path) return;
  ed.ol.goto = null;
  let at = -1, line = 0;
  for (const [n, l] of s.ol.found || []) {
    if (!l.who.some((x) => olKey(x) === g.key)) continue;
    if (l.at > at + 1) { at = l.at; line = n; }          // the latest; of one change's lines, its first
  }
  if (line) edShowFile(g.path, line);
  else paneNote(`${g.name}'s change to ${edRel(g.path)} isn't in your copy of the file yet: Dropbox hasn't brought it here, or those lines were changed here since`);
}

// "added “three”, “components”": a line's pieces, each quoted, the first few.
const olPieces = (did, list) => !list || !list.length ? ""
  : `${did} ${list.slice(0, 3).map((t) => `“${t.length > 60 ? t.slice(0, 60) + "…" : t}”`).join(", ")}${list.length > 3 ? ` and ${list.length - 3} more` : ""}`;
let OlChip = null;
function olChipWidget(A) {
  return OlChip ||= class extends A.WidgetType {
    constructor(who, at, what) { super(); this.who = who; this.at = at; this.what = what; }
    eq(o) { return olNames(o.who) === olNames(this.who) && o.at === this.at && o.what === this.what; }
    toDOM() {
      const n = el("span", { class: "ed-ol-chip" }, ...this.who.slice(0, 2).map(olChip));
      olHover(n, () => [olCardHead(this.who), el("div", { text: `Edited here: ${olWhen(this.at)}` }),
        this.what ? el("div", { class: "q", text: this.what }) : null].filter(Boolean));
      return n;
    }
    ignoreEvent() { return true; }
  };
}
const olChip = (p) => el("span", { class: "ed-ol-who", style: `--who: ${olColor(p)}`, text: olInitials(p) });
// A person's initials, pressed: their latest change under `under` (olGoTo).
// `rows()`: what its card says, worked out as it is shown (its "ago" as of then).
function olChipButton(p, under, rows) {
  const b = el("button", { type: "button", class: "ed-ol-who", style: `--who: ${olColor(p)}`,
    "aria-label": `${p.name}, last edit ${olWhen(p.at)}: click to go to it`,
    onmousedown: (ev) => ev.stopPropagation(),
    onclick: (ev) => { ev.preventDefault(); ev.stopPropagation(); olHideCard(); olGoTo(p, under); } }, olInitials(p));
  olHover(b, rows);
  return b;
}

// ---- the card a person's initials show on hover: drawn in the page, not the browser's own tooltip (which a page
// shown as a screencast, as the platform's Browser shows one, never draws)
// "1:19 PM (2 min ago)", or "Nov 23, 1:19 PM (…)" for another day.
function olWhen(at) {
  const d = new Date(at * 1000), today = d.toDateString() === new Date().toDateString();
  const t = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  return `${today ? t : `${d.toLocaleDateString([], { month: "short", day: "numeric" })}, ${t}`} (${ago(at)})`;
}
const olCard = { box: null, anchor: null, timer: 0, watch: 0 };
function olHover(node, rows) {
  node.addEventListener("mouseenter", () => olHoverIn(node, rows));
  node.addEventListener("mouseleave", olHoverOut);
}
function olHoverIn(node, rows) {
  clearTimeout(olCard.timer);
  olCard.timer = setTimeout(() => olShowCard(node, rows()), olCard.box ? 0 : 250);
}
function olHoverOut() { clearTimeout(olCard.timer); olCard.timer = setTimeout(olHideCard, 80); }
function olShowCard(anchor, rows) {
  olHideCard();
  const box = olCard.box = el("div", { class: "ed-ol-card", role: "tooltip" }, ...rows);
  olCard.anchor = anchor;
  document.body.append(box);
  const r = anchor.getBoundingClientRect(), w = box.offsetWidth, h = box.offsetHeight;
  box.style.left = `${Math.round(Math.max(8, Math.min(r.left + r.width / 2 - w / 2, window.innerWidth - w - 8)))}px`;
  box.style.top = `${Math.round(r.bottom + 6 + h > window.innerHeight - 8 ? r.top - h - 6 : r.bottom + 6)}px`;
  olCard.watch = setInterval(() => { if (!anchor.isConnected || !anchor.matches(":hover")) olHideCard(); }, 300);
}
function olHideCard() {
  clearInterval(olCard.watch);
  if (olCard.box) olCard.box.remove();
  olCard.box = olCard.anchor = null;
}
const olCardHead = (who) => el("div", { class: "hd" }, ...who.slice(0, 2).map(olChip),
  el("b", { text: olNames(who) }), el("span", { class: "q", text: "on Overleaf" }));
// Beside the header's actors' avatars: everyone who changed the project in the window, the latest first. Each person's
// initials one button, and the part holding them one, kept from one header to the next (edKeep: the header is drawn
// again every few seconds and at each edit -- a button made anew between a press and its release would take that click
// away, and a card shown over one would go with it).
function olWho(x) {
  const v = ed.ol.view, all = ed.ol.everyone;
  if (!v || !v.project || !all.length || (x && x !== ed.s)) return null;
  return edKeep("ol-people", "span", { class: "ed-ol-people" },
    ...all.slice(0, 5).map((p) => {
      const rows = () => [olCardHead([p]),
        el("div", { text: `Last edit: ${olWhen(p.at)}` }),
        el("div", { class: "q", text: `in ${edRel(p.path)}` }),
        el("div", { class: "q", text: `${p.files} file${p.files === 1 ? "" : "s"} changed in the last ${edWindowSaid()}` }),
        el("div", { class: "go", text: "Click to go to it" })];
      return edKeep(`ol-who:${olKey(p)}`, "button", { type: "button", class: "ed-ol-who", style: `--who: ${olColor(p)}`,
        "aria-label": `${p.name}, last edit ${olWhen(p.at)}: click to go to it`,
        onmousedown: (ev) => ev.stopPropagation(),
        onclick: (ev) => { ev.preventDefault(); ev.stopPropagation(); olHideCard(); olGoTo(p); },
        onmouseenter: (ev) => olHoverIn(ev.currentTarget, rows), onmouseleave: olHoverOut }, olInitials(p));
    }),
    all.length > 5 ? el("span", { class: "n", text: `+${all.length - 5}` }) : null);
}
// On a tree's row: who changed the file, or (a closed folder's) one in it.
function olRowMarks(path, dir) {
  const by = new Map();
  for (const [p, people] of Object.entries(ed.ol.files)) {
    if (dir ? !edUnder(p, path) : p !== path) continue;
    for (const x of people) if (!by.has(olKey(x)) || by.get(olKey(x)).at < x.at) by.set(olKey(x), x);
  }
  if (!by.size) return null;
  const people = [...by.values()].sort((a, b) => b.at - a.at);
  return el("span", { class: "ed-ol-row" }, ...people.slice(0, 3).map((p) => olChipButton(p, path, () => [olCardHead([p]),
    el("div", { text: `Last edit ${dir ? "in this folder" : "to this file"}: ${olWhen(p.at)}` }),
    el("div", { class: "go", text: "Click to go to it" })])));
}

// Its decorations, in each text file's view (edAdd's view).
function olField(s) {
  const A = s.A, set = A.StateEffect.define();
  const field = A.StateField.define({
    create: () => A.Decoration.none,
    update(deco, tr) {
      deco = deco.map(tr.changes);
      for (const e of tr.effects) if (e.is(set)) deco = e.value;
      return deco;
    },
    provide: (f) => A.EditorView.decorations.from(f),
  });
  s.ol = { set, sig: "" };
  return field;
}

// ---- the header's button, and its menu
// One button, made once and kept from one header to the next (edKeep), as Execute is: what it says and its title as the
// sign-in and the project are. The header is drawn again every few seconds and at each edit: a button made anew
// between a press and its release would take that click away, and the menu would be left anchored to one gone.
function olButton(x) {
  const v = ed.ol.view;
  if (!v || (x && x !== ed.s)) return null;          // a file shown, not edited (an image, a PDF): none
  const [cls, title, text] = !v.project && !v.synced && !v.signed_in
    ? ["ed-ol-btn quiet", "Link an Overleaf project to see who changed lines there", "Overleaf"]
    : !v.signed_in
      ? ["ed-ol-btn want", v.signed_out ? "Your Overleaf sign-in lapsed. Sign in again to see who changed lines there."
        : "Sign in to Overleaf to see who changed lines there",
      v.signing && v.signing.state === "open" ? "Signing in to Overleaf…" : v.signed_out ? "Overleaf: sign in again" : "Sign in to Overleaf"]
      : ["ed-ol-btn", !v.project ? "No Overleaf project for this folder. Click to link one."
        : `Overleaf project: ${v.project.name}. Who changed it there in the last ${edWindowSaid()} is shown by their initials.`,
      "Overleaf"];
  return edKeep("ol-button", "button", { type: "button", class: cls, title, onclick: (ev) => olOpenPop(ev.currentTarget) },
    text);
}
function olOpenPop(anchor) {
  if (ed.ol.pop) return olClosePop();
  const box = el("div", { class: "ed-sendpop ed-olpop", role: "dialog", "aria-label": "Overleaf" });
  ed.ol.pop = { box, anchor, off: null, linking: false };
  const outside = (ev) => { if (!box.contains(ev.target) && !anchor.contains(ev.target)) olClosePop(); };
  const esc = (ev) => { if (ev.key === "Escape") olClosePop(); };
  document.addEventListener("pointerdown", outside, true);
  document.addEventListener("keydown", esc, true);
  ed.ol.pop.off = () => { document.removeEventListener("pointerdown", outside, true); document.removeEventListener("keydown", esc, true); };
  document.body.append(box);
  olDrawPop();
}
// The menu drawn again as what it says changed -- not while a project's link is typed in it.
function olRedrawPop() { if (ed.ol.pop && !ed.ol.pop.linking) olDrawPop(); }
function olClosePop() {
  const p = ed.ol.pop;
  if (!p) return;
  ed.ol.pop = null;
  p.off(); p.box.remove();
}
async function olDo(path, body = {}) {
  try { ed.ol.view = await post(`overleaf/${path}`, body); ed.ol.err = ""; }
  catch (e) { ed.ol.err = e.message; }
  if (ed.s && ed.s.ol) ed.s.ol.sig = "";
  await olLoad();
}
// Who changed the open file (no file open: the project) in the window, as Overleaf's history has it (overleaf/files) --
// as the header and the tree have it, whether or not Dropbox has brought the change here yet: one of whose no line here
// is marked, said not in the file here yet (Dropbox has not brought it, or its lines were changed here since).
function olMenuWho() {
  const win = edWindowSaid(), open = ed.s && ed.s.path;
  if (!open) {
    const all = ed.ol.everyone;
    return el("div", { class: "ed-ol-say quiet", text: all.length
      ? `Changed on Overleaf in the last ${win}: ${all.map((p) => `${p.name}, ${p.files} file${p.files === 1 ? "" : "s"}, last edit ${olWhen(p.at)}`).join("; ")}`
      : `No one else changed this project on Overleaf in the last ${win}.` });
  }
  const who = ed.ol.files[open] || [];
  const here = new Set(ed.ol.path === open ? ed.ol.people.map(olKey) : []);
  return el("div", { class: "ed-ol-say quiet", text: who.length
    ? `Changed this file on Overleaf in the last ${win}: ${who.map((p) => `${p.name}, last edit ${olWhen(p.at)}${here.has(olKey(p)) ? "" : " (not in your copy of the file yet)"}`).join("; ")}`
    : `No one else changed this file on Overleaf in the last ${win}.` });
}
function olDrawPop() {
  const p = ed.ol.pop, v = ed.ol.view;
  if (!p || !v) return;
  const rows = [];
  const signing = v.signing && v.signing.state === "open";
  if (!v.signed_in) {
    rows.push(el("div", { class: "ed-ol-say", text: v.signed_out
      ? "Your Overleaf sign-in lapsed. Sign in again to see who changed this paper's lines on Overleaf."
      : "Sign in to Overleaf to see who changed this paper's lines there. A Chrome window opens on Overleaf's sign-in; sign in any way you like, and it closes by itself." }));
    if (signing) rows.push(el("div", { class: "ed-ol-row" }, el("span", { class: "ed-ol-wait", text: "Waiting for you to sign in, in the Chrome window…" }),
      el("button", { type: "button", onclick: () => olDo("cancel") }, "Cancel")));
    else rows.push(el("div", { class: "ed-ol-row" }, el("button", { type: "button", class: "primary", onclick: () => olDo("signin") }, "Sign in")));
    if (v.signing && v.signing.state === "failed") rows.push(el("div", { class: "ed-ol-err", text: v.signing.error || "The sign-in failed." }));
    if (v.signing && v.signing.state === "timeout") rows.push(el("div", { class: "ed-ol-err", text: "The sign-in window closed after waiting a long while." }));
  } else {
    rows.push(el("div", { class: "ed-ol-row" }, el("span", { class: "ed-ol-say", text: `Signed in as ${v.signed_in.email || "you"}` }),
      el("button", { type: "button", onclick: () => olDo("signout") }, "Sign out")));
    rows.push(el("div", { class: "ed-ol-say", text: v.project
      ? `Project: ${v.project.name}${v.project.how === "auto" ? " (this folder is its Dropbox copy)" : " (linked)"}`
      : v.synced ? `No project of yours is called “${v.synced}”. Link it by its Overleaf link:` : "No Overleaf project for this folder. Link one by its Overleaf link:" }));
    if (v.project) rows.push(olMenuWho());
    if (!v.project || p.linking) {
      const input = el("input", { type: "url", class: "ed-ol-url", placeholder: "https://www.overleaf.com/project/…", "aria-label": "The project's Overleaf link" });
      input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") olDo("link", { url: input.value }); });
      rows.push(el("div", { class: "ed-ol-row" }, input, el("button", { type: "button", onclick: () => olDo("link", { url: input.value }) }, "Link")));
      setTimeout(() => input.focus(), 0);
    } else {
      rows.push(el("div", { class: "ed-ol-row" },
        el("button", { type: "button", onclick: () => { p.linking = true; olDrawPop(); } }, "Link another project…"),
        v.project.how === "set" ? el("button", { type: "button", onclick: () => olDo("link", { url: "" }) }, "Use the folder's own") : null));
    }
  }
  if (ed.ol.err) rows.push(el("div", { class: "ed-ol-err", text: ed.ol.err }));
  p.box.replaceChildren(el("div", { class: "ed-send-hd", text: "Overleaf" }), ...rows);
  const r = p.anchor.getBoundingClientRect(), w = Math.min(360, window.innerWidth - 16);
  p.box.style.width = `${w}px`;
  p.box.style.left = `${Math.round(Math.max(8, Math.min(r.right - w, window.innerWidth - w - 8)))}px`;
  p.box.style.top = `${Math.round(r.bottom + 6)}px`;
}

// Its parts, for latex.js to give to edAdd; started once the panel is (olStart).
export const olParts = { head: olButton, who: olWho, marks: olRowMarks, view: olField,
  windowPicked: () => { olFiles(); olAsk(true); },        // the Changes window picked: asked again at once
  viewed: (s) => { s.ol.sig = ""; olMark(s, ed.ol.path === s.path ? ed.ol.lines : []); olAsk(true); } };
export function olStart() {
  if (!galaxia) return;
  olLoad();
  clearInterval(ed.ol.timer);
  ed.ol.timer = setInterval(() => { olAsk(); if (!document.hidden) olFiles(); }, OL_EVERY);
}
