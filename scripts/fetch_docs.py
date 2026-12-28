"""Download the documentation corpus from pinned upstream releases into `data/docs`.

Everything fetched is listed below; the script takes no arguments. Site markup is removed so that the text
chunks well. The wording is not changed, except that Spark's HTML tables become Markdown tables.
"""

from __future__ import annotations

import re
import shutil
import textwrap
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

import httpx
import yaml  # type: ignore[import-untyped,unused-ignore]

OUT = Path(__file__).resolve().parents[1] / "data" / "docs"


@dataclass(frozen=True)
class Source:
    project: str
    repo: str
    tag: str
    version: str
    root: str
    pages: tuple[str, ...]
    has_notice: bool = True


SOURCES = (
    Source(
        "spark",
        "apache/spark",
        "v4.3.0",
        "4.3.0",
        "docs",
        (
            "cluster-overview",
            "job-scheduling",
            "rdd-programming-guide",
            "running-on-yarn",
            "spark-connect-overview",
            "sql-data-sources-jdbc",
            "sql-data-sources-parquet",
            "sql-distributed-sql-engine",
            "sql-performance-tuning",
            "sql-ref-ansi-compliance",
            "sql-ref-null-semantics",
            "sql-ref-syntax-dml-insert-table",
            "sql-ref-syntax-dml-merge-into",
            "sql-ref-syntax-qry-explain",
            "sql-ref-syntax-qry-select-hints",
            "sql-ref-syntax-qry-select-join",
            "submitting-applications",
            "tuning",
        ),
    ),
    Source(
        "iceberg",
        "apache/iceberg",
        "apache-iceberg-1.12.0",
        "1.12.0",
        "docs/docs",
        (
            "branching",
            "configuration",
            "evolution",
            "hive-migration",
            "maintenance",
            "partitioning",
            "performance",
            "reliability",
            "schemas",
            "spark-configuration",
            "spark-ddl",
            "spark-procedures",
            "spark-queries",
            "spark-structured-streaming",
            "spark-writes",
            "table-migration",
        ),
    ),
    Source(
        "trino",
        "trinodb/trino",
        "484",
        "484",
        "docs/src/main/sphinx",
        (
            "admin/dynamic-filtering",
            "admin/fault-tolerant-execution",
            "admin/graceful-shutdown",
            "admin/properties-query-management",
            "admin/properties-resource-management",
            "admin/resource-groups",
            "admin/spill",
            "connector/hive",
            "connector/iceberg",
            "installation/deployment",
            "object-storage/file-system-cache",
            "object-storage/file-system-s3",
            "optimizer/cost-based-optimizations",
            "optimizer/cost-in-explain",
            "optimizer/pushdown",
            "optimizer/statistics",
            "overview/concepts",
            "sql/explain-analyze",
        ),
        has_notice=False,
    ),
)

VARIABLES = {
    "spark": {
        "site.SPARK_VERSION": "4.3.0",
        "site.SPARK_VERSION_SHORT": "4.3.0",
        "site.SCALA_BINARY_VERSION": "2.13",
    },
    "iceberg": {"icebergVersion": "1.12.0"},
    "trino": {},
}

_FRONT = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_TABLE = re.compile(r"<table.*?</table>", re.DOTALL)
_HIGHLIGHT = re.compile(r"\{%\s*highlight\s+(\w+).*?%\}(.*?)\{%\s*endhighlight\s*%\}", re.DOTALL)
_LIQUID = re.compile(r"\{%.*?%\}|\{:[^}\n]*\}")
_LINK = re.compile(r"(?<!!)\[([^\]\[]+)\]\((?!https?://)[^)]*\)")
_ROLE = re.compile(r"\{[a-z:-]+\}`([^`<]+?)(?:\s*<[^`>]*>)?`")
_INCLUDE = re.compile(r"^```\{include\} (\S+)\n(?::.*\n)*```$", re.MULTILINE)
_LIST_TABLE = re.compile(
    r"^[ \t]*(:{3,})\{list-table\}(.*?)\n(.*?)^[ \t]*\1[ \t]*$", re.DOTALL | re.MULTILINE
)
_ANCHOR = re.compile(r"^\([\w.-]+\)=\n", re.MULTILINE)
_DIRECTIVE = re.compile(r"^[ \t]*:{3,}(?:\{([\w-]+)\}.*)?$\n?", re.MULTILINE)
_RAW = re.compile(r"^```\{raw\}.*?^```$\n?", re.DOTALL | re.MULTILINE)
_FENCED = re.compile(r"^[ \t]*(`{3,}).*?^[ \t]*\1`*[ \t]*$", re.DOTALL | re.MULTILINE)


