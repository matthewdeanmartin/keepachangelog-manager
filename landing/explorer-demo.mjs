// Read-only fixtures for the static Explorer. Draft text stays in the editor.
const projects = [
  ["atlas", "routing", "main", "3.2.0"],
  ["atlas", "fares", "main", "3.2.0"],
  ["commuter-ios", "app", "release/2.8", "2.8.0"],
  ["departure-boards", "display", "main", "1.9.0"],
  ["station-guide", "docs", "main", "1.4.1"],
].map(([name, component, branch, release]) => {
  const repo = "/sample/" + name;
  const folder = repo + (name === "atlas" ? "/" + component : "") + "/tickets";
  return { repo, component, branch, release, folder };
});
const date = (days) =>
  new Date(Date.now() - days * 86400000).toISOString().slice(0, 10);
const rows = [
  [
    0,
    "Respect station closures in route suggestions",
    "blocked",
    "urgent",
    "fixed",
    9,
    "The last train still appears when its destination is closed. Waiting on the updated overnight service feed.",
  ],
  [
    1,
    "Cap contactless fares across midnight",
    "in-progress",
    "high",
    "fixed",
    6,
    "Keep the daily cap tied to the service day. Check a transfer at 00:05 and a second journey after 04:00.",
  ],
  [
    2,
    "Keep the last journey available offline",
    "accepted",
    "high",
    "added",
    12,
    "Cache the last itinerary on the device. Show the timetable timestamp when the connection drops in a tunnel.",
  ],
  [
    3,
    "Announce platform changes on the concourse",
    "in-progress",
    "high",
    "added",
    5,
    "Refresh platform numbers on every display. Highlight the new platform for two minutes.",
  ],
  [
    4,
    "Publish the accessible transfers guide",
    "proposed",
    "normal",
    "added",
    3,
    "Map step-free transfers at Central and Riverside. Include the lift opening hours.",
  ],
  [
    0,
    "Avoid transfers shorter than walking time",
    "done",
    "high",
    "fixed",
    16,
    "Include walking time across platforms when ranking transfers.",
  ],
  [
    1,
    "Explain weekend fare discounts",
    "accepted",
    "low",
    "changed",
    17,
    "Return a short discount explanation on the fare breakdown.",
  ],
  [
    2,
    "Make the departure countdown readable in large type",
    "in-progress",
    "normal",
    "fixed",
    8,
    "Test larger text sizes with long station names and a boarding alert.",
  ],
  [
    3,
    "Replace stale arrivals after reconnecting",
    "blocked",
    "urgent",
    "fixed",
    2,
    "The platform board displays a cached train twice after reconnecting. Waiting for a reproducible device trace.",
  ],
  [
    4,
    "Update bicycle carriage rules",
    "done",
    "normal",
    "changed",
    14,
    "Include peak-hour exceptions and folding bicycle guidance.",
  ],
  [
    0,
    "Expose wheelchair-friendly route options",
    "accepted",
    "normal",
    "added",
    19,
    "Allow a rider to exclude stairs and stations with reported lift outages.",
  ],
  [
    1,
    "Add fixtures for split-ticket refunds",
    "proposed",
    "normal",
    "test",
    7,
    "Cover outbound-only refunds and a cancellation on the second leg.",
  ],
  [
    2,
    "Remove the old journey sharing sheet",
    "done",
    "low",
    "removed",
    21,
    "The native sharing menu now handles accessible journey summaries.",
  ],
  [
    3,
    "Measure board refresh time",
    "proposed",
    "low",
    "chore",
    11,
    "Collect timing samples on the oldest supported station display.",
  ],
  [
    4,
    "Translate station aliases in search examples",
    "blocked",
    "normal",
    "changed",
    6,
    "Awaiting review of the bilingual station list.",
  ],
  [
    0,
    "Retire the winter timetable",
    "done",
    "normal",
    "removed",
    50,
    "Keep a copy of the last seasonal schedule for support.",
    true,
  ],
  [
    2,
    "Support animated station backgrounds",
    "wontfix",
    "low",
    "changed",
    39,
    "Testing showed reduced readability in daylight.",
    true,
  ],
  [
    1,
    "Correct duplicate transfer charges",
    "done",
    "urgent",
    "fixed",
    31,
    "One transfer now counts as a single journey.",
    true,
  ],
];

const tickets = rows.map(
  (
    [project, title, status, priority, category, days, body, archived = false],
    i,
  ) => {
    const info = projects[project];
    const num = String(i + 1).padStart(4, "0");
    const task_id =
      num + "-" + title.toLowerCase().split(" ").slice(0, 4).join("-");
    const created = date(days);
    const history = [created + " created proposed"];
    if (status !== "proposed")
      history.push(date(days - 1) + " status proposed → " + status);
    if (archived) history.push(date(2) + " archived " + status);
    return {
      ...info,
      title,
      status,
      priority,
      category,
      created,
      task_id,
      body,
      archived,
      path: info.folder + "/" + task_id + ".md",
      milestone: info.release,
      stable_id: "63c7615f-eafe-4bcf-8338-201a1a35" + num,
      history: history.join(" | "),
      lint: [],
      labels: [info.component, category],
      assignees: [["Maya", "Noah", "Alex", "Sam"][i % 4]],
    };
  },
);
const ranks = ["urgent", "high", "normal", "low"];
const views = {
  "Release blockers": { status: "blocked", priority: "urgent", scope: "open" },
  "Atlas · 3.2.0": { repo: projects[0].repo, release: "3.2.0", scope: "open" },
  "Mobile · next release": { repo: projects[2].repo, scope: "open" },
  "Archived work": { scope: "archived" },
};

