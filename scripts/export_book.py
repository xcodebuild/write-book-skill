#!/usr/bin/env python3
"""
Export a Markdown manuscript to EPUB and/or DOCX via pandoc.
"""

from __future__ import annotations

import argparse
import html
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export a Markdown manuscript to EPUB and/or DOCX."
    )
    parser.add_argument("input", help="Path to the Markdown manuscript.")
    parser.add_argument(
        "--formats",
        default="epub",
        help="Comma-separated output formats. Supported: epub,docx. Default: epub",
    )
    parser.add_argument(
        "--output-dir",
        default=".",
        help="Directory for exported files. Default: current directory",
    )
    parser.add_argument(
        "--title",
        help="Optional title metadata override passed to pandoc.",
    )
    parser.add_argument(
        "--css",
        help="Optional CSS file for EPUB output.",
    )
    parser.add_argument(
        "--epub-cover-image",
        help="Optional cover image for EPUB output.",
    )
    parser.add_argument(
        "--epub-name",
        help="Optional EPUB filename. Default: <input-stem>.epub",
    )
    parser.add_argument(
        "--docx-name",
        help="Optional DOCX filename. Default: <input-stem>.docx",
    )
    parser.add_argument(
        "--toc",
        action="store_true",
        help="Enable table of contents in exported files.",
    )
    return parser.parse_args()


def ensure_pandoc() -> str:
    pandoc = shutil.which("pandoc")
    if not pandoc:
        print("Error: pandoc not found in PATH.", file=sys.stderr)
        sys.exit(1)
    return pandoc


def normalize_formats(raw: str) -> list[str]:
    formats = []
    for item in raw.split(","):
        fmt = item.strip().lower()
        if not fmt:
            continue
        if fmt not in {"epub", "docx"}:
            print(f"Error: unsupported format '{fmt}'. Use epub and/or docx.", file=sys.stderr)
            sys.exit(1)
        if fmt not in formats:
            formats.append(fmt)
    if not formats:
        print("Error: no valid output formats provided.", file=sys.stderr)
        sys.exit(1)
    return formats


def build_command(
    pandoc: str,
    input_path: Path,
    output_path: Path,
    title: str | None,
    toc: bool,
    css: Path | None,
    epub_cover_image: Path | None,
) -> list[str]:
    cmd = [pandoc, str(input_path), "-o", str(output_path)]
    if toc:
        cmd.append("--toc")
    if title:
        cmd.extend(["-M", f"title={title}"])
    if css and output_path.suffix.lower() == ".epub":
        cmd.extend(["--css", str(css)])
    if epub_cover_image and output_path.suffix.lower() == ".epub":
        cmd.extend(["--epub-cover-image", str(epub_cover_image)])
    return cmd


def _find_opf_path(extract_dir: Path) -> Path | None:
    container_path = extract_dir / "META-INF" / "container.xml"
    if container_path.exists():
        tree = ET.parse(container_path)
        root = tree.getroot()
        ns = {"c": "urn:oasis:names:tc:opendocument:xmlns:container"}
        elem = root.find(".//c:rootfile", ns)
        if elem is not None:
            full_path = elem.attrib.get("full-path")
            if full_path:
                path = extract_dir / full_path
                if path.exists():
                    return path
    matches = list(extract_dir.rglob("content.opf"))
    return matches[0] if matches else None


def postprocess_epub(output_path: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="export-book-epub-") as tmp:
        temp_dir = Path(tmp)
        with zipfile.ZipFile(output_path, "r") as zf:
            zf.extractall(temp_dir)

        opf_path = _find_opf_path(temp_dir)
        if not opf_path:
            return

        ns = {
            "opf": "http://www.idpf.org/2007/opf",
            "dc": "http://purl.org/dc/elements/1.1/",
        }
        tree = ET.parse(opf_path)
        root = tree.getroot()

        title = "Cover"
        title_elem = root.find(".//dc:title", ns)
        if title_elem is not None and title_elem.text:
            title = title_elem.text

        manifest_items = root.findall(".//opf:manifest/opf:item", ns)
        cover_href = None
        cover_id = None
        cover_page_href = None
        stylesheet_hrefs: list[str] = []
        for item in manifest_items:
            href = item.attrib.get("href")
            if not href:
                continue
            media_type = item.attrib.get("media-type", "")
            props = item.attrib.get("properties", "")
            if media_type == "text/css":
                stylesheet_hrefs.append(href)
            if "cover-image" in props.split():
                cover_href = href
                cover_id = item.attrib.get("id")

        for ref in root.findall(".//opf:guide/opf:reference", ns):
            if ref.attrib.get("type") == "cover":
                cover_page_href = ref.attrib.get("href")
                break

        if not cover_page_href:
            for item in manifest_items:
                href = item.attrib.get("href", "")
                if href.endswith("cover.xhtml"):
                    cover_page_href = href
                    break

        if not cover_href or not cover_page_href:
            return

        metadata = root.find("opf:metadata", ns)
        if metadata is not None and cover_id:
            has_epub2_cover_meta = False
            for meta in metadata.findall("opf:meta", ns):
                if (
                    meta.attrib.get("name") == "cover"
                    and meta.attrib.get("content") == cover_id
                ):
                    has_epub2_cover_meta = True
                    break
            if not has_epub2_cover_meta:
                ET.SubElement(
                    metadata,
                    f"{{{ns['opf']}}}meta",
                    {"name": "cover", "content": cover_id},
                )

        cover_page_path = (opf_path.parent / cover_page_href).resolve()
        cover_image_path = (opf_path.parent / cover_href).resolve()
        rel_cover_image = os.path.relpath(
            cover_image_path, start=cover_page_path.parent
        ).replace(os.sep, "/")
        stylesheet_links = "\n".join(
            f'  <link rel="stylesheet" type="text/css" href="{html.escape(os.path.relpath((opf_path.parent / href).resolve(), start=cover_page_path.parent).replace(os.sep, "/"))}" />'
            for href in stylesheet_hrefs
        )

        cover_doc = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="zh" xml:lang="zh">
