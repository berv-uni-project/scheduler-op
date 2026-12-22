// Pure timetable rendering helpers. All API-provided text goes in through
// textContent / style properties, never innerHTML.
export const DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"];
export const FIRST_HOUR = 7;
export const LAST_HOUR = 17;

function el(doc, tag, className, text) {
  const node = doc.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

// Deterministic colour per course id: same course, same colour.
export function courseColor(course) {
  let hash = 0;
  const s = String(course);
  for (let i = 0; i < s.length; i += 1) {
    hash = (hash * 31 + s.charCodeAt(i)) >>> 0;
  }
  return `hsl(${hash % 360}, 65%, 78%)`;
}

// Room grid: days 1-5 by hours FIRST_HOUR..LAST_HOUR. Cells outside the
// room's open hours/days get class "closed", others "open"; cells holding
// a course get "active".
export function buildRoomGrid(doc, room, entries) {
  const section = el(doc, "section", "room");
  section.append(el(doc, "h3", "room-title", `Schedule in room ${room.name}`));
  const wrapper = el(doc, "div", "table-wrapper");
  const table = el(doc, "table", "timetable");
  const head = el(doc, "tr");
  head.append(el(doc, "th", null, "Time"));
  for (const name of DAY_NAMES) head.append(el(doc, "th", null, name));
  const thead = el(doc, "thead");
  thead.append(head);
  const tbody = el(doc, "tbody");

  const roomEntries = entries.filter((e) => e.room === room.name);
  for (let hour = FIRST_HOUR; hour <= LAST_HOUR; hour += 1) {
    const row = el(doc, "tr");
    row.append(el(doc, "th", "hour", `${hour}:00`));
    for (let day = 1; day <= 5; day += 1) {
      const isOpen =
        (room.days || []).includes(day) && hour >= room.start_hour && hour < room.end_hour;
      const cell = el(doc, "td", isOpen ? "open" : "closed");
      const here = roomEntries.filter(
        (e) => e.day === day && hour >= e.start_hour && hour <= e.end_hour,
      );
      for (const entry of here) {
        const span = el(doc, "span", "course", entry.course);
        span.style.background = courseColor(entry.course);
        cell.append(span);
      }
      if (here.length > 0) {
        cell.className = here.length > 1 ? "active conflict" : "active";
        if (here.length === 1) cell.style.background = courseColor(here[0].course);
      }
      row.append(cell);
    }
    tbody.append(row);
  }
  table.append(thead, tbody);
  wrapper.append(table);
  section.append(wrapper);
  return section;
}

export function buildResult(doc, result) {
  const root = el(doc, "div", "job-result");
  const grids = el(doc, "div", "grids");
  for (const room of result.rooms || []) {
    grids.append(buildRoomGrid(doc, room, result.entries || []));
  }
  const side = el(doc, "aside", "summary");
  side.append(el(doc, "h4", "conflicts", `Conflicts: ${result.conflicts}`));
  side.append(el(doc, "h5", null, "Invalid courses"));
  const invalid = result.invalid_courses || [];
  if (invalid.length === 0) {
    side.append(el(doc, "p", "no-invalid", "None"));
  } else {
    const ul = el(doc, "ul", "invalid-courses");
    for (const course of invalid) ul.append(el(doc, "li", null, String(course)));
    side.append(ul);
  }
  root.append(grids, side);
  return root;
}
