"""Write one plain explanation per experience in data/stories.json: how the experience shows the
sociological imagination. Runs once with Claude Sonnet; the app shows the stored text, so every participant
reads the same explanation.

    .venv/bin/python build_explanations.py --limit 5   # pilot
    .venv/bin/python build_explanations.py             # all experiences (finished ones are skipped)
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed

from pydantic import BaseModel, Field

import llm
import si
from config import BUILD_EFFORT, BUILD_MODEL, DATA_DIR

STORIES = DATA_DIR / "stories.json"


class Explanation(BaseModel):
    explanation: str = Field(description=(
        "Two short paragraphs, 100-140 words in total, separated by a blank line. First, in 2-3 sentences: what "
        "happened to the student and how it felt to them. Second: the larger social forces that shaped it, and why "
        "many people share this kind of trouble. No headings, labels or lists."))


PROMPT = """HawkAI teaches first-year UNCW students the sociological imagination through narratives written by past students.

<definition>
{definition}
</definition>

A student will read the passage below and then your explanation of it. Explain how this experience shows the sociological imagination: start from what the student lived through, then show the social structures that shaped it. Use only what the passage says about the student's life; general sociological knowledge is welcome for the social side, but never invent details about the student. Do not quote long stretches of the passage back. Make the point about personal troubles and public issues in your own words for this passage; avoid stock phrases such as "a public issue and not only a personal trouble".

Notes from an earlier reading, for reference only:
Personal side: {micro}
Social side: {macro}
Link: {connection}

{style}

<passage title="{title}">
{text}
</passage>"""


def explain(s: dict) -> str:
    prompt = PROMPT.format(definition=si.DEFINITION, style=si.STYLE, title=s["title"], text=s["text"],
                           micro=s["micro"], macro=s["macro"], connection=s["connection"])
    text = llm.generate_json(BUILD_MODEL, prompt, Explanation, effort=BUILD_EFFORT).explanation.strip()
    if "—" in text:
        text = text.replace(" — ", ", ").replace("—", ", ")
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()

    data = json.loads(STORIES.read_text())
    todo = [s for s in data["stories"] if not s.get("explanation")]
    if args.limit:
        todo = todo[:args.limit]
    print(f"{len(data['stories'])} experiences, writing {len(todo)} explanations with {BUILD_MODEL}...")
    failed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(explain, s): s for s in todo}
        for i, fut in enumerate(as_completed(futures), 1):
            try:
                futures[fut]["explanation"] = fut.result()
            except Exception as exc:
                failed += 1
                print(f"  ! {futures[fut]['id']}: {exc}")
            if i % 20 == 0 or i == len(todo):
                STORIES.write_text(json.dumps(data, indent=1, ensure_ascii=False))
                print(f"  {i}/{len(todo)}  cost so far ${llm.cost():.2f}")
    print(f"Done. {failed} failed. This run cost about ${llm.cost():.2f}.")


if __name__ == "__main__":
    main()
