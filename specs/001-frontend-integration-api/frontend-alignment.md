# Frontend Alignment Register: 001-frontend-integration-api

**Date**: 2026-11-30 · **Status**: Decided. **Approved by the frontend team (2026-11-30)**: the §3 contract and the §5 change list.

This register compares what the repo baseline (`docs/architecture/`, ADRs, constitution) said
with what the frontend needs, and records one decision per gap.

**Guiding decision:** the backend adopts the contract the frontend already speaks. The frontend
changes as little as possible: the bot-check widget, plus configuration.

## 1. Sources reviewed

| Source | What was reviewed |
|---|---|
| Frontend repo `SebastianAyala201/posgrado-fisi-crm`, `main` @ `577713f` (final version) | Whole source: `src/lib/services/repositorio.ts` (Repository pattern: `RepositorioLocal` demo / `RepositorioHttp` API), `mapeo.ts` (translation between the English API and the Spanish domain), `domain/*`, `store.tsx`, `ia/*`, every page and component. **This is the reference.** |
| Deployed site `posgrado-fisi-crm.vercel.app` | An earlier build of the same repo, in demo mode. It has no `analitica` page and no `mapeo.ts`. |
| Figma `Posgrado FISI – Diseño web` | Only the public thumbnail (the file needs a login). It shows the same screens. |
| Repo | constitution, `CLAUDE.md`, `docs/architecture/*`, ADR-0001…0008 |

The frontend README names a backend `posgrado-fisi-crm-backend` on Render
(`posgrado-fisi-api.onrender.com`). That repo is not public and the URL returns 404. **This repo
is that backend.** It is deployed on Render to match (ADR-0011).

## 2. Gaps and decisions

**Who** column: **BE** = this repo, **FE** = frontend change, **Doc** = baseline updated in this
branch.

### A. Architecture

| # | Gap | Decision | Who |
|---|---|---|---|
| A1 | The baseline put the staff CRM in the Django admin (ADR-0002). The frontend has a complete staff portal. | The portal is the staff UI. The Django admin is kept for superusers and catalogs only. [ADR-0009](../../docs/adr/0009-frontend-staff-portal.md) | BE, Doc |
| A2 | JWT was deferred (ADR-0003). The portal sends `Authorization: Bearer`, expects an 8-hour token without refresh, and redirects to login on `401`. | One JWT access token valid for **8 h**, no refresh. Login takes `{username, password}`, where `username` holds the email, and returns `{access, name, role}`. [ADR-0010](../../docs/adr/0010-staff-api-jwt.md) | BE, Doc |
| A3 | The constitution said the staff UI is the admin, JWT is deferred, and hosting is GCP. | Amended to **v1.1.0**. | Doc |
| A4 | The portal loads **all** leads (with notes and history) and computes the dashboard, Kanban, filters and CSV in the browser. | `GET /leads/` returns a **plain array** for the current cycle (`?cycle=` selects another), with notes and transitions embedded. It is not paginated (about 1,000 per cycle). Server-side reports move to 002. | BE, Doc |
| A5 | AI and analytics: `GET /ia/predictions/`, `GET /ia/model/`, `GET /reports/overview/`, `POST /ia/chat/` (LLM chat on the **public** site). | **Separate feature `002-ia-analytics`.** Until it ships, the frontend's calls fail gracefully: predictions fall back to `null` and the analytics page shows an error. The chat's LLM provider is undecided, because of personal data and Ley 29733 rules on data sent abroad. | — (002) |
| A6 | The frontend assumes Render hosting. The baseline says GCP (ADR-0004). | **Render**: web service (Docker), Render Postgres, cron jobs, Blueprint `render.yaml`. [ADR-0011](../../docs/adr/0011-hosting-render.md) supersedes ADR-0004 and the scheduling part of ADR-0005. | BE, Doc |
| A7 | "Restaurar demo" and the demo login hints | They only appear in demo mode (`MODO_DEMO`). Nothing to do. | — |

### B. Public registration (`POST /api/v1/registrations/`)

| # | Gap | Decision | Who |
|---|---|---|---|
| B1 | Field names | The backend uses the frontend's names: `first_name, last_name, email, phone, program, channel, preferred_contact, message, consent, promo_opt_in` (§3). | BE |
| B2 | Only `consent: true` is sent, with no version or time. | Required to be `true`. The backend stamps the time and the configured current version **`v1-2026-11`** (`VERSION_CONSENTIMIENTO` in the frontend). If the consent text changes, the frontend constant and the backend setting change in the same release. | BE |
| B3 | **No Turnstile token**, although the form says "Protegido contra bots con Cloudflare Turnstile". | **The one required FE change:** a widget plus a `turnstile_token` field. It is verified server-side (ADR-0006). | **FE** |
| B4 | No UTM capture | Optional `utm_source`, `utm_medium` and `utm_campaign` are accepted if they are ever sent. Not required. | — |
| B5 | A blank "¿Cómo nos conociste?" is sent as `web`. | Store `web`. The "not declared" distinction is dropped. | BE, Doc |
| B6 | `program: "orientacion"` | Stored as no program. Returned as `program: null`, which the frontend maps back to `orientacion`. | BE |
| B7 | Programs are hardcoded in the frontend. | The seed catalog uses the same 7 codes. Public catalog endpoints are deferred, since the frontend does not call them. | BE |
| B8 | `preferred_contact`: `whatsapp, email, phone` | A new lead attribute with these codes. | BE, Doc |
| B9 | `message` (≤ 500 characters) | A new optional lead attribute. | BE, Doc |
| B10 | The phone is sent as 9 national digits. The frontend strips `+51` when reading. | Normalize to E.164 (region PE) and return E.164. Email is always required on the public form. The phone is required unless `preferred_contact = email`. | BE |
| B11 | The response is read as `{id}` and shown as "Código de registro". The same `id` is used in `/portal/interesado/?id=`. | The **lead's public id is a short random code** (for example `PG-7K3M9Q`). The response is `{id, message}` for both new and duplicate registrations, so it reveals nothing. | BE |

