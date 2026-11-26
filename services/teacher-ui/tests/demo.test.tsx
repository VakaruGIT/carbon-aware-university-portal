// Enter demo (README -> Demo mode): the shared tour component, with steps made up for the test.
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";

import DemoTour from "../src/components/DemoTour";
import type { DemoStep } from "../src/lib/demo";

const STEPS: DemoStep[] = [
  { path: "/one", target: "#part-one", title: "First", text: "The first part." },
  { path: "/two", target: "#part-two", title: "Second", text: "The second part." },
  { target: "#nowhere", title: "Third", text: "A part that is not on the page." },
];

function Where() {
  return <p data-testid="where">{useLocation().pathname}</p>;
}

function show(steps = STEPS) {
  render(
    <MemoryRouter initialEntries={["/one"]}>
      <DemoTour steps={steps} />
      <Where />
      <Routes>
        <Route path="/one" element={<div id="part-one">one</div>} />
        <Route path="/two" element={<div id="part-two">two</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

const box = () => screen.queryByRole("dialog", { name: "Demo" });

test("Enter demo shows the first step and highlights its part", async () => {
  show();
  await userEvent.click(screen.getByRole("button", { name: "Enter demo" }));
  expect(box()).toHaveTextContent("1 of 3");
  expect(box()).toHaveTextContent("First");
  await waitFor(() => expect(document.getElementById("part-one")).toHaveClass("ring-primary"));
  expect(screen.queryByRole("button", { name: "Enter demo" })).not.toBeInTheDocument();
});

test("Next opens the next page and moves the highlight", async () => {
  show();
  await userEvent.click(screen.getByRole("button", { name: "Enter demo" }));
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  expect(screen.getByTestId("where")).toHaveTextContent("/two");
  expect(box()).toHaveTextContent("Second");
  await waitFor(() => expect(document.getElementById("part-two")).toHaveClass("ring-primary"));
});

test("a part that is missing still shows the box, and Finish ends the demo", async () => {
  show();
  await userEvent.click(screen.getByRole("button", { name: "Enter demo" }));
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  expect(box()).toHaveTextContent("Third");
  await userEvent.click(screen.getByRole("button", { name: "Finish" }));
  expect(box()).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Enter demo" })).toBeInTheDocument();
});

test("Esc ends the demo and removes the highlight; a clicker's PageDown is Next", async () => {
  show();
  await userEvent.click(screen.getByRole("button", { name: "Enter demo" }));
  fireEvent.keyDown(window, { key: "PageDown" });
  expect(box()).toHaveTextContent("Second");
  await waitFor(() => expect(document.getElementById("part-two")).toHaveClass("ring-primary"));
  fireEvent.keyDown(window, { key: "Escape" });
  expect(box()).not.toBeInTheDocument();
  expect(document.getElementById("part-two")).not.toHaveClass("ring-primary");
});

test("a UI without steps shows no demo button", () => {
  show([]);
  expect(screen.queryByRole("button", { name: "Enter demo" })).not.toBeInTheDocument();
});
