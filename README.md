# HawkAI

HawkAI teaches the **sociological imagination** through narratives written by UNCW sociology students. A student types a question or something from their own life, and HawkAI shows them real student experiences that connect personal troubles to public issues.

Built for the Department of Sociology & Criminology at the University of North Carolina Wilmington as part of ongoing LLM research.

> Research paper: *Generating Connections, Not Content: The Hawk AI Place-Based LLM* (Elliott, Engelman, Oh, Butler)

---

## How it works

| Step | What the student sees |
|------|-----------------------|
| **1. Ask** | The student types a question, a topic, or an experience of their own. |
| **2. Choose** | HawkAI offers three student narratives that fit what they wrote. |
| **3. Read** | Each narrative comes with its analysis: the personal experience (micro), the social structure behind it (macro), and how the two connect. |
| **4. Talk** | The student can ask follow-up questions, see a similar or a different narrative, or share their own experience to find narratives that connect to it. |

Answers mark which parts come from the narrative **[N]** and which from general sociology **[G]**.

---

## Run it on your computer

You need Python 3.13 and a Claude API key.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env        # then paste your Claude API key into .env
.venv/bin/python app.py
```

Open http://localhost:5001.

Never commit `.env`. It is already listed in `.gitignore`.

---

## Put it online (Vercel, free)

1. Sign in at [vercel.com](https://vercel.com) with GitHub (free **Hobby** plan).
2. Click **Add New → Project**, pick this repository, and click **Deploy**.
3. Under **Settings → Environment Variables**, add `ANTHROPIC_API_KEY` with your Claude key, then redeploy.
4. Under the **Storage** tab, create a **Neon** database and connect it to the project, then redeploy. This is where study sessions are saved.

After this, every push to `main` updates the live site automatically.

---

## Study logs

- Add `?pid=P07` to the link to tag a participant in the logs.
- Events go to the `events` table in the Neon database (`DATABASE_URL`). Locally, without a database, they go to `logs/`.
- Download them as CSV and JSONL:

```bash
DATABASE_URL=... .venv/bin/python export_logs.py [YYYY-MM-DD]
```

---

## Rebuilding the narrative data

The analyses in `data/stories.json` are written once with Claude Sonnet, so every participant sees the same, checked text. Only rebuild after adding new narratives:

```bash
.venv/bin/pip install -r requirements-setup.txt
.venv/bin/python setup.py               # add new narrative files to embeddingDatabase.json
.venv/bin/python build_index.py         # split narratives into passages
.venv/bin/python experience_check.py    # find which narratives describe lived experience
.venv/bin/python chunk_experiences.py --all
.venv/bin/python build_stories.py       # write the micro / macro / connection analyses
```

Narratives that were already processed are skipped. `setup.py` is the original HawkAI script and still uses Gemini to embed new files, so that one step needs a `GOOGLE_API_KEY` in `.env`.

---

## Main files

| File | What it does |
|------|--------------|
| `app.py` | Web server and routes |
| `stories.py` | Picks narratives and connects a student's own experience to them |
| `si.py` | The sociological imagination definition HawkAI teaches |
| `generation.py` | Prompts for follow-up conversations |
| `llm.py` | Claude client (Haiku 5.5 live, Sonnet 5.5 for building data) |
| `embeddings.py` | Free local search model in `embed_model/` (no key needed) |
| `event_log.py`, `export_logs.py` | Study logging and export |
| `config.py` | Settings |
| `templates/`, `static/` | The web pages |
| `data/` | Built narrative data |

---

## Working on this project

The repository belongs to Dr. Shane Elliott. Students who join the project are added as collaborators under **Settings → Collaborators** and removed when their work is done.

Original HawkAI by Luke Butler. HawkAI 3.0 by Sathvik Thota.
