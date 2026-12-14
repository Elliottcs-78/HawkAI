"""Remove the names of private people from the narratives the app serves.

Claude reads each narrative once and lists the names of private individuals (the student, family, friends,
partners, teachers, coworkers). Published authors, scholars and public figures are kept. Each listed name is
then replaced with "[name]" in every data file, only inside the records of the narrative it came from.

    .venv/bin/python anonymize.py --find     # ask Claude for the names (cached in data/names_found.json)
    .venv/bin/python anonymize.py --apply    # replace them in data/*.json

data/names_found.json holds the names themselves, so it is never committed or deployed.
"""
import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

from pydantic import BaseModel, Field

import llm
from config import BUILD_MODEL, DATA_DIR

FOUND = DATA_DIR / "names_found.json"
NID = re.compile(r"^n[0-9a-f]{8}$")
REPLACEMENT = "[name]"


class Names(BaseModel):
    names: list[str] = Field(description=(
        "Every name of a private individual in the narrative, copied exactly as written: the student, family members, "
        "friends, partners, classmates, teachers, coaches, coworkers, neighbours. Include every form that appears "
        "(full name, first name alone, last name alone, nickname). Leave out published authors and scholars, "
        "anyone cited as a source, public figures, celebrities, fictional characters, brands and places."))


PROMPT = """This narrative was written by a university student for a sociology course. Before it is shown to other students, the names of private people must be removed.

List the names of private individuals that appear in it, as the schema describes. If there are none, return an empty list.

<narrative>
{text}
</narrative>"""


def find():
    narratives = json.loads((DATA_DIR / "narratives.json").read_text())
    found = json.loads(FOUND.read_text()) if FOUND.exists() else {}
    todo = [n for n in narratives if n["id"] not in found]
    print(f"{len(narratives)} narratives, {len(found)} done, checking {len(todo)} with {BUILD_MODEL}...")
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(llm.generate_json, BUILD_MODEL, PROMPT.format(text=n["text"]), Names, "low"): n["id"]
                   for n in todo}
        for i, fut in enumerate(as_completed(futures), 1):
            nid = futures[fut]
            try:
                found[nid] = sorted({x.strip() for x in fut.result().names if len(x.strip()) > 1})
            except Exception as exc:
                print(f"  ! {nid}: {exc}")
            if i % 25 == 0 or i == len(todo):
                FOUND.write_text(json.dumps(found, indent=1, ensure_ascii=False))
                print(f"  {i}/{len(todo)}  cost so far ${llm.cost():.2f}")
    print(f"{sum(bool(v) for v in found.values())} narratives contain names. Cost about ${llm.cost():.2f}.")


def _patterns(names: list[str]) -> list[re.Pattern]:
    # Full names first, so "Sarah Jones" is replaced before "Sarah". Case-sensitive: only the capitalized name.
    return [re.compile(rf"(?<![A-Za-z]){r"\s+".join(re.escape(p) for p in name.split())}(?![A-Za-z])")
            for name in sorted(set(names), key=len, reverse=True)]


def _scrub(value, scope, pats_by_nid, counts):
    if isinstance(value, str):
        pats = pats_by_nid.get(scope)
        if not pats:
            return value
        for p in pats:
            value, n = p.subn(REPLACEMENT, value)
            counts[scope] = counts.get(scope, 0) + n
        return value
    if isinstance(value, list):
        return [_scrub(v, scope, pats_by_nid, counts) for v in value]
    if isinstance(value, dict):
        own = value.get("narrative_id") or value.get("id")
        if isinstance(own, str) and NID.match(own.split("-")[0]):
            scope = own.split("-")[0]
        return {k: _scrub(v, k if NID.match(k) else scope, pats_by_nid, counts) for k, v in value.items()}
    return value


def _dump_like(data, original: str) -> str:
    """Write the data with the same JSON layout the file already uses, so the diff shows only the names."""
    before = json.loads(original)
    for indent in (None, 1, 2, 4):
        for ascii_ in (False, True):
            if json.dumps(before, indent=indent, ensure_ascii=ascii_) == original.rstrip("\n"):
                return json.dumps(data, indent=indent, ensure_ascii=ascii_) + original[len(original.rstrip("\n")):]
    return json.dumps(data, indent=1, ensure_ascii=False)


def apply():
    found = json.loads(FOUND.read_text())
    pats_by_nid = {nid: _patterns(names) for nid, names in found.items() if names}
    for path in sorted(DATA_DIR.glob("*.json")):
        if path == FOUND:
            continue
        counts = {}
        data = _scrub(json.loads(path.read_text()), None, pats_by_nid, counts)
        total = sum(counts.values())
        if total:
            path.write_text(_dump_like(data, path.read_text(encoding="utf-8")))
        print(f"{path.name:32} {total} replacements")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--find", action="store_true")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    if args.find:
        find()
    if args.apply:
        apply()
