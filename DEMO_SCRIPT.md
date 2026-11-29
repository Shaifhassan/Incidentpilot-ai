# IncidentPilot AI – Demo video script (about 5:00)

Format: screen recording with voice-over. Resolution 1920×1080, browser at 100% zoom, light theme (switch to dark at 4:30).
Start URL: http://localhost:3000. Run `docker compose up --build -d --wait` from the repo root first.

## Before recording (checklist)

- Stack is running and you are signed in (Google or GitHub) with a **fresh account** so onboarding shows.
- Have ready: an OpenRouter key and a Tavily key (blur or crop them on screen; they are masked after saving anyway).
- Docker knowledge-base document already uploaded (or have a Docker `.md` ready to upload live).
- Files to attach from `backend/sample_incidents/docker_oom/`: `dmesg.log`, `docker-events.log`, `docker-inspect.json`.
- Incident text to paste (from `description.md`):
  > The report-worker container keeps restarting every few minutes since this morning's release (v2.8.0). Users see 'report generation failed'. The Nginx in front of the internal API also logs some 502s. Attached: docker inspect excerpt, docker events and the kernel log from the host.
- Do one dry run first. An investigation takes a while, so record it live and trim the waiting in editing (speed up the timeline section 3×).

## Script

| Time | Screen | Voice-over |
|---|---|---|
| **0:00–0:20** | Title card, then the marketing site at `/` with the **Open console** button. | "When production breaks at 2 a.m., you lose time digging through logs and runbooks. IncidentPilot AI is a team of AI agents that investigates an incident for you and returns an evidence-backed root cause and a recovery plan." |
| **0:20–0:40** | Scroll the marketing page, then click **Open console**. Sign-in screen, then sign in. | "It's one stack on one URL: marketing site, console, auth and API. I'll sign in with Google. Every user's data is private and scoped to their own account." |
| **0:40–1:20** | Onboarding: connect OpenRouter. Paste key, **Validate and save**, choose a model. | "First, bring your own key. You connect your own OpenRouter account, so there is no shared key and no surprise bill. The key is validated, encrypted at rest and never shown again. Then I pick a default model from the live OpenRouter catalog." |
| **1:20–1:50** | Settings → API keys. Show the masked OpenRouter key (`••••••••a1b2`). Add the Tavily key, **Validate and save**. Point at **Test connection** and **Remove key**. | "Settings shows the key masked, and it stays saved across restarts. Web research is optional and also bring-your-own: add your Tavily key and the agents can search the web. Skip it and they use only your knowledge base and attachments." |
| **1:50–2:30** | Knowledge page. Upload a Docker runbook (modal closes right after upload). Status goes from indexing to ready. Type "OOM killed container" in the retrieval playground. | "Next, your knowledge base. Upload runbooks, post-mortems or logs. They're parsed, secrets are redacted, then chunked and indexed in the background. The playground lets you test retrieval: results are grouped per document with their matching excerpts. Seeded system runbooks are shared and read-only, and your uploads stay private." |
| **2:30–3:00** | Chat. Show the welcome screen and suggested prompts. Paste the incident text, drag in the three log files, point at the attachment chips. | "Now the incident. I describe what happened and drag in the Docker inspect output, the Docker events and the kernel log. Attachments are validated, large logs are condensed into a deterministic digest, and passwords and tokens are masked before anything reaches a model." |
| **3:00–3:50** | Press send. Show the live agent timeline (sped up): knowledge-base and web research in parallel, then merge, dedupe and rerank. | "Six agents now work together. Knowledge-base and web research run in parallel, results are merged, deduplicated and reranked, and if the evidence is thin the workflow loops back for more research. Progress streams live and survives a page reload." |
| **3:50–4:30** | The report: severity, probable causes, facts versus inferences, evidence, diagnostic and remediation steps. Click **Copy** on a command. Scroll with the floating composer visible. | "The result is a structured report: severity, probable causes, and a clear split between facts and inferences. Here it finds the container being OOM-killed after the v2.8.0 release, which explains the restarts and the 502s. Every step cites its evidence. Commands are suggestions you can copy, never run, and every action needs human approval. Notice the composer floats while the conversation scrolls." |
| **4:30–4:50** | Type a follow-up ("What memory limit should I set?") and show the answer. Then switch to dark theme. | "You can keep the conversation going with follow-ups. History is saved, searchable and renameable. The app is responsive, accessible, and has a dark theme." |
| **4:50–5:10** | Settings → Webhooks: show a webhook with delivery history. Closing title card with the repo/URL. | "Finally, send the result to Slack or any system through signed webhooks, with SSRF protection and delivery only when you approve it. IncidentPilot AI: faster root cause, with a human always in control." |

## Optional extras (cut if over time)

- Show **Settings → Models and agents** to override the model or temperature per agent.
- Run `linux_disk_exhaustion` or `insufficient_evidence` to show the "not enough evidence" path, where the report lists missing information instead of guessing.
- Cancel a running investigation to show job control.

## Notes for recording

- Use a screen recorder such as OBS or Win+G, and record the voice-over separately for cleaner audio.
- Hide secrets: crop or blur key fields, and use a throwaway OpenRouter key with a spend limit.
- Keep the cursor slow and deliberate, and pause about one second on each key result.
