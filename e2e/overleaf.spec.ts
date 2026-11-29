// Who changed the paper on Overleaf, in the LaTeX editor's header (panel/overleaf.js): its Overleaf button and the
// initials of each co-author who changed the project there, each kept from one header to the next (galaxia-fileedit's
// edKeep) -- the header is drawn again every few seconds and at each edit, and a control made anew between a press and
// its release would take that click away. Here it is drawn again at each press itself, every time. Overleaf is stood in
// for by the panel's requests to its backend (overleaf, overleaf/files, overleaf/changes), answered here: a project
// linked and signed in, and a co-author who changed one of its files a minute ago. Its menu says who changed the file
// open -- with none open, the project -- as Overleaf's history has it, whether or not their change is in the file here.
import fs from "node:fs";
import path from "node:path";
import type { Route } from "@playwright/test";
import * as galaxia from "./galaxia/test";
import { expect, test } from "./galaxia/test";
import { NOW } from "./galaxia/home";
import { editorPanel, endEditor, project, startEditor } from "./latex-home";

// The apps' frames in one process in Chrome (Galaxia's oneProcess): the editor closed by its row's card (endEditor's
// closePanel) is a hover from the page into the Sidebar's frame -- the list, where Galaxia draws it -- and on to its
// card's popup, which Playwright's pointer does not carry across processes. A Galaxia from before the Sidebar ships none,
// and needs none: its list is the page's own.
(galaxia as { oneProcess?: () => void }).oneProcess?.();

test("its Overleaf button and a co-author's initials take their click though the header is drawn again between press and release", async ({
  page,
  request,
}) => {
  const { repo } = project();
  fs.writeFileSync(path.join(repo, "paper.tex"), "\\documentclass{article}\n\\begin{document}\nHello.\n\\end{document}\n");
  fs.writeFileSync(path.join(repo, "intro.tex"), "Intro.\n");
  const ada = { id: "u1", name: "Ada Lovelace", at: NOW - 60, files: 1, path: path.join(repo, "intro.tex") };
  const answer = (json: unknown) => (route: Route) => route.fulfill({ json });
  await page.route(
    (u) => u.pathname === "/api/overleaf",
    answer({ signed_in: { email: "me@example.com", user_id: "me" }, project: { id: "p1", name: "Paper", how: "set" } }),
  );
  await page.route((u) => u.pathname === "/api/overleaf/files", answer({ files: { [ada.path]: [ada] }, people: [ada] }));
  await page.route((u) => u.pathname === "/api/overleaf/changes", answer({ lines: [], people: [] }));
  const { sid, src } = await startEditor(page, repo);
  const panel = editorPanel(page);
  await panel.locator(".ed-row", { hasText: "paper.tex" }).first().click();
  await expect(panel.locator(".cm-content")).toContainText("Hello.");
  await expect(panel.locator(".ed-head .ed-status")).toHaveText("Saved");

  // from now on each press in the header draws it again (edHead) before anything else has it
  const frame = page.frames().find((f) => f.url().startsWith(src.origin))!;
  await frame.evaluate(async (module) => {
    const { edHead } = (await import(module)) as { edHead: () => void };
    const w = window as unknown as { pressed: number };
    w.pressed = 0;
    document.querySelector(".ed-head")!.addEventListener(
      "mousedown",
      () => {
        w.pressed++;
        edHead();
      },
      true,
    );
  }, "/api/fileedit/editor.js");
  const presses = () => frame.evaluate(() => (window as unknown as { pressed: number }).pressed);

  // the Overleaf button: its menu opened, and closed again
  const button = panel.locator(".ed-head .ed-ol-btn");
  await button.click();
  await expect(panel.locator(".ed-olpop")).toContainText("Project: Paper");
  await button.click();
  await expect(panel.locator(".ed-olpop")).toHaveCount(0);
  // a co-author's initials: their latest change opened, in another file
  const initials = panel.locator(".ed-head .ed-ol-people .ed-ol-who");
  await expect(initials).toHaveText("AL");
  await initials.click();
  await expect(panel.locator(".ed-head .ed-path")).toContainText("intro.tex");
  await expect(panel.locator(".cm-content")).toContainText("Intro.");
  expect(await presses()).toBe(3);
  await endEditor(page, request, sid, src);
});

test("its Overleaf menu says who changed the file there from Overleaf's history, their change in the file here yet or not", async ({
  page,
  request,
}) => {
  const { repo } = project();
  fs.writeFileSync(path.join(repo, "paper.tex"), "\\documentclass{article}\n\\begin{document}\nHello.\n\\end{document}\n");
  fs.writeFileSync(path.join(repo, "intro.tex"), "Intro.\n");
  const ada = { id: "u1", name: "Ada Lovelace", at: NOW - 60, files: 1, path: path.join(repo, "intro.tex") };
  let history: { files: Record<string, object[]>; people: object[] } = { files: {}, people: [] };
  await page.route(
    (u) => u.pathname === "/api/overleaf",
    (route: Route) =>
      route.fulfill({
        json: { signed_in: { email: "me@example.com", user_id: "me" }, project: { id: "p1", name: "Paper", how: "set" } },
      }),
  );
  await page.route((u) => u.pathname === "/api/overleaf/files", (route: Route) => route.fulfill({ json: history }));
  // none of her lines here: Dropbox hasn't brought her change yet
  await page.route((u) => u.pathname === "/api/overleaf/changes", (route: Route) =>
    route.fulfill({ json: { lines: [], people: [] } }),
  );
  const { sid, src } = await startEditor(page, repo);
  const panel = editorPanel(page);
  const button = panel.locator(".ed-head .ed-ol-btn");
  const menu = panel.locator(".ed-olpop");

  // no file open: the project's
  await button.click();
  await expect(menu).toContainText("No one else changed this project on Overleaf in the last");
  // her change come in while it is open (overleaf/files, asked every few seconds): drawn again, saying so
  history = { files: { [ada.path]: [ada] }, people: [ada] };
  await expect(menu).toContainText("Changed on Overleaf in the last", { timeout: 15_000 });
  await expect(menu).toContainText("Ada Lovelace, 1 file, last edit");
  await button.click();
  await expect(menu).toHaveCount(0);
  // her file open: her change, from Overleaf's history, not in the file here yet
  await panel.locator(".ed-row", { hasText: "intro.tex" }).first().click();
  await expect(panel.locator(".cm-content")).toContainText("Intro.");
  await button.click();
  await expect(menu).toContainText("Changed this file on Overleaf in the last");
  await expect(menu).toContainText("Ada Lovelace, last edit");
  await expect(menu).toContainText("(not in your copy of the file yet)");
  await button.click();
  // a file she didn't change
  await panel.locator(".ed-row", { hasText: "paper.tex" }).first().click();
  await expect(panel.locator(".cm-content")).toContainText("Hello.");
  await button.click();
  await expect(menu).toContainText("No one else changed this file on Overleaf in the last");
  await button.click();
  await endEditor(page, request, sid, src);
});
