# IncidentPilot AI — SaaS marketing site

A single-page TypeScript marketing site for IncidentPilot AI, the multi-agent incident
investigation and remediation assistant in this repository. The console lives in the sibling
[`frontend/`](../frontend) app.

## Run it

```bash
cd saas
npm install
npm run dev
```

Open **http://127.0.0.1:5173/** (the root URL is the page). The primary **Open console** action in the
nav, hero and closing section points to **http://localhost:3000/app**, where the shipped console runs.

Override the destination with an environment variable when needed:

```bash
# saas/.env.local
VITE_CONSOLE_URL=https://console.example.com/app
```

Production build:

```bash
npm run build
npm run preview   # http://127.0.0.1:4173/
```

## Root Compose

The site is service **`saas`** in the repository root [`compose.yaml`](../compose.yaml):

```bash
# from the repository root
docker compose up --build -d saas
```

It builds the static site into Nginx and serves it at **http://localhost:5173/** by default. Change
`SAAS_PORT` to move it. The console URL is baked at build time:

```dotenv
SAAS_PORT=5173
VITE_CONSOLE_URL=http://localhost:3000/app
```

The container has a `/healthz` endpoint and no dependency on the API/auth services. Run the full
stack with `docker compose up --build -d` when the console is also wanted.

## Stack and layout

- Vite 7 + strict TypeScript, no runtime framework or Node server.
- Static HTML in [`index.html`](index.html); the only page script is [`src/main.ts`](src/main.ts).
- Page styles in [`src/style.css`](src/style.css), layered over the local Taste Skill kit in
  [`public/assets`](public/assets).
- Fonts are vendored in [`public/fonts`](public/fonts): Geist and Geist Mono.
- Brand mark, palette and product language are taken from the frontend app: the Activity-line mark,
  `#26785b` emerald action, `#f7f9f6` / `#eef2ed` neutral grounds, and the six agent names from the
  incident workspace. The site was checked as `software` by the skill's gate.
- `share.jpg` is the social preview crop of the hero.

## Page sections

1. Hero: incident response for on-call teams, six-agent claim, and a live HTML preview of an
   investigation.
2. Incident workspace: the list beside the open report, agent activity and evidence sources.
3. How the agent team investigates an incident: three product visuals — log reading, agent timeline,
   numbered sources.
4. Incident evidence: the dealt `counter-rolls` moment with six agents, one report, no commands run.
5. Incident remediation reports wait for approval: the human approval boundary and a webhook preview.
6. Close and footer with the main console action.

No pricing, testimonials, customer logos or invented outcomes were added; the brief does not provide
them.

## Verification

- `npm run build` — TypeScript check and Vite production build pass.
- Taste Skill finish gate — **GATE: PASS** (copy lint, quick consistency at 1440 and 390, layout check
  at 1440x900 and 390x844, and the 320px overflow walk).
- Default URL verified on the Vite dev server: `GET /` → `200`, title
  “IncidentPilot AI: incident response for on-call teams”, all three console links present.

The kit checker leaves non-blocking WARNs for the dealt counter-rolls digit strips, the moment's
on-view animation, the centred hero pill's 8px optical offset, the evidence section's word count, the
dark footer's open space, and the intentional nav-plus-hero repetition of the main action. They are
listed in the gate output and do not fail.

## Notes for the console URL

The marketing site and the console are separate deployments. If the console is not running on
`localhost:3000`, the CTA returns a connection error; set `VITE_CONSOLE_URL` to the deployed console
origin. The frontend's `/app` route is the protected workspace entry point.
