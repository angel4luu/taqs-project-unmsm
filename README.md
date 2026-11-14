# Posgrado FISI Admissions CRM — Backend

REST API backend for the admissions and prospect follow-up system (**Admisión y seguimiento de
interesados**) of the Unidad de Posgrado, Facultad de Ingeniería de Sistemas e Informática,
Universidad Nacional Mayor de San Marcos (UNMSM).

> The public registration site lives in a separate frontend repository. This repo contains the
> public REST API, the data model, and the **staff CRM built on the Django admin**: lead list,
> Kanban board, notes, and Director reports.

## Problem

Today, prospects for the graduate programs arrive through Facebook, Instagram, LinkedIn and
TikTok. All of them are sent to one WhatsApp number answered by one person. Follow-up is manual,
data is kept in Excel, and nobody records why about 75% of the ~1,000 prospects per semester
never apply. There are no reports and the staff is overloaded.

## Goal

Make sure no prospect gets lost between their first question and their application:

- **Single registration form** that stores each prospect with their channel and program of
  interest, and explicit data-processing consent.
- **CRM for UPG staff**: funnel states (Kanban), follow-up notes, reminders, and duplicate
  detection.
- **Traceability**: full history of state changes and the reason for each non-conversion.
- **Reports for the Director**: prospects by channel, conversion per stage, response times,
  and non-conversion reasons.

## Tech stack

| Area | Choice |
|---|---|
| Language / framework | Python 3.12, Django 5.2 LTS, Django REST Framework |
| Staff UI | Django admin with custom Kanban and report views |
| API contract | OpenAPI 3 (drf-spectacular) |
| Database | PostgreSQL 16 |
| Public form protection | Cloudflare Turnstile + DRF throttling |
| Background jobs | Management commands in Cloud Run jobs, triggered by Cloud Scheduler |
| Testing / quality | pytest, pytest-django, factory_boy, ruff, uv |
| Environments | Local Docker Compose during the sprints. GCP staging (Cloud Run + Cloud SQL, demo data) at the end of the MVP. No production in the MVP |

## Architecture

- [Architecture overview](docs/architecture/overview.md): context, C4 diagrams, deployment,
  cross-cutting concerns, open questions
- [Domain model](docs/architecture/domain-model.md): glossary, entities, funnel state machine,
  roles, indicators
- [API guidelines](docs/architecture/api-guidelines.md): conventions for every endpoint
- [Roadmap](docs/architecture/roadmap.md): Spec Kit features 001–008 by sprint
- [Architecture Decision Records](docs/adr/README.md)
- [Architecture deck (PDF, Spanish)](docs/architecture/architecture-deck.pdf): built from
  `architecture-deck.md` with `docs/architecture/build-deck.sh`. Diagrams are in
  [docs/architecture/diagrams/](docs/architecture/diagrams/README.md).

## Roadmap (3 two-week Scrum sprints)

| Sprint | Weeks | Focus |
|---|---|---|
| 1. Foundations and capture | 1–2 | Architecture, PostgreSQL data model, registration API |
| 2. CRM and funnel | 3–4 | Django back-office, Kanban states, notes log per prospect |
| 3. Testing and release | 5–6 | Reports, Excel import, GCP staging deployment (demo data), end-to-end tests, UPG training and manuals |

## How we work: Spec-Driven Development

This project uses [GitHub Spec Kit](https://github.com/github/spec-kit). Each feature goes
through:

1. `/speckit-specify`: write the feature spec (what and why).
2. `/speckit-clarify`: resolve ambiguities.
3. `/speckit-plan`: technical plan, data model, API contracts.
4. `/speckit-tasks`: ordered task list.
5. `/speckit-analyze`: consistency check across artifacts.
6. `/speckit-implement`: build it.

The project's principles are in [`.specify/memory/constitution.md`](.specify/memory/constitution.md).
Feature artifacts are stored in `specs/NNN-feature-name/`.

## Repository layout

```text
.
├── CLAUDE.md          # Guidance for AI coding agents
├── docs/
│   ├── architecture/  # Architecture baseline (overview, domain model, API guidelines, roadmap)
│   ├── adr/           # Architecture Decision Records
│   └── source/        # Diagnosis and strategic proposal (source context, PDF)
├── specs/             # Spec Kit feature specs, plans and tasks (created per feature)
└── .specify/          # Spec Kit config, templates and constitution
```

The Django project layout is defined in the first feature's plan.

## Getting started

No code yet. Setup, run and test instructions will be added with the first feature
(Sprint 1).

## Team: Group 9

Course: Tendencias de Arquitectura de Software, Unidad de Posgrado FISI, UNMSM.

- Ayala Alberca, Sebastián
- Ayala Salvatierra, Freddy
- Gamarra Chavez, Diego
- Jara Espinoza, Ángela
- Reyes Fabian, Zamir
