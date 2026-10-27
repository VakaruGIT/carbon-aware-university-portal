import { render, screen } from "@testing-library/react";

import App from "../src/App";

test("the app renders", () => {
  render(<App />);
  expect(screen.getByRole("heading", { name: "Teacher portal" })).toBeInTheDocument();
});
