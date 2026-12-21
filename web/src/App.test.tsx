import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { App } from "./App";

describe("placeholder", () => {
  it("renders the product name", () => {
    expect(renderToStaticMarkup(<App />)).toContain("The Water Must Flow");
  });
});
