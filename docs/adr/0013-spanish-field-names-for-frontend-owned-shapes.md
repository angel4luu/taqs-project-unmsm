# ADR-0013: Spanish field names where the frontend owns the response shape

- **Status:** Accepted (2026-12-07)
- **Date:** 2026-12-06
- **Deciders:** UPG/FISI project team (accepted with the feature 002 pull request)

## Context

`docs/architecture/api-guidelines.md` requires English snake_case JSON fields and lowercase
English codes. Feature 001 kept that rule because the frontend's `mapeo.ts` translates its
Spanish domain names into the API's English names.

Two later features expose shapes that the frontend reads **without** a mapping layer:

- 006, `POST /api/v1/ia/chat/`: `{respuesta, fuente}` (already merged, never recorded as an
  exception).
- 002, `GET /api/v1/ia/predictions/`, `GET /api/v1/ia/model/`, `GET /api/v1/reports/overview/`:
  `pronostico`, `probabilidad`, `nivel` (`postuló`, `cerrado`), `factores`, `historico`,
  `proyeccion`, and the model card read by `modelo.ts` as `typeof modelo.json`.

Constitution principle I makes the frontend's existing client the reference contract. The
workflow section also says a plan that deviates from the architecture baseline needs an ADR.

## Decision

We will keep the English snake_case rule for every endpoint whose fields the frontend maps
(`mapeo.ts`), and we will use the frontend's own Spanish field names and values, verbatim, for
endpoints whose shapes the frontend reads directly. Today that is the chat endpoint (006) and
the three IA and reports endpoints (002). Error envelopes and error codes stay in English on
every endpoint. `api-guidelines.md` lists these endpoints as documented exceptions.

## Consequences

- The frontend needs no change for these screens (002 SC-001, 006 contract).
- The API mixes two naming styles. The exception list in `api-guidelines.md` keeps it visible,
  and the OpenAPI contracts are the reference for each endpoint.
- A new endpoint can use Spanish names only if the frontend already reads that shape without
  mapping; it must be added to the exception list in the same pull request.

## Alternatives considered

- **English names everywhere and a mapping layer in the frontend**: rejected; it needs frontend
  work for screens that already work, against constitution I.
- **Recording the exception in the guidelines without an ADR**: rejected; the workflow requires
  an ADR for a deviation from the baseline.
