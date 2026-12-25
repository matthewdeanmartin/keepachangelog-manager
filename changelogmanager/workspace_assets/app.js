import { provider } from "./provider.js";
const $ = (id) => document.getElementById(id);
const filters = [
  "category",
  "branch",
  "component",
  "release",
  "priority",
  "scope",
];
const dialog = document.querySelector("dialog");
let editable = false,
  targets = [],
  boardMode = false;
const editor = $("editor");
let editToken = "",
  approval = "",
  transition = "";
const priorities = ["urgent", "high", "normal", "low"];

function inScope(item, scope) {
  const closed = ["done", "wontfix"].includes(item.status);
  if (scope === "all") return true;
  if (scope === "archived") return item.archived;
  if (scope === "open") return !closed && !item.archived;
  if (scope === "closed") return closed;
  return !item.archived;
}
function age(created) {
  const date = Date.parse(created);
  if (!Number.isFinite(date) || date > Date.now()) return "Age unknown";
  const days = Math.floor((Date.now() - date) / 86400000);
  return days ? days + "d old" : "Today";
}
function renderBoard(tickets) {
  $("table").hidden = boardMode;
  $("lanes").hidden = !boardMode || !tickets.length;
  $("lanes").replaceChildren();
  if (!boardMode || !tickets.length) return;
  for (const rank of priorities) {
    const lane = el("div");
    const cards = tickets.filter(
      (ticket) =>
        (priorities.includes(ticket.priority) ? ticket.priority : "normal") ===
        rank,
    );
    lane.append(el("h3", label(rank) + " · " + cards.length));
    for (const ticket of cards) {
      const card = el("button");
      card.append(
        el(
          "small",
          [basename(ticket.repo), ticket.component].filter(Boolean).join(" / "),
        ),
        el("strong", ticket.title),
        el(
          "small",
          label(ticket.status) +
            (ticket.archived ? " · Archived" : "") +
            " · " +
            age(ticket.created),
        ),
      );
      card.title = ticket.path;
      card.onclick = () => openTicket(ticket.path);
      lane.append(card);
    }
    if (!cards.length) lane.append(el("small", "No tickets on this page"));
    $("lanes").append(lane);
  }
}
function switchMode(board) {
  if (board === boardMode) return;
  boardMode = board;
  $("board").setAttribute("aria-pressed", String(board));
  $("list").setAttribute("aria-pressed", String(!board));
  if (board && !$("scope").value && !["done", "wontfix"].includes(state.status))
    $("scope").value = "open";
  menus();
  search();
}
$("board").onclick = () => switchMode(true);
$("list").onclick = () => switchMode(false);