function query(params) {
  if (params.summary)
    return {
      groups: tickets.map((t) => ({ ...t, total: 1 })),
      targets: projects,
      editable: true,
    };
  if (params.path) {
    const ticket = tickets.find((t) => t.path === params.path);
    if (!ticket) throw Error("Unknown sample ticket");
    return ticket;
  }
  const results = tickets.filter((t) => {
    const closed = ["done", "wontfix"].includes(t.status);
    const matches = {
      current: !t.archived,
      all: true,
      closed,
      open: !closed && !t.archived,
      archived: t.archived,
    };
    if (!matches[params.scope || "current"]) return false;
    if (
      [
        "repo",
        "component",
        "status",
        "priority",
        "branch",
        "category",
        "release",
      ].some((k) => params[k] && t[k] !== params[k])
    )
      return false;
    return [t.title, t.body, t.path, t.stable_id, ...t.labels, ...t.assignees]
      .join(" ")
      .toLowerCase()
      .includes((params.q || "").toLowerCase());
  });
  if (params.board)
    results.sort(
      (a, b) =>
        ranks.indexOf(a.priority) - ranks.indexOf(b.priority) ||
        a.created.localeCompare(b.created),
    );
  const offset = Number(params.offset) || 0;
  const size = 10;
  return {
    tickets: results.slice(offset, offset + size),
    matches: results.length,
    size,
  };
}

function markdown(t) {
  return [
    "# " + t.task_id + " — " + t.title,
    "",
    "- **Category:** " + t.category,
    "- **Status:** " + t.status,
    "- **Priority:** " + t.priority,
    "- **Milestone:** " + t.release,
    "- **Created:** " + t.created,
    ...(t.stable_id
      ? [
          "- **KATL-ID:** " + t.stable_id,
          "- **Assignees:** " + t.assignees.join(", "),
          "- **Labels:** " + t.labels.join(", "),
          "- **KATL-History:** " + t.history,
        ]
      : []),
    ...(t.archived ? ["- **KATL-Archived:** " + date(2)] : []),
    "",
    "---",
    "",
    t.body,
  ].join("\n");
}

function preview({ token, text, status, priority, transition }) {
  const original = token === "draft" ? "" : markdown(query({ path: token }));
  const lines = text.split("\n");
  const set = (name, value) => {
    const divider = lines.indexOf("---");
    const prefix = "- **" + name + ":** ";
    const index = lines.findIndex(
      (line, i) => (divider < 0 || i < divider) && line.startsWith(prefix),
    );
    if (index >= 0) lines.splice(index, 1, ...(value ? [prefix + value] : []));
    else if (value) lines.splice(1, 0, prefix + value);
  };
  if (status) set("Status", status);
  if (priority) set("Priority", priority);
  if (transition === "archive") set("KATL-Archived", date(0));
  if (transition === "reopen") {
    set("KATL-Archived", "");
    set("Status", "accepted");
  }
  const before = original ? original.split("\n") : [];
  let start = 0,
    tail = 0;
  while (start < before.length && before[start] === lines[start]) start++;
  while (
    tail < Math.min(before.length, lines.length) - start &&
    before.at(-1 - tail) === lines.at(-1 - tail)
  )
    tail++;
  if (start === lines.length && start === before.length)
    throw Error("Change the Markdown, status or priority to see a preview.");
  const diff = [
    ...before.slice(0, start).map((s) => " " + s),
    ...before.slice(start, before.length - tail).map((s) => "-" + s),
    ...lines.slice(start, lines.length - tail).map((s) => "+" + s),
    ...lines.slice(lines.length - tail).map((s) => " " + s),
  ].join("\n");
  return { diff };
}

function ticket(input) {
  if (input.action === "preview") return preview(input);
  if (input.action === "open") {
    const t = query({ path: input.path });
    return { path: t.path, branch: t.branch, token: t.path, text: markdown(t) };
  }
  if (input.action === "new") {
    const target = projects.find((p) => p.folder === input.folder);
    if (!target) throw Error("Choose a sample folder.");
    return {
      token: "draft",
      path: target.folder + "/draft.md",
      branch: target.branch,
      text: markdown({
        ...target,
        task_id: "draft",
        title: input.title,
        status: "proposed",
        priority: "normal",
        category: "added",
        created: date(0),
        body: "",
      }),
    };
  }
  throw Error("Demo mode cannot save changes.");
}
export const provider = {
  demo: true,
  query: (params) => structuredClone(query(params)),
  views: () => structuredClone(views),
  ticket,
};