### C. Staff portal

| # | Gap | Decision | Who |
|---|---|---|---|
| C1 | Quick-add calls `POST /registrations/` (no Turnstile, no consent flag, `<phone>@sin-correo.local` as email, `preferred_contact: whatsapp`) and then adds a `note`. | If the request carries a **valid staff token**, the registration is a manual entry: no bot check, `consent_source = staff`, consent recorded as given to staff, placeholder email domain treated as absent, channel required. | BE |
| C2 | Stage codes `new, contacted, follow_up, enrolled, exam, interview, admitted, lost` | Adopted as-is. The transitions match the frontend's `embudo.ts` one to one. | BE, Doc |
| C3 | Forward skipping was **[validate]**. | No forward skipping, as in the frontend. | Doc |
| C4 | Loss reasons are 6 codes: `cost, schedule, other_university, requirements, postponed, unresponsive`. `loss_reason: ""` is sent on non-lost moves. | Use these 6. An empty string means none. Adding `failed_exam` or `failed_interview` is a question for the Director, and would need a one-line frontend change (`MOTIVOS_NO_CONVERSION`). | BE, Doc |
| C5 | Note kinds `whatsapp, call, email, note`. Notes are read with `id, kind, body, created_at, author`. | Adopted. `note` (Nota interna) does not count as contact. System notes (re-registration, field changes) are returned as `note`, with author "Sistema". | BE, Doc |
| C6 | The frontend reads `first_contacted_at` and `first_response_hours`. | First contact = the earlier of the first contact note and the first move out of `new`. | BE, Doc |
| C7 | `PATCH /leads/{id}/ {follow_up_at}` | A new lead attribute. It is cleared at `admitted` or `lost`. | BE, Doc |
| C8 | "Sin atender" (> 48 h) is computed in the browser. | Nothing on the server for 001. The digest in 003 uses the same 48 h threshold. | Doc |
| C9 | "Copiar CSV" is available to both roles, in the browser. | Accepted for the demo. Both roles already receive the full list. Least privilege on exports is revisited for production. | Doc |
| C10 | No cycle concept in the frontend | `GET /leads/` defaults to the current cycle. | BE |
| C11 | No assignment in the frontend | `assigned_to` is kept in the backend as optional, and is not returned in 001. | — |
| C12 | `author` and `actor` are display names. | Return the staff member's display name, or "Formulario web", "Importación" or "Sistema". | BE |
| C13 | The frontend sends no expected stage. | Moves are serialized with a row lock and validated against the current stage. If the move is no longer allowed, the response is `409 invalid_transition`. | BE |
| C14 | The frontend sends `Content-Type` and `Authorization` with `GET`, `POST` and `PATCH`. | CORS: the Vercel production origin plus a regex for the team's previews, those methods and headers, no credentials. | BE, Doc |

## 3. The contract (from `mapeo.ts` and `repositorio.ts`)

**Lead object**, returned by `GET /leads/` (as an array) and by every lead mutation:

```json
{
  "id": "PG-7K3M9Q",
  "first_name": "María", "last_name": "Quispe Rojas",
  "email": "maria@example.com", "phone": "+51987654321",
  "program": "mia",
  "channel": "instagram",
  "preferred_contact": "whatsapp",
  "message": "¿Tienen horarios de fin de semana?",
  "promo_opt_in": false,
  "stage": "follow_up",
  "loss_reason": null,
  "created_at": "2027-01-15T14:03:00Z",
  "last_activity_at": "2027-01-16T10:00:00Z",
  "first_contacted_at": "2027-01-15T18:20:00Z",
  "first_response_hours": 4.3,
  "follow_up_at": "2027-01-20T14:00:00Z",
  "possible_duplicate": false,
  "consent": { "at": "2027-01-15T14:03:00Z", "version": "v1-2026-11" },
  "notes": [ { "id": 812, "kind": "call", "body": "Se envió el brochure.", "created_at": "…", "author": "Mesa de admisión" } ],
  "transitions": [ { "from_stage": "contacted", "to_stage": "follow_up", "created_at": "…", "actor": "Mesa de admisión", "loss_reason": null } ]
}
```

Notes and transitions are ordered newest first. `possible_duplicate` is an extra field, which the
frontend ignores.

