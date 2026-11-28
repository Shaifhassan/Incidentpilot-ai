import { render, screen, fireEvent } from "@testing-library/react";
import { it, expect, vi } from "vitest";
import { RichText } from "../src/components/RichText";
import { Modal } from "../src/components/ui";
it("renders Markdown safely and routes evidence references", () => {
  const cite = vi.fn();
  const { container } = render(
    <RichText
      text={
        "# Report\n\n<script>alert(1)</script>\n\nSee [A1]. [Unsafe](javascript:alert(1))"
      }
      onCitation={cite}
    />,
  );
  expect(container.querySelector("script")).toBeNull();
  expect(container.querySelector('a[href^="javascript"]')).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "A1" }));
  expect(cite).toHaveBeenCalledWith("A1");
});
it("provides an accessible dialog title and close action", () => {
  const close = vi.fn();
  render(
    <Modal open onOpenChange={close} title="Evidence">
      <p>Source details</p>
    </Modal>,
  );
  expect(screen.getByRole("dialog", { name: "Evidence" })).toBeInTheDocument();
  fireEvent.click(screen.getByLabelText("Close dialog"));
  expect(close).toHaveBeenCalledWith(false);
});

it("copies the actual text of syntax-highlighted code", async () => {
  const writeText = vi.fn().mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", {
    value: { writeText },
    configurable: true,
  });
  render(<RichText text={"```js\nconst answer = 42;\n```"} />);
  fireEvent.click(screen.getByRole("button", { name: "Copy code" }));
  expect(writeText).toHaveBeenCalledWith("const answer = 42;\n");
});
