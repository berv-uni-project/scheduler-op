// Hash router. A view module exports render(container, params) and may
// return a cleanup function, which runs before the next view renders.
export function parseHash(hash, routes) {
  const path = (hash || "").replace(/^#/, "") || "/";
  const segments = path.split("/").filter(Boolean);
  for (const route of routes) {
    const pattern = route.path.split("/").filter(Boolean);
    if (pattern.length !== segments.length) continue;
    const params = {};
    let matched = true;
    for (let i = 0; i < pattern.length; i += 1) {
      if (pattern[i].startsWith(":")) {
        try {
          params[pattern[i].slice(1)] = decodeURIComponent(segments[i]);
        } catch {
          matched = false;
          break;
        }
      } else if (pattern[i] !== segments[i]) {
        matched = false;
        break;
      }
    }
    if (matched) return { route, params };
  }
  return null;
}

export function createRouter(container, routes) {
  let cleanup = null;

  function runCleanup() {
    if (typeof cleanup === "function") cleanup();
    cleanup = null;
  }

  function show() {
    runCleanup();
    container.replaceChildren();
    const match = parseHash(window.location.hash, routes);
    if (!match) {
      const p = document.createElement("p");
      p.textContent = "Page not found.";
      container.append(p);
      return;
    }
    cleanup = match.route.view.render(container, match.params) || null;
  }

  function start() {
    window.addEventListener("hashchange", show);
    window.addEventListener("popstate", show);
    show();
  }

  function stop() {
    window.removeEventListener("hashchange", show);
    window.removeEventListener("popstate", show);
    runCleanup();
  }

  return { start, stop, show };
}
