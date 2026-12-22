// About view: renders one card per contributor from contributors.json.
const IMAGE_PATH = /^assets\/[\w-][\w.-]*$/;
const SOCIALS = [
  ["facebook", "Facebook"],
  ["github", "GitHub"],
  ["linkedin", "LinkedIn"],
];

function isWebUrl(value) {
  if (typeof value !== "string") return false;
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

function buildCard(person) {
  const card = document.createElement("article");
  card.className = "contributor-card";

  if (typeof person.image === "string" && IMAGE_PATH.test(person.image)) {
    const img = document.createElement("img");
    img.className = "contributor-image";
    img.src = person.image;
    img.alt = String(person.name ?? "");
    img.width = 135;
    img.height = 135;
    card.append(img);
  }

  const name = document.createElement("h2");
  name.className = "contributor-name";
  name.textContent = String(person.name ?? "");
  card.append(name);

  const nim = document.createElement("p");
  nim.className = "contributor-nim";
  nim.textContent = `NIM: ${person.nim ?? ""}`;
  card.append(nim);

  const links = SOCIALS.filter(([key]) => isWebUrl(person[key]));
  if (links.length > 0) {
    const list = document.createElement("p");
    list.className = "contributor-links";
    for (const [key, label] of links) {
      const a = document.createElement("a");
      a.href = person[key];
      a.rel = "noopener noreferrer";
      a.target = "_blank";
      a.textContent = label;
      list.append(a);
    }
    card.append(list);
  }
  return card;
}

export function render(container, params) {
  const controller = new AbortController();

  const heading = document.createElement("h1");
  heading.textContent = "About";
  const list = document.createElement("section");
  list.className = "contributor-list";
  container.replaceChildren(heading, list);

  function showError() {
    const p = document.createElement("p");
    p.className = "error";
    p.setAttribute("role", "alert");
    p.textContent = "Could not load the contributor list.";
    list.replaceChildren(p);
  }

  fetch("contributors.json", { signal: controller.signal })
    .then((response) => {
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    })
    .then((data) => {
      if (controller.signal.aborted) return;
      if (!Array.isArray(data)) throw new Error("Unexpected format");
      list.replaceChildren(
        ...data
          .filter((person) => person && typeof person === "object")
          .map(buildCard),
      );
    })
    .catch(() => {
      if (!controller.signal.aborted) showError();
    });

  return () => controller.abort();
}
