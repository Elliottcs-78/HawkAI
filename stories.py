"""The live sociological-imagination flow: pick stories for a student's message, find similar and
different stories, and connect a student's own experience to stories in the corpus."""
import json
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field

import embeddings
import llm
import si
from config import DATA_DIR, LITE_MODEL, LIVE_EFFORT
from retrieval import BM25

MENU_SIZE = 3
STRONG = 4


class Start(BaseModel):
    intent: Literal["definition", "own_story", "explore"] = Field(description=(
        "definition: the student asks what the sociological imagination is or how it works. "
        "own_story: the student describes something that happened in their own life. "
        "explore: anything else (wants examples, names a topic, says hello, asks for help)."))
    search_text: str = Field(description=(
        "1-2 sentences describing the kind of lived experiences that would best match the student's message, "
        "naming the life area and social structure if there is one. If the message names nothing specific, "
        "describe varied everyday experiences shaped by social structures."))


START_PROMPT = """A student using HawkAI typed the message below. HawkAI teaches the sociological imagination through real narratives written by UNCW students.

<message>
{message}
</message>

Classify the message and describe which student narratives would fit it best."""


class Link(BaseModel):
    id: str
    closeness: Literal["close", "pattern"] = Field(description=(
        "close: the two experiences are similar on the surface. "
        "pattern: the situations differ, but the same social structure shapes both."))
    reason: str = Field(description=(
        "2 plain sentences addressed to the student ('your experience'): what the two experiences share and which "
        "social structure links them. Be honest: if the situations differ, say so, then name the shared pattern."))


class Connected(BaseModel):
    noticed: str = Field(description=(
        "One plain sentence addressed to the student: the social structure you see underneath their experience. "
        "No praise, no therapy language."))
    links: list[Link] = Field(description="Exactly 3 stories from the candidates, strongest connection first.")


CONNECT_PROMPT = """A student using HawkAI, a tool that teaches the sociological imagination, shared this experience from their own life:

<their_story>
{story}
</their_story>

<definition>
{definition}
</definition>

Candidate experiences from narratives written by UNCW students:
{candidates}

Choose exactly 3 candidates that connect to the student's experience, strongest first. A connection can be a similar experience, or a different situation shaped by the same social structure (that is the sociological imagination at work). Use the ids exactly as given.

{style}"""


