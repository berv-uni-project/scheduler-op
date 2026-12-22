import { createJob, ApiError, NetworkError } from "../api.js";

const ALGORITHMS = [
  ["hill_climbing", "Hill Climbing"],
  ["simulated_annealing", "Simulated Annealing"],
  ["genetic_algorithm", "Genetic Algorithm"],
];

function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "text") node.textContent = value;
    else if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  for (const child of children) node.append(child);
  return node;
}

export function render(container, params) {
  const heading = el("h1", { text: "Build a timetable" });
  const intro = el("p", {
    text: "Enter the address of a test case file, or upload one instead.",
  });

  const urlInput = el("input", {
    type: "url",
    id: "home-url",
    name: "url",
    placeholder: "https://example.com/Testcase.txt",
    autocomplete: "off",
  });
  const urlField = el("div", { className: "home-field" }, [
    el("label", { htmlFor: "home-url", text: "Test case URL" }),
    urlInput,
  ]);

  const fileInput = el("input", {
    type: "file",
    id: "home-file",
    name: "file",
    accept: ".txt,text/plain",
  });
  const fileField = el("div", { className: "home-field" }, [
    el("label", { htmlFor: "home-file", text: "Or upload a .txt file" }),
    fileInput,
  ]);

  const select = el("select", { id: "home-algorithm", name: "algorithm" });
  for (const [value, label] of ALGORITHMS) {
    select.append(el("option", { value, text: label }));
  }
  const algorithmField = el("div", { className: "home-field" }, [
    el("label", { htmlFor: "home-algorithm", text: "Algorithm" }),
    select,
  ]);

  const errorBox = el("p", { className: "home-error", hidden: true });
  errorBox.setAttribute("role", "alert");
  const submit = el("button", { type: "submit", text: "Create schedule" });

  const form = el("form", { className: "home-form", noValidate: true }, [
    urlField,
    fileField,
    algorithmField,
    errorBox,
    submit,
  ]);

  function showError(message) {
    errorBox.textContent = message;
    errorBox.hidden = false;
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    errorBox.hidden = true;
    errorBox.textContent = "";

    const url = urlInput.value.trim();
    const file = fileInput.files && fileInput.files[0];
    if (url && file) {
      showError("Provide either a URL or a file, not both.");
      return;
    }
    if (!url && !file) {
      showError("Provide a URL or choose a .txt file.");
      return;
    }

    const data = new FormData();
    data.append("algorithm", select.value);
    if (url) data.append("url", url);
    else data.append("file", file, file.name);

    submit.disabled = true;
    try {
      const job = await createJob(data);
      location.hash = "#/jobs/" + job.id;
    } catch (err) {
      if (err instanceof ApiError || err instanceof NetworkError) {
        showError(err.message);
      } else {
        showError("Something went wrong. Please try again.");
      }
      submit.disabled = false;
    }
  });

  container.replaceChildren(heading, intro, form);
  return undefined;
}
