# Contract: email content

What each email contains. Wording is the default copy (es-PE); the UPG may adjust it without
changing the structure. Every email has a plain-text body and an HTML alternative with the same
content, `From: DEFAULT_FROM_EMAIL` and `Reply-To: NOTIFICATIONS_REPLY_TO`. User-provided text is
escaped in HTML.

## 1. Confirmation (`notifications/confirmation/`)

- **To**: the prospect's email.
- **Subject**: `Recibimos tu solicitud · Posgrado FISI ({public_id})`
- **Body** (in order):
  1. `Hola, {first_name}:`
  2. `Gracias por tu interés en la Unidad de Posgrado de la FISI (UNMSM). Recibimos tu solicitud de información.`
  3. `Tu código de registro es {public_id}.`
  4. Program block, one of:
     - with program and brochure: `Programa: {program.name}` + `Brochure: {program.brochure_url}`
     - with program, no brochure: `Programa: {program.name}` (no brochure line)
     - orientation (no program): `Aún no elegiste un programa: un asesor te ayudará a encontrar el que mejor se ajusta a ti.`
  5. `Te contactaremos por {preferred_contact label: WhatsApp | correo | llamada} en los próximos días hábiles.`
  6. Contact block: `¿Dudas? Escríbenos a {UPG_CONTACT_EMAIL} o por WhatsApp al {UPG_CONTACT_WHATSAPP} ({UPG_CONTACT_HOURS}).`
  7. Privacy note: `Tratamos tus datos según la Ley N.º 29733 para atender tu solicitud. Más información: {PORTAL_BASE_URL}/privacidad/`
  8. Signature: `Unidad de Posgrado · Facultad de Ingeniería de Sistemas e Informática · UNMSM`

## 2. Daily digest (`notifications/digest/`)

- **To**: one staff member (R9).
- **Subject**: `Seguimiento del día {Lima date, "lunes 7 de diciembre"}: {total} interesado(s) por atender`
- **Body**:
  1. `Hola, {display_name}:`
  2. Summary line: `Sin atender: {n1} · Seguimientos para hoy o vencidos: {n2} · Sin actividad: {n3}`
  3. One section per non-empty group, in this order, oldest first. Each line:
     - **Sin atender**: `{first_name} {last_name} · {program short_name | "Por definir (orientación)"} · registrado hace {N} días` → link
     - **Seguimientos para hoy o vencidos**: `… · {stage label} · programado para el {dd-mmm} ({"hoy" | "vencido hace N días"})` → link
     - **Sin actividad**: `… · {stage label} · sin actividad hace {N} días` → link
     - Link: `{PORTAL_BASE_URL}/portal/interesado/?id={public_id}`
  4. Footer: `Este resumen se envía de lunes a sábado desde las 08:00. Abrir el portal: {PORTAL_BASE_URL}/portal/`
- Empty groups are omitted; a recipient with no leads gets no email.
