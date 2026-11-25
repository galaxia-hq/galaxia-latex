// What the LaTeX editor's browser tests share: a project to open -- a git repository the test makes, with a script that
// draws an SVG -- a file opened as an agent's link to it opens it (`ag://latex/file/<path>`, drawn as Chat draws a
// message and clicked), the app's pane and panel, one started from the menu on a folder with its actor (and closed
// again), the calls its panel makes over its own connection to Galaxia held or changed by the test (`holdCalls`), and
// what a preview's PDF viewer says.
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import type { APIRequestContext, Page } from "@playwright/test";
import { atEnd, closePanel, expect, streamsAsRequests } from "./galaxia/test";
import { CLAUDE, openActor } from "./galaxia/home";

export const editorPane = (page: Page) => page.locator("#top-row > .app-pane[data-app=latex]");
export const editorPanel = (page: Page) => editorPane(page).frameLocator("iframe");

export function project(): { repo: string; plot: string } {
  const repo = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "galaxia-latex-")));
  const plot = path.join(repo, "plot.py");
  fs.writeFileSync(
    plot,
    'print(\'drawing\')\nopen(\'out.svg\', \'w\').write(\'<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><rect width="40" height="40" fill="#3a7"/></svg>\')\n',
  );
  const env = {
    ...process.env,
    GIT_AUTHOR_NAME: "t",
    GIT_AUTHOR_EMAIL: "t@t",
    GIT_COMMITTER_NAME: "t",
    GIT_COMMITTER_EMAIL: "t@t",
  };
  execFileSync("git", ["init", "-q"], { cwd: repo, env });
  execFileSync("git", ["add", "."], { cwd: repo, env });
  execFileSync("git", ["commit", "-qm", "init"], { cwd: repo, env });
  return { repo, plot };
}

/** For expect.poll: what pdf.js's viewer in a preview says of its PDF -- `expr`, of its PDFViewerApplication `app` -- or
 * null while there is no viewer, or none with its PDF loaded yet. A viewer's frame is there before pdf.js has run in it
 * (no PDFViewerApplication yet), and expect.poll does not call again after a call that throws. */
export const inPdf = (page: Page, expr: string) => async () => {
  const viewer = page.frames().find((f) => /\/_ag\/lib\/pdfjs\/web\/viewer\.html/.test(f.url()));
  if (!viewer) return null;
  return viewer
    .evaluate(`(app => (app && app.pdfDocument ? ${expr} : null))(globalThis.PDFViewerApplication)`)
    .catch((e: Error) => `not read: ${e.message}`); // its frame gone meanwhile (a PDF built again): read again
};

/** A message's words in the actor's pane, drawn as Chat draws them (the page's markdown): its first link. */
async function says(page: Page, id: string, md: string) {
  await page.locator("#pane-here").evaluate(
    (here, [id, text]) => {
      const ag = (window as unknown as { agPage: { ui: { markdown: (t: string) => HTMLElement } } }).agPage;
      const box = ag.ui.markdown(text);
      box.id = id;
      Object.assign(box.style, { position: "absolute", left: "40px", top: "60px", zIndex: "50" });
      here.append(box);
    },
    [id, md],
  );
  return page.locator(`#${id} a`).first();
}

let links = 0;
const folderOf = new WeakMap<Page, string>(); // the folder a LaTeX editor the page opens with none named is opened on
/** The file opened in a LaTeX editor as an agent's link to it opens it: the one open takes it, else a new one -- on the
 * file's folder: the test home's actors work in a folder that is not there (a link of theirs names none), so the
 * page's open of one is given the file's. */
export async function openFile(page: Page, file: string) {
  if (!folderOf.has(page))
    await page.route("**/api/apps/open", async (route) => {
      const b = route.request().postDataJSON() as { folder?: string | null };
      await route.continue({ postData: JSON.stringify({ ...b, folder: b.folder || folderOf.get(page) }) });
    });
  folderOf.set(page, path.dirname(file));
  const n = ++links;
  const link = await says(page, `said-${n}`, `[${path.basename(file)}](ag://latex/file${file})`);
  await link.click();
  await expect(editorPane(page)).toHaveCount(1);
  await expect(editorPanel(page).locator(".ed-head .ed-path")).toContainText(path.basename(file));
  await expect(editorPanel(page).locator(".cm-content")).toHaveCount(1);
  await page.locator(`#said-${n}`).evaluate((el) => el.remove());
}

/** Claude Code set up here, and only it -- whatever the machine has (CI: none) -- so what starts an actor is offered:
 * the home read by requests, which this route answers, its stream held back. Before the page opens. */
export async function claudeRuns(page: Page) {
  await page.route("**/api/home", async (route) => {
    const home = await (await route.fetch()).json();
    home.harnesses = ["claude"];
    home.harness_info.claude = { ...home.harness_info.claude, runs: true };
    await route.fulfill({ json: home });
  });
  await streamsAsRequests(page);
  await page.route("**/api/stream*", (route) => route.abort());
}

