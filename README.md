# Field Desk

[![CI](https://github.com/hindbakal/field-desk/actions/workflows/blank.yml/badge.svg)](https://github.com/hindbakal/field-desk/actions/workflows/blank.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776ab)
![FastAPI](https://img.shields.io/badge/FastAPI-REST_API-009688)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2-d71f00)

Field Desk is an internal tool for a newsroom. A reporter writes the story **from the scene on a phone**, adds **photos and video**, and sends it to the editor. The editor reviews it, asks for changes or approves it, then publishes it. Every step is kept in a history.

This is a **portfolio project with sample data**. The demo accounts, stories and photos are fictional.

*Français plus bas.*

| Reporter: my stories | Reporter: writing a story | Editor: review |
|---|---|---|
| ![My stories](docs/reporter-stories.png) | ![Story editor](docs/reporter-story.png) | ![Editor review](docs/editor-review.png) |

## Features

- **Two roles.** Reporters file and edit their own stories. Editors see the review queue and decide.
- **Editorial workflow:** draft → submitted → approved → published, with "changes requested" sending a story back to the reporter with a note. The rules live in one small, tested state machine (`app/workflow.py`).
- **Ready-to-submit checklist:** a story needs a real headline, at least 30 words and one photo or video before it can go to the editor.
- **Photos and video from the phone.** The file picker opens the camera on mobile, and uploads show a progress bar. The server checks the **file's first bytes** (JPEG, PNG, WebP, HEIC, MP4, MOV), not its name, and stops reading a file as soon as it passes the size limit (15 MB for photos, 300 MB for video by default).
- **Location:** one tap adds the phone's GPS position to the story.
- **Works with a weak signal:** if the connection drops, the draft is kept on the phone and sent when the network is back.
- **Bilingual interface:** English and French.
- **History:** who created, sent, approved, sent back or published the story, and when.

## How it's built

- **Backend:** Python 3.12, **FastAPI**, **SQLAlchemy 2** and Pydantic v2. SQLite by default; any SQLAlchemy database works through `FIELD_DESK_DATABASE_URL` (for example PostgreSQL).
- **Security:** passwords hashed with PBKDF2 (standard library), random bearer tokens stored only as SHA-256 hashes, reporters can only read their own stories and files, and media is served only to signed-in users.
- **Web client:** plain HTML, CSS and JavaScript in `web/`, no build step, designed for a phone first.
- **Tests:** 31 **pytest** tests cover the workflow rules, permissions, file checks and the full API flow. **Ruff** checks style. Both run on every push with **GitHub Actions**.
- The API documents itself: open `/docs` for the interactive OpenAPI page.

## Run it locally

Requirements: Python 3.12 or later.

```bash
git clone https://github.com/hindbakal/field-desk.git
cd field-desk
python -m venv .venv && source .venv/bin/activate   # on Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:create_app --factory --reload
```

Open http://127.0.0.1:8000 and sign in with a demo account (password `demo1234`):

| Email | Role |
|---|---|
| reporter@example.com | Reporter |
| reporter2@example.com | Reporter |
| editor@example.com | Editor |

Run the tests with `pytest` and the linter with `ruff check .`.

## API at a glance

| Method | Path | Who | What |
|---|---|---|---|
| POST | `/api/auth/login` | anyone | Get a token |
| GET | `/api/stories` | both | Reporters see their own stories, editors see all (`?status=` to filter) |
| POST | `/api/stories` | reporter | Start a draft |
| PATCH | `/api/stories/{id}` | both | Edit, while the story is in the right state |
| POST | `/api/stories/{id}/media` | reporter | Upload a photo or video (multipart) |
| POST | `/api/stories/{id}/actions` | both | `submit`, `request_changes` (with a note), `approve`, `publish` |
| GET | `/api/review-queue` | editor | Stories waiting for a decision |

## Project structure

```
app/workflow.py     editorial state machine and submit checklist (no database)
app/media.py        file-type detection and size-limited saving
app/routers/        auth and stories endpoints
app/models.py       SQLAlchemy models: users, tokens, stories, media, history
web/                phone-first client (HTML, CSS, JavaScript, EN/FR strings)
tests/              pytest suite
```

---

## En français

Field Desk est un outil interne de salle de rédaction. Le journaliste rédige l’article **sur le terrain, depuis son téléphone**, ajoute **photos et vidéos**, puis l’envoie à la rédaction. Le rédacteur le révise, demande des changements ou l’approuve, puis le publie. Chaque étape est gardée dans un historique.

- Deux rôles : journaliste et rédaction, avec un flux brouillon → soumis → approuvé → publié.
- Photos et vidéos vérifiées d’après leur contenu, avec une limite de taille ; position GPS en un geste ; brouillon gardé sur le téléphone sans réseau.
- Interface en français et en anglais.
- Python, FastAPI, SQLAlchemy, 31 tests pytest et intégration continue avec GitHub Actions.

Projet de portfolio avec des données fictives.

![Changements demandés](docs/reporter-changes-fr.png)

## Author

**Hind Bakal**, web and mobile application developer · [hindbakal.github.io](https://hindbakal.github.io) · [GitHub](https://github.com/hindbakal) · [LinkedIn](https://www.linkedin.com/in/hind-bakal-266a9b303)

Licensed under the [MIT License](LICENSE).
