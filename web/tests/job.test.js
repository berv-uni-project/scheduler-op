import { test, beforeEach, mock } from "node:test";
import assert from "node:assert/strict";
import { installDom, jsonResponse, flush, RESULT } from "./env.js";
import { createJobView, POLL_INTERVAL_MS } from "../views/job.js";
import { createRouter } from "../router.js";
import * as jobModule from "../views/job.js";
import * as home from "../views/home.js";

let container;

beforeEach(() => {
  mock.restoreAll();
  mock.timers.reset();
  installDom();
  container = document.getElementById("app");
});

function useFetch(...responses) {
  const queue = [...responses];
  const fn = mock.fn(async () => {
    const next = queue.length > 1 ? queue.shift() : queue[0];
    if (next instanceof Error) throw next;
    return next;
  });
  globalThis.fetch = fn;
  return fn;
}

const job = (status, extra = {}) =>
  jsonResponse(200, { id: "abc", status, result: null, error: null, ...extra });

test("polls every 2 seconds while pending or running, then stops on success", async () => {
  mock.timers.enable({ apis: ["setTimeout"] });
  const fetchMock = useFetch(
    job("pending"),
    job("running"),
    job("succeeded", { result: RESULT }),
  );
  const view = createJobView(container, "abc");
  await view.start();
  assert.equal(POLL_INTERVAL_MS, 2000);
  assert.equal(fetchMock.mock.callCount(), 1);
  assert.match(container.textContent, /pending/);

  mock.timers.tick(1999);
  await flush();
  assert.equal(fetchMock.mock.callCount(), 1);
  mock.timers.tick(1);
  await flush();
  assert.equal(fetchMock.mock.callCount(), 2);
  assert.match(container.textContent, /running/);

  mock.timers.tick(2000);
  await flush();
  assert.equal(fetchMock.mock.callCount(), 3);
  assert.ok(container.querySelector(".job-result"));

  mock.timers.tick(10000);
  await flush();
  assert.equal(fetchMock.mock.callCount(), 3);
  assert.equal(fetchMock.mock.calls[0].arguments[0], "/api/jobs/abc");
});

test("success renders per-room grid, conflict count and invalid courses", async () => {
  mock.timers.enable({ apis: ["setTimeout"] });
  useFetch(job("succeeded", { result: RESULT }));
  await createJobView(container, "abc").start();
  assert.equal(container.querySelectorAll("section.room").length, 1);
  assert.match(container.querySelector(".room-title").textContent, /R1/);
  assert.equal(container.querySelectorAll("tbody tr").length, 11);
  assert.match(container.querySelector(".conflicts").textContent, /Conflicts: 3/);
  assert.deepEqual(
    [...container.querySelectorAll(".invalid-courses li")].map((li) => li.textContent),
    ["BAD1"],
  );
  assert.equal(container.querySelector("td.active .course").textContent, "IF1");
});

test("failure shows the error message and stops polling", async () => {
  mock.timers.enable({ apis: ["setTimeout"] });
  const fetchMock = useFetch(job("failed", { error: "File format is invalid" }));
  await createJobView(container, "abc").start();
  assert.equal(container.querySelector(".job-error").textContent, "File format is invalid");
  mock.timers.tick(10000);
  await flush();
  assert.equal(fetchMock.mock.callCount(), 1);
});

test("API error (404) shows the detail message and stops polling", async () => {
  mock.timers.enable({ apis: ["setTimeout"] });
  const fetchMock = useFetch(jsonResponse(404, { detail: "Job not found" }));
  await createJobView(container, "abc").start();
  assert.equal(container.querySelector(".job-error").textContent, "Job not found");
  mock.timers.tick(10000);
  await flush();
  assert.equal(fetchMock.mock.callCount(), 1);
});

test("network error shows a connection error with Retry that resumes polling", async () => {
  mock.timers.enable({ apis: ["setTimeout"] });
  const fetchMock = useFetch(
    new TypeError("Failed to fetch"),
    job("running"),
    job("succeeded", { result: RESULT }),
  );
  await createJobView(container, "abc").start();
  assert.match(container.querySelector(".connection-error").textContent, /Connection error/);
  mock.timers.tick(10000);
  await flush();
  assert.equal(fetchMock.mock.callCount(), 1);

  container.querySelector("button.retry").click();
  await flush();
  assert.equal(fetchMock.mock.callCount(), 2);
  assert.match(container.textContent, /running/);

  mock.timers.tick(2000);
  await flush();
  assert.ok(container.querySelector(".job-result"));
});

