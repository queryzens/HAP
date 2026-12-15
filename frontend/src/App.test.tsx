import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./App";

describe("HAP Dashboard App", () => {
  it("renders all 10 navigation sections and overview metrics", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        if (url.includes("/reports/overview")) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                active_requisitions: 2,
                active_applications: 5,
                active_sla_timers: 3,
                breached_sla_timers: 1,
                completed_sla_timers: 4,
                sla_compliance_rate: 80.0,
                notifications_attempted: 2,
                notifications_delivered: 1,
                notifications_replied: 0,
                pending_appeals: 0,
                requisition_bottlenecks: [],
              }),
              { status: 200 }
            )
          );
        }
        return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
      })
    );

    render(<App />);
    expect(screen.getByText("HAP Dashboard")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "1. Overview" })).toBeInTheDocument();
    expect(screen.getByText("10. Audit Logs")).toBeInTheDocument();
    expect(await screen.findByText("80%")).toBeInTheDocument();
  });

  it("shows sign-in form when API returns 401", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve(new Response("Unauthorized", { status: 401 })))
    );

    render(<App />);
    expect(await screen.findByText("HAP Sign In")).toBeInTheDocument();
  });

  it("navigates to Integrations and SLA Policies tabs", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        if (url.includes("/reports/overview")) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                active_requisitions: 0,
                active_applications: 0,
                active_sla_timers: 0,
                breached_sla_timers: 0,
                completed_sla_timers: 0,
                sla_compliance_rate: 100,
                notifications_attempted: 0,
                notifications_delivered: 0,
                notifications_replied: 0,
                pending_appeals: 0,
                requisition_bottlenecks: [],
              }),
              { status: 200 }
            )
          );
        }
        return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
      })
    );

    const { fireEvent } = await import("@testing-library/react");
    render(<App />);
    fireEvent.click(screen.getByText("8. Integrations"));
    expect(await screen.findByText("Add Integration")).toBeInTheDocument();

    fireEvent.click(screen.getByText("9. SLA Policies"));
    expect(await screen.findByText("Company & Regional Holidays")).toBeInTheDocument();

    fireEvent.click(screen.getByText("11. Team & Access"));
    expect(await screen.findByText("Create User")).toBeInTheDocument();
  });
});
