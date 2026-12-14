"""Sections of the policy wording and claims manual."""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from backend import db

FILES = {
    "policy_wording": ("policy_wording.md", "Policy wording"),
    "claims_manual": ("claims_manual.md", "Claims manual"),
}
SEARCH_LIMIT = 8


@lru_cache(maxsize=2)
def _document(name: str) -> dict[str, Any] | None:
    entry = FILES.get(name)
    if entry is None:
        return None
    filename, label = entry
    text = (db.DATA_DIR / filename).read_text()
    version_match = re.search(r"^Version (\d+(?:\.\d+)*)", text, re.MULTILINE)
    version = version_match.group(1) if version_match else ""
    sections: list[dict[str, str]] = []
    matches = list(re.finditer(r"^## (\d+)\. (.+)$", text, re.MULTILINE))
    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections.append(
            {
                "section_id": match.group(1),
                "title": match.group(2).strip(),
                "text": text[start:end].strip(),
            }
        )
    return {"document": name, "label": label, "version": version, "sections": sections}


def label(document: str) -> str:
    """Return the display label for a document."""
    entry = FILES.get(document)
    return entry[1] if entry else document


def list_sections(document: str) -> dict[str, Any] | None:
    """Return a document's version and sections without their text."""
    parsed = _document(document)
    if parsed is None:
        return None
    return {
        "document": document,
        "version": parsed["version"],
        "sections": [
            {"section_id": section["section_id"], "title": section["title"]}
            for section in parsed["sections"]
        ],
    }


def get_section(document: str, section_id: str) -> dict[str, Any] | None:
    """Return one section of a document, or None if it is unknown."""
    parsed = _document(document)
    if parsed is None:
        return None
    for section in parsed["sections"]:
        if section["section_id"] == section_id:
            return {
                "document": document,
                "version": parsed["version"],
                "section_id": section["section_id"],
                "title": section["title"],
                "text": section["text"],
            }
    return None


def _snippet(text: str, terms: list[str]) -> str:
    lower = text.lower()
    positions = [lower.find(term) for term in terms if lower.find(term) >= 0]
    position = min(positions) if positions else 0
    start = max(0, position - 60)
    end = min(len(text), start + 180)
    snippet = " ".join(text[start:end].split())
    return ("..." if start else "") + snippet + ("..." if end < len(text) else "")


def search_sections(query: str) -> dict[str, Any]:
    """Search both documents by case-insensitive terms."""
    terms = [term for term in re.findall(r"[a-z0-9]+", query.lower()) if term]
    if not terms:
        return {"query": query, "matches": []}
    results: list[tuple[int, int, int, dict[str, Any]]] = []
    order = 0
    for name in FILES:
        parsed = _document(name)
        if parsed is None:
            continue
        for section in parsed["sections"]:
            title = section["title"].lower()
            body = section["text"].lower()
            combined = f"{title}\n{body}"
            if not all(term in combined for term in terms):
                continue
            title_hits = sum(title.count(term) for term in terms)
            hits = sum(combined.count(term) for term in terms)
            results.append(
                (
                    -title_hits,
                    -hits,
                    order,
                    {
                        "document": name,
                        "version": parsed["version"],
                        "section_id": section["section_id"],
                        "title": section["title"],
                        "snippet": _snippet(section["text"], terms),
                    },
                )
            )
            order += 1
    results.sort(key=lambda item: item[:3])
    return {"query": query, "matches": [item[3] for item in results[:SEARCH_LIMIT]]}
