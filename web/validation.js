// Builds the list of file format errors shown for a failed job. All text is
// set through textContent, so markup in a message is displayed as text.
// errors is an array of {line, message}; total is the full error count.
export function buildValidationErrors(doc, errors, total) {
  const list = doc.createElement("ul");
  list.className = "validation-errors";
  for (const error of errors) {
    const item = doc.createElement("li");
    item.textContent = `Line ${error.line}: ${error.message}`;
    list.appendChild(item);
  }
  const fragment = doc.createDocumentFragment();
  fragment.appendChild(list);
  if (total > errors.length) {
    const more = doc.createElement("p");
    more.className = "validation-more";
    more.textContent = `and ${total - errors.length} more errors not shown`;
    fragment.appendChild(more);
  }
  return fragment;
}