class StoryIndex:
    def __init__(self, data_dir=DATA_DIR):
        data = json.loads((data_dir / "stories.json").read_text())
        self.built_at = data["built_at"]
        self.stories = data["stories"]
        self.by_id = {s["id"]: s for s in self.stories}
        self.row = {s["id"]: i for i, s in enumerate(self.stories)}
        self.vectors = np.load(data_dir / "story_embeddings.npy")
        self.strength = np.asarray([s["si_strength"] for s in self.stories])
        self.bm25 = BM25([f"{s['title']} {s['preview']} {s['micro']} {' '.join(s['structures'])} {s['text']}"
                          for s in self.stories])
        notes_file = data_dir / "content_notes.json"
        self.notes = json.loads(notes_file.read_text()) if notes_file.exists() else {}

    # ---- what the browser gets -------------------------------------------------------------
    def card(self, s: dict, reason: str = "", closeness: str = "") -> dict:
        return {"id": s["id"], "title": s["title"], "preview": s["preview"], "structures": s["structures"],
                "content_note": self.notes.get(s["narrative_id"], []), "reason": reason, "closeness": closeness}

    def page(self, sid: str) -> dict | None:
        s = self.by_id.get(sid)
        if not s:
            return None
        others = [{"id": o, "title": self.by_id[o]["title"]} for o in s["others"] if o in self.by_id]
        return {**self.card(s), "narrative_id": s["narrative_id"], "text": s["text"], "key_phrases": s["key_phrases"],
                "micro": s["micro"], "macro": s["macro"], "connection": s["connection"],
                "reflection_quote": s["reflection_quote"], "questions": s["questions"], "others": others}

    # ---- choosing stories ------------------------------------------------------------------
    def _pick(self, order, k: int, seen: set, diverse: bool = True) -> list[dict]:
        picked, narratives, primaries = [], set(), set()
        for passes in (0, 1):
            for i in order:
                s = self.stories[i]
                if s["id"] in seen or s["narrative_id"] in narratives or s in picked:
                    continue
                if diverse and passes == 0 and s["structures"][0] in primaries:
                    continue
                picked.append(s)
                narratives.add(s["narrative_id"])
                primaries.add(s["structures"][0])
                if len(picked) == k:
                    return picked
        return picked

    def menu(self, text: str, seen=()) -> list[dict]:
        q = embeddings.embed_queries([text])[0]
        dense = self.vectors @ q
        lexical = self.bm25.scores(text)
        fused = np.zeros(len(self.stories))
        for weight, scores in ((1.0, dense), (0.6, lexical)):
            order = np.argsort(-scores)
            fused[order] += weight / (60 + np.arange(1, len(order) + 1))
        fused += 0.004 * (self.strength - 3)
        fused[self.strength < STRONG] = -1
        return [self.card(s) for s in self._pick(np.argsort(-fused), MENU_SIZE, set(seen))]

    def similar(self, sid: str, seen=()) -> list[dict]:
        base = self.by_id[sid]
        shared = [set(s["structures"]) & set(base["structures"]) for s in self.stories]
        score = self.vectors @ self.vectors[self.row[sid]] + np.asarray([0.15 * len(x) for x in shared])
        score[self.strength < 3] = -1
        order = np.argsort(-score)
        picked = self._pick(order, MENU_SIZE, {sid, *seen} | {o for o in base["others"]}, diverse=False)
        out = []
        for s in picked:
            common = [x for x in s["structures"] if x in base["structures"]]
            reason = (f"Also shaped by {self._list(common).lower()}." if common
                      else "A similar kind of experience in a different setting.")
            out.append(self.card(s, reason, "close"))
        return out

    def different(self, sid: str, seen=()) -> list[dict]:
        base = self.by_id[sid]
        mine = set(base["structures"])
        score = -(self.vectors @ self.vectors[self.row[sid]]) * 0.5 + 0.2 * self.strength
        score[[bool(set(s["structures"]) & mine) for s in self.stories]] = -9
        score[self.strength < STRONG] = -9
        order = [i for i in np.argsort(-score) if score[i] > -5]
        picked = self._pick(order, MENU_SIZE, {sid, *seen})
        was = base["structures"][0].lower()
        return [self.card(s, f"Here the structure at work is {s['structures'][0].lower()}, not {was}. "
                             "Look for how it shapes the student's experience in the same way.") for s in picked]

    def connect(self, story: str, seen=()) -> dict:
        v = embeddings.embed_documents([story])[0]
        dense = self.vectors @ v
        dense[self.strength < 3] = -1
        close = self._pick(np.argsort(-dense), 6, set(seen), diverse=False)
        # Strong stories from other structures give Claude room for a deeper, structure-level link.
        rest = np.argsort(-(dense + 0.05 * self.strength))
        wide = self._pick(rest, 4, set(seen) | {s["id"] for s in close})
        candidates = close + wide
        blocks = "\n\n".join(
            f'<candidate id="{s["id"]}">\n{s["title"]}: {s["preview"]}\nStructures: {", ".join(s["structures"])}\n'
            f'{" ".join(s["text"].split()[:180])}\n</candidate>' for s in candidates)
        prompt = CONNECT_PROMPT.format(story=story, definition=si.SHORT_DEFINITION, candidates=blocks, style=si.STYLE)
        noticed, links = "", []
        try:
            result = llm.generate_json(LITE_MODEL, prompt, Connected, effort=LIVE_EFFORT)
            noticed = result.noticed.strip()
            ids = {s["id"] for s in candidates}
            for link in result.links:
                if link.id in ids and link.id not in {x["id"] for x in links}:
                    links.append(self.card(self.by_id[link.id], link.reason.strip(), link.closeness))
        except Exception as exc:
            print(f"Connect ranking failed, using closest stories: {exc}")
        for s in candidates:  # never come back empty-handed
            if len(links) >= MENU_SIZE:
                break
            if s["id"] not in {x["id"] for x in links}:
                links.append(self.card(s, f"Both experiences involve {s['structures'][0].lower()}.", "pattern"))
        return {"noticed": noticed, "stories": links[:MENU_SIZE]}

    @staticmethod
    def _list(items: list[str]) -> str:
        return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def read_message(message: str) -> Start:
    try:
        return llm.generate_json(LITE_MODEL, START_PROMPT.format(message=message), Start, effort=LIVE_EFFORT)
    except Exception as exc:
        print(f"Reading the message failed, showing general stories: {exc}")
        return Start(intent="explore", search_text=message)
