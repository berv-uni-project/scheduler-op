import { JSDOM } from "jsdom";

// Installs a fresh jsdom window as the global browser environment and
// returns the window. Timers are left alone so node:test mock timers apply.
export function installDom(hash = "") {
  const dom = new JSDOM('<!doctype html><div id="app"></div>', {
    url: "http://localhost/" + hash,
  });
  const { window } = dom;
  globalThis.window = window;
  globalThis.document = window.document;
  globalThis.location = window.location;
  globalThis.FormData = window.FormData;
  return window;
}

// A minimal fetch Response stand-in.
export function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  };
}

// Lets pending promise callbacks run without touching timers.
export async function flush(times = 10) {
  for (let i = 0; i < times; i += 1) await Promise.resolve();
}

export const RESULT = {
  conflicts: 3,
  invalid_courses: ["BAD1"],
  rooms: [{ name: "R1", days: [1, 2, 3, 4, 5], start_hour: 7, end_hour: 17 }],
  entries: [{ course: "IF1", room: "R1", day: 1, start_hour: 8, end_hour: 9 }],
};