class _Table(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th") and self.rows:
            self.rows[-1].append("")
        elif tag == "code":
            self._add("`")

    def handle_endtag(self, tag: str) -> None:
        if tag == "code":
            self._add("`")

    def handle_data(self, data: str) -> None:
        self._add(data)

    def _add(self, text: str) -> None:
        if self.rows and self.rows[-1]:
            self.rows[-1][-1] += text


def markdown_table(rows: list[list[str]]) -> str:
    cleaned = [[" ".join(cell.split()).replace("|", "\\|") for cell in row] for row in rows if row]
    if not cleaned:
        return ""
    lines = ["| " + " | ".join(row) + " |" for row in cleaned]
    return "\n".join([lines[0], "|" + "---|" * len(cleaned[0]), *lines[1:]])


def html_table(match: re.Match[str]) -> str:
    parser = _Table()
    parser.feed(match.group())
    return "\n" + markdown_table(parser.rows) + "\n"


def list_table(match: re.Match[str]) -> str:
    """Turn a MyST list-table into a Markdown table."""
    rows: list[list[str]] = []
    lines = [line for line in match.group(3).splitlines() if not line.lstrip().startswith(":")]
    for line in textwrap.dedent("\n".join(lines)).splitlines():
        if line.startswith("* -"):
            rows.append([line[4:]])
        elif line.startswith("  -") and rows:
            rows[-1].append(line[4:])
        elif line.startswith("  ") and rows:
            rows[-1][-1] += " " + line.strip()
    return f"{match.group(2).strip()}\n\n{markdown_table(rows)}\n"


def outside_code(text: str, clean: object) -> str:
    """Apply `clean` to the prose only, so that code samples stay exactly as published."""
    parts, cursor = [], 0
    for fence in _FENCED.finditer(text):
        parts += [clean(text[cursor : fence.start()]), fence.group()]
        cursor = fence.end()
    return "".join([*parts, clean(text[cursor:])])


def clean_prose(text: str) -> str:
    text = _COMMENT.sub("", text)
    text = _TABLE.sub(html_table, text)
    text = _LIQUID.sub("", text)
    text = _ANCHOR.sub("", text)
    text = _LIST_TABLE.sub(list_table, text)
    text = _DIRECTIVE.sub(lambda m: f"{m.group(1).capitalize()}:\n" if m.group(1) else "", text)
    text = _ROLE.sub(r"\1", text)
    text = _LINK.sub(r"\1", text)
    text = re.sub(r"^!!! (\w+).*$", lambda m: f"{m.group(1).capitalize()}:", text, flags=re.MULTILINE)
    text = re.sub(r"^\* This will become a table of contents.*\n", "", text, flags=re.MULTILINE)
    return re.sub(r"</?(?:div|span|br|p|a|img|ul|li|em|b|code|td|tr|table)\b[^>]*>", "", text)


def convert(raw: str, name: str, variables: dict[str, str]) -> tuple[str, str]:
    """Return the title and the cleaned body."""
    for variable, value in variables.items():
        raw = re.sub(r"\{\{\s*" + re.escape(variable) + r"\s*\}\}", value, raw)
    front = _FRONT.match(raw)
    meta = yaml.safe_load(front.group(1)) if front else {}
    body = raw[front.end() :] if front else raw
    body = _HIGHLIGHT.sub(lambda m: f"```{m.group(1)}\n{m.group(2).strip()}\n```", body)
    # Tables and comments can span code fences, so remove them before splitting on fences.
    body = outside_code(_RAW.sub("", _COMMENT.sub("", body)), clean_prose)
    # Link targets that still need a site variable are of no use here.
    body = re.sub(r"^\[[^\]]+\]: .*\{\{site\..*\n", "", body, flags=re.MULTILINE)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    heading = re.search(r"^# (.+)$", body, re.MULTILINE)
    title = str(meta.get("displayTitle") or meta.get("title") or (heading.group(1) if heading else name))
    return title.strip().strip("`"), body


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "licenses").mkdir(parents=True)
    rows = []
    with httpx.Client(timeout=30, follow_redirects=True) as client:

        def get(source: Source, path: str) -> str:
            url = f"https://raw.githubusercontent.com/{source.repo}/{source.tag}/{path}"
            return client.get(url).raise_for_status().text

        for source in SOURCES:
            suffixes = {"LICENSE": "LICENSE"} | ({"NOTICE": "NOTICE"} if source.has_notice else {})
            for name in suffixes:
                (OUT / "licenses" / f"{source.project}-{name}.txt").write_text(get(source, name), "utf-8")
            for page in source.pages:
                path = f"{source.root}/{page}.md"
                raw = get(source, path)
                folder = path.rsplit("/", 1)[0]
                raw = _INCLUDE.sub(lambda m, s=source, f=folder: get(s, f"{f}/{m.group(1)}"), raw)
                title, body = convert(raw, page, VARIABLES[source.project])
                if page == "spark-configuration":  # Iceberg has two pages titled "Configuration"
                    title = "Spark Configuration"
                stem = page.rsplit("/", 1)[-1]
                doc_id = stem if stem.startswith(f"{source.project}-") else f"{source.project}-{stem}"
                if source.project == "iceberg":
                    doc_id = f"iceberg-{stem}"
                url = f"https://github.com/{source.repo}/blob/{source.tag}/{path}"
                meta = {
                    "id": doc_id,
                    "title": f"{source.project.capitalize()}: {title}",
                    "tags": [source.project],
                    "license": "Apache-2.0",
                    "source": url,
                    "version": source.version,
                }
                front = yaml.safe_dump(meta, sort_keys=False, width=1000)
                (OUT / f"{doc_id}.md").write_text(f"---\n{front}---\n{body}\n", encoding="utf-8")
                rows.append(f"| `{doc_id}` | {source.project} {source.version} | [source]({url}) |")
    (OUT / "README.md").write_text(README.format(rows="\n".join(rows)), encoding="utf-8")
    print(f"wrote {len(rows)} documents")


README = """# Document corpus

Documentation pages from Apache Spark, Apache Iceberg and Trino, each pinned to one release. All three
projects publish them under the Apache License 2.0; the licenses and notices are in `licenses/`.

**Changes:** `scripts/fetch_docs.py` added front matter, removed site markup, comments and relative links,
inlined included fragments, and converted tables to Markdown. Trino publishes no NOTICE file.

Apache Spark, Apache Iceberg and Trino are trademarks of their owners. This project is not affiliated with or
endorsed by them.

| Document id | Release | Page |
|---|---|---|
{rows}
"""


if __name__ == "__main__":
    main()
