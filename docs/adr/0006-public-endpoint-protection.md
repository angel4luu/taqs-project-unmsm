# ADR-0006: Public endpoint protection with Cloudflare Turnstile + throttling

- **Status:** Accepted
- **Date:** 2026-11-02
- **Deciders:** Group 9

## Context

The registration endpoint is public, anonymous, and linked from paid ads. Spam would pollute the
funnel metrics and could trigger confirmation emails to arbitrary addresses (abuse and a
reputation risk).

## Decision

- The frontend embeds the **Cloudflare Turnstile** widget and sends `turnstile_token` with the
  form. The backend verifies it server-side (`siteverify` with the secret key and the client IP)
  before calling any service. A failure returns `400` with code `captcha_failed`.
- **DRF throttling** per IP on public endpoints (rates in [api-guidelines.md §6](../architecture/api-guidelines.md#6-security)),
  backed by Django's **database cache**, so limits are shared across Cloud Run instances without
  Redis.
- `NUM_PROXIES` is configured so the real client IP is read from `X-Forwarded-For` behind
  Google's front end.
- **Locally**, the frontend and backend use Cloudflare's official **test keys**, which always
  pass, so the full verification path runs. Automated **tests** replace the verifier with a
  fake. Verification is never switched off in deployed environments.

## Consequences

- Turnstile is free, privacy-friendly and does not depend on Google tracking.
- The frontend team must integrate the widget. Site and secret keys are configured per
  environment.
- If Cloudflare is unreachable, registrations fail. The verifier uses a 3-second timeout and logs
  the outage. Failing open is **not** allowed.

## Alternatives considered

- **reCAPTCHA v3**: similar protection, but tracks users and returns scores that need tuning.
- **Honeypot + rate limit only**: too weak for a public form linked from paid ads.
