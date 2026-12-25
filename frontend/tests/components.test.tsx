import React from "react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

describe("Core Design System UI primitives", () => {
  it("renders accessible Button variants with default button type", () => {
    render(<Button variant="gold">Open Command Center</Button>);
    const btn = screen.getByRole("button", { name: "Open Command Center" });
    expect(btn).toHaveAttribute("type", "button");
  });

  it("renders Badge variants cleanly", () => {
    render(<Badge variant="sage">Actual Verified</Badge>);
    expect(screen.getByText("Actual Verified")).toBeInTheDocument();
  });

  it("associates Input labels and hints with accessible ids", () => {
    render(
      <Input
        label="Cafe Name"
        placeholder="Atelier Espresso"
        hint="Shown on digital menu"
      />
    );
    const input = screen.getByLabelText("Cafe Name");
    expect(input).toHaveAttribute("placeholder", "Atelier Espresso");
    expect(screen.getByText("Shown on digital menu")).toBeInTheDocument();
  });
});
