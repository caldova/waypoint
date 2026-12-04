import assert from "node:assert/strict";
import { test } from "node:test";
import {
  LAST_STEP,
  VOLUME_DEFAULT,
  VOLUME_STEPS,
  openSection,
  parseStep,
  revealed,
  sliderToVolume,
  stageKeyAction,
  stepForAction,
  volumeFromParam,
  volumeToSlider,
} from "./qualityStage.ts";

test("steps accept names, legacy names and indexes", () => {
  assert.equal(parseStep("train"), 2);
  assert.equal(parseStep("payoff"), 3);
  assert.equal(parseStep("orient"), 0);
  assert.equal(parseStep("optimized"), 1);
  assert.equal(parseStep("rft"), 2);
  assert.equal(parseStep("evidence"), 3);
  assert.equal(parseStep("4"), 3);
  assert.equal(parseStep("99"), LAST_STEP);
  assert.equal(parseStep("nope"), 0);
  assert.equal(revealed(1, "build"), true);
  assert.equal(revealed(1, "train"), false);
});

test("a detail section only opens once its step is revealed", () => {
  assert.equal(openSection("train", 2), "train");
  assert.equal(openSection("train", 1), null);
  assert.equal(openSection("payoff", 3), "payoff");
  assert.equal(openSection("bogus", 3), null);
});

test("presenter keys skip text fields, the slider and open cards, but work on stage controls", () => {
  assert.equal(stageKeyAction("PageDown", "stage-control"), "next");
  assert.equal(stageKeyAction("PageDown", "control"), null);
  assert.equal(stageKeyAction(" ", "stage-control"), null);
  assert.equal(stageKeyAction(" ", "page"), "next");
  assert.equal(stageKeyAction("ArrowRight", "editable"), null);
  assert.equal(stageKeyAction("ArrowRight", "panel"), null);
  assert.equal(stageKeyAction("Escape", "panel"), "close");
  assert.equal(stepForAction("prev", 0), 0);
  assert.equal(stepForAction("last", 1), LAST_STEP);
  assert.equal(stepForAction("next", 3), 3);
});

test("the what-if slider has 20 log steps from 1K to 2M and snaps ?volume=", () => {
  assert.equal(VOLUME_STEPS.length, 20);
  assert.equal(sliderToVolume(-3), 1_000);
  assert.equal(sliderToVolume(99), 2_000_000);
  assert.equal(sliderToVolume(volumeToSlider(100_000)), 100_000);
  assert.equal(volumeFromParam("100,000"), 100_000);
  assert.equal(volumeFromParam("90000"), 100_000);
  assert.equal(volumeFromParam(null), VOLUME_DEFAULT);
  assert.equal(volumeFromParam("abc"), VOLUME_DEFAULT);
});
