The report-worker container keeps restarting every few minutes since this morning's release (v2.8.0).
Users see 'report generation failed'. The Nginx in front of the internal API also logs some 502s.
Attached: docker inspect excerpt, docker events and the kernel log from the host.
