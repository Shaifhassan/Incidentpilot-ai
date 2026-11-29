import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import { useMutation, useQuery, useInfiniteQuery } from "@tanstack/react-query";
import { Activity, ArrowDown, ArrowUp, Paperclip, X } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { api, type Schema } from "../api/services";
import { download, request } from "../api/client";
import { client } from "../app/query";
import { useUI, emptyDraft, type Upload } from "../stores/ui";
import { Button, ErrorBox, Loading } from "../components/ui";
import { RichText } from "../components/RichText";
import { Investigation } from "./Investigation";
import { validateFile } from "../lib/uploads";
export function Chat() {
  const { conversationId } = useParams();
  const navigate = useNavigate();
  const key = conversationId || "new";
  const draft = useUI((s) => s.drafts[key] || emptyDraft);
  const setDraft = useUI((s) => s.setDraft);
  const box = useRef<HTMLTextAreaElement>(null);
  const viewport = useRef<HTMLDivElement>(null);
  const root = useRef<HTMLElement>(null);
  const composer = useRef<HTMLFormElement>(null);
  const conversationIdRef = useRef<string | undefined>(undefined);
  const near = useRef(true);
  const lock = useRef(false);
  const [bottom, setBottom] = useState(true);
  const [uploadError, setUploadError] = useState("");
  const reduced = useReducedMotion();
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  const info = useQuery({ queryKey: ["info"], queryFn: api.info });
  const details = useQuery({
    queryKey: ["conversation", conversationId],
    queryFn: () => api.conversation(conversationId!),
    enabled: !!conversationId,
  });
  const messages = useInfiniteQuery({
    queryKey: ["messages", conversationId],
    queryFn: ({ pageParam }) => api.messages(conversationId!, pageParam),
    initialPageParam: 0,
    getNextPageParam: (last, all) =>
      all.reduce((n, p) => n + p.items.length, 0) < last.total
        ? last.offset + last.limit
        : undefined,
    enabled: !!conversationId,
  });
  const jobs = useQuery({
    queryKey: ["jobs", conversationId],
    queryFn: () => api.jobs(conversationId!),
    enabled: !!conversationId,
    refetchInterval: 10000,
  });
  conversationIdRef.current = conversationId;
  const allMessages = messages.data?.pages.flatMap((p) => p.items) || [];
  useEffect(() => {
    const element = viewport.current;
    if (!element) return;
    const observer = new MutationObserver(() => {
      if (near.current && conversationId)
        element.scrollTop = element.scrollHeight;
    });
    observer.observe(element, {
      childList: true,
      subtree: true,
      characterData: true,
    });
    return () => observer.disconnect();
  }, [conversationId]);
  // The composer floats over the conversation; reserve its height at the end of
  // the scroll area so the last message can always be scrolled fully into view.
  useEffect(() => {
    const form = composer.current;
    const section = root.current;
    if (!form || !section) return;
    const observer = new ResizeObserver(() => {
      section.style.setProperty("--composer-h", form.offsetHeight + "px");
      if (near.current && conversationIdRef.current && viewport.current)
        viewport.current.scrollTop = viewport.current.scrollHeight;
    });
    observer.observe(form);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    if (box.current) {
      box.current.style.height = "auto";
      box.current.style.height = Math.min(box.current.scrollHeight, 220) + "px";
    }
  }, [draft.text]);
  useEffect(() => {
    if (near.current && conversationId)
      viewport.current?.scrollTo({
        top: viewport.current.scrollHeight,
        behavior: reduced ? "instant" : "smooth",
      });
  }, [allMessages.length, jobs.data, reduced, conversationId]);
  const updateUpload = (
    draftKey: string,
    id: string,
    patch: Partial<Upload>,
  ) => {
    const d = useUI.getState().drafts[draftKey] || emptyDraft;
    setDraft(draftKey, {
      uploads: d.uploads.map((u) => (u.key === id ? { ...u, ...patch } : u)),
    });
  };
  const upload = async (draftKey: string, u: Upload) => {
    const generation = useUI.getState().generation;
    updateUpload(draftKey, u.key, { status: "uploading", error: undefined });
    try {
      const body = new FormData();
      body.append("file", u.file);
      if (draftKey !== "new") body.append("conversation_id", draftKey);
      const result = await request<Schema<"AttachmentOut">>(
        "/attachments",
        "POST",
        body,
      );
      if (generation !== useUI.getState().generation) return;
      if (result.status === "failed")
        throw new Error(result.status_message || "File processing failed");
      updateUpload(draftKey, u.key, { status: "uploaded", id: result.id });
    } catch (e) {
      if (generation !== useUI.getState().generation) return;
      updateUpload(draftKey, u.key, {
        status: "failed",
        error: e instanceof Error ? e.message : "Upload failed",
      });
    }
  };
  const add = (files: File[]) => {
    setUploadError("");
    const accepted: Upload[] = [];
    for (const file of files) {
      const error = validateFile(
        file,
        info.data?.max_upload_size_mb,
        info.data?.allowed_attachment_extensions,
      );
      if (error) {
        setUploadError(`${file.name}: ${error}`);
        continue;
      }
      accepted.push({ key: crypto.randomUUID(), file, status: "ready" });
    }
    setDraft(key, { uploads: [...draft.uploads, ...accepted] });
    for (const u of accepted) void upload(key, u);
  };
  const send = useMutation({
    mutationFn: async () => {
      if (lock.current) return;
      lock.current = true;
      const generation = useUI.getState().generation;
      try {
        let id = conversationId;
        const current = useUI.getState().drafts[key] || emptyDraft;
        if (!current.text.trim() && !current.uploads.length) return;
        if (current.uploads.some((u) => u.status !== "uploaded"))
          throw new Error("Wait for uploads or remove failed files.");
        if (!id) {
          id = (
            await request<Schema<"ConversationOut">>("/conversations", "POST", {
              title: current.text.slice(0, 80) || "Log investigation",
            })
          ).id;
          if (generation !== useUI.getState().generation) return;
          useUI.getState().moveDraft(key, id);
          navigate("/app/chat/" + id, { replace: true });
        }
        await request<Schema<"MessageAccepted">>(
          `/conversations/${id}/messages`,
          "POST",
          {
            content: current.text,
            attachment_ids: current.uploads.map((u) => u.id),
          },
        );
        if (generation !== useUI.getState().generation) return;
        setDraft(id, { text: "", uploads: [] });
        near.current = true;
        await client.invalidateQueries({ queryKey: ["messages"] });
        await client.invalidateQueries({ queryKey: ["jobs"] });
        await client.invalidateQueries({ queryKey: ["conversations"] });
      } finally {
        lock.current = false;
      }
    },
  });
  const pending = draft.uploads.some(
    (u) => u.status === "uploading" || u.status === "ready",
  );
  const active = jobs.data?.items.some((j) =>
    ["queued", "running"].includes(j.status),
  );
  const ready =
    !!settings.data?.openrouter_key.configured && !!settings.data.default_model;
  const disabled =
    send.isPending ||
    pending ||
    !!active ||
    !ready ||
    (!draft.text.trim() && !draft.uploads.length) ||
    draft.uploads.some((u) => u.status === "failed");
  const rendered = new Set<string>();
  return (
    <section className="chat" ref={root}>
      <div
        className="messages"
        ref={viewport}
        onScroll={() => {
          const el = viewport.current;
          if (el) {
            near.current =
              el.scrollHeight - el.scrollTop - el.clientHeight < 120;
            setBottom(near.current);
          }
        }}
      >
        {!conversationId && (
          <motion.div
            initial={reduced ? false : { opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="welcome"
          >
            <div className="mark">
              <Activity size={32} />
            </div>
            <p className="eyebrow">FROM SIGNAL TO SOLUTION</p>
            <h1>What are we investigating today?</h1>
            <p>
              Bring the symptoms, logs, and questions.
              <br />
              Your incident response team will connect the evidence.
            </p>
            <div className="suggestions">
              {[
                "Application errors",
                "Database connectivity",
                "Docker failures",
                "API outages",
                "Multi-log investigations",
              ].map((x) => (
                <Button
                  key={x}
                  onClick={() => {
                    setDraft(key, {
                      text: "Help investigate " + x.toLowerCase() + ". ",
                    });
                    box.current?.focus();
                  }}
                >
                  {x}
                  <span>↗</span>
                </Button>
              ))}
            </div>
          </motion.div>
        )}
        {conversationId && (
          <h2 className="conversation-title">
            {details.data?.title || "Investigation"}
          </h2>
        )}
        {messages.isPending && conversationId && <Loading />}
        {allMessages.map((m) => {
          if (m.role === "assistant" && m.investigation_id) {
            if (rendered.has(m.investigation_id)) return null;
            rendered.add(m.investigation_id);
            return (
              <Investigation
                key={m.id}
                id={m.investigation_id}
                onFollowUp={() => box.current?.focus()}
              />
            );
          }
          const job =
            m.investigation_id ||
            jobs.data?.items.find((j) => j.input_message_id === m.id)?.id;
          if (job) rendered.add(job);
          return (
            <div key={m.id}>
              <article className={m.role === "user" ? "user" : "report"}>
                <RichText text={m.content} />
                {m.attachment_ids.map((id) => (
                  <Attachment key={id} id={id} />
                ))}
              </article>
              {job && (
                <Investigation
                  id={job}
                  onFollowUp={() => box.current?.focus()}
                />
              )}
            </div>
          );
        })}
        {messages.hasNextPage && (
          <Button onClick={() => messages.fetchNextPage()}>
            Load more messages
          </Button>
        )}
        {jobs.data?.items
          .filter((j) => !rendered.has(j.id))
          .sort((a, b) => a.created_at.localeCompare(b.created_at))
          .map((j) => (
            <Investigation
              key={j.id}
              id={j.id}
              onFollowUp={() => box.current?.focus()}
            />
          ))}
        <ErrorBox
          error={messages.error || jobs.error || details.error}
          retry={() => {
            messages.refetch();
            jobs.refetch();
          }}
        />
      </div>
      {!bottom && (
        <Button
          className="scroll-bottom"
          onClick={() => {
            near.current = true;
            viewport.current?.scrollTo({
              top: viewport.current.scrollHeight,
              behavior: "smooth",
            });
          }}
        >
          <ArrowDown size={16} /> Latest messages
        </Button>
      )}
      {!ready && (
        <p className="notice compact">
          Configure your <Link to="/app/settings/api">OpenRouter key</Link> and{" "}
          <Link to="/app/settings/models">default model</Link> before
          investigating.
        </p>
      )}
      <form
        ref={composer}
        className="composer"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          add(Array.from(e.dataTransfer.files));
        }}
        onSubmit={(e) => {
          e.preventDefault();
          if (!disabled) send.mutate();
        }}
      >
        <textarea
          ref={box}
          aria-label="Describe the incident"
          placeholder="Describe the incident. What changed? What failed?"
          value={draft.text}
          onChange={(e) => setDraft(key, { text: e.target.value })}
          onKeyDown={(e) => {
            if (
              e.key === "Enter" &&
              !e.shiftKey &&
              !e.nativeEvent.isComposing
            ) {
              e.preventDefault();
              if (!disabled) send.mutate();
            }
          }}
        />
        <div className="attachment-list">
          {draft.uploads.map((u) => (
            <div className="attachment" key={u.key}>
              <Paperclip size={14} />
              <div>
                {u.file.name}
                <small>
                  {(u.file.size / 1024).toFixed(1)} KB · {u.status}
                </small>
                {u.error && <small className="error">{u.error}</small>}
              </div>
              {u.status === "failed" && (
                <Button type="button" onClick={() => upload(key, u)}>
                  Retry
                </Button>
              )}
              <Button
                type="button"
                aria-label={"Remove " + u.file.name}
                disabled={u.status === "uploading"}
                onClick={() => {
                  setDraft(key, {
                    uploads: draft.uploads.filter((x) => x.key !== u.key),
                  });
                }}
              >
                <X size={14} />
              </Button>
            </div>
          ))}
        </div>
        <div className="composerbar">
          <label className="upload">
            <Paperclip size={16} /> Attach logs
            <input
              aria-label="Attach incident files"
              type="file"
              multiple
              accept=".log,.txt,.md,.json,.csv,.pdf"
              disabled={send.isPending}
              onChange={(e) => {
                add(Array.from(e.target.files || []));
                e.target.value = "";
              }}
            />
          </label>
          <small>
            {active
              ? "Investigation in progress"
              : "Commands require your review"}
          </small>
          <Button
            variant="primary"
            disabled={disabled}
            aria-label="Send incident"
          >
            <ArrowUp size={20} />
          </Button>
        </div>
        <ErrorBox error={send.error || uploadError} />
      </form>
    </section>
  );
}
function Attachment({ id }: { id: string }) {
  const q = useQuery({
    queryKey: ["attachment", id],
    queryFn: () => request<Schema<"AttachmentOut">>(`/attachments/${id}`),
  });
  const save = useMutation({
    mutationFn: () =>
      download(
        `/attachments/${id}/download`,
        q.data?.original_filename || "attachment",
      ),
  });
  return (
    <>
      <Button
        onClick={() => save.mutate()}
        disabled={!q.data || save.isPending}
      >
        <Paperclip size={14} />
        {q.data?.original_filename || "Loading attachment…"}
      </Button>
      <ErrorBox error={q.error || save.error} />
    </>
  );
}
