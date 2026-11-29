# YouTube upload copy

## Title options

- IncidentPilot AI: AI Agents That Find the Root Cause of Production Incidents (Demo)
- From Logs to Root Cause in Minutes – IncidentPilot AI Demo
- Debug Production Incidents with Multi-Agent AI – IncidentPilot AI

## Description

When production breaks, you lose time digging through logs and runbooks. IncidentPilot AI is a team of AI agents that investigates an incident for you and returns an evidence-backed root cause analysis and a recovery plan. A human stays in control of every step.

In this demo I investigate a real-looking Docker incident: a report-worker container that keeps restarting after a release, with 502s on the Nginx in front. I attach the Docker inspect output, the Docker events log and the kernel log, and IncidentPilot finds the cause.

⏱ Chapters
0:00 Why incident response is slow
0:20 The console and sign-in
0:40 Bring your own OpenRouter key and choose a model
1:20 Settings: masked keys and optional Tavily web research
1:50 Knowledge base and the retrieval playground
2:30 Describing the incident and attaching logs
3:00 Six agents investigate, live
3:50 The root cause report: facts vs. inferences, evidence, fix steps
4:30 Follow-up questions and dark theme
4:50 Webhooks and wrap-up

✅ What you'll see
• Multi-agent investigation: parallel knowledge-base and web research, merge, dedupe and rerank, with automatic retries when evidence is thin
• Structured report: severity, probable causes, facts vs. inferences, diagnostic and remediation steps
• Bring your own keys: OpenRouter and Tavily, encrypted at rest, shown masked, never shared
• Private knowledge base with hybrid retrieval (vector + keyword + error codes) and cross-encoder reranking
• Secret redaction before anything reaches a model, and large-log digests
• Live progress streaming, follow-up questions and saved conversations
• Safe by design: commands are suggestions you copy, never executed
• Signed webhooks with SSRF protection

🛠 Built with
FastAPI, LangGraph, LlamaIndex, LanceDB, OpenRouter, Tavily, React, Vite, PostgreSQL, Better Auth, Docker Compose

🔗 Links
Source code: <add repo URL>
Try it: <add live URL>

#IncidentResponse #SRE #DevOps #AIAgents #LangGraph #RootCauseAnalysis #Observability #LLM #FastAPI #React

## Tags

incident response, root cause analysis, AI agents, multi-agent, LangGraph, SRE, DevOps, production incident, log analysis, RAG, OpenRouter, Tavily, FastAPI, React, Docker OOM, AI troubleshooting

## Pinned comment

Want to try it on your own incidents? Bring your own OpenRouter key (and optionally Tavily for web research). Which incident type should I demo next: Nginx 502s, Oracle connection errors or disk exhaustion?
