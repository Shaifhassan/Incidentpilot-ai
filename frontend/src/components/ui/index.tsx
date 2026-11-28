import {
  useState,
  useId,
  cloneElement,
  isValidElement,
  type ReactElement,
  type ReactNode,
  type ButtonHTMLAttributes,
} from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { cva } from "class-variance-authority";
import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";
import { X, Copy, Check, LoaderCircle } from "lucide-react";
const variants = cva("button", {
  variants: {
    variant: {
      default: "",
      primary: "primary",
      ghost: "ghost",
      danger: "danger",
    },
  },
  defaultVariants: { variant: "default" },
});
export function Button({
  variant,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "default" | "primary" | "ghost" | "danger";
}) {
  return (
    <button
      {...props}
      className={twMerge(clsx(variants({ variant }), props.className))}
    />
  );
}
export function Modal({
  title,
  description,
  open,
  onOpenChange,
  children,
  busy = false,
}: {
  title: string;
  description?: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  children: ReactNode;
  busy?: boolean;
}) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay" />
        <Dialog.Content className="modal">
          <div className="row between">
            <Dialog.Title>{title}</Dialog.Title>
            <Dialog.Close asChild>
              <Button aria-label="Close dialog" variant="ghost" disabled={busy}>
                <X size={18} />
              </Button>
            </Dialog.Close>
          </div>
          <Dialog.Description>
            {description || "Review the details below."}
          </Dialog.Description>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
export function ErrorBox({
  error,
  retry,
}: {
  error: unknown;
  retry?: () => void;
}) {
  return error ? (
    <div role="alert" className="error">
      {typeof error === "object" && error !== null && "message" in error
        ? String(error.message)
        : String(error)}
      {retry && <Button onClick={retry}>Try again</Button>}
    </div>
  ) : null;
}
export function Loading() {
  return (
    <div className="skeleton" role="status">
      <LoaderCircle size={18} className="spin" /> Loading…
    </div>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}
export function CopyButton({
  text,
  label = "Copy",
}: {
  text: string;
  label?: string;
}) {
  const [state, setState] = useState("");
  return (
    <Button
      type="button"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setState("Copied");
        } catch {
          setState("Copy unavailable");
        }
      }}
    >
      {state === "Copied" ? <Check size={14} /> : <Copy size={14} />}{" "}
      {state || label}
    </Button>
  );
}
export function Pager({
  offset,
  total,
  onChange,
  size = 20,
}: {
  offset: number;
  total: number;
  onChange: (n: number) => void;
  size?: number;
}) {
  return (
    <div className="row pager">
      <Button
        disabled={offset === 0}
        onClick={() => onChange(Math.max(0, offset - size))}
      >
        Previous
      </Button>
      <span>
        {total
          ? `${offset + 1}–${Math.min(offset + size, total)} of ${total}`
          : "No results"}
      </span>
      <Button
        disabled={offset + size >= total}
        onClick={() => onChange(offset + size)}
      >
        Next
      </Button>
    </div>
  );
}
export function Field({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {isValidElement(children)
        ? cloneElement(children as ReactElement<{ id: string }>, { id })
        : children}
    </div>
  );
}
export function safeUrl(url?: string | null) {
  return url && /^https?:\/\//i.test(url) ? url : undefined;
}
