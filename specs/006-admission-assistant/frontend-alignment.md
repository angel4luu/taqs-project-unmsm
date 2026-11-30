# Frontend Alignment Register: Admission Assistant (006)

**Date**: 2026-11-30 · **Frontend reviewed**: `SebastianAyala201/posgrado-fisi-crm` @ `577713f`

**Status**: Draft. Split from `002-ia-analytics` (its gap G12). Decisions Q1 = A and Q2 = B taken
by the team on 2026-11-30.

## 1. Sources reviewed

| File | What it tells us |
|---|---|
| `src/components/Asistente.tsx` | Public landing-page widget. Sends the conversation without the initial greeting; shows `respuesta`; on any error shows a fixed fallback text. Subtitle "Respuestas automáticas · IA". |
| `src/lib/services/repositorio.ts` | `chat(mensajes)` → `POST /ia/chat/` with `{messages}`; sends the staff token only if one exists (visitors have none). |
| `src/lib/domain/tipos.ts`, `repositorio.ts` | `MensajeChat {role: 'user'|'assistant', content}`, `RespuestaChat {respuesta, fuente: 'llm'|'faq'}` |
| `src/lib/ia/asistente.ts` | Demo-mode FAQ: topics and Spanish answers; says the backend "uses an LLM if a key is configured" |
| `src/lib/services/ia.ts` | Older FAQ variant (legacy) |

## 2. Gaps and decisions

| Id | Gap | Decision |
|---|---|---|
| A1 | Request and response use the frontend's names (`messages`, `respuesta`, `fuente`). | Backend adopts them as is (constitution I). |
| A2 | The frontend's FAQ hard-codes the 2027-I dates and the program list. | The backend's rules use the catalog (programs, current cycle dates), so answers stay current. |
| A3 | No source of truth for requirements, modality, costs policy. | A small set of admission facts, editable by the Director in the back-office, seeded from the frontend's FAQ texts. To be validated by the Director. |
| A4 | Constitution IV: "Public endpoints MUST be limited to registration". | **Q1 = A**: amend the constitution (MINOR, v1.2.0) to allow this one public endpoint with the FR-009–FR-013 limits. Needs 2 team approvals. |
| A5 | Visitor text sent to an external model = possible transfer abroad of personal data (Ley 29733); cost and abuse on a public endpoint. | **Q2 = B**: language model with FAQ fallback, behind an ADR (provider, data sent, region, retention, training opt-out, cost cap, abuse). Redact emails, phones, DNIs before sending. |
| A6 | No bot check in the widget. | Rate, size and conversation limits plus the spending cap. No Turnstile now (would need a frontend change). |
| A7 | Visitors must be told about the external AI service. | **Decided (Q1 = A)**: one line in the widget, visible before typing. Proposed text: "Respuestas automáticas generadas con un servicio de IA externo. No compartas datos personales (DNI, teléfono, correo)." |
| A8 | On error the widget shows its own fallback text; the backend should rarely error. | The backend always answers (rules) except for validation and throttling errors. |

## 3. Contract

```text
POST /api/v1/ia/chat/          (public, anonymous, throttled)
{ "messages": [{"role": "user"|"assistant", "content": str ≤ 500}] }   # 1–20 items, last is "user"
200 { "respuesta": str, "fuente": "llm"|"faq" }
400 validation_error · 429 throttled (Retry-After)   # 001 error envelope
```

## 4. What the backend absorbs

- Field names as the widget sends them; greeting not included.
- Fallback to rules on any provider problem, so the widget's own error text rarely shows.

## 5. Frontend change list

| Change | Required? |
|---|---|
| Privacy notice line in the widget (text in A7) | **Required** (the only frontend change in 006) |

## 6. Pending

- [x] Spec Q1: privacy notice shown in the widget (A7).
- [ ] Constitution v1.2.0 amendment (public assistant endpoint), 2 approvals.
- [ ] ADR-0012: language model provider and data handling (during `/speckit-plan`).
- [ ] Director validates the admission facts and the costs wording.
- [ ] Send §3 and §5 to the frontend team.
