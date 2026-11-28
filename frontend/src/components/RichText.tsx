import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeHighlight from "rehype-highlight";
import { CopyButton } from "./ui";
import { isValidElement, type ReactNode } from "react";
export function textContent(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textContent).join("");
  if (isValidElement<{ children?: ReactNode }>(node))
    return textContent(node.props.children);
  return "";
}
export function RichText({
  text,
  onCitation,
}: {
  text: string;
  onCitation?: (id: string) => void;
}) {
  const value = onCitation
    ? text.replace(/\[([AKWH]\d+)\](?!\()/g, "[$1](#evidence-$1)")
    : text;
  return (
    <div className="prose">
      <Markdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeHighlight]}
        components={{
          a: ({ href, children }) =>
            href?.startsWith("#evidence-") ? (
              <button
                className="citation"
                onClick={() => onCitation?.(href.slice(10))}
              >
                {children}
              </button>
            ) : (
              <a href={href} target="_blank" rel="noopener noreferrer">
                {children}
              </a>
            ),
          pre: ({ children }) => (
            <div className="codeblock">
              <pre>{children}</pre>
              <CopyButton text={textContent(children)} label="Copy code" />
            </div>
          ),
          code: ({ children, className }) => (
            <code className={className}>{children}</code>
          ),
        }}
      >
        {value}
      </Markdown>
    </div>
  );
}
