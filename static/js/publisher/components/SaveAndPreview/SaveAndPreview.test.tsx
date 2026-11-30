import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import "@testing-library/jest-dom";
import type { FormEvent } from "react";

import SaveAndPreview from "./SaveAndPreview";

vi.mock("@canonical/react-ds-global", () => {
  const Button = ({
    anticipation: _anticipation,
    children,
    disabled,
    importance: _importance,
    loading,
    ...props
  }: React.ButtonHTMLAttributes<HTMLButtonElement> & {
    anticipation?: string;
    importance?: string;
    loading?: boolean;
  }) => (
    <button
      aria-disabled={disabled || loading ? "true" : undefined}
      disabled={disabled || loading}
      {...props}
    >
      {children}
    </button>
  );

  return {
    Button,
    withTooltip: (Component: React.ComponentType) => Component,
  };
});

const reset = vi.fn();

const renderComponent = (
  isDirty: boolean,
  isSaving: boolean,
  isValid: boolean,
  showPreview = false,
) => {
  return render(
    <SaveAndPreview
      snapName="test-snap-name"
      isDirty={isDirty}
      reset={reset}
      isSaving={isSaving}
      isValid={isValid}
      showPreview={showPreview}
    />,
  );
};

beforeEach(() => {
  reset.mockClear();
});

afterEach(() => {
  vi.restoreAllMocks();
});

test("the 'Revert' button is disabled by default", () => {
  renderComponent(false, false, true);
  expect(screen.getByRole("button", { name: "Revert" })).toBeDisabled();
});

test("the 'Revert' button is enabled is data is dirty", () => {
  renderComponent(true, false, true);
  expect(screen.getByRole("button", { name: "Revert" })).not.toBeDisabled();
});

test("the 'Save' button is disabled by default", () => {
  renderComponent(false, false, true);
  expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
});

test("the 'Save' button is enabled is data is dirty", () => {
  renderComponent(true, false, true);
  expect(screen.getByRole("button", { name: "Save" })).not.toBeDisabled();
});

test("the 'Save' button shows loading state if saving", () => {
  renderComponent(true, true, true);
  expect(screen.getByRole("button", { name: "Saving" })).toBeInTheDocument();
});

test("the 'Save' button is disabled when saving", () => {
  renderComponent(true, true, true);
  expect(screen.getByRole("button", { name: "Saving" })).toBeDisabled();
});

test("the 'Save' button is disabled if the form is invalid", () => {
  renderComponent(false, false, false);
  expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
});

test("revert button resets the form", async () => {
  const user = userEvent.setup();
  renderComponent(true, false, true);
  await user.click(screen.getByRole("button", { name: "Revert" }));
  await waitFor(() => {
    expect(reset).toHaveBeenCalled();
  });
});

test.each([
  ["opens", {} as Window, true],
  ["is blocked", null, false],
])("prepares the preview form when the popup %s", async (_, popup, opened) => {
  const user = userEvent.setup();
  const openSpy = vi.spyOn(window, "open").mockReturnValue(popup);
  render(
    <>
      <SaveAndPreview
        snapName="test-snap-name"
        isDirty={false}
        reset={reset}
        isSaving={false}
        isValid={true}
        showPreview={true}
      />
      <form id="preview-form" onSubmit={(event) => event.preventDefault()} />
    </>,
  );

  await user.click(screen.getByRole("button", { name: "Preview" }));

  const form = document.getElementById("preview-form") as HTMLFormElement;
  expect(openSpy).toHaveBeenCalledOnce();
  expect(form.getAttribute("action")).toBe("/test-snap-name/preview");
  expect(form.getAttribute("method")).toBe("POST");
  expect(form.getAttribute("enctype")).toBe("multipart/form-data");
  expect(form.getAttribute("rel")).toBe("opener");
  expect(form.getAttribute("target")).toMatch(
    opened ? /^snap-preview-/ : /^_blank$/,
  );
});

test("preview action revert resets the form", () => {
  render(
    <form>
      <SaveAndPreview
        snapName="test-snap-name"
        isDirty={true}
        reset={reset}
        isSaving={false}
        isValid={true}
        showPreview={true}
      />
    </form>,
  );

  const previewWindow = { close: vi.fn() } as unknown as Window;

  window.dispatchEvent(
    new MessageEvent("message", {
      data: { type: "snapcraft-preview-action", action: "revert" },
      origin: window.location.origin,
      source: previewWindow,
    }),
  );

  expect(reset).toHaveBeenCalled();
});

test("preview action save submits the form", () => {
  const handleSubmit = vi.fn((event: FormEvent<HTMLFormElement>) =>
    event.preventDefault(),
  );

  const { container } = render(
    <form onSubmit={handleSubmit}>
      <SaveAndPreview
        snapName="test-snap-name"
        isDirty={true}
        reset={reset}
        isSaving={false}
        isValid={true}
        showPreview={true}
      />
    </form>,
  );

  const previewWindow = { close: vi.fn() } as unknown as Window;

  const form = container.querySelector("form") as HTMLFormElement;
  if (form) {
    Object.defineProperty(form, "requestSubmit", {
      value: undefined,
      writable: true,
    });
  }

  window.dispatchEvent(
    new MessageEvent("message", {
      data: { type: "snapcraft-preview-action", action: "save" },
      origin: window.location.origin,
      source: previewWindow,
    }),
  );

  expect(handleSubmit).toHaveBeenCalled();
});
