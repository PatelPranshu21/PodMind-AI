# PodMind AI

**PodMind AI** is a personalized podcast intelligence platform that automatically discovers new podcast episodes from YouTube channels and RSS feeds, acquires transcripts, ranks episodes and timestamped clips against each user's interests using local TF-IDF + Cosine Similarity, and delivers personalized email digests and transcript-grounded Q&A.

> *"Don't spend 90 minutes searching for 10 minutes of useful information. Let PodMind find those 10 minutes for you."*

---

## Key Features

- **User Authentication & Onboarding**
  - JWT access tokens with automatic single-flight refresh via `HttpOnly` refresh-token cookies and token rotation.
  - 17 selectable interest categories (Artificial Intelligence, Machine Learning, Deep Learning, Data Science, Programming, Software Development, Cybersecurity, Startups, Entrepreneurship, Business, Finance, Investing, Marketing, Productivity, Technology, Science, Personal Development).
- **Automatic Podcast Discovery & Monitoring**
  - **YouTube Data API v3:** Search/follow channels, discover uploads, and automatically exclude Shorts (`< 600s` configurable minimum).
  - **Podcasting 2.0 RSS/Atom Feeds:** Add/remove feeds with SSRF-safe fetching, iTunes/Podcasting 2.0 `<podcast:transcript>` namespace support, and global `(source_type, external_id)` deduplication.
  - **APScheduler:** Configurable 5-hour background monitoring with pause/resume controls and shared-data-aware safe deletion/unfollowing.
- **PostgreSQL-Backed Sequential Processing Queue (`concurrency = 1`)**
  - Atomic job claiming (`SELECT ... FOR UPDATE SKIP LOCKED`), startup interrupted-job recovery, and per-episode retry cooldowns.
  - **Free Transcript Acquisition Priority:**
    1. Podcasting 2.0 RSS transcripts (`TXT`, `SRT`, `VTT`)
    2. Authorized YouTube captions (no scraping)
    3. Explicit publisher-provided public transcript links (SSRF-safe, HTML error-page filtering)
    4. Optional local CPU Whisper fallback (disabled by default: `WHISPER_DOWNLOAD_ENABLED=false`, `RSS_AUDIO_TRANSCRIPTION_ENABLED=false`)
- **Personalized Recommendations & Bounded Clip Playback (Local TF-IDF + Cosine Similarity)**
  - Hybrid deterministic + `scikit-learn` TF-IDF cosine similarity scoring (0–100) — runs 100% locally on CPU with zero LLM calls required.
  - **Recommendation-First Clips:** Identifies relevant timestamped transcript segments strictly from each user's recommended episodes, grouping nearby segments (≤ 20s gap, ≤ 7 min max).
  - **Bounded Clip Player:** Supports both HTML5 RSS audio (`timeupdate` auto-pause + Replay) and embedded YouTube IFrame clips (`start`/`end` enforcement + Replay).
- **Personalized Email Digest System**
  - Daily/weekly timezone-aware scheduling (`zoneinfo`), read-only digest preview, per-user delivery ledger (`email_digest_delivery_items`) preventing duplicate sends, and Brevo/SMTP support.
  - Includes **Useful Clips From This Episode** with direct bounded-playback links.
- **Ask the Podcast & Cross-Podcast Search (Optional LLM)**
  - Episode-specific multi-turn Q&A and cross-podcast comparison grounded strictly in PostgreSQL full-text-retrieved transcript segments with timestamp citations via an OpenAI-compatible provider abstraction.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, React Router, Axios, Lucide React |
| **Backend** | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, APScheduler, `scikit-learn`, `httpx` |
| **Database & Infra** | PostgreSQL 16 (Alpine), Docker, Docker Compose |

---

## Project Structure

```text
PodMind AI/
├── backend/
│   ├── alembic/                # Database migrations (0001–0012)
│   ├── app/
│   │   ├── api/v1/endpoints/   # Auth, interests, channels, feeds, episodes, intelligence, recommendations, chat, cross_podcast, email, monitoring
│   │   ├── core/               # Config, security, scheduler, exceptions, SSRF URL safety
│   │   ├── db/                 # SQLAlchemy engine, session, base
│   │   ├── models/             # User, Channel, Episode, ProcessingJob, Transcript, Analysis, Recommendation, Chat, EmailDigest
│   │   ├── schemas/            # Pydantic request/response schemas
│   │   ├── services/           # Monitoring, RSS, YouTube, Transcript, TF-IDF, Recommendation, Worker, Email, LLM, Retrieval
│   │   └── main.py             # FastAPI app & lifespan
│   ├── tests/                  # Automated verification suites
│   ├── Dockerfile
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/         # Sidebar, Navbar, EpisodeIntelligenceModal, AskPodcastPanel, etc.
│   │   ├── context/            # AuthContext
│   │   ├── layouts/            # DashboardLayout
│   │   ├── pages/              # Dashboard, Channels, Feeds, Episodes, EpisodePlayer, Recommendations, CrossSearch, EmailPreferences, Settings
│   │   ├── services/           # Axios client + single-flight refresh, viewCache, domain API services
│   │   └── types/              # TypeScript API types
│   ├── package.json
│   └── vite.config.ts
├── docker-compose.yml
├── .gitignore
└── README.md
```

---

## Quick Start

### 1. Configure Environment Variables

Copy `backend/.env.example` to `.env` in the repository root and fill in your values (never commit `.env`):

```powershell
Copy-Item backend\.env.example .env
```

Key settings in `.env`:
- `DATABASE_URL` / `POSTGRES_*` — PostgreSQL 16 credentials
- `JWT_SECRET_KEY` — Strong random secret for JWT signing
- `YOUTUBE_API_KEY` — Optional YouTube Data API v3 key (backend only)
- `MONITORING_ENABLED=true`, `MONITORING_INTERVAL_HOURS=5`, `AUTO_PROCESS_ON_DISCOVERY=true`
- `AI_ANALYSIS_ENABLED=false` — Keeps LLM calls paused; local TF-IDF recommendations and clips still run automatically
- `WHISPER_DOWNLOAD_ENABLED=false`, `RSS_AUDIO_TRANSCRIPTION_ENABLED=false` — Resource-safe defaults
- `EMAIL_ENABLED=false`, `EMAIL_SCHEDULER_ENABLED=false` — Configure `SMTP_*` (e.g., Brevo `smtp-relay.brevo.com:587`) when ready

### 2. Start PostgreSQL & Backend (Docker)

```powershell
docker compose up -d db backend
```

Run database migrations:

```powershell
docker exec podmind-backend alembic upgrade head
```

Verify backend health at `http://127.0.0.1:8000/health` (API docs at `http://127.0.0.1:8000/docs`).

### 3. Start Frontend (Native Node / Vite)

```powershell
cd frontend
npm install
npm run dev -- --port 5173
```

Open `http://localhost:5173` in your browser.

---

## Running Tests & Production Build

```powershell
# Backend verification suites (inside backend container)
docker exec podmind-backend python -m tests.test_tfidf_recommendations
docker exec podmind-backend python -m tests.test_personalized_intelligence
docker exec podmind-backend python -m tests.test_free_transcript_providers
docker exec podmind-backend python -m tests.test_automation_pipeline

# Frontend TypeScript check & production build
cd frontend
npm run build
```

---

## License

MIT
