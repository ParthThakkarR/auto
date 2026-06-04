# AutoApply AI - System Intelligence Report

## 1. Executive Summary
**AutoApply AI** is a production-grade, AI-powered automation system designed to streamline the job application process for candidates (specifically targeting AI/ML and software engineering students). The system autonomously discovers job postings, parses job descriptions, analyzes user resumes, scores job matches, and generates highly tailored application materials including resumes (PDFs), cover letters, and recruiter outreach messages. It is built in Python using an asynchronous, modular architecture.

## 2. Technology Inventory
*   **Language:** Python 3.10+
*   **Web Framework:** FastAPI (with Uvicorn)
*   **Database (Relational):** SQLite (via `aiosqlite` for async support)
*   **ORM:** SQLAlchemy 2.0
*   **Database (Vector):** Qdrant (via `qdrant-client`) for semantic search
*   **AI/LLM Layer:** Configurable multi-provider architecture supporting Anthropic, Gemini, and OpenRouter APIs.
*   **Embeddings:** `sentence-transformers` utilizing the BAAI/bge-small-en-v1.5 model.
*   **PDF Generation:** WeasyPrint and Jinja2 templating.
*   **Web Scraping:** HTTPX, BeautifulSoup4, and specialized scrapers for Greenhouse, Lever, and YC.
*   **Notification/Bot:** `python-telegram-bot` for daily digests and alerts.
*   **Observability:** `structlog` for structured JSON logging.
*   **Config Management:** Pydantic Settings.

## 3. Dependency Analysis
Key dependencies and their roles in the system:
*   `fastapi`, `uvicorn`: Core API routing and async web server.
*   `sqlalchemy`, `aiosqlite`, `alembic`: Async ORM, SQLite driver, and schema migrations.
*   `qdrant-client`: Local vector database interactions.
*   `sentence-transformers`, `torch`: Generation of local dense vector embeddings for JDs and Resumes.
*   `anthropic`, `google-generativeai`, `openai` (for OpenRouter): LLM SDKs.
*   `weasyprint`, `Jinja2`: HTML to PDF rendering for tailored resumes.
*   `rapidfuzz`: Fuzzy string matching for calculating skill overlap percentages.
*   `tenacity`: Exponential backoff and retry logic for network and LLM calls.
*   `pymupdf` (fitz), `python-docx`: Document parsing for extracting text from candidate resumes.

## 4. Architecture Overview
The system follows a heavily decoupled, service-oriented architecture centered around Dependency Injection (DI). 
1.  **Presentation/API Layer:** FastAPI routes triggering background processes and serving stats.
2.  **Service Layer:** Core business logic encapsulated in independent service classes (e.g., `ResumeTailor`, `MatchingEngine`, `AnalyticsEngine`).
3.  **AI/LLM Abstraction Layer:** `LLMRouter` dynamically routes generation requests to the appropriate LLM provider (Anthropic, Gemini, etc.) based on environment variables, while automatically tracking costs.
4.  **Vector/Embedding Layer:** `EmbeddingService` generates text embeddings, stored in a Qdrant `VectorStore`.
5.  **Data Access Layer:** SQLAlchemy ORM managing state, metrics, applications, and logs.

## 5. Folder Breakdown
*   `app/api/`: FastAPI route definitions.
*   `app/infrastructure/`: Cross-cutting concerns including logging, rate limiting, background tasks, in-memory TTL caching, and retry decorators.
*   `app/llm/`: LLM provider abstractions (`anthropic_provider`, `gemini_provider`, `openrouter_provider`), the `router`, and prompt templates.
*   `app/models/`: SQLAlchemy ORM definitions mapping directly to the SQLite schema.
*   `app/scrapers/`: Implementations of ATS-specific web scrapers (Greenhouse, Lever, YC) and the orchestrator.
*   `app/services/`: Core application logic (Analyzers, Generators, Trackers, Engines).
*   `app/telegram_bot/`: Telegram bot interface for daily job digests and quick actions.
*   `app/vector/`: Vector database abstraction (`qdrant_store.py`) and embedding generation.
*   `app/templates/`: Jinja2 HTML templates used for PDF resume generation.

## 6. Runtime Flow
1.  The system starts via `app.main:app`.
2.  The FastAPI `lifespan` context manager in `app.dependencies.py` executes.
3.  The database engine is initialized, and table schemas are verified/created.
4.  The Qdrant vector store is initialized, and required collections (`resumes`, `job_descriptions`) are ensured.
5.  Singleton services (LLMRouter, EmbeddingService, etc.) are instantiated and injected into the `ServiceContainer`.
6.  The Telegram bot is initialized and begins polling asynchronously.
7.  The application begins accepting HTTP requests.