| Value set | Codes |
|---|---|
| stage | `new, contacted, follow_up, enrolled, exam, interview, admitted, lost` |
| channel | `facebook, instagram, linkedin, tiktok, whatsapp, web, referral` |
| preferred_contact | `whatsapp, email, phone` |
| note kind | `whatsapp, call, email, note` |
| loss_reason | `cost, schedule, other_university, requirements, postponed, unresponsive` |
| program | `mgti, msw, mia, madi, mcs, dis, ddt`, or `null` (request: `orientacion`) |
| role | `personal, director` |

**Endpoints in 001**

| Method | Path | Auth | Request → response |
|---|---|---|---|
| POST | `/api/v1/registrations/` | public + Turnstile, **or** staff token (quick-add) | `{first_name, last_name, email, phone, program, channel, preferred_contact, message, consent, promo_opt_in, turnstile_token}` → `201 {id, message}` |
| POST | `/api/v1/auth/token/` | public, throttled | `{username, password}` → `{access, name, role}` |
| GET | `/api/v1/leads/` | staff | `?cycle=` (optional) → `[Lead]` |
| POST | `/api/v1/leads/{id}/stage/` | staff | `{stage, loss_reason}` → `Lead` |
| POST | `/api/v1/leads/{id}/notes/` | staff | `{kind, body}` → `Lead` |
| PATCH | `/api/v1/leads/{id}/` | staff | `{follow_up_at}` → `Lead` |

Errors use the standard envelope. The frontend displays `error.message`, and on `401` it clears the
session and goes to login.

**Endpoints in 002-ia-analytics** (not in this feature): `GET /api/v1/ia/predictions/`,
`GET /api/v1/ia/model/`, `GET /api/v1/reports/overview/`, `POST /api/v1/ia/chat/`. Their shapes
are defined by the types `Predicciones`, `Modelo` (`modelo.json`), `Analitica` and
`RespuestaChat` in the frontend.

## 4. What the backend absorbs instead of the frontend

| Frontend behavior that is left unchanged | Backend handling |
|---|---|
| No consent version sent | Version stamped from server config |
| Quick-add through the public endpoint | Staff token ⇒ manual-entry path |
| Placeholder email `@sin-correo.local` | Treated as no email |
| `program: "orientacion"` | Stored as no program |
| Blank channel sent as `web` | Stored as `web` |
| `loss_reason: ""` on normal moves | Treated as none |
| Full list loaded and filtered in the browser | Unpaginated current-cycle array |
| No expected stage on moves | Row lock plus validation, `409` when the move is no longer allowed |
| 8-hour token, no refresh | 8-hour access token |

## 5. Frontend change list (to send to the frontend team)

1. **Required:** add the Cloudflare Turnstile widget to `Formulario.tsx` and send its token as
   `turnstile_token` in `registroAApi`. The quick-add (`AltaModal`) needs nothing, because it
   travels with the staff token.
2. **Configuration:** `NEXT_PUBLIC_API_URL` = the Render URL of this backend (no trailing `/`). Add
   the Turnstile site key per environment.
3. **Optional, later:** capture UTM parameters, and add `failed_exam` / `failed_interview` if the
   Director wants them.

## 6. Pending tasks (before merging this branch)

The text baseline (constitution, ADRs, overview, domain model, API guidelines, roadmap, CLAUDE.md,
README) is updated. The deck and the diagrams are **not**. They still show the Django-admin staff
UI, GCP hosting and the old roadmap.

- [ ] **Architecture deck**: update `docs/architecture/architecture-deck.md` (staff UI, JWT, ADR
  table with 0009–0011, Render deployment, new roadmap) and rebuild `architecture-deck.pdf` with
  `build-deck.sh`.
- [ ] **Container diagram**: `diagrams/container-diagram.eraser` and
  `diagrams/mermaid/container-diagram.mmd`. Staff use the portal (Vercel) over the JWT API, the
  admin is only for TI and catalogs, and the GCP containers become Render services. Re-export the
  PNG.
- [ ] **Deployment diagram**: `diagrams/deployment-diagram.eraser`. GCP (Cloud Run, Cloud SQL,
  Scheduler, Secret Manager) becomes Render (web service, Postgres, cron job, env groups,
  Blueprint). Re-export the PNG.
- [ ] **Layers diagram**: `diagrams/layers.eraser` and `diagrams/mermaid/layers.mmd`. Admin views
  are no longer a staff entry point, and the staff API is added. Re-export the PNG.
- [ ] **ERD**: `diagrams/database-erd.eraser` and `diagrams/mermaid/database-erd.mmd`.
  - lead fields: public code id, nullable `program`, `preferred_contact`, `message`,
    `follow_up_at`, `possible_duplicate`
  - program fields
  - lowercase codes for stages, note kinds and loss reasons

  Re-export the PNG.
- [ ] **Figma check**: someone with access reviews the Figma file for screens that are not in the
  repo.
- [ ] **Constitution v1.1.0**: approval from 2 team members in the PR.
- [x] **Send §5 to the frontend team** and confirm the contract in §3 (approved 2026-11-30).
