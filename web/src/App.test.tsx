import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { App } from "./App";

describe("web foundation shell", () => {
  it("renders the shell and its primary controls without errors", () => {
    const markup = renderToStaticMarkup(<App />);
    expect(markup).toContain("The Water Must Flow");
    expect(markup).toContain("Litany ledger");
    expect(markup).toContain("Shai-Hulud watch");
    expect(markup).toContain("Sietch run");
    expect(markup).toContain("What the replay found");
    expect(markup).toContain("March — June");
    expect(markup).toContain("Unofficial fan-made tribute, not affiliated with Dune or its rights holders.");
  });
});