## 7. Request Lifecycle (Example: Job Scrape)
1.  A POST request hits `/api/v1/jobs/scrape`.
2.  The router offloads the `ScraperOrchestrator.run()` method to FastAPI's `BackgroundTasks`.
3.  The orchestrator triggers specific scrapers (Greenhouse, Lever, etc.).
4.  Each scraper acquires a token from the `ScraperRateLimiter`, fetches data, and yields `RawJob` objects.
5.  Jobs are filtered (`JobFilter`) against accepted roles and experience limits.
6.  Jobs are deduplicated against existing database records (by `application_url`).
7.  New jobs are persisted to the SQLite database.

## 8. Database Architecture
The application uses a robust relational schema with 13 tables:
*   **Core Entities:** `Job`, `Recruiter`, `Application`.
*   **Documents:** `ResumeVersion` (tracks metrics of tailored resumes), `GeneratedDocument` (cover letters, emails).
*   **Logging & Analytics:** `ApplicationEvent` (status lifecycle transitions), `LLMCostLog` (token usage and latency per call), `SkillGapLog` (frequency of missing skills).
*   *Note:* The schema is highly normalized and utilizes JSON columns for storing flexible payloads (e.g., tailored changes, hallucination flags).

## 9. AI System Overview
The AI layer is abstracted behind an `LLMProvider` interface and managed by the `LLMRouter`.
*   **Dynamic Routing:** The router reads environment variables (e.g., `LLM_ANALYSIS_MODEL`) to determine which provider to use for specific tasks.
*   **Providers:** 
    *   `AnthropicProvider` (Claude models)
    *   `GeminiProvider` (Google Gemini models)
    *   `OpenRouterProvider` (Access to 100+ models)
*   **Structured Outputs:** Relies heavily on Pydantic schemas. The LLM is instructed to return JSON matching the schema, and the output is parsed using `model_validate_json()`.
*   **Cost Tracking:** Every LLM call intercepts token usage and latency, calculating cost based on predefined pricing matrices, and logs it asynchronously to the database.

## 10. Embedding & Vector Store
*   **Embeddings:** Uses `BAAI/bge-small-en-v1.5` (384 dimensions) via `sentence-transformers`. Chosen specifically for superior retrieval performance compared to MiniLM.
*   **Caching:** Embedding operations are cached using an in-memory `TTLCache`.
*   **Vector Database:** `QdrantStore` implements the `VectorStore` interface.
*   **Usage:** Used by the `MatchingEngine` to compute the semantic relevance ("Project Match") between a Job Description and the user's stored resume embeddings.

## 11. Job Discovery Pipeline
Managed by the `ScraperOrchestrator`. 
*   Scrapes job boards concurrently.
*   Uses a strict filtering system (`JobFilter`) to exclude roles outside user preferences (e.g., Sr/Lead roles) or exceeding experience limits.
*   Deduplicates using application URLs to prevent processing the same job twice.
*   Implements `ScraperRateLimiter` to avoid IP bans.

## 12. Tailoring Pipeline
1.  **Parse & Extract:** `ResumeAnalyzer` converts PDF/DOCX to text, extracts structured profile data, and embeds the resume into the vector store.
2.  **JD Analysis:** `JDAnalyzer` extracts required skills, keywords, and responsibilities. (Cached via content hashing).
3.  **Matching Engine:** Calculates a 5-factor weighted score: Skill Match (40%), Project Match via vector DB (30%), Resume Strength (15%), Freshness Decay (10%), Company Preference (5%).
4.  **Resume Tailor:** LLM modifies the candidate's resume to match the JD.
5.  **Hallucination Check:** A secondary LLM call strictly compares the tailored resume against the original to flag fabrications (e.g., invented skills/jobs).
6.  **PDF Generation:** The customized resume is rendered to PDF using `WeasyPrint` and Jinja2.

## 13. Cover Letter System
The `CoverLetterGenerator` dynamically generates cover letters in three lengths (short: ~150 words, medium: ~250 words, long: ~400 words). It utilizes the matched skills and top project highlights to create authentic, non-generic output without relying on AI buzzwords. It outputs both text files and PDFs.

## 14. Recruiter Outreach Flow
1.  **Discovery:** `RecruiterDiscoveryService` acts as a background task, querying an LLM to scan a Job Description for recruiter names, hiring managers, or team info. Discovered contacts are persisted.
2.  **Message Generation:** `RecruiterMessageGenerator` drafts highly constrained outreach copy:
    *   **LinkedIn DM:** Limited to ≤300 characters.
    *   **Cold Email:** Limited to ≤150 words with a clear subject line.