test("stop() cancels pending polls", async () => {
  mock.timers.enable({ apis: ["setTimeout"] });
  const fetchMock = useFetch(job("running"));
  const view = createJobView(container, "abc");
  await view.start();
  view.stop();
  mock.timers.tick(10000);
  await flush();
  assert.equal(fetchMock.mock.callCount(), 1);
});

test("shareable link #/jobs/<id> loads that job through the router", async () => {
  mock.timers.enable({ apis: ["setTimeout"] });
  installDom("#/jobs/1234-abcd");
  container = document.getElementById("app");
  const fetchMock = useFetch(job("succeeded", { result: RESULT }));
  const router = createRouter(container, [
    { path: "/", view: home },
    { path: "/jobs/:id", view: jobModule },
  ]);
  router.start();
  await flush();
  assert.equal(fetchMock.mock.calls[0].arguments[0], "/api/jobs/1234-abcd");
  assert.ok(container.querySelector(".job-result"));
  router.stop();
});

test("leaving the job route stops polling", async () => {
  mock.timers.enable({ apis: ["setTimeout"] });
  installDom("#/jobs/xyz");
  container = document.getElementById("app");
  const fetchMock = useFetch(job("running"));
  const router = createRouter(container, [
    { path: "/", view: home },
    { path: "/jobs/:id", view: jobModule },
  ]);
  router.start();
  await flush();
  assert.equal(fetchMock.mock.callCount(), 1);
  window.location.hash = "#/";
  router.show();
  mock.timers.tick(10000);
  await flush();
  assert.equal(fetchMock.mock.callCount(), 1);
  router.stop();
});

test("home submit posts FormData and redirects to the job hash without reload", async () => {
  mock.timers.enable({ apis: ["setTimeout"] });
  const fetchMock = useFetch(jsonResponse(202, { id: "new-id", status: "pending" }));
  home.render(container, {});
  container.querySelector("#home-url").value = "https://example.com/t.txt";
  container.querySelector("#home-algorithm").value = "genetic_algorithm";
  container
    .querySelector("form")
    .dispatchEvent(new window.Event("submit", { cancelable: true }));
  await flush();
  const [path, options] = fetchMock.mock.calls[0].arguments;
  assert.equal(path, "/api/jobs");
  assert.equal(options.method, "POST");
  assert.equal(options.body.get("url"), "https://example.com/t.txt");
  assert.equal(options.body.get("algorithm"), "genetic_algorithm");
  assert.equal(window.location.hash, "#/jobs/new-id");
});

test("API text is rendered as text, never as HTML", async () => {
  mock.timers.enable({ apis: ["setTimeout"] });
  const evil = '<img src=x onerror="window.pwned=1">';
  const result = {
    conflicts: 0,
    invalid_courses: [evil],
    rooms: [{ name: evil, days: [1], start_hour: 7, end_hour: 17 }],
    entries: [{ course: evil, room: evil, day: 1, start_hour: 8, end_hour: 8 }],
  };
  useFetch(job("succeeded", { result }));
  await createJobView(container, "abc").start();
  assert.equal(container.querySelectorAll("img").length, 0);
  assert.ok(container.textContent.includes(evil));
  assert.equal(container.querySelector(".invalid-courses li").textContent, evil);
  assert.equal(container.querySelector(".room-title").textContent, `Schedule in room ${evil}`);
  assert.equal(window.pwned, undefined);

  useFetch(job("failed", { error: evil }));
  await createJobView(container, "abc").start();
  assert.equal(container.querySelectorAll("img").length, 0);
  assert.equal(container.querySelector(".job-error").textContent, evil);

  useFetch(jsonResponse(400, { detail: evil }));
  await createJobView(container, "abc").start();
  assert.equal(container.querySelectorAll("img").length, 0);
  assert.equal(container.querySelector(".job-error").textContent, evil);
});
