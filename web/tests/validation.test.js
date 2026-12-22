import { test, beforeEach, mock } from "node:test";
import assert from "node:assert/strict";
import { installDom, jsonResponse } from "./env.js";
import { buildValidationErrors } from "../validation.js";
import { createJobView } from "../views/job.js";

let container;

beforeEach(() => {
  mock.restoreAll();
  mock.timers.reset();
  installDom();
  container = document.getElementById("app");
});

function render(errors, total) {
  const host = document.createElement("div");
  host.appendChild(buildValidationErrors(document, errors, total));
  return host;
}

const ERRORS = [
  { line: 3, message: "Bad time" },
  { line: 7, message: "Unknown room" },
];

test("list renders line numbers and reasons", () => {
  const host = render(ERRORS, 2);
  assert.deepEqual(
    [...host.querySelectorAll("ul.validation-errors li")].map((li) => li.textContent),
    ["Line 3: Bad time", "Line 7: Unknown room"],
  );
});

test("more note appears only when total exceeds the list", () => {
  assert.equal(render(ERRORS, 2).querySelector(".validation-more"), null);
  const host = render(ERRORS, 52);
  assert.match(host.querySelector(".validation-more").textContent, /50 more errors not shown/);
});

test("markup in a message becomes text", () => {
  const evil = '<img src=x onerror="window.pwned=1">';
  const host = render([{ line: 1, message: evil }], 1);
  assert.equal(host.querySelectorAll("img").length, 0);
  assert.equal(host.querySelector("li").textContent, `Line 1: ${evil}`);
  assert.equal(window.pwned, undefined);
});

test("failed job view shows the message, issues and more note", async () => {
  globalThis.fetch = mock.fn(async () =>
    jsonResponse(200, {
      id: "abc",
      status: "failed",
      result: null,
      error: "The file format is invalid",
      validation_errors: ERRORS,
      validation_error_total: 5,
    }),
  );
  await createJobView(container, "abc").start();
  assert.equal(container.querySelector(".job-error").textContent, "The file format is invalid");
  assert.equal(container.querySelectorAll(".validation-errors li").length, 2);
  assert.match(container.querySelector(".validation-more").textContent, /3 more/);
});

test("failed job without validation errors shows no list", async () => {
  globalThis.fetch = mock.fn(async () =>
    jsonResponse(200, {
      id: "abc",
      status: "failed",
      result: null,
      error: "boom",
      validation_errors: null,
      validation_error_total: null,
    }),
  );
  await createJobView(container, "abc").start();
  assert.equal(container.querySelector(".job-error").textContent, "boom");
  assert.equal(container.querySelector(".validation-errors"), null);
});
