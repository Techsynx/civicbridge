from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

_HEADING_RE = re.compile(r"^##\s+(.+?)(?:\s+\{#([a-zA-Z0-9_\-]+)\})?\s*$")


@dataclass(frozen=True)
class PortalEntry:
    domain: str
    url: str
    label: str


@dataclass(frozen=True)
class DocChunk:
    pack_id: str
    doc_id: str
    section: str
    title: str
    doc_title: str
    category: str
    content: str

    @property
    def citation_id(self) -> str:
        return f"{self.doc_id}:{self.section}"

    @property
    def citation_tag(self) -> str:
        return f"[{self.citation_id}]"


@dataclass
class CivicPack:
    pack_id: str
    name: str
    version: str
    jurisdiction: str
    languages: list[str]
    description: str
    allowed_portals: list[PortalEntry] = field(default_factory=list)
    helplines: dict[str, str] = field(default_factory=dict)
    chunks: list[DocChunk] = field(default_factory=list)
    is_template: bool = False
    raw_manifest_yaml: str = ""
    raw_sample_md: str = ""


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "overview"


def _parse_markdown_sections(
    pack_id: str,
    doc_id: str,
    doc_title: str,
    category: str,
    markdown: str,
) -> list[DocChunk]:
    chunks: list[DocChunk] = []
    current_section = "overview"
    current_title = doc_title
    buffer: list[str] = []

    for line in markdown.splitlines():
        heading_match = _HEADING_RE.match(line)
        if heading_match:
            body = "\n".join(buffer).strip()
            if body:
                chunks.append(
                    DocChunk(
                        pack_id=pack_id,
                        doc_id=doc_id,
                        section=current_section,
                        title=current_title,
                        doc_title=doc_title,
                        category=category,
                        content=body,
                    )
                )
            current_title = heading_match.group(1).strip()
            current_section = heading_match.group(2) or _slugify(current_title)
            buffer = []
        elif not line.startswith("# "):
            buffer.append(line)

    tail = "\n".join(buffer).strip()
    if tail:
        chunks.append(
            DocChunk(
                pack_id=pack_id,
                doc_id=doc_id,
                section=current_section,
                title=current_title,
                doc_title=doc_title,
                category=category,
                content=tail,
            )
        )
    return chunks


def load_civic_packs(packs_dir: str | Path = "civic_packs") -> list[CivicPack]:
    root = Path(packs_dir)
    if not root.is_absolute() and not root.exists():
        repo_root = Path(__file__).resolve().parent.parent.parent
        candidate = repo_root / packs_dir
        if candidate.exists():
            root = candidate
    if not root.exists():
        return []

    packs: list[CivicPack] = []
    for pack_path in sorted(root.iterdir()):
        if not pack_path.is_dir():
            continue
        manifest_file = pack_path / "manifest.yaml"
        if not manifest_file.exists():
            continue

        raw_manifest = manifest_file.read_text(encoding="utf-8")
        data = yaml.safe_load(raw_manifest) or {}
        pack_id = str(data.get("pack_id") or pack_path.name)
        is_template = pack_path.name.startswith("_")

        portals = [
            PortalEntry(
                domain=str(item["domain"]).lower(),
                url=str(item["url"]),
                label=str(item.get("label") or item["domain"]),
            )
            for item in (data.get("allowed_portals") or [])
            if isinstance(item, dict) and item.get("domain") and item.get("url")
        ]

        chunks: list[DocChunk] = []
        raw_sample_md = ""
        for doc_meta in data.get("documents") or []:
            doc_file = pack_path / str(doc_meta["file"])
            if not doc_file.exists():
                continue
            md_text = doc_file.read_text(encoding="utf-8")
            if is_template and not raw_sample_md:
                raw_sample_md = md_text
            chunks.extend(
                _parse_markdown_sections(
                    pack_id=pack_id,
                    doc_id=str(doc_meta["id"]),
                    doc_title=str(doc_meta.get("title") or doc_meta["id"]),
                    category=str(doc_meta.get("category") or "general"),
                    markdown=md_text,
                )
            )

        packs.append(
            CivicPack(
                pack_id=pack_id,
                name=str(data.get("name") or pack_id),
                version=str(data.get("version") or "0.1.0"),
                jurisdiction=str(data.get("jurisdiction") or "Unspecified"),
                languages=[str(lang) for lang in (data.get("languages") or ["en"])],
                description=str(data.get("description") or "").strip(),
                allowed_portals=portals,
                helplines={str(k): str(v) for k, v in (data.get("helplines") or {}).items()},
                chunks=chunks,
                is_template=is_template,
                raw_manifest_yaml=raw_manifest,
                raw_sample_md=raw_sample_md,
            )
        )
    return packs
