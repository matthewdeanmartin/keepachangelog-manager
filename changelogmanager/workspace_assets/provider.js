// Only the loopback server ships this provider.
const token =
  location.hash.slice(1) || sessionStorage.getItem("katl-session") || "";
history.replaceState(null, "", "/");
sessionStorage.setItem("katl-session", token);

async function request(url, payload) {
  const response = await fetch(url, {
    method: payload ? "POST" : "GET",
    body: payload ? JSON.stringify(payload) : undefined,
    headers: { "X-KATL-Session": token, "Content-Type": "application/json" },
  });
  if (!response.ok) throw Error(await response.text());
  return response.json();
}

export const provider = {
  demo: false,
  query: (params) => request("/api?" + new URLSearchParams(params)),
  views: () => request("/views"),
  changeView: (payload) => request("/views", payload),
  ticket: (payload) => request("/tickets", payload),
};