let revision = 0;
function invalidate() {
  revision++;
  approval = "";
  $("review").hidden = true;
  $("edit-error").textContent = "";
}
function setupEditor(title) {
  editToken = "";
  transition = "";
  editor.querySelector("h2").textContent = title;
  $("draft").hidden = true;
  $("create-fields").hidden = true;
  $("changes").hidden = false;
  $("set-status").value = $("set-priority").value = "";
  invalidate();
  if (dialog.open) dialog.close();
  editor.showModal();
}
function editError(error) {
  $("edit-error").textContent = error.message || "Unable to edit this ticket.";
}
async function begin(payload) {
  try {
    const version = revision;
    const draft = await provider.ticket(payload);
    if (!editor.open || version !== revision) return;
    editToken = draft.token;
    $("destination").textContent = draft.branch + " · " + draft.path;
    $("create-fields").hidden = true;
    $("draft").hidden = false;
    $("source").value = draft.text;
    if (transition) {
      $("changes").hidden = true;
      await preview();
    } else $("source").focus();
  } catch (error) {
    editError(error);
  }
}
async function preview() {
  invalidate();
  const version = revision;
  $("preview").disabled = true;
  try {
    const data = await provider.ticket({
      action: "preview",
      token: editToken,
      text: $("source").value,
      priority: $("set-priority").value,
      status: $("set-status").value,
      transition,
    });
    if (!editor.open || revision !== version) return;
    approval = data.approval;
    $("diff").replaceChildren(
      ...data.diff.split("\n").map((line) => {
        const span = el("span", line + "\n");
        span.className = line.startsWith("+")
          ? "plus"
          : line.startsWith("-")
            ? "minus"
            : "";
        return span;
      }),
    );
    $("review").hidden = false;
    $("review").scrollIntoView({ block: "start" });
    if (!provider.demo) $("write").focus({ preventScroll: true });
  } catch (error) {
    editError(error);
  } finally {
    $("preview").disabled = false;
  }
}
$("new").onclick = () => {
  setupEditor("New ticket");
  $("create-fields").hidden = false;
  $("summary").value = "";
  $("target").replaceChildren(
    new Option("Select a destination", ""),
    ...targets.map(
      (t) =>
        new Option(
          [t.folder, t.component, t.branch].filter(Boolean).join(" · "),
          t.folder,
        ),
    ),
  );
  const matching = targets.filter(
    (t) =>
      (!state.repo || state.repo === t.repo) &&
      (!$("component").value || $("component").value === t.component),
  );
  if (matching.length === 1) $("target").value = matching[0].folder;
  if (!targets.length)
    $("edit-error").textContent =
      "No scanned checkout. Register a repository, scan and refresh.";
  $("target").focus();
};
$("start").onclick = () => {
  if (!$("target").value || !$("summary").value.trim()) {
    $("edit-error").textContent = "Select a ticket folder and enter a title.";
    return;
  }
  invalidate();
  begin({
    action: "new",
    folder: $("target").value,
    title: $("summary").value,
  });
};
for (const action of ["edit", "archive", "reopen"]) {
  $(action).onclick = () => {
    setupEditor(label(action) + " ticket");
    transition = action === "edit" ? "" : action;
    begin({ action: "open", path: selected });
  };
}
$("write").onclick = async () => {
  if (provider.demo) return;
  $("write").disabled = true;
  try {
    await provider.ticket({ action: "save", token: editToken, approval });
    editor.close();
    await refresh();
    $("stamp").textContent =
      "Saved locally · " +
      $("destination")
        .textContent.split(/[/\\\\]/)
        .at(-1);
  } catch (error) {
    editError(error);
  } finally {
    $("write").disabled = false;
  }
};
$("preview").onclick = preview;
$("changes").oninput = invalidate;
editor.onkeydown = (event) => {
  if (
    event.ctrlKey &&
    event.key === "Enter" &&
    editToken &&
    !$("preview").disabled
  ) {
    event.preventDefault();
    preview();
  }
};
dialog.onkeydown = (event) => {
  if (event.key === "e" && !$("edit").hidden) {
    event.preventDefault();
    $("edit").click();
  }
};

const state = { repo: "", status: "", offset: 0 };
let groups = [],
  size = 60,
  generation = 0,
  timer,
  selected;
const label = (value) =>
  value ? value[0].toUpperCase() + value.slice(1).replaceAll("-", " ") : "";
