"""Build data/stories.json: every lived experience in the corpus, annotated and analysed through the
sociological imagination (micro, macro, connection). Runs once with Claude Sonnet; the app then serves
these analyses directly, so every participant sees the same, checked text.

    .venv/bin/python build_stories.py --limit 5   # pilot on 5 narratives
    .venv/bin/python build_stories.py             # all narratives (cached results are reused)
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field

import embeddings
import llm
import si
from config import BUILD_EFFORT, BUILD_MODEL, DATA_DIR
from generation import _normalise

CACHE = DATA_DIR / "story_notes_cache.json"
OUT = DATA_DIR / "stories.json"
VECTORS = DATA_DIR / "story_embeddings.npy"

Structure = Literal[tuple(si.STRUCTURES)]


class ExperienceNote(BaseModel):
    chunk: int
    title: str = Field(description="3-7 plain words naming what happened, sentence case, no names. E.g. 'Cut from the football team for being small'.")
    preview: str = Field(description="One plain sentence, at most 25 words, saying what happened. Start with the event, not 'A student'.")
    si_strength: int = Field(description="1-5: how well this experience lets a first-year student see a personal trouble connected to a public issue. 5 = the macro structure is clearly visible in a specific, vivid event. 1 = too vague or no structure visible.")
    structures: list[Structure] = Field(description="1-3 social structures at work in this experience, most important first.")
    micro: str = Field(description="Micro level, 2-3 sentences: what happened in this student's life, plainly.")
    macro: str = Field(description="Macro level, 2-3 sentences: the larger social structure(s) at work here and how they operate in society generally.")
    connection: str = Field(description="The connection, 3-4 sentences: how that structure shaped or constrained this student's experience, and why it is a public issue and not only a personal trouble.")
    key_phrases: list[str] = Field(description="1-3 short phrases (2-8 words) copied exactly from this chunk where the macro structure shows in the student's life.")
    questions: list[str] = Field(description="3 short follow-up questions (under 12 words) a curious first-year student might ask about this story and the sociological imagination.")


class ReflectionNote(BaseModel):
    chunk: int
    own_insight: bool = Field(description="True if the student states their own insight about how society shaped their life or others' lives. False if it mainly summarizes readings, theories or the course.")
    insight_quote: str = Field(description="If own_insight: one sentence copied exactly from this chunk that states that insight. Otherwise empty.")


class Notes(BaseModel):
    experiences: list[ExperienceNote]
    reflections: list[ReflectionNote]


PROMPT = """You are preparing teaching material for HawkAI, which teaches UNCW students the sociological imagination through narratives written by past UNCW sociology students.

<definition>
{definition}
</definition>

Below is one narrative, already split into numbered chunks. "experience" chunks are things the student lived through; "reflection" chunks are everything else.

For EVERY experience chunk ({experience_list}), write the notes described in the schema. The analysis (micro, macro, connection) must follow the definition: start from the specific micro-level experience, name the macro-level structure, and trace how that structure shaped or constrained the experience. Use only what the narrative says about the student's life; general sociological knowledge is welcome for the macro level, but never invent details about the student.

For EVERY reflection chunk ({reflection_list}), say whether it contains the student's own insight and, if so, copy one sentence exactly.

{style}