<head>
  <meta charset="utf-8" />
  <meta name="generator" content="export_book.py" />
  <title>{html.escape(title)}</title>
{stylesheet_links}
</head>
<body id="cover" epub:type="cover">
  <section class="cover-page">
    <img class="cover-image" src="{html.escape(rel_cover_image)}" alt="{html.escape(title)}" />
  </section>
</body>
</html>
"""
        cover_page_path.write_text(cover_doc, encoding="utf-8")

        extra_css = """

body#cover {
  margin: 0;
  padding: 0;
}

.cover-page {
  margin: 0;
  padding: 0;
  text-align: center;
  page-break-after: always;
}

.cover-image {
  display: block;
  width: 100%;
  height: auto;
  max-width: 100%;
  margin: 0 auto;
}
"""
        for href in stylesheet_hrefs:
            css_path = (opf_path.parent / href).resolve()
            if css_path.exists():
                current = css_path.read_text(encoding="utf-8")
                if ".cover-image" not in current:
                    css_path.write_text(current + extra_css, encoding="utf-8")

        nav_item = root.find(".//opf:manifest/opf:item[@properties='nav']", ns)
        if nav_item is not None:
            nav_href = nav_item.attrib.get("href")
            if nav_href:
                nav_path = (opf_path.parent / nav_href).resolve()
                if nav_path.exists():
                    nav_text = nav_path.read_text(encoding="utf-8")
                    if 'epub:type="landmarks"' not in nav_text:
                        insert = """
<nav epub:type="landmarks" id="landmarks" hidden="hidden">
  <ol>
    <li><a epub:type="cover" href="text/cover.xhtml">Cover</a></li>
    <li><a epub:type="bodymatter" href="text/ch001.xhtml">Start Reading</a></li>
  </ol>
</nav>
"""
                        nav_text = nav_text.replace("</body>", f"{insert}\n</body>")
                        nav_path.write_text(nav_text, encoding="utf-8")

        tree.write(opf_path, encoding="utf-8", xml_declaration=True)

        temp_output = output_path.with_suffix(output_path.suffix + ".tmp")
        with zipfile.ZipFile(temp_output, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            mimetype_path = temp_dir / "mimetype"
            if mimetype_path.exists():
                zf.write(mimetype_path, "mimetype", compress_type=zipfile.ZIP_STORED)
            for path in sorted(temp_dir.rglob("*")):
                if path.is_dir() or path == mimetype_path:
                    continue
                zf.write(path, path.relative_to(temp_dir).as_posix())
        temp_output.replace(output_path)


def main() -> int:
    args = parse_args()
    pandoc = ensure_pandoc()

    input_path = Path(args.input).expanduser().resolve()
    if not input_path.exists():
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        return 1
    if input_path.suffix.lower() != ".md":
        print(f"Error: input must be a Markdown file: {input_path}", file=sys.stderr)
        return 1

    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    css_path = Path(args.css).expanduser().resolve() if args.css else None
    if css_path and not css_path.exists():
        print(f"Error: CSS file not found: {css_path}", file=sys.stderr)
        return 1
    cover_path = (
        Path(args.epub_cover_image).expanduser().resolve()
        if args.epub_cover_image
        else None
    )
    if cover_path and not cover_path.exists():
        print(f"Error: cover image not found: {cover_path}", file=sys.stderr)
        return 1

    outputs: list[Path] = []
    for fmt in normalize_formats(args.formats):
        if fmt == "epub":
            name = args.epub_name or f"{input_path.stem}.epub"
        else:
            name = args.docx_name or f"{input_path.stem}.docx"
        output_path = output_dir / name
        cmd = build_command(
            pandoc=pandoc,
            input_path=input_path,
            output_path=output_path,
            title=args.title,
            toc=args.toc,
            css=css_path,
            epub_cover_image=cover_path,
        )
        print("Running:", " ".join(cmd))
        result = subprocess.run(cmd, check=False)
        if result.returncode != 0:
            return result.returncode
        if fmt == "epub" and cover_path:
            postprocess_epub(output_path)
        outputs.append(output_path)

    for path in outputs:
        if not path.exists():
            print(f"Error: expected output missing: {path}", file=sys.stderr)
            return 1
        print(f"Created: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
