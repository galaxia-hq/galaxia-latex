// What the LaTeX editor's browser tests share: a project to open -- a git repository the test makes, with a script that
// draws an SVG -- a file opened as an agent's link to it opens it (`ag://latex/file/<path>`, drawn as Chat draws a
// message and clicked), the app's pane and panel, one started from the menu on a folder with its actor (and closed
// again), and what a preview's PDF viewer says. The calls its panel makes over its own connection to Galaxia are held or
// changed with Galaxia's `holdCalls` (./galaxia/test).
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import type { APIRequestContext, FrameLocator, Page } from "@playwright/test";
import { atEnd, closePanel, expect } from "./galaxia/test";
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
  const viewer = page.frames().find((f) => /\/api\/fileedit\/pdfjs\/web\/viewer\.html/.test(f.url()));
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
  if (!folderOf.has(page)) await opensAt(page, () => folderOf.get(page));
  folderOf.set(page, path.dirname(file));
  const n = ++links;
  const link = await says(page, `said-${n}`, `[${path.basename(file)}](ag://latex/file${file})`);
  await link.click();
  await expect(editorPane(page)).toHaveCount(1);
  await expect(editorPanel(page).locator(".ed-head .ed-path")).toContainText(path.basename(file));
  await expect(editorPanel(page).locator(".cm-content")).toHaveCount(1);
  await page.locator(`#said-${n}`).evaluate((el) => el.remove());
}

/** The page's opens of a LaTeX editor that name no folder given `folder()`'s: on the page's own connection (the system
 * tier's apps.open: Galaxia's shipped opensAs) -- or, a Galaxia from before it ships one (galaxia/connection.ts), its
 * POST /api/apps/open. */
async function opensAt(page: Page, folder: () => string | undefined) {
  const connection = await import("./galaxia/connection").catch(() => null);
  if (connection)
    return connection.opensAs(page, (args, go) => {
      if (args.app !== "latex" || args.folder) return false;
      go.pass({ ...args, folder: folder() });
      return true;
    });
  await page.route("**/api/apps/open", async (route) => {
    const b = route.request().postDataJSON() as { folder?: string | null };
    await route.continue({ postData: JSON.stringify({ ...b, folder: b.folder || folder() }) });
  });
}

/** Claude Code set up here, and only it -- whatever the machine has (CI: none) -- so what starts an actor is offered:
 * in the home the page follows, held still from its first. Before the page opens. */
export async function claudeRuns(page: Page) {
  const runs = (home: { harnesses: string[]; harness_info: Record<string, object> }) => {
    home.harnesses = ["claude"];
    home.harness_info.claude = { ...home.harness_info.claude, runs: true };
    return home;
  };
  await homeAs(page, runs);
  // and the list's (the Sidebar's), which follows the home on its own connection -- a Galaxia from before it ships no
  // such helper (galaxia/sidebar.ts), and its list reads the page's home
  const sidebar = await import("./galaxia/sidebar").catch(() => null);
  if (sidebar) await sidebar.sidebarHomeAs(page, runs);
}

/** A home as a test changes it: JSON, read as it comes. */
type Home = ReturnType<typeof JSON.parse>;
/** The home the page follows as `change` makes it, held still from its first, as a load reads it: on the page's own
 * connection (the system tier's home.watch: Galaxia's shipped pageHomeAs) -- or, a Galaxia from before it ships one
 * (galaxia/connection.ts), its GET /api/home, its streams held back. */
async function homeAs(page: Page, change: (home: Home) => Home) {
  type Connection = {
    pageHomeAs?: (page: Page, change: (home: Home) => Home, o: { still: boolean }) => Promise<unknown>;
  };
  const connection = (await import("./galaxia/connection").catch(() => null)) as Connection | null;
  if (connection?.pageHomeAs) return void (await connection.pageHomeAs(page, change, { still: true }));
  await page.route("**/api/home", async (route) => {
    await route.fulfill({ json: change(await (await route.fetch()).json()) });
  });
  const galaxia = (await import("./galaxia/test")) as unknown as { streamsAsRequests: (page: Page) => Promise<void> };
  await galaxia.streamsAsRequests(page);
  await page.route("**/api/stream*", (route) => route.abort());
}

const started = new Set<string>(); // the actors of the apps started, not yet forgotten

/** A LaTeX editor started from the menu on `repo`, with its actor (Claude Code set up here, the page's stream held back;
 * the actor's session is only made, never run): the actor's row, and how to put the home back. */
export async function startEditor(page: Page, repo: string) {
  await claudeRuns(page);
  await openActor(page, CLAUDE);
  const row = (await list(page)).locator("#agents .gatherer-row").first();
  await row.hover();
  await row.locator("button.new-more").click();
  await (await listMenus(page)).locator(".row-menu[role=menu]").getByText("LaTeX Editor…", { exact: true }).click();
  const box = (await listMenus(page)).locator(".start-box[role=dialog]", { hasText: "New LaTeX Editor" });
  await box.locator("input").fill(repo);
  await box.locator("button.go").first().click();
  await expect(editorPane(page)).toHaveCount(1);
  // the app and its actor, one task (the platform's task_links.py): the task's row shown, the app's mark among its
  // faces; its actor, the one attached to the app's instance
  const actor = (await list(page)).locator("#agents .agent.task:has(> .a-main[aria-current=true])");
  const mark = /^(https?:\/\/[^/]+)?\/apps\/mark\/latex\.svg$/; // (the Sidebar's frame, of an origin of its own: the whole address)
  await expect(actor.locator(".t-faces img.t-app")).toHaveAttribute("src", mark);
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

const SIDEBAR = "#slot-side > .app-pane[data-app=sidebar] > iframe";
/** The list of actors where Galaxia draws it: the Sidebar's frame, in the list's column -- or, a Galaxia from before it,
 * the page itself. */
export async function list(page: Page): Promise<Page | FrameLocator> {
  return (await page.locator(SIDEBAR).count()) ? page.frameLocator(SIDEBAR) : page;
}
/** Where the list's menus and boxes open: the Sidebar's popup (its page, once placed), or the page itself. */
export async function listMenus(page: Page): Promise<Page | FrameLocator> {
  return (await page.locator(SIDEBAR).count())
    ? page.locator(".app-popup[data-app=sidebar]:not(.waiting):not(.placing):not(.grow)").frameLocator("iframe")
    : page;
}
