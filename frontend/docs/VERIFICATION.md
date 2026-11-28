# Verification evidence

Date: 2026-11-28. Frontend-only image: incidentpilot-web:local. Compose service: incidentpilot-frontend-web-1.

Test outcomes: 14 Vitest, 6 demo Playwright, 1 real FastAPI integration (external providers faked), 1 production-container browser smoke. TypeScript/lint/build succeeded. Container health passed. Deep routes and /healthz returned 200; production mock worker returned 404.

Runtime defaults: frontend/public auth port 3000; backend API port 8080; external auth upstream host port 3001. OAuth/provider secrets are not in frontend environment/build layers.

Real external OAuth and paid-provider results are not part of this evidence. See IMPLEMENTATION_PROGRESS.md for operational next steps. Generated screenshots/traces are in ignored test-results/ and may be overwritten on rerun.

Final rebuilt image ID: sha256:465be0c1de648fbb2aac10e86176618c75e215e1c2441195a5135be5e2d58fb8. Final production smoke passed, Nginx configuration test passed, and runtime asset scan confirmed no synthetic demo JWT or mock service worker. Container left running and healthy on port 3000.