for (const [field, options] of [
  [
    "status",
    ["proposed", "accepted", "in-progress", "blocked", "done", "wontfix"],
  ],
  ["priority", priorities],
]) {
  $("set-" + field).replaceChildren(
    new Option("From Markdown", ""),
    ...options.map((value) => new Option(label(value), value)),
  );
}
const basename = (path) => path.split(/[\\/]/).pop();
const el = (tag, text) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
};
const get = provider.query;
let views = new Map();
function criteria() {
  const values = {
    q: $("q").value.trim(),
    repo: state.repo,
    status: state.status,
  };
  for (const key of filters) values[key] = $(key).value;
  return Object.fromEntries(
    Object.entries(values).filter(([, value]) => value),
  );
}
function activeView(name) {
  $("views").value = name;
  $("forget").hidden = provider.demo || !name;
}
async function loadViews(name = "") {
  views = new Map(Object.entries(await provider.views()));
  $("views").replaceChildren(
    new Option(provider.demo ? "Sample views" : "Saved views", ""),
    ...Array.from(views.keys(), (key) => new Option(key, key)),
  );
  activeView(views.has(name) ? name : "");
}
async function changeView(action, name, values) {
  if (provider.demo) return;
  try {
    await provider.changeView({ action, name, filters: values });
    await loadViews(action === "save" ? name : "");
    $("name-view").hidden = true;
    $("error").textContent = "";
  } catch (error) {
    $("error").textContent = error.message;
  }
}
$("save").onclick = () => {
  $("name-view").hidden = false;
  $("view-name").value = "";
  $("view-name").focus();
};
$("cancel").onclick = () => {
  $("name-view").hidden = true;
};
$("name-view").onsubmit = (event) => {
  event.preventDefault();
  changeView("save", $("view-name").value.trim(), criteria());
};
$("forget").onclick = () => {
  const name = $("views").value;
  if (name && confirm('Delete saved view "' + name + '"?'))
    changeView("remove", name, views.get(name));
};
$("views").onchange = () => {
  const name = $("views").value;
  activeView(name);
  const values = views.get(name) || {};
  state.repo = values.repo || "";
  state.status = values.status || "";
  $("q").value = values.q || "";
  $("name-view").hidden = true;
  populate(values);
  menus();
  search();
};
function failed(error) {
  $("error").textContent = error.message || "Cannot read the index.";
  $("count").textContent = "Unavailable";
}
function menu(id, key, all) {
  const nav = $(id);
  nav.replaceChildren();
  const counts = new Map([["", 0]]);
  for (const item of groups) {
    if (!inScope(item, $("scope").value)) continue;
    counts.set("", counts.get("") + item.total);
    counts.set(item[key], (counts.get(item[key]) || 0) + item.total);
  }
  if (!counts.has(state[key])) counts.set(state[key], 0);
  const names = new Set();
  for (const [value, count] of counts) {
    const button = el("button");
    let name = !value ? all : key === "status" ? label(value) : basename(value);
    if (key === "repo" && names.has(name)) name = value;
    names.add(name);
    button.append(el("span", name), el("small", count.toLocaleString()));
    button.title = value || all;
    button.setAttribute("aria-pressed", String(state[key] === value));
    button.onclick = () => {
      state[key] = value;
      menu(id, key, all);
      search();
    };
    nav.append(button);
  }
}
function menus() {
  menu("statuses", "status", "All tickets");
  menu("repos", "repo", "All repositories");
}
async function openTicket(path) {
  try {
    const data = await get({ path });
    selected = data.path;
    const closed = ["done", "wontfix"].includes(data.status);
    $("edit").hidden = !editable || !!data.archived;
    $("archive").hidden = !editable || !closed || !!data.archived;
    $("reopen").hidden = !editable || !closed;
    $("number").textContent = data.task_id;
    $("title").textContent = data.title;
    $("fields").replaceChildren();
    for (const [name, value] of Object.entries({
      Status: label(data.status) + (data.archived ? " · Archived" : ""),
      Priority: label(data.priority) || "Normal",
      Created: data.created,
      History: data.history?.split(" | ").join("\n"),
      Branch: data.branch,
      Assignees: data.assignees.join(", "),
      Labels: data.labels.join(", "),
      Milestone: data.milestone,
      Tracker: data.tracker,
      "KATL ID": data.stable_id,
      File: path,
      Warnings: data.lint.join(" · "),
    })) {
      if (value) $("fields").append(el("dt", name), el("dd", value));
    }
    $("body").textContent = data.body.trim() || "No description yet.";
    $("copy").textContent = "Copy ticket path";
    dialog.showModal();
  } catch (error) {
    failed(error);
  }
}
function renderRow(ticket) {
  const row = el("tr");
  const title = el("td"),
    repo = el("td"),
    status = el("td");
  title.append(
    el("button", ticket.title),
    el(
      "small",
      [
        ticket.task_id,
        ticket.archived ? "Archived" : "",
        ticket.priority ? label(ticket.priority) : "",
      ]
        .filter(Boolean)
        .join(" · "),
    ),
  );
  repo.append(
    el("span", basename(ticket.repo)),
    el("small", [ticket.component, ticket.branch].filter(Boolean).join(" / ")),
  );
  repo.title = ticket.repo;
  const badge = el("span", label(ticket.status));
  badge.className = "badge " + ticket.status.replace(/[^a-z-]/g, "");
  status.append(badge);
  const category = el("td", label(ticket.category));
  if (ticket.release) category.append(el("small", ticket.release));
  row.append(title, repo, category, status);
  row.onclick = () => openTicket(ticket.path);
  return row;
}
async function search(offset = 0) {
  const sequence = ++generation;
  state.offset = offset;
  $("error").textContent = "";
  $("location").textContent = state.repo
    ? basename(state.repo)
    : "All repositories";
  $("location").title = state.repo || "";
  $("heading").textContent =
    label(state.status) ||
    ($("scope").value && $("scope").value !== "all"
      ? label($("scope").value) + " tickets"
      : "All tickets");
  $("prev").disabled = $("next").disabled = true;
  const params = criteria();
  const saved = views.get($("views").value);
  if (
    !saved ||
    ["q", "repo", "status", ...filters].some(
      (key) => saved[key] !== params[key],
    )
  )
    activeView("");
  params.offset = offset;
  if (boardMode) params.board = "1";
  try {
    const result = await get(params);
    if (sequence !== generation) return;
    size = result.size;
    $("rows").replaceChildren(
      ...(boardMode ? [] : result.tickets.map(renderRow)),
    );
    renderBoard(result.tickets);
    $("empty").hidden = !!result.matches;
    $("count").textContent = result.matches
      ? offset +
        1 +
        "–" +
        (offset + result.tickets.length) +
        " of " +
        result.matches.toLocaleString() +
        " tickets"
      : "0 tickets";
    $("prev").disabled = offset === 0;
    $("next").disabled = offset + size >= result.matches;
  } catch (error) {
    if (sequence === generation) {
      $("rows").replaceChildren();
      $("lanes").replaceChildren();
      $("empty").hidden = true;
      failed(error);
    }
  }
}
function populate(criteriaValues) {
  for (const key of filters) {
    const current = criteriaValues[key] || "";
    if (key === "scope") {
      $(key).value = current;
      continue;
    }
    const values = [
      ...new Set(groups.map((g) => g[key]).filter(Boolean)),
    ].sort();
    $(key).replaceChildren(
      new Option(
        "All " +
          {
            release: "target releases",
            priority: "priorities",
            branch: "branches",
            category: "categories",
            component: "components",
          }[key],
        "",
      ),
      ...values.map((value) => new Option(value, value)),
    );
    if (current && !values.includes(current))
      $(key).add(new Option(current + " (unavailable)", current));
    $(key).value = current;
  }
}
async function refresh() {
  $("refresh").disabled = true;
  try {
    const snapshot = await get({ summary: 1 });
    groups = snapshot.groups;
    editable = snapshot.editable;
    targets = snapshot.targets;
    $("new").hidden = !editable;
    document.querySelector(".local").textContent = provider.demo
      ? "●  Demo · Sample data"
      : editable
        ? "●  Local editing enabled"
        : "●  Local index · Read only";
    menus();
    populate(criteria());
    $("stamp").textContent = provider.demo
      ? "Sample workspace"
      : groups.length
        ? "Scanned " +
          new Date(
            groups
              .map((g) => g.scanned_at)
              .sort()
              .at(-1),
          ).toLocaleString()
        : "No indexed tickets in registered roots";
    await search();
    await loadViews($("views").value);
  } catch (error) {
    failed(error);
  } finally {
    $("refresh").disabled = false;
  }
}
$("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText(selected);
    $("copy").textContent = "Copied";
  } catch {
    $("copy").textContent = "Select the file path above to copy it";
  }
};
$("refresh").onclick = refresh;
$("prev").onclick = () => search(Math.max(0, state.offset - size));
$("next").onclick = () => search(state.offset + size);
$("reset").onclick = () => {
  activeView("");
  $("name-view").hidden = true;
  state.repo = state.status = $("q").value = "";
  for (const name of filters) $(name).value = "";
  menus();
  search();
};
$("q").oninput = () => {
  clearTimeout(timer);
  timer = setTimeout(() => search(), 180);
};
for (const name of filters)
  $(name).onchange = () => {
    menus();
    search();
  };