const started = new Set<string>(); // the actors of the apps started, not yet forgotten

/** A LaTeX editor started from the menu on `repo`, with its actor (Claude Code set up here, the page's stream held back;
 * the actor's session is only made, never run): the actor's row, and how to put the home back. */
export async function startEditor(page: Page, repo: string) {
  await claudeRuns(page);
  await openActor(page, CLAUDE);
  const row = page.locator("#agents .gatherer-row").first();
  await row.hover();
  await row.locator("button.new-more").click();
  await page.locator(".row-menu[role=menu]").getByText("LaTeX Editor…", { exact: true }).click();
  const box = page.locator(".start-box[role=dialog]", { hasText: "New LaTeX Editor" });
  await box.locator("input").fill(repo);
  await box.locator("button.go").first().click();
  await expect(editorPane(page)).toHaveCount(1);
  // the app and its actor, one task (the dashboard's task_links.py): the task's row shown, the app's mark among its
  // faces; its actor, the one attached to the app's instance
  const actor = page.locator("#agents .agent.task:has(> .a-main[aria-current=true])");
  await expect(actor.locator(".t-faces img.t-app")).toHaveAttribute("src", "/apps/mark/latex.svg");
  await expect(actor.locator(".t-faces .t-face")).toHaveCount(1);
  const src = new URL((await editorPane(page).locator("iframe").getAttribute("src")) || "");
  const listed = await (await page.request.get(`/api/apps?gatherer=${src.searchParams.get("gatherer")}`)).json();
  const sid: string = (listed.attached[src.searchParams.get("instance") || ""] || [])[0] || "";
  expect(sid).toMatch(/^[0-9a-f-]{36}$/);
  started.add(sid);
  atEnd(async (p) => {
    // the test failed before its endEditor: the actor forgotten all the same (the app closed with every app)
    if (started.delete(sid)) await p.request.post("/api/discard", { data: { session_id: sid } });
  });
  return { actor, sid, src };
}

/** The home as it was, for the tests after: the app closed, its actor (never started) forgotten. */
export async function endEditor(page: Page, request: APIRequestContext, sid: string, src: URL) {
  await closePanel(page, editorPane(page));
  await expect(editorPane(page)).toHaveCount(0);
  const closed = await request.post("/api/apps/close", {
    data: { gatherer: src.searchParams.get("gatherer"), instance: src.searchParams.get("instance") },
  });
  expect(closed.ok()).toBe(true);
  const discarded = await request.post("/api/discard", { data: { session_id: sid } });
  expect(discarded.ok(), await discarded.text()).toBe(true);
  started.delete(sid);
}

/** The calls named in `held` its panel makes over its own connection to Galaxia (/_galaxia/ws), answered by the test --
 * each with what its function returns -- the rest passed on to the dashboard; and the answers to those named in
 * `replies` changed by them on their way back. Before the panel opens. -> the calls held, as they come. */
export async function holdCalls(
  page: Page,
  held: Record<string, (args: Record<string, unknown>) => unknown>,
  replies: Record<string, (value: unknown) => unknown> = {},
): Promise<{ call: string; args: Record<string, unknown> }[]> {
  const calls: { call: string; args: Record<string, unknown> }[] = [];
  await page.routeWebSocket(/\/_galaxia\/ws\?/, (ws) => {
    const server = ws.connectToServer();
    const asked = new Map<number, string>(); // a call whose answer is changed: its id -> its name
    ws.onMessage((raw) => {
      if (typeof raw === "string") {
        let m: { id?: number; call?: string; args?: Record<string, unknown> } | null = null;
        try {
          m = JSON.parse(raw);
        } catch {
          m = null;
        }
        if (m && m.call && m.id !== undefined && held[m.call]) {
          calls.push({ call: m.call, args: m.args || {} });
          const value = held[m.call](m.args || {});
          ws.send(JSON.stringify({ reply: m.id, value: value === undefined ? null : value }));
          return;
        }
        if (m && m.call && m.id !== undefined && replies[m.call]) asked.set(m.id, m.call);
      }
      server.send(raw);
    });
    server.onMessage((raw) => {
      if (typeof raw === "string" && asked.size) {
        let m: { reply?: number; value?: unknown; error?: string; bytes?: number } | null = null;
        try {
          m = JSON.parse(raw);
        } catch {
          m = null;
        }
        if (m && m.reply !== undefined && asked.has(m.reply) && !m.error && !m.bytes) {
          const name = asked.get(m.reply)!;
          asked.delete(m.reply);
          ws.send(JSON.stringify({ ...m, value: replies[name](m.value) }));
          return;
        }
      }
      ws.send(raw);
    });
  });
  return calls;
}
