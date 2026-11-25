# LaTeX Editor

Edit a paper's LaTeX live with your actors, build it and see the PDF: the paper's files edited by you and
the actors at once, and beside them its build -- latexmk on its main .tex unless you or an agent set another command
-- with the PDF it makes, SyncTeX from a line to its place in the PDF and back, and the build's errors and warnings on
their lines. One per folder, with an agent of its own.

An app of [Galaxia](https://github.com/szeighami/Galaxia) (`app.toml`: what it is, its tools, what it may do). Its
backend is the Python package `galaxia_latex` (`python -m galaxia_latex.backend`), its panel `panel/`.

Its builds run latexmk and synctex where they are installed; signing in to Overleaf, a Chrome.

## Install

From Galaxia's Apps page, or:

```sh
ag apps install https://github.com/szeighami/galaxia-latex
```

Galaxia shows what the app may do and asks before it installs it.

## Develop

A venv with Galaxia and this app installed (Python 3.11 or newer), and the browser tests' Node packages (Node 22,
pnpm through corepack):

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install "galaxia[dashboard] @ git+https://github.com/szeighami/Galaxia"   # or: pip install -e "../Galaxia[dashboard]"
pip install -e .
corepack pnpm install --frozen-lockfile
corepack pnpm exec playwright install chromium firefox webkit
```

Galaxia installed with `-e` from a checkout builds its dashboard's page when the dashboard first starts; build it once
before the browser tests: `python -m application_layer.dashboard.page_build`. To try the app in a dashboard of your
own, add the folder holding this one to `AG_APPS_PATH` and restart the dashboard.

## Test

With the venv active (Galaxia's `application_layer/testing/README.md` says how each works):

```sh
python -m unittest discover -s tests                                           # its Python tests
python -m galaxia_app.conformance --app . -- python -m galaxia_latex.backend   # its backend against the protocol
python -m application_layer.testing.lint_panels                                # its panel, linted
corepack pnpm e2e                                                              # its browser tests: Chromium, Firefox, WebKit
```

`corepack pnpm e2e --project=firefox` runs one engine; `GALAXIA_E2E_PORT` sets the test dashboard's port.

## CI

`.github/workflows/tests.yml` runs all of these on each pull request and push to `main` (and by hand, against a
Galaxia branch if given). Galaxia's repository is private, so CI checks it out with a deploy key:

1. `ssh-keygen -t ed25519 -N "" -C galaxia-latex-ci -f galaxia_deploy_key`
2. In szeighami/Galaxia, Settings > Deploy keys: add `galaxia_deploy_key.pub`, read-only.
3. Here, Settings > Secrets and variables > Actions: a secret `GALAXIA_DEPLOY_KEY` holding `galaxia_deploy_key` (the
   private key). Then delete both files.

Without the secret, a run says so in a notice and runs no tests.
