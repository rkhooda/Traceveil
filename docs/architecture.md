# Initial architecture

Traceveil is a small monorepo with an independently runnable Next.js frontend and FastAPI backend. PostgreSQL is provided for local development through Docker Compose; database models and migrations are deferred to a later phase.

```text
Browser → Next.js frontend → FastAPI (/api)
                               │
                         PostgreSQL (planned)
```

The backend separates API routes, core configuration, schemas, and services so future image-analysis work has a clear home. No image analysis, AI models, persistence logic, or forensic results are implemented in this foundation phase.
