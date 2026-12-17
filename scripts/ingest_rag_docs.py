import re
from pathlib import Path
from hireflow.app.db import init_rag_db, delete_job_chunks, ingest_rubric

DOCS_DIR = Path("src/hireflow/data/rag_docs")


def chunk_markdown_by_section(filepath: Path, max_chars: int = 1200) -> list[str]:
    text = filepath.read_text(encoding="utf-8").strip()
    lines = text.splitlines()
    doc_title = lines[0] if lines and lines[0].startswith("# ") else filepath.stem
    sections = re.split(r"(?m)^(?=## )", text)
    chunks = []

    for sec in sections:
        sec = sec.strip()
        if not sec or sec == doc_title:
            continue
        full_chunk = f"{doc_title}\n{sec}"
        if len(full_chunk) <= max_chars:
            chunks.append(full_chunk)
        else:
            paragraphs = sec.split("\n\n")
            current = f"{doc_title}\n"
            for para in paragraphs:
                if len(current) + len(para) > max_chars and current.strip() != doc_title:
                    chunks.append(current.strip())
                    current = f"{doc_title}\n{para}\n\n"
                else:
                    current += para + "\n\n"
            if current.strip() != doc_title:
                chunks.append(current.strip())
    return chunks


def ingest_all_docs(job_id: str) -> None:
    init_rag_db()
    delete_job_chunks(job_id)

    md_files = sorted(DOCS_DIR.glob("*.md"))
    if not md_files:
        raise FileNotFoundError(f"No .md files found in {DOCS_DIR.resolve()}")

    total = 0
    for md_file in md_files:
        chunks = chunk_markdown_by_section(md_file)
        ingest_rubric(job_id=job_id, source_name=md_file.name, chunks=chunks)
        print(f"Indexed {len(chunks):2d} chunks <- {md_file.name}")
        total += len(chunks)

    print(f"\nDone! Total chunks indexed in Qdrant for job_id='{job_id}': {total}")


if __name__ == "__main__":
    ingest_all_docs(job_id="job-senior-backend-2026")
