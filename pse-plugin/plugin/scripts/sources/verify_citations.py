#!/usr/bin/env python3
"""Verify BibTeX entries against Crossref, DataCite, OpenAlex, and arXiv."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from difflib import SequenceMatcher
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unicodedata
from urllib import error as urllib_error
from urllib import parse as urllib_parse
from urllib import request as urllib_request
import xml.etree.ElementTree as ET


DEFAULT_TIMEOUT = 15.0
USER_AGENT = "Agentic-PSE-Citation-Verifier/1.0 (https://github.com/tannerpolley/agentic-pse)"
TITLE_MATCH_THRESHOLD = 0.80

ENTRY_START_RE = re.compile(r"@([A-Za-z]+)\s*([{(])")
ARXIV_ID_RE = re.compile(
    r"(?:arxiv:\s*|https?://arxiv\.org/(?:abs|pdf)/)?((?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?)",
    re.IGNORECASE,
)
DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)
ARXIV_DOI_RE = re.compile(r"^10\.48550/arxiv\.(.+)$", re.IGNORECASE)
ANNOT_LINE_RE = re.compile(r"^%\s*(?:UNVERIFIED|RETRACTED|MISMATCH|ERROR)\s*\(.*\)\s*$")
RETRACTION_TITLE_RE = re.compile(
    r"^\s*(?:retracted\s*:|retraction\s*(?:notice|note|of|statement)|withdrawn\s*:)",
    re.IGNORECASE,
)


@dataclass
class BibEntry:
    key: str
    entry_type: str
    start: int
    end: int
    fields: dict[str, str] = field(default_factory=dict)

    @property
    def title(self) -> str:
        return self.fields.get("title", "")

    @property
    def author(self) -> str:
        return self.fields.get("author", "") or self.fields.get("editor", "")

    @property
    def year(self) -> int | None:
        raw = self.fields.get("year", "") or self.fields.get("date", "")
        match = re.search(r"\b((?:1[5-9]|20)\d{2})\b", raw)
        return int(match.group(1)) if match else None

    @property
    def doi(self) -> str | None:
        raw = self.fields.get("doi", "").strip()
        if not raw:
            url = self.fields.get("url", "").strip()
            match = re.search(r"https?://(?:dx\.)?doi\.org/(10\.\d{4,9}/[^\s}]+)", url, re.IGNORECASE)
            if match:
                raw = match.group(1)
        if not raw:
            return None
        cleaned = DOI_PREFIX_RE.sub("", raw).strip().rstrip(".")
        return cleaned if cleaned.startswith("10.") else None

    @property
    def arxiv_id(self) -> str | None:
        eprint = self.fields.get("eprint", "").strip()
        archive = self.fields.get("archiveprefix", "").strip().lower()
        eprint_type = self.fields.get("eprinttype", "").strip().lower()
        if eprint:
            if archive == "arxiv" or eprint_type == "arxiv" or re.fullmatch(
                r"(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?", eprint, re.IGNORECASE
            ):
                match = ARXIV_ID_RE.search(eprint)
                if match:
                    return match.group(1)
        doi = self.doi
        if doi:
            match = ARXIV_DOI_RE.match(doi)
            if match:
                return match.group(1)
        url = self.fields.get("url", "").strip()
        if "arxiv.org" in url.lower():
            match = ARXIV_ID_RE.search(url)
            if match:
                return match.group(1)
        return None


@dataclass
class RemoteMetadata:
    source: str
    title: str
    authors: list[str]
    years: set[int]
    retracted: bool = False
    retraction_reason: str = ""
    doi: str | None = None


@dataclass
class VerificationResult:
    key: str
    entry_type: str
    status: str  # verified | mismatch | retracted | unverified | error
    source: str | None
    doi: str | None
    arxiv_id: str | None
    reasons: list[str]
    expected: dict[str, object]
    observed: dict[str, object] | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "entry_type": self.entry_type,
            "status": self.status,
            "source": self.source,
            "doi": self.doi,
            "arxiv_id": self.arxiv_id,
            "reasons": self.reasons,
            "expected": self.expected,
            "observed": self.observed,
        }


def _strip_bib_comments(text: str) -> str:
    """Replace top-level % comment lines with spaces to keep offsets intact."""
    out: list[str] = []
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith("%"):
            eol = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")
            out.append(" " * (len(line) - len(eol)) + eol)
        else:
            out.append(line)
    return "".join(out)


def _find_matching_delimiter(
    text: str,
    open_pos: int,
    open_ch: str,
    close_ch: str,
    *,
    allow_quotes: bool = False,
) -> int:
    depth = 1
    pos = open_pos + 1
    length = len(text)
    in_quotes = False
    quote_brace_depth = 0
    brace_depth = 0
    while pos < length:
        ch = text[pos]
        if ch == "\\" and pos + 1 < length:
            pos += 2
            continue
        if in_quotes:
            if ch == "{":
                quote_brace_depth += 1
            elif ch == "}" and quote_brace_depth > 0:
                quote_brace_depth -= 1
            elif ch == '"' and quote_brace_depth == 0:
                in_quotes = False
        elif open_ch == "(" and brace_depth > 0:
            if ch == "{":
                brace_depth += 1
            elif ch == "}":
                brace_depth -= 1
        elif allow_quotes and ch == '"' and depth == 1:
            in_quotes = True
            quote_brace_depth = 0
        elif open_ch == "(" and ch == "{":
            brace_depth = 1
        elif ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return pos
        pos += 1
    return -1


def _read_field_value(body: str, pos: int) -> tuple[str, int]:
    length = len(body)
    parts: list[str] = []
    while pos < length:
        while pos < length and body[pos].isspace():
            pos += 1
        if pos >= length:
            break
        ch = body[pos]
        if ch == "{":
            end = _find_matching_delimiter(body, pos, "{", "}", allow_quotes=False)
            if end < 0:
                parts.append(body[pos + 1 :])
                pos = length
                break
            parts.append(body[pos + 1 : end])
            pos = end + 1
        elif ch == '"':
            pos += 1
            start = pos
            depth = 0
            while pos < length:
                c = body[pos]
                if c == "\\" and pos + 1 < length:
                    pos += 2
                    continue
                if c == "{":
                    depth += 1
                elif c == "}" and depth > 0:
                    depth -= 1
                elif c == '"' and depth == 0:
                    break
                pos += 1
            parts.append(body[start:pos])
            if pos < length and body[pos] == '"':
                pos += 1
        else:
            start = pos
            while pos < length and body[pos] not in ",#\r\n}":
                pos += 1
            parts.append(body[start:pos].strip())
        while pos < length and body[pos].isspace():
            pos += 1
        if pos < length and body[pos] == "#":
            pos += 1
            continue
        break
    return " ".join(part.strip() for part in parts if part.strip()), pos


def _parse_fields(body: str, string_macros: dict[str, str]) -> dict[str, str]:
    fields: dict[str, str] = {}
    pos = 0
    length = len(body)
    while pos < length:
        while pos < length and (body[pos].isspace() or body[pos] == ","):
            pos += 1
        if pos >= length:
            break
        name_match = re.match(r"([A-Za-z0-9_:-]+)\s*=", body[pos:])
        if not name_match:
            next_comma = body.find(",", pos)
            if next_comma < 0:
                break
            pos = next_comma + 1
            continue
        name = name_match.group(1).lower()
        pos += name_match.end()
        raw_value, pos = _read_field_value(body, pos)
        if raw_value in string_macros:
            raw_value = string_macros[raw_value]
        fields[name] = " ".join(raw_value.split())
    return fields


def parse_bibtex(text: str) -> list[BibEntry]:
    """Parse BibTeX entries while preserving byte/character start and end offsets."""
    masked = _strip_bib_comments(text)
    entries: list[BibEntry] = []
    string_macros: dict[str, str] = {}
    cursor = 0
    length = len(masked)
    while cursor < length:
        match = ENTRY_START_RE.search(masked, cursor)
        if not match:
            break
        entry_type = match.group(1).lower()
        open_ch = match.group(2)
        close_ch = "}" if open_ch == "{" else ")"
        open_pos = match.end() - 1
        close_pos = _find_matching_delimiter(masked, open_pos, open_ch, close_ch, allow_quotes=True)
        if close_pos < 0:
            cursor = match.end()
            continue
        inner = text[open_pos + 1 : close_pos]
        if entry_type == "string":
            parsed = _parse_fields(inner, string_macros)
            string_macros.update(parsed)
        elif entry_type not in {"comment", "preamble"}:
            comma_pos = inner.find(",")
            if comma_pos > 0:
                key = inner[:comma_pos].strip()
                fields = _parse_fields(inner[comma_pos + 1 :], string_macros)
                if key:
                    entries.append(
                        BibEntry(
                            key=key,
                            entry_type=entry_type,
                            start=match.start(),
                            end=close_pos + 1,
                            fields=fields,
                        )
                    )
        cursor = close_pos + 1
    return entries


TEX_LETTER_MACROS = {
    "ss": "ss",
    "o": "o",
    "O": "O",
    "ae": "ae",
    "AE": "AE",
    "oe": "oe",
    "OE": "OE",
    "aa": "a",
    "AA": "A",
    "l": "l",
    "L": "L",
    "i": "i",
    "j": "j",
}
TEX_LETTER_MACRO_RE = re.compile(r"\\(ss|ae|AE|oe|OE|aa|AA|o|O|l|L|i|j)(?![A-Za-z])(?:\{\})?")
LATIN_TRANSLITERATIONS = str.maketrans(
    {
        "ß": "ss",
        "ẞ": "SS",
        "ø": "o",
        "Ø": "O",
        "æ": "ae",
        "Æ": "AE",
        "œ": "oe",
        "Œ": "OE",
        "ł": "l",
        "Ł": "L",
        "đ": "d",
        "Đ": "D",
        "ð": "d",
        "Ð": "D",
        "þ": "th",
        "Þ": "TH",
    }
)


def strip_latex(text: str) -> str:
    """Normalize LaTeX accents, braces, and punctuation to plain comparable ASCII."""
    if not text:
        return ""
    # Map TeX letter macros (\ss, \o, \ae, ...) before accent and generic \cmd stripping.
    cleaned = TEX_LETTER_MACRO_RE.sub(lambda m: TEX_LETTER_MACROS[m.group(1)], text)
    # Replace common LaTeX accent sequences like \'e, \"{o}, {\'a}, \c{c}
    cleaned = re.sub(r"\\['\"`^~=.uvHc]\s*\{?([A-Za-z])\}?", r"\1", cleaned)
    # Unwrap simple formatting commands like \emph{...}, \textit{...}, \ce{...}
    for _ in range(3):
        updated = re.sub(r"\\[A-Za-z]+\*?(?:\[[^\]]*\])?\{([^{}]*)\}", r"\1", cleaned)
        if updated == cleaned:
            break
        cleaned = updated
    cleaned = re.sub(r"\\[A-Za-z]+\*?", " ", cleaned)
    cleaned = cleaned.replace("{", "").replace("}", "").replace("$", "")
    cleaned = cleaned.translate(LATIN_TRANSLITERATIONS)
    normalized = unicodedata.normalize("NFKD", cleaned)
    ascii_text = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return ascii_text


def normalize_text(text: str) -> str:
    plain = strip_latex(text).lower()
    plain = re.sub(r"[^a-z0-9]+", " ", plain)
    return " ".join(plain.split())


def split_bibtex_authors(raw_author: str) -> list[str]:
    """Split a BibTeX author field on top-level 'and' separators."""
    if not raw_author.strip():
        return []
    authors: list[str] = []
    depth = 0
    buf: list[str] = []
    i = 0
    n = len(raw_author)
    while i < n:
        ch = raw_author[i]
        if ch == "{":
            depth += 1
            buf.append(ch)
            i += 1
        elif ch == "}":
            depth = max(0, depth - 1)
            buf.append(ch)
            i += 1
        elif depth == 0 and re.match(r"\s+and\s+", raw_author[i:], re.IGNORECASE):
            sep = re.match(r"\s+and\s+", raw_author[i:], re.IGNORECASE)
            assert sep is not None
            authors.append("".join(buf).strip())
            buf = []
            i += sep.end()
        else:
            buf.append(ch)
            i += 1
    if buf:
        authors.append("".join(buf).strip())
    return [a for a in authors if a]


def extract_surname(author_name: str) -> str:
    """Extract normalized surname from 'Last, First' or 'First Last' or '{Org}'."""
    raw = author_name.strip()
    if not raw:
        return ""
    if raw.startswith("{") and raw.endswith("}"):
        # Corporate or institutional author
        return normalize_text(raw)
    if "," in raw:
        # BibTeX 'Last, First' or 'von Last, Jr, First'
        surname_part = raw.split(",", 1)[0]
        return normalize_text(surname_part)
    # 'First [Middle] [von] Last'
    tokens = normalize_text(raw).split()
    if not tokens:
        return ""
    return tokens[-1]


def surname_matches(bib_surname: str, remote_authors: list[str]) -> bool:
    """Check whether the BibTeX first-author surname matches the remote first author."""
    if not bib_surname or not remote_authors:
        return False
    remote_first = extract_surname(remote_authors[0])
    if not remote_first:
        return False
    if bib_surname == remote_first:
        return True
    bib_tokens = bib_surname.split()
    remote_tokens = remote_first.split()
    if bib_tokens and remote_tokens and bib_tokens[-1] == remote_tokens[-1]:
        return True
    # Handle hyphenated or corporate first-author names where one contains the surname token
    if bib_tokens and bib_tokens[-1] in remote_tokens:
        return True
    if remote_tokens and remote_tokens[-1] in bib_tokens:
        return True
    return SequenceMatcher(None, bib_surname, remote_first).ratio() >= 0.88


def title_matches(bib_title: str, remote_title: str) -> tuple[bool, float]:
    norm_bib = normalize_text(bib_title)
    norm_remote = normalize_text(remote_title)
    if not norm_bib or not norm_remote:
        return False, 0.0
    if norm_bib == norm_remote:
        return True, 1.0
    ratio = SequenceMatcher(None, norm_bib, norm_remote).ratio()
    if ratio >= TITLE_MATCH_THRESHOLD:
        return True, ratio
    # Allow matching the main title when one omits a subtitle after ':'
    bib_main = normalize_text(bib_title.split(":", 1)[0])
    remote_main = normalize_text(remote_title.split(":", 1)[0])
    if bib_main and remote_main and len(bib_main.split()) >= 4:
        main_ratio = SequenceMatcher(None, bib_main, remote_main).ratio()
        if main_ratio >= 0.90:
            return True, main_ratio
    return False, ratio


def _extract_crossref_years(msg: dict) -> set[int]:
    years: set[int] = set()
    for field_name in ("published-print", "published-online", "published", "issued", "created"):
        part = msg.get(field_name)
        if isinstance(part, dict):
            date_parts = part.get("date-parts")
            if isinstance(date_parts, list) and date_parts and isinstance(date_parts[0], list) and date_parts[0]:
                first = date_parts[0][0]
                if isinstance(first, int):
                    years.add(first)
    return years


def _crossref_retraction(msg: dict) -> tuple[bool, str]:
    updates = msg.get("update-to") or []
    for item in updates:
        if isinstance(item, dict):
            update_type = str(item.get("type", "")).lower()
            label = str(item.get("label", "")).lower()
            if "retract" in update_type or "retract" in label:
                return True, f"Crossref update-to marks {item.get('type') or item.get('label')}"
    relation = msg.get("relation") or {}
    if isinstance(relation, dict):
        for rel_key, rel_items in relation.items():
            if "retract" in rel_key.lower() and rel_items:
                return True, f"Crossref relation {rel_key}"
    titles = msg.get("title") or []
    if titles and RETRACTION_TITLE_RE.search(str(titles[0])):
        return True, "Crossref title indicates retraction/withdrawal"
    return False, ""


def parse_crossref_work(msg: dict) -> RemoteMetadata:
    titles = msg.get("title") or []
    title = str(titles[0]) if titles else ""
    authors: list[str] = []
    for author in msg.get("author") or msg.get("editor") or []:
        if not isinstance(author, dict):
            continue
        if author.get("family"):
            given = author.get("given", "")
            authors.append(f"{author['family']}, {given}".strip(", "))
        elif author.get("name"):
            authors.append("{" + str(author["name"]) + "}")
    retracted, reason = _crossref_retraction(msg)
    return RemoteMetadata(
        source="crossref",
        title=title,
        authors=authors,
        years=_extract_crossref_years(msg),
        retracted=retracted,
        retraction_reason=reason,
        doi=msg.get("DOI"),
    )


def parse_datacite_work(payload: dict) -> RemoteMetadata:
    attrs = (payload.get("data") or {}).get("attributes") or {}
    titles = attrs.get("titles") or []
    title = ""
    if titles and isinstance(titles[0], dict):
        title = str(titles[0].get("title", ""))
    authors: list[str] = []
    for creator in attrs.get("creators") or []:
        if not isinstance(creator, dict):
            continue
        if creator.get("familyName"):
            given = creator.get("givenName", "")
            authors.append(f"{creator['familyName']}, {given}".strip(", "))
        elif creator.get("name"):
            authors.append(str(creator["name"]))
    years: set[int] = set()
    pub_year = attrs.get("publicationYear")
    if isinstance(pub_year, int):
        years.add(pub_year)
    elif isinstance(pub_year, str) and pub_year.isdigit():
        years.add(int(pub_year))
    retracted = bool(RETRACTION_TITLE_RE.search(title))
    reason = "DataCite title indicates retraction/withdrawal" if retracted else ""
    return RemoteMetadata(
        source="datacite",
        title=title,
        authors=authors,
        years=years,
        retracted=retracted,
        retraction_reason=reason,
        doi=attrs.get("doi"),
    )


def parse_openalex_work(payload: dict) -> RemoteMetadata:
    title = str(payload.get("display_name") or payload.get("title") or "")
    authors: list[str] = []
    for authorship in payload.get("authorships") or []:
        if not isinstance(authorship, dict):
            continue
        author_info = authorship.get("author") or {}
        name = author_info.get("display_name") or authorship.get("raw_author_name") or ""
        if name:
            authors.append(str(name))
    years: set[int] = set()
    pub_year = payload.get("publication_year")
    if isinstance(pub_year, int):
        years.add(pub_year)
    retracted = bool(payload.get("is_retracted"))
    reason = "OpenAlex is_retracted=true" if retracted else ""
    if not retracted and RETRACTION_TITLE_RE.search(title):
        retracted = True
        reason = "OpenAlex title indicates retraction/withdrawal"
    doi_raw = payload.get("doi")
    doi = DOI_PREFIX_RE.sub("", doi_raw) if isinstance(doi_raw, str) else None
    return RemoteMetadata(
        source="openalex",
        title=title,
        authors=authors,
        years=years,
        retracted=retracted,
        retraction_reason=reason,
        doi=doi,
    )


def parse_arxiv_atom(xml_text: str) -> RemoteMetadata | None:
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(xml_text)
    entry = root.find("atom:entry", ns)
    if entry is None:
        return None
    title_el = entry.find("atom:title", ns)
    title = " ".join((title_el.text or "").split()) if title_el is not None else ""
    # arXiv returns an error entry with id .../errors when an ID is invalid
    id_el = entry.find("atom:id", ns)
    if id_el is not None and (id_el.text or "").strip().endswith("/errors"):
        return None
    authors: list[str] = []
    for author_el in entry.findall("atom:author", ns):
        name_el = author_el.find("atom:name", ns)
        if name_el is not None and name_el.text:
            authors.append(" ".join(name_el.text.split()))
    years: set[int] = set()
    for tag in ("atom:published", "atom:updated"):
        el = entry.find(tag, ns)
        if el is not None and el.text:
            m = re.match(r"(\d{4})-", el.text.strip())
            if m:
                years.add(int(m.group(1)))
    if not title and not authors:
        return None
    retracted = bool(RETRACTION_TITLE_RE.search(title))
    reason = "arXiv title indicates withdrawal" if retracted else ""
    return RemoteMetadata(
        source="arxiv",
        title=title,
        authors=authors,
        years=years,
        retracted=retracted,
        retraction_reason=reason,
    )


class HttpClient:
    """Thin stdlib HTTP wrapper with polite User-Agent and explicit timeouts."""

    def __init__(self, timeout: float = DEFAULT_TIMEOUT, user_agent: str = USER_AGENT):
        self.timeout = timeout
        self.user_agent = user_agent

    def get(self, url: str) -> tuple[int, str]:
        req = urllib_request.Request(
            url,
            headers={
                "User-Agent": self.user_agent,
                "Accept": "application/json, application/atom+xml;q=0.9, */*;q=0.8",
            },
        )
        try:
            with urllib_request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                return resp.status, body
        except urllib_error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
            return exc.code, body


def _query_crossref_doi(doi: str, client: HttpClient) -> tuple[RemoteMetadata | None, str | None]:
    url = f"https://api.crossref.org/works/{urllib_parse.quote(doi, safe='')}"
    status, body = client.get(url)
    if status == 404:
        return None, None
    if status != 200:
        return None, f"Crossref HTTP {status}"
    data = json.loads(body)
    msg = data.get("message")
    if not isinstance(msg, dict):
        return None, "Crossref returned malformed payload"
    return parse_crossref_work(msg), None


def _query_datacite_doi(doi: str, client: HttpClient) -> tuple[RemoteMetadata | None, str | None]:
    url = f"https://api.datacite.org/dois/{urllib_parse.quote(doi, safe='')}"
    status, body = client.get(url)
    if status == 404:
        return None, None
    if status != 200:
        return None, f"DataCite HTTP {status}"
    data = json.loads(body)
    if not isinstance(data.get("data"), dict):
        return None, "DataCite returned malformed payload"
    return parse_datacite_work(data), None


def _query_openalex_doi(doi: str, client: HttpClient) -> tuple[RemoteMetadata | None, str | None]:
    encoded = urllib_parse.quote(f"https://doi.org/{doi}", safe="")
    url = f"https://api.openalex.org/works/{encoded}"
    status, body = client.get(url)
    if status == 404:
        return None, None
    if status != 200:
        return None, f"OpenAlex HTTP {status}"
    data = json.loads(body)
    if not isinstance(data, dict) or not data.get("id"):
        return None, "OpenAlex returned malformed payload"
    return parse_openalex_work(data), None


def _query_arxiv_id(arxiv_id: str, client: HttpClient) -> tuple[RemoteMetadata | None, str | None]:
    url = f"https://export.arxiv.org/api/query?id_list={urllib_parse.quote(arxiv_id, safe='')}"
    status, body = client.get(url)
    if status == 404:
        return None, None
    if status != 200:
        return None, f"arXiv HTTP {status}"
    try:
        meta = parse_arxiv_atom(body)
    except ET.ParseError as exc:
        return None, f"arXiv XML parse error: {exc}"
    return meta, None


def _search_openalex_by_title(entry: BibEntry, client: HttpClient) -> tuple[list[RemoteMetadata], str | None]:
    query = normalize_text(entry.title)
    if not query:
        return [], None
    url = f"https://api.openalex.org/works?search={urllib_parse.quote(query)}&per-page=5"
    status, body = client.get(url)
    if status != 200:
        return [], f"OpenAlex search HTTP {status}"
    data = json.loads(body)
    results = data.get("results") or []
    return [parse_openalex_work(item) for item in results if isinstance(item, dict)], None


def _search_crossref_by_title(entry: BibEntry, client: HttpClient) -> tuple[list[RemoteMetadata], str | None]:
    query = normalize_text(entry.title)
    if not query:
        return [], None
    url = f"https://api.crossref.org/works?query.title={urllib_parse.quote(query)}&rows=5"
    status, body = client.get(url)
    if status != 200:
        return [], f"Crossref search HTTP {status}"
    data = json.loads(body)
    items = (data.get("message") or {}).get("items") or []
    return [parse_crossref_work(item) for item in items if isinstance(item, dict)], None


def _compare_entry_with_metadata(entry: BibEntry, meta: RemoteMetadata) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if not entry.title:
        reasons.append("missing BibTeX title")
    else:
        ok_title, ratio = title_matches(entry.title, meta.title)
        if not ok_title:
            reasons.append(f"title mismatch (similarity {ratio:.2f})")

    bib_authors = split_bibtex_authors(entry.author)
    bib_surname = extract_surname(bib_authors[0]) if bib_authors else ""
    if not bib_surname:
        reasons.append("missing BibTeX first author")
    elif not meta.authors:
        reasons.append(f"{meta.source} record has no authors")
    elif not surname_matches(bib_surname, meta.authors):
        remote_surname = extract_surname(meta.authors[0])
        reasons.append(f"first-author mismatch (bib='{bib_surname}', {meta.source}='{remote_surname}')")

    bib_year = entry.year
    if bib_year is None:
        reasons.append("missing BibTeX year")
    elif not meta.years:
        reasons.append(f"{meta.source} record has no publication year")
    elif bib_year not in meta.years:
        years_str = "/".join(str(y) for y in sorted(meta.years))
        reasons.append(f"year mismatch (bib={bib_year}, {meta.source}={years_str})")

    return len(reasons) == 0, reasons


def verify_entry(entry: BibEntry, client: HttpClient) -> VerificationResult:
    bib_authors = split_bibtex_authors(entry.author)
    bib_surname = extract_surname(bib_authors[0]) if bib_authors else ""
    expected = {
        "title": entry.title,
        "first_author_surname": bib_surname,
        "year": entry.year,
    }
    doi = entry.doi
    arxiv_id = entry.arxiv_id

    errors: list[str] = []
    meta: RemoteMetadata | None = None

    try:
        if doi:
            for lookup in (_query_crossref_doi, _query_datacite_doi, _query_openalex_doi):
                candidate, err = lookup(doi, client)
                if err:
                    errors.append(err)
                if candidate is not None:
                    meta = candidate
                    break
            # Cross-check OpenAlex for retraction flags when resolved via Crossref/DataCite.
            if meta is not None and not meta.retracted and meta.source != "openalex":
                try:
                    oa_meta, _ = _query_openalex_doi(doi, client)
                    if oa_meta is not None and oa_meta.retracted:
                        meta.retracted = True
                        meta.retraction_reason = oa_meta.retraction_reason or "OpenAlex is_retracted=true"
                except (OSError, urllib_error.URLError, json.JSONDecodeError, ValueError):
                    pass
        elif arxiv_id:
            candidate, err = _query_arxiv_id(arxiv_id, client)
            if err:
                errors.append(err)
            meta = candidate
        else:
            # No DOI or arXiv ID: search OpenAlex first, then fall through to Crossref
            # if OpenAlex yields no matching candidate.
            candidates: list[RemoteMetadata] = []
            best_match: RemoteMetadata | None = None
            for search in (_search_openalex_by_title, _search_crossref_by_title):
                found, err = search(entry, client)
                if err:
                    errors.append(err)
                candidates.extend(found)
                for cand in found:
                    matched, _ = _compare_entry_with_metadata(entry, cand)
                    if matched:
                        best_match = cand
                        break
                if best_match is not None:
                    break
            if best_match is not None:
                meta = best_match
            elif errors:
                return VerificationResult(
                    key=entry.key,
                    entry_type=entry.entry_type,
                    status="error",
                    source=None,
                    doi=doi,
                    arxiv_id=arxiv_id,
                    reasons=errors,
                    expected=expected,
                )
            else:
                return VerificationResult(
                    key=entry.key,
                    entry_type=entry.entry_type,
                    status="unverified",
                    source=None,
                    doi=doi,
                    arxiv_id=arxiv_id,
                    reasons=["no DOI or arXiv ID and no title/author/year match found"],
                    expected=expected,
                )
    except (OSError, urllib_error.URLError, json.JSONDecodeError, ValueError) as exc:
        return VerificationResult(
            key=entry.key,
            entry_type=entry.entry_type,
            status="error",
            source=None,
            doi=doi,
            arxiv_id=arxiv_id,
            reasons=[f"lookup error: {exc}"],
            expected=expected,
        )

    if meta is None:
        if errors:
            return VerificationResult(
                key=entry.key,
                entry_type=entry.entry_type,
                status="error",
                source=None,
                doi=doi,
                arxiv_id=arxiv_id,
                reasons=errors,
                expected=expected,
            )
        return VerificationResult(
            key=entry.key,
            entry_type=entry.entry_type,
            status="unverified",
            source=None,
            doi=doi,
            arxiv_id=arxiv_id,
            reasons=["identifier did not resolve in Crossref, DataCite, OpenAlex, or arXiv"],
            expected=expected,
        )

    observed = {
        "title": meta.title,
        "first_author": meta.authors[0] if meta.authors else "",
        "years": sorted(meta.years),
        "retracted": meta.retracted,
    }
    if meta.retracted:
        reasons = [meta.retraction_reason or "retracted work"]
        _, meta_reasons = _compare_entry_with_metadata(entry, meta)
        reasons.extend(meta_reasons)
        return VerificationResult(
            key=entry.key,
            entry_type=entry.entry_type,
            status="retracted",
            source=meta.source,
            doi=doi or meta.doi,
            arxiv_id=arxiv_id,
            reasons=reasons,
            expected=expected,
            observed=observed,
        )

    matched, reasons = _compare_entry_with_metadata(entry, meta)
    if not matched:
        return VerificationResult(
            key=entry.key,
            entry_type=entry.entry_type,
            status="mismatch",
            source=meta.source,
            doi=doi or meta.doi,
            arxiv_id=arxiv_id,
            reasons=reasons,
            expected=expected,
            observed=observed,
        )

    return VerificationResult(
        key=entry.key,
        entry_type=entry.entry_type,
        status="verified",
        source=meta.source,
        doi=doi or meta.doi,
        arxiv_id=arxiv_id,
        reasons=[],
        expected=expected,
        observed=observed,
    )


def annotation_comment(result: VerificationResult) -> str | None:
    if result.status == "verified":
        return None
    tag = result.status.upper()
    detail = "; ".join(result.reasons) if result.reasons else result.status
    return f"% {tag} ({detail})"


def annotate_bibtex(text: str, entries: list[BibEntry], results: list[VerificationResult]) -> str:
    """Idempotently add or refresh verifier comment lines above flagged BibTeX entries."""
    by_key = {res.key: res for res in results}
    lines = text.splitlines(keepends=True)
    # Compute starting line index (0-based) for each entry
    offsets: list[int] = []
    pos = 0
    for line in lines:
        offsets.append(pos)
        pos += len(line)

    def line_index_for_offset(offset: int) -> int:
        lo, hi = 0, len(offsets) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            if offsets[mid] <= offset:
                lo = mid + 1
            else:
                hi = mid - 1
        return max(0, hi)

    entry_line_map: dict[int, VerificationResult] = {}
    for entry in entries:
        if entry.key in by_key:
            entry_line_map[line_index_for_offset(entry.start)] = by_key[entry.key]

    new_lines: list[str] = []
    for idx, line in enumerate(lines):
        if idx in entry_line_map:
            # Remove any immediately preceding verifier annotation line(s) for idempotency
            while new_lines and ANNOT_LINE_RE.match(new_lines[-1].rstrip("\r\n")):
                new_lines.pop()
            comment = annotation_comment(entry_line_map[idx])
            if comment is not None:
                eol = "\r\n" if line.endswith("\r\n") else "\n"
                new_lines.append(comment + eol)
        new_lines.append(line)
    return "".join(new_lines)


def verify_file(
    bib_path: Path,
    *,
    client: HttpClient | None = None,
    annotate: bool = False,
) -> tuple[list[VerificationResult], int]:
    text = bib_path.read_text(encoding="utf-8")
    entries = parse_bibtex(text)
    http = client or HttpClient()
    results = [verify_entry(entry, http) for entry in entries]

    if annotate:
        updated = annotate_bibtex(text, entries, results)
        if updated != text:
            fd, temp_path = tempfile.mkstemp(prefix=".verify-bib-", dir=bib_path.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    stream.write(updated)
                os.replace(temp_path, bib_path)
            finally:
                Path(temp_path).unlink(missing_ok=True)

    if any(r.status == "error" for r in results):
        return results, 2
    if any(r.status in {"mismatch", "retracted", "unverified"} for r in results):
        return results, 1
    return results, 0


def build_summary(results: list[VerificationResult]) -> dict[str, int]:
    counts = {name: 0 for name in ("verified", "mismatch", "retracted", "unverified", "error")}
    for res in results:
        counts[res.status] = counts.get(res.status, 0) + 1
    counts["total"] = len(results)
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify BibTeX entries against Crossref, DataCite, OpenAlex, and arXiv."
    )
    parser.add_argument("bib", type=Path, help="Path to a .bib file")
    parser.add_argument(
        "--annotate",
        action="store_true",
        help="Idempotently insert %% UNVERIFIED/RETRACTED/MISMATCH comments above flagged entries",
    )
    parser.add_argument("--json", action="store_true", help="Emit structured JSON output")
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help=f"Per-request HTTP timeout in seconds (default: {DEFAULT_TIMEOUT})",
    )
    parser.add_argument(
        "--mailto",
        default="",
        help="Optional contact email appended to User-Agent for polite API pools",
    )
    args = parser.parse_args(argv)

    if not args.bib.is_file():
        print(f"verify_citations error: file not found: {args.bib}", file=sys.stderr)
        return 2
    if args.timeout <= 0:
        print("verify_citations error: --timeout must be positive", file=sys.stderr)
        return 2

    ua = USER_AGENT
    if args.mailto.strip():
        ua = f"Agentic-PSE-Citation-Verifier/1.0 (mailto:{args.mailto.strip()})"

    try:
        results, exit_code = verify_file(
            args.bib,
            client=HttpClient(timeout=args.timeout, user_agent=ua),
            annotate=args.annotate,
        )
    except (OSError, UnicodeError) as exc:
        print(f"verify_citations error: {exc}", file=sys.stderr)
        return 2

    summary = build_summary(results)
    if args.json:
        payload = {
            "file": str(args.bib),
            "summary": summary,
            "entries": [res.to_dict() for res in results],
        }
        print(json.dumps(payload, indent=2))
    else:
        for res in results:
            src = f" [{res.source}]" if res.source else ""
            detail = f" — {'; '.join(res.reasons)}" if res.reasons else ""
            print(f"{res.status.upper():10s} {res.key}{src}{detail}")
        print(
            f"Summary: {summary['total']} entries "
            f"({summary['verified']} verified, {summary['mismatch']} mismatch, "
            f"{summary['retracted']} retracted, {summary['unverified']} unverified, "
            f"{summary['error']} error)."
        )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
