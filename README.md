# mlrd.se

My personal site. Markdown files in `content/`, built by `build.py` into a `build/` directory.

## Commands

- `uv run python build.py` — rebuild static HTML from `content/*.md` into `build/`
- `cd build && uv run python -m http.server` — preview at http://localhost:8000
