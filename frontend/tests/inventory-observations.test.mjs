import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { transformWithOxc } from "vite";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

const source = readFileSync(new URL("../src/pages/InventoryObservations.tsx", import.meta.url), "utf8");
const transformed = await transformWithOxc(source, "InventoryObservations.tsx", { jsx: { runtime: "classic" } });
const InventoryObservations = new Function("React",
  transformed.code.replace('import { useState } from "react";', "const { useState } = React;")
    .replace("export default function", "return function")
)(React);

test("unverified inventory shows the warning and labels source quantities as historical", () => {
  const html = renderToStaticMarkup(React.createElement(InventoryObservations, {
    reason: "Inventory data not yet verified",
    observations: [{ id: "1", source: "store", sku: "A", snapshot_date: "2026-12-18",
      store_id: null, batch_number: null, lot_number: null, quantity_on_hand: null }],
  }));
  assert.match(html, /Inventory data not yet verified/);
  assert.match(html, /historical source values/);
  assert.match(html, /Unknown/);
  assert.match(html, /Search recent SKUs/);
  assert.match(html, /All sources/);
  assert.doesNotMatch(html, /Replenishment Plan/);
});
