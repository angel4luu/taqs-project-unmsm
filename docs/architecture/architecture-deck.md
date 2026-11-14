---
marp: true
lang: es
size: 16:9
paginate: true
title: Arquitectura del backend · CRM de Admisión Posgrado FISI
footer: "Grupo 9 · Tendencias de Arquitectura de Software · Posgrado FISI – UNMSM"
style: |
  :root {
    --navy: #1b2a41;
    --orange: #e8590c;
    --teal: #0f766e;
    --muted: #5b6475;
    --soft: #f4f1ec;
  }
  section {
    font-family: "Inter", "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    font-size: 24px;
    color: var(--navy);
    background: #ffffff;
    padding: 56px 64px 64px;
  }
  h1 { color: var(--orange); font-size: 44px; margin: 0 0 8px; }
  h2 { color: var(--navy); font-size: 34px; margin: 0 0 18px; border-bottom: 4px solid var(--orange); padding-bottom: 6px; }
  h3 { color: var(--teal); font-size: 24px; margin: 8px 0 6px; }
  strong { color: var(--orange); }
  em { color: var(--muted); }
  table { font-size: 19px; border-collapse: collapse; }
  th { background: var(--navy); color: #fff; }
  td, th { padding: 6px 12px; }
  code { background: var(--soft); color: var(--navy); }
  pre { font-size: 17px; background: var(--soft); border-left: 4px solid var(--orange); }
  footer { color: var(--muted); font-size: 14px; }
  section::after { color: var(--muted); font-size: 14px; }
  .cols { display: grid; grid-template-columns: 1fr 1fr; gap: 32px; }
  .kpi { display: flex; gap: 24px; margin: 12px 0 20px; }
  .kpi div { flex: 1; background: var(--soft); border-radius: 12px; padding: 14px 18px; }
  .kpi b { display: block; font-size: 40px; color: var(--orange); }
  .small { font-size: 18px; color: var(--muted); }
  section.lead { background: var(--navy); color: #fff; justify-content: center; }
  section.lead h1 { color: #fff; font-size: 56px; }
  section.lead h2 { color: var(--orange); border: none; }
  section.lead p { color: #d7dce5; }
  section.lead footer, section.lead::after { color: #9aa4b5; }
  img[alt~="center"] { display: block; margin: 0 auto; }
---

<!-- _class: lead -->
<!-- _paginate: false -->

# Arquitectura del backend

## CRM de Admisión y Seguimiento de Interesados

Unidad de Posgrado · FISI – UNMSM

**Grupo 9**: Ayala Alberca, Sebastián · Ayala Salvatierra, Freddy · Gamarra Chavez, Diego · Jara Espinoza, Ángela · Reyes Fabian, Zamir

---

## Contexto: el problema actual

<div class="kpi">
  <div><b>~1 000</b>interesados por semestre</div>
  <div><b>~250</b>postulantes</div>
  <div><b>25 %</b>de conversión</div>
  <div><b>0</b>motivos de no conversión registrados</div>
</div>

- La captación llega por **Facebook, Instagram, LinkedIn y TikTok** y todo se deriva a **un solo WhatsApp**, atendido por **una persona**.
- La respuesta es manual (se envía un brochure) y los datos se guardan **a mano en Excel**. No hay base de datos.
- **No hay reportes**: no se sabe qué canal funciona ni por qué el 75 % no postula.
- El datacenter de la FISI **no está disponible**.

---

## Objetivo y alcance del MVP

> **Que ningún interesado se pierda**, desde que pregunta hasta que postula.

<div class="cols">
<div>

### Dentro del MVP (backend)
- API REST pública para el **formulario único**
- **CRM para el personal UPG** en Django admin: embudo, Kanban y bitácora
- **Trazabilidad** completa y motivos de no conversión
- **Reportes** para el Director
- Correos de confirmación y recordatorios
- Importación del Excel histórico (2025)

</div>
<div>

### Fuera del MVP
- Producción con datos reales
- Integración con WhatsApp Business o el chatbot
- Webhook de Meta Lead Ads
- Portal de personal SPA con JWT
- Trámites de grados y gestión académica

</div>
</div>

---

## Impulsores de arquitectura

<div class="cols">
<div>

### Atributos de calidad (prioridad)
1. **Trazabilidad**: cada cambio queda registrado y cada pérdida tiene motivo
2. **Protección de datos**: Ley N.º 29733
3. **Usabilidad** para un personal reducido
4. **Mantenibilidad**: traspaso a TI de la FISI
5. **Rendimiento**: p95 < 500 ms en el registro

</div>
<div>

### Restricciones
- **6 semanas**, 3 sprints Scrum, 5 desarrolladores
- **Django + PostgreSQL** (propuesta estratégica)
- **Google Cloud** (sin datacenter propio)
- Presupuesto mínimo: escalar a cero
- Frontend en un **repositorio separado**

</div>
</div>

<p class="small">Carga esperada: ~2 000 leads al año y pocos usuarios internos, con picos tras las campañas. No justifica distribuir el sistema.</p>

---

## Estilo arquitectónico: monolito modular con capa de servicios

<div class="cols">
<div>

![w:500 center](diagrams/layers.png)

</div>
<div>

- **Un solo proyecto Django**, desplegado como un servicio y dividido en *apps* por dominio.
- **Toda regla de negocio vive en `services.py`**. La API, el admin y los comandos solo la invocan.
- Las lecturas van en `selectors.py`, para reutilizarlas en el admin, la API y los reportes.

**¿Por qué no microservicios?** Con este equipo, plazo y carga, sumarían costo operativo sin aportar beneficios.

</div>
</div>

---

## Diagrama de contenedores (C4 nivel 2)

![h:470 center](diagrams/container-diagram.png)

<p class="small">En C4, un <b>contenedor</b> es una aplicación o almacén de datos que se ejecuta por separado (no un contenedor Docker). Cada flecha indica la tecnología o el protocolo.</p>

---

## Diagrama de despliegue (fin del MVP)

![h:470 center](diagrams/deployment-diagram.png)

<p class="small">Frontend en <b>Vercel</b> · backend en <b>GCP staging</b> con datos de demostración · CORS restringido a los dominios de Vercel · sin producción en el MVP.</p>

---

## Módulos y dependencias

| App Django | Responsabilidad | Puede depender de |
|---|---|---|
| `core` | Errores, logging, request ID, health checks | — |
| `accounts` | Usuarios y roles (Director, Personal UPG) | core |
| `catalog` | Programas y procesos de admisión | core |
| `leads` | Interesados, leads, embudo, historial, notas, deduplicación, enums | catalog, accounts, core |
| `intake` | API pública, Turnstile, *throttling*, importación de Excel | leads, catalog, core |
| `notifications` | Adaptador de correo, confirmación, reintentos, recordatorios | leads, core |
| `reporting` | Indicadores, páginas de reportes, exportación CSV | leads, catalog, core |

<p class="small"><code>leads</code> no conoce a <code>intake</code>, <code>notifications</code> ni <code>reporting</code>: se comunican mediante señales o hooks registrados en <code>AppConfig.ready()</code>.</p>

---

## Modelo de datos

![h:450 center](diagrams/database-erd.png)

<p class="small"><b>7 tablas</b>. Consentimiento como campos del interesado. Etapas, canales y motivos de pérdida como enums en código. <b>Lead</b> = interés en un programa y proceso de admisión, donde vive el embudo.</p>

---

## Embudo de admisión: máquina de estados

![w:1100 center](diagrams/funnel.png)

- Cada cambio pasa por **`change_stage()`**, que valida la transición y bloquea la fila (`select_for_update`).
- El **historial es de solo inserción**: guarda el actor, la fecha, la etapa anterior y la nueva.
- Pasar a **No convertido** exige un **motivo de un catálogo**, para medir por qué no se postula.

---

## Flujo: registro público de un interesado

1. El interesado llena el formulario: datos, programa, canal y **consentimiento**.
2. `POST /api/v1/registrations/`: primero el **throttling** por IP y luego la verificación de **Cloudflare Turnstile**.
3. `register_lead()` **deduplica** por email y teléfono normalizados (E.164, PE).
4. En una sola transacción se guardan el interesado con su consentimiento, el lead (etapa *Nuevo*) y la transición inicial.
5. La respuesta `201` es **idéntica si el interesado ya existía**, para no revelar datos.
6. Con `on_commit` se envía el **correo de confirmación**. Si falla, queda pendiente y un job lo reintenta durante 24 h.

---

## Contrato de API

<div class="cols">
<div>

- **API-first**: el esquema **OpenAPI 3** (drf-spectacular) es el contrato con el frontend.
- Versionado en la ruta: `/api/v1/`
- JSON en *snake_case*, fechas ISO 8601 en UTC
- Sin IDs autoincrementales expuestos
- CI valida el esquema (`--fail-on-warn`)

</div>
<div>

```json
{
  "error": {
    "code": "validation_error",
    "message": "Algunos datos no son válidos.",
    "details": {
      "email": ["Ingresa un correo válido."]
    },
    "request_id": "a1b2c3d4"
  }
}
```

<p class="small">Un único formato de error, con mensajes en español.</p>

</div>
</div>

---

## Seguridad y protección de datos personales

<div class="cols">
<div>

### Ley N.º 29733
- **Consentimiento explícito** guardado con la versión del texto y la fecha
- Opt-in **separado** para comunicaciones promocionales
- Anonimización ante solicitudes ARCO
- **Ningún dato personal en los logs**

</div>
<div>

### Controles técnicos
- Personal: sesión del Django admin y roles por grupo
- API pública anónima con **Turnstile** y **throttling**
- DRF exige autenticación por defecto, así que lo público es explícito
- Secretos en **Secret Manager**, HTTPS, CORS estricto
- Historial y notas de **solo inserción**

</div>
</div>

---

## Entornos

<div class="cols">
<div>

### Sprints 1–3: todo local
- **Docker Compose**: Django, PostgreSQL 16 y Mailpit (bandeja de correo local)
- El equipo frontend levanta el mismo entorno
- Turnstile con **claves de prueba**; los comandos programados se ejecutan a mano
- **CI en cada PR**: lint, pruebas en PostgreSQL, migraciones, esquema y `check --deploy`

</div>
<div>

### Fin del MVP: *staging*
- Backend en **GCP**: Cloud Run, Cloud SQL, Scheduler y Secret Manager
- Frontend en **Vercel** (Next.js)
- **Solo datos de demostración**; producción queda fuera del MVP
- **Ensayo de despliegue** el día 1 del Sprint 3

</div>
</div>

---

## Decisiones de arquitectura (ADR)

| ADR | Decisión |
|---|---|
| 0001 | Monolito modular en Django + DRF con capa de servicios |
| 0002 | **Django admin** como interfaz del personal UPG (Kanban y reportes) |
| 0003 | Sesiones para el admin, API pública anónima, **JWT diferido** |
| 0004 | Cloud Run + Cloud SQL; local durante los sprints y *staging* al final |
| 0005 | Cloud Scheduler + Cloud Run Jobs para tareas programadas, **sin Celery ni Redis** |
| 0006 | Cloudflare Turnstile + *throttling* en endpoints públicos |
| 0007 | pytest sobre **PostgreSQL**, cobertura ≥ 80 % en el dominio |
| 0008 | uv + ruff como herramientas de Python *(propuesta)* |

<p class="small">Formato de Michael Nygard. Cada decisión registra su contexto, consecuencias y alternativas descartadas.</p>

---

## Riesgos y próximos pasos

<div class="cols">
<div>

### Riesgos principales
- **Problemas al desplegar al final**: entorno local parecido a Cloud Run y ensayo temprano
- **UX limitada del Django admin**: Kanban simple, y la API permite un portal futuro
- **El personal sigue en WhatsApp**: alta manual rápida con canal obligatorio
- **Ampliación del alcance**: roadmap con exclusiones explícitas

</div>
<div>

### Por validar con el Director
- Etapas del embudo y motivos de no conversión
- Umbrales de leads "sin atender" y "estancados"
- Proveedor y remitente de correo
- Muestra del Excel 2025

**Siguiente paso:** iniciar el **Sprint 1** con la base del proyecto (estructura, Docker y CI)

</div>
</div>

---

<!-- _class: lead -->
<!-- _paginate: false -->

# ¡Gracias!

## Preguntas

Documentación: `docs/architecture/` · Decisiones: `docs/adr/`
