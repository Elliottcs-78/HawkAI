# HawkAI

HawkAI teaches the **sociological imagination** through narratives written by UNCW sociology students. Instead of explaining the concept in the abstract, it shows how real student experiences connect personal troubles to public issues.

Built for the Department of Sociology & Criminology at the University of North Carolina Wilmington.

---

## The idea

> The sociological imagination, from C. Wright Mills, is seeing how personal troubles connect to public issues. Something that happens in one person's life (the micro level) is often shaped by larger social structures such as class, gender norms, race, family or school (the macro level).

Most AI tools answer from general knowledge. HawkAI answers from the lived experiences of students at the same university, so the concept is learned through people the student can relate to.

---

## How it works

| Step | What the student sees |
|------|-----------------------|
| **1. Ask** | The student types a question, a topic, or an experience of their own. |
| **2. Choose** | HawkAI offers three student narratives that fit what they wrote. |
| **3. Read** | The student reads the experience in the narrative's own words, then a short explanation of how it shows the sociological imagination: how a personal trouble is shaped by larger social structures. |
| **4. Talk** | The student asks follow-up questions, opens a similar or a different narrative, or shares their own experience to find narratives that connect to it. |

Every answer marks where it comes from: **[N]** from the narrative, **[G]** from general sociology, **[N+G]** from both.

---

## The narratives

| | |
|---|---|
| Narratives in the collection | 628 |
| Narratives that describe lived experience | 194 |
| Experiences analysed | 442 |
| Experiences strong enough to start with | 284 |

Each experience is linked to the social structures at work in it, such as social class and money, gender norms, race and ethnicity, family, school, work, religion, media, body and beauty standards, and community.

The explanations are written once ahead of time, so every student sees the same text. The names of private people in the narratives (the student, family, friends, teachers) are replaced with "[name]"; published authors and public figures are kept.

---

## Built with

| Part | Tool |
|------|------|
| Web app | Python, Flask |
| Language model | Claude Haiku 5.5 (live answers), Claude Sonnet 5.5 (preparing the explanations) |
| Search | Local embedding model (bge-small) combined with keyword search |
| Study logs | Postgres |

---

## Project structure

| File | What it does |
|------|--------------|
| `app.py` | Web server and routes |
| `stories.py` | Picks narratives and connects a student's own experience to them |
| `si.py` | The definition HawkAI teaches and the social structures it uses |
| `generation.py` | Follow-up conversation prompts |
| `build_stories.py` | Finds and tags each lived experience in the narratives |
| `build_explanations.py` | Writes the explanation shown for each experience |
| `anonymize.py` | Removes the names of private people from the narratives |
| `templates/`, `static/` | The web pages |
| `data/` | The prepared narrative data |

---

## Running locally

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env        # add a Claude API key
.venv/bin/python app.py
```

Then open http://localhost:5001.
