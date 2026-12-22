import { getJob as defaultGetJob, NetworkError } from "../api.js";
import { buildResult } from "../timetable.js";
import { buildValidationErrors } from "../validation.js";

export const POLL_INTERVAL_MS = 2000;

// Creates the job view controller. Dependencies are injectable for tests;
// timers are looked up on globalThis at call time so fake timers work.
export function createJobView(container, id, deps = {}) {
  const getJob = deps.getJob || defaultGetJob;
  const interval = deps.intervalMs || POLL_INTERVAL_MS;
  const doc = container.ownerDocument || document;
  let timer = null;
  let stopped = false;

  function clearTimer() {
    if (timer !== null) {
      globalThis.clearTimeout(timer);
      timer = null;
    }
  }

  function show(...nodes) {
    container.replaceChildren(...nodes);
  }

  function message(className, text) {
    const p = doc.createElement("p");
    p.className = className;
    p.textContent = text;
    return p;
  }

  function showError(text) {
    show(message("job-error", text));
  }

  function showConnectionError() {
    const retry = doc.createElement("button");
    retry.type = "button";
    retry.className = "retry";
    retry.textContent = "Retry";
    retry.addEventListener("click", () => {
      show(message("job-status", "Reconnecting..."));
      poll();
    });
    show(message("connection-error", "Connection error: cannot reach the server."), retry);
  }

  async function poll() {
    clearTimer();
    if (stopped) return;
    let job;
    try {
      job = await getJob(id);
    } catch (err) {
      if (stopped) return;
      if (err instanceof NetworkError) showConnectionError();
      else showError(err && err.message ? err.message : "Request failed");
      return;
    }
    if (stopped) return;
    if (job.status === "succeeded") {
      show(buildResult(doc, job.result));
    } else if (job.status === "failed") {
      const issues = job.validation_errors;
      if (Array.isArray(issues) && issues.length > 0) {
        const total = Number.isInteger(job.validation_error_total)
          ? job.validation_error_total
          : issues.length;
        show(
          message("job-error", job.error || "The job failed"),
          buildValidationErrors(doc, issues, total),
        );
      } else {
        showError(job.error || "The job failed");
      }
    } else {
      show(message("job-status", `Status: ${job.status}`));
      timer = globalThis.setTimeout(poll, interval);
    }
  }

  function start() {
    show(message("job-status", "Loading..."));
    return poll();
  }

  function stop() {
    stopped = true;
    clearTimer();
  }

  return { start, stop, poll };
}

export function render(container, params) {
  const view = createJobView(container, params.id);
  view.start();
  return () => view.stop();
}
