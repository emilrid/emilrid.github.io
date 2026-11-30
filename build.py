#!/usr/bin/env python3
"""Build the site: content/*.md -> *.html"""
import re
from pathlib import Path
import shutil

SRC = Path("content")
OUT = Path("build")

import tomllib

def parse_front_matter(text):
    m = re.match(r"^\[meta\]\n(.*?)\n\n(.*)", text, re.DOTALL)
    if not m:
        return {}, text
    fm, body = m.groups()
    meta = tomllib.loads(fm)
    return meta, body

def render_meta(meta):
    if not meta:
        return ""
    parts = []
    for key, value in meta.items():
        if key == "title":
            continue
        if isinstance(value, bool):
            value = "true" if value else "false"
        elif isinstance(value, list):
            value = ", ".join(str(v) for v in value)
        parts.append(f'<span class="meta-item"><strong>{key}:</strong> {value}</span>')
    if not parts:
        return ""
    return f'<div class="meta">{"".join(parts)}</div>'


def link_html(href):
    # Rewrite source-relative .md links to their .html build target
    if href.endswith(".md"):
        return href[:-3] + ".html"
    return href

def md_to_html(md):
    # Escape HTML in the raw markdown, then convert markdown constructs.
    # Fenced code blocks first (placeholder, re-insert later)
    blocks = []
    def stash(m):
        lang = m.group(1) or ""
        code = m.group(2).strip("\n").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        blocks.append(f'<pre><code>{code}</code></pre>')
        return f"\x00BLOCK{len(blocks)-1}\x00"
    text = re.sub(r"```([^\n]*)\n(.*?)```", stash, md, flags=re.DOTALL)
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    # Stash inline code first so emphasis regexes ignore its contents
    inline_code = []
    def stash_inline(m):
        inline_code.append(m.group(1).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
        return f"\x00INLINE{len(inline_code)-1}\x00"
    text = re.sub(r"`([^`]+)`", stash_inline, text)
    # Images / videos
    def media(m):
        alt, src = m.group(1), m.group(2)
        if src.lower().endswith((".mov", ".mp4", ".webm")):
            return f'<figure><video src="{src}" controls></video><figcaption>{alt}</figcaption></figure>'
        return f'<figure><img src="{src}" alt="{alt}"><figcaption>{alt}</figcaption></figure>'
    text = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", media, text)
    # Links
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", lambda m: f'<a href="{link_html(m.group(2))}">{m.group(1)}</a>', text)
    # Headings (h1..h6)
    text = re.sub(r"^(#{1,6}) (.*)$", lambda m: f"<h{len(m.group(1))}>{m.group(2)}</h{len(m.group(1))}>", text, flags=re.MULTILINE)
    # Bold/italic
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\w)\*([^*]+)\*(?!\w)", r"<em>\1</em>", text)
    # Inline code restore happens after all transforms
    # Lists
    def list_block(m):
        items = []
        for line in m.group(0).strip().splitlines():
            line = re.sub(r"^[-*+] ", "", line.strip())
            line = line.strip()
            if line: items.append("  <li>%s</li>" % line)
        return "<ul>\n" + "\n".join(items) + "\n</ul>"
    def ordered_list_block(m):
        items = []
        for line in m.group(0).strip().splitlines():
            line = re.sub(r"^\d+\. ", "", line.strip())
            if line: items.append("  <li>%s</li>" % line)
        return "<ol>\n" + "\n".join(items) + "\n</ol>"
    text = re.sub(r"(?:^\d+\. .*(?:\n|$))+", lambda m: ordered_list_block(m) + "\n\n", text, flags=re.MULTILINE)
    text = re.sub(r"(?:^[-*+] .*(?:\n|$))+", lambda m: list_block(m) + "\n\n", text, flags=re.MULTILINE)
    # Paragraphs: split on blank lines
    # Split on blank lines, then split each block so text and figures stay separate
    raw_blocks = [b.strip() for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
    out = []
    for b in raw_blocks:
        # A whole block consisting of a stashed fenced code block stays its own block
        if re.fullmatch(r"\x00BLOCK\d+\x00", b.strip()):
            out.append(blocks[int(re.fullmatch(r"\x00BLOCK(\d+)\x00", b.strip()).group(1))])
            continue
        parts = re.split(r"(<figure>.*?</figure>|<h[1-6]>.*?</h[1-6]>|<ul>.*?</ul>|<ol>.*?</ol>|<pre>.*?</pre>)", b, flags=re.DOTALL)
        parts = [p for p in parts if p.strip()]
        text_run = ""
        for part in parts:
            part = part.strip()
            if part.startswith("<figure>") or part.startswith("<h") or part.startswith("<ul>") or part.startswith("<ol>") or part.startswith("<pre>"):
                if text_run:
                    out.append("<p>" + text_run.replace("\n", " ") + "</p>")
                    text_run = ""
                out.append(part)
            else:
                text_run = (text_run + "\n" + part) if text_run else part
        if text_run:
            out.append("<p>" + text_run.replace("\n", " ") + "</p>")
    # Re-insert stashed fenced blocks (they are not paragraphs or figures)
    out = "\n".join(out)
    def restore(m):
        idx = int(m.group(1))
        return blocks[idx]
    out = re.sub(r"\x00BLOCK(\d+)\x00", restore, out)
    def restore_inline(m):
        idx = int(m.group(1))
        return f"<code>{inline_code[idx]}</code>"
    out = re.sub(r"\x00INLINE(\d+)\x00", restore_inline, out)
    return out

NAV = ["index", "about", "posts"]

def nav_html(depth):
    pre = "../" * depth
    links = [f'<a href="{pre}{p}.html">{p}</a>' for p in NAV]
    return "<nav>" + " | ".join(links) + "</nav>"

def page_html(title, body, depth=0, font_link="", font_css="", meta=None):
    pre = "../" * depth
    meta_html = render_meta(meta) if meta else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="stylesheet" href="{pre}style.css">
{font_link}
{font_css}
</head>
<body>
<header>{nav_html(depth)}</header>
<main><h1>{title}</h1>{meta_html}{body}</main>
</body>
</html>
"""

def main():
    # Wipe previous build output
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    # Copy static files into the build dir
    shutil.copy("style.css", OUT / "style.css")
    shutil.copytree("public", OUT / "public")

    for md in sorted(SRC.rglob("*.md")):
        text = md.read_text(encoding="utf-8")
        meta, body = parse_front_matter(text)
        title = meta.get("title", md.stem)
        if "posts" in md.parts:
            out = Path("posts") / (md.stem + ".html")
        else:
            out = Path(md.stem + ".html")
        # normalize image paths in blog pages (src="../../public/..." -> "../public/...")
        body = md_to_html(body)
        if "posts" in md.parts:
            body = re.sub(r'(src|href)="\.\./\.\./', lambda m: f'{m.group(1)}="../', body)
        dest = OUT / out
        dest.parent.mkdir(parents=True, exist_ok=True)
        depth = 1 if "posts" in md.parts else 0
        font = meta.get("font")
        font_link = ""
        font_css = ""
        if font:
            font_link = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=' + font.replace(" ", "+") + '&display=swap">'
            font_css = "<style>body { font-family: \"" + font + "\", monospace; }</style>"
        dest.write_text(page_html(title, body, depth, font_link, font_css, meta), encoding="utf-8")
        print("built", dest)

if __name__ == "__main__":
    main()
