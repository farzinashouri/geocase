# Contributing to GeoCase

The full workflow lives in [docs/contributing/workflow.md](docs/contributing/workflow.md). This page is the short version.

## Environments

Two are maintained deliberately and are not interchangeable:

- **conda `geocase` (Python 3.14)** — `conda env create -f environment.yml && conda activate geocase`. The only environment with GDAL (`osgeo`). Use it for anything touching `examples/` or fixture generation.
- **`.venv` (CI mirror, Python 3.11)** — `python3.11 -m venv .venv && .venv/bin/python -m pip install -e ".[dev]"`. Use it to reproduce a CI failure at the supported floor.

## Rules

- **Test first.** Write the failing test, watch it fail, then write the code that makes it pass.
- **Docs follow code** in the same change. Generated files (`docs/_generated/*`, catalog pages, checksums) are regenerated, never hand-edited.
- **Corpus changes are named** in `CHANGELOG.md` by case id and by what changed.
- **If you edit `CHANGELOG.md`**, run `python scripts/generate_changelog_page.py` and commit
  `docs/changelog.md` in the same pull request. CI fails if the two files differ. The script
  needs only Python, no conda environment.
- Adding a case: see [docs/adding-a-case.md](docs/adding-a-case.md).

## Gates

```bash
pytest tests -q
ruff format --check src tests && ruff check src tests
mypy src
mkdocs build --strict
```

Catalog gates are listed in [CLAUDE.md](CLAUDE.md) and need the conda environment.

## Before you open a pull request

Comment on the issue first and wait for a reply, so that two people don't do
the same work. If there is no issue, open one. A typo or a broken link needs
neither.

The label `agent:ready` marks work planned for the maintainer's own agent. It
is not an open invitation: ask before you take one.

## Using AI tools

AI-assisted contributions are welcome. GeoCase is built with AI help too. The
same rules apply to everyone:

- **Say so.** Name the tool in the pull request and say what it did.
- **A person checks it first.** Read the whole diff, run the tests, and be able
  to explain every change. List only checks that you really ran.
- **A person answers.** Reply to review questions yourself.
- **No unattended agents.** Don't point an agent at this repository to find
  issues and open pull requests without a person reviewing each one.
- **One at a time.** Until your first pull request is merged, keep one open.

The pull request template asks about these points. The maintainer may also ask
you a question about the change before reviewing it.

Pull requests that don't follow these rules may be closed without a full
review. You are welcome to come back with one that does.

## Found a bug?

Open an issue with the bug report template. Include the case id and a minimal repro.