document.addEventListener("keydown", (event) => {
  if (
    event.key === "/" &&
    !dialog.open &&
    !$("editor").open &&
    !document.activeElement.matches("input")
  ) {
    event.preventDefault();
    $("q").focus();
  }
});

if (provider.demo) {
  document.title = "KATL Explorer · Interactive demo";
  $("demo-banner").hidden = false;
  editor.addEventListener("close", () => {
    invalidate();
    editToken = "";
    $("source").value = $("summary").value = "";
    $("diff").replaceChildren();
  });
  $("save").hidden = $("write").hidden = $("copy").hidden = true;
  $("refresh").title = "Restore the initial demo view";
  $("refresh").textContent = "Reset demo";
  $("refresh").onclick = () => location.reload();
  $("new").textContent = "+ Draft ticket";
  $("edit").textContent = "Preview edit";
  $("archive").textContent = "Preview archive";
  $("reopen").textContent = "Preview reopening";
  editor.querySelector(".eyebrow").textContent = "Demo · Preview only";
  $("review").querySelector("p").textContent =
    "Preview only. Close to discard this draft. Sample data never changes.";
  $("empty").querySelector("p").textContent =
    "Clear the filters or try another sample view.";
  document.querySelector("footer span").textContent =
    "Try a sample view or open a ticket to preview a Markdown diff.";
}
refresh();