<narrative title="{title}">
{chunks}
</narrative>"""


def numbered(chunks: list[dict]) -> str:
    return "\n\n".join(f'<chunk n="{c["chunk"]}" kind="{c["kind"]}">\n{c["text"]}\n</chunk>' for c in chunks)


def annotate(nid: str, item: dict) -> dict:
    chunks = item["chunks"]
    exp = [c["chunk"] for c in chunks if c["kind"] == "experience"]
    ref = [c["chunk"] for c in chunks if c["kind"] != "experience"]
    prompt = PROMPT.format(definition=si.DEFINITION, style=si.STYLE, title=item["title"], chunks=numbered(chunks),
                           experience_list=", ".join(map(str, exp)) or "none", reflection_list=", ".join(map(str, ref)) or "none")
    notes = llm.generate_json(BUILD_MODEL, prompt, Notes, effort=BUILD_EFFORT)
    got = {e.chunk for e in notes.experiences}
    if not set(exp) <= got:
        raise ValueError(f"{nid}: missing notes for experience chunks {sorted(set(exp) - got)}")
    return notes.model_dump()


def verified(phrases: list[str], text: str) -> list[str]:
    source = _normalise(text)
    return [p.strip() for p in phrases if len(p.split()) >= 2 and _normalise(p) in source]


def assemble(raw: dict, narratives: dict, notes_by_id: dict) -> list[dict]:
    stories = []
    for nid, item in raw.items():
        if nid not in notes_by_id:
            continue
        note = notes_by_id[nid]
        chunks = {c["chunk"]: c for c in item["chunks"]}
        insights = []
        for r in note["reflections"]:
            c = chunks.get(r["chunk"])
            if c and r["own_insight"] and r["insight_quote"] and verified([r["insight_quote"]], c["text"]):
                insights.append((r["chunk"], r["insight_quote"].strip()))
        ids = [f"{nid}-{e['chunk']}" for e in note["experiences"] if e["chunk"] in chunks]
        for e in note["experiences"]:
            c = chunks.get(e["chunk"])
            if not c or c["kind"] != "experience":
                continue
            quote = min(insights, key=lambda q: (q[0] < e["chunk"], abs(q[0] - e["chunk"])))[1] if insights else ""
            stories.append({
                "id": f"{nid}-{e['chunk']}", "narrative_id": nid, "chunk": e["chunk"],
                "title": e["title"].strip(), "preview": e["preview"].strip(),
                "si_strength": max(1, min(5, int(e["si_strength"]))),
                "structures": list(dict.fromkeys(e["structures"]))[:3],
                "micro": e["micro"].strip(), "macro": e["macro"].strip(), "connection": e["connection"].strip(),
                "key_phrases": verified(e["key_phrases"], c["text"])[:3],
                "questions": [q.strip() for q in e["questions"] if q.strip()][:3],
                "reflection_quote": quote,
                "text": c["text"], "words": len(c["text"].split()),
                "others": [i for i in ids if i != f"{nid}-{e['chunk']}"],
                "narrative_title": narratives.get(nid, {}).get("title", item["title"]),
            })
    return stories


def embed_text(s: dict) -> str:
    return f"{s['title']}. {s['micro']} Structures: {', '.join(s['structures'])}.\n\n{s['text']}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="only annotate this many new narratives (pilot)")
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()

    raw = {nid: v for nid, v in json.loads((DATA_DIR / "experience_chunks.json").read_text())["narratives"].items()
           if any(c["kind"] == "experience" for c in v["chunks"])}
    narratives = {n["id"]: n for n in json.loads((DATA_DIR / "narratives.json").read_text())}
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    todo = [nid for nid in sorted(raw) if nid not in cache]
    if args.limit:
        todo = todo[:args.limit]
    print(f"{len(raw)} narratives with experiences, {len(cache)} already annotated, annotating {len(todo)} with {BUILD_MODEL}...")

    failed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(annotate, nid, raw[nid]): nid for nid in todo}
        for i, fut in enumerate(as_completed(futures), 1):
            nid = futures[fut]
            try:
                cache[nid] = fut.result()
            except Exception as exc:
                failed += 1
                print(f"  ! {nid}: {exc}")
            if i % 10 == 0 or i == len(todo):
                CACHE.write_text(json.dumps(cache, indent=1, ensure_ascii=False))
                print(f"  {i}/{len(todo)}  cost so far ${llm.cost():.2f}")

    stories = assemble(raw, narratives, cache)
    print(f"Embedding {len(stories)} stories with {embeddings.MODEL_NAME}...")
    vectors = embeddings.embed_documents([embed_text(s) for s in stories])
    np.save(VECTORS, vectors)
    OUT.write_text(json.dumps({"built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                               "model": BUILD_MODEL, "stories": stories}, indent=1, ensure_ascii=False))
    strong = sum(s["si_strength"] >= 4 for s in stories)
    print(f"Done: {len(stories)} stories ({strong} strong) from {len({s['narrative_id'] for s in stories})} narratives. "
          f"{failed} failed. This run cost about ${llm.cost():.2f}.")


if __name__ == "__main__":
    main()
