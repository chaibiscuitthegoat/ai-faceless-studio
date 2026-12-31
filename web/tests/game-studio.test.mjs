import test from "node:test";
import assert from "node:assert/strict";
import { emptyGamePlan, createGameScaffold, handoffBrief } from "../src/lib/game-studio-model.ts";

test("starter plan keeps the concept and creates editable planning sections", () => {
  const initial = { ...emptyGamePlan(), title: "Lantern Isles", brief: "Explore islands", platform: "Mobile" };
  const plan = createGameScaffold(initial);
  assert.equal(plan.title, initial.title);
  assert.equal(plan.platform, "Mobile");
  assert.ok(plan.design_document.includes(initial.brief));
  assert.ok(plan.mechanics && plan.progression && plan.levels.length && plan.scenes.length && plan.asset_plan.length);
  assert.equal(initial.levels.length, 0);
});

test("handoff includes context and stays within studio brief limits", () => {
  const plan = createGameScaffold({ ...emptyGamePlan(), title: "Lantern Isles", brief: "Explore islands" });
  assert.ok(handoffBrief(plan).includes("Lantern Isles"));
  assert.ok(handoffBrief({ ...plan, design_document: "x".repeat(12000) }).length <= 2000);
});