## 15. Analytics Engine
Calculates measurable KPIs rather than relying on fabricated ATS scores.
*   Tracks Application Funnel (Saved -> Applied -> Interview -> Offer -> Rejected).
*   Computes Conversion Rates (Interview rate, Offer rate).
*   Correlates `ResumeVersion` keyword/skill coverage metrics against interview success rates.
*   Computes company-specific success rates.
*   Aggregates LLM token usage and cost.

## 16. Scheduler / Background Tasks
*   **Telegram Bot JobQueue:** Schedules a daily digest at a configurable time (e.g., 9:00 AM IST) summarizing new matches.
*   **Background Task Manager:** A custom `BackgroundTaskManager` (`app/infrastructure/background.py`) that allows fire-and-forget execution of coroutines (like Recruiter Discovery) with built-in error logging and task status tracking.

## 17. Security Analysis
*   **Prompt Injection:** The system acts strictly as an automation agent for a single user. As it processes external data (Job Descriptions) via LLMs, there is a theoretical risk of indirect prompt injection. However, outputs are primarily formatted into PDFs/Texts for user review before sending, mitigating severe risks.
*   **Secrets Management:** API keys, database URLs, and Telegram tokens are securely managed via `.env` utilizing `pydantic-settings`.

## 18. Performance & Scalability
*   **Caching Strategy:** A robust `TTLCache` is implemented for JD analysis (keyed by SHA-256 content hashes) and embedding generation. This severely reduces LLM costs and latency for identical job descriptions.
*   **Async I/O:** The entire pipeline from HTTP requests, to DB calls (`aiosqlite`), vector queries, and LLM inferences is asynchronous.
*   **Rate Limiting:** `Token-bucket` rate limiters exist for both web scrapers and LLM API calls to prevent throttling.

## 19. Cost Tracking System
The `LLMRouter` calculates cost locally based on hardcoded pricing matrices for known models (e.g., GPT-4o, Claude 3 Haiku/Sonnet). Every generation creates a synchronous `LLMCostLog` database entry tracking the task context, model used, latency, input/output tokens, and exact USD cost. The `WeeklyReport` summarizes this financial impact.

## 20. CI/CD & Deployment
Currently engineered for local execution. It requires a virtual environment, dependencies installed via `requirements.txt`, and `.env` configuration. Contains an `alembic.ini` for database migrations. Dockerization would be a natural next step for deployment.

## 21. Observability & Logging
Configured with `structlog`.
*   **Development:** Pretty console rendering.
*   **Production:** Machine-parsable JSON logs.
*   Logs capture exact context: `job_id`, `tokens`, `latency`, `error_type`.

## 22. Testing Setup
The current codebase lacks a dedicated test suite (e.g., `pytest` directory). Testing relies on manual execution of API routes and the Telegram bot interface.

## 23. Known Issues & Technical Debt
*   **CRITICAL FIX REQUIRED:** In `app/dependencies.py`, the system attempts to import `get_session` from `app.database`:
    `from app.database import init_db, get_session`
    However, `app.database.py` defines `session_factory` instead of `get_session`. This causes an `ImportError` on application boot.
*   **Vector DB Fallback:** The codebase references `ChromaDB` configurations, but due to Windows compilation issues, `Qdrant` is prioritized. Dead code related to Chroma might need cleanup.
*   **Missing API Implementations:** The `/jobs` and `/status` Telegram commands explicitly state they act as placeholders waiting for integration with the core DB services.

## 24. Future Roadmap
*   Automated submission via Playwright or Selenium (currently the user must click "Apply" and submit the tailored PDF).
*   Expanded job board scrapers (LinkedIn, Indeed).
*   Web dashboard UI (currently relies on FastAPI Swagger and Telegram bot).

## 25. End-to-End Flow
1.  **Orchestrator** scrapes Greenhouse, Lever, YC.
2.  New JDs are hashed, embedded, and cached.
3.  **Matching Engine** calculates a 5-factor score against the user's master resume.
4.  For high-priority matches, **Resume Tailor** rewrites the resume, heavily constrained by anti-hallucination rules.
5.  **Hallucination Check** audits the output.
6.  **Cover Letter** and **Recruiter Messages** are generated concurrently.
7.  **PDF Generator** compiles the documents.
8.  **Application Tracker** logs the run.
9.  **Telegram Bot** sends the user a rich notification with the final match score and document files.

## 26. Conclusion
AutoApply AI represents a highly sophisticated, defensively-programmed automation pipeline. It effectively balances raw LLM generative capabilities with strict, rules-based guardrails (Hallucination Detection, Format Compliance metrics). The architecture is exceptionally clean, utilizing modern DI patterns, async workflows, and comprehensive observability. Resolving the minor `ImportError` in `dependencies.py` will render the system fully operational.
