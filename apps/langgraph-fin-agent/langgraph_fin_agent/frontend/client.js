/* Tokens deliberately live only in this module's memory, never browser storage. */
let token = "";
export function researchErrorMessage(errors = []) {
  if (!errors.length) return "";
  const stages = errors.map((error) => `${error.stage}: ${error.code}`).join("; ");
  return errors.some((error) => error.code === "timeout")
    ? `Research timed out (${stages}). A timeout is not an investment conclusion. Retry after checking the server's research timeout settings and provider availability.`
    : `Research errors: ${stages}. Review the limitations before using this result.`;
}
// A newly created record may fall outside the currently loaded history page.
export function withSelected(items, selected) {
  return selected && !items.some((item) => item.id === selected.id)
    ? [...items, selected]
    : [...items];
}
export function setToken(value) {
  token = value.trim();
}
export async function request(
  path,
  { method = "GET", body, key, signal } = {},
) {
  const headers = { Authorization: `Bearer ${token}` };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (key) headers["Idempotency-Key"] = key;
  const timeout = AbortSignal.timeout(35000);
  const response = await fetch(path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: "omit",
    cache: "no-store",
    redirect: "error",
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  });
  if (!response.ok) {
    const message = response.status === 401
      ? "Workspace login rejected. Use the temporary login token printed by the currently running API server. Restarting the server changes this token. NVIDIA, FMP and Alpaca keys cannot be used here."
      : `Request failed (${response.status}).`;
    const error = new Error(
      `${message} Reference: ${response.headers.get("X-Request-ID") || "unavailable"}`,
    );
    error.status = response.status;
    throw error;
  }
  return response.json();
}
export const escape = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (ch) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        ch
      ],
  );
export const pathID = (value) => encodeURIComponent(value);
export const money = (value) =>
  value == null
    ? "Unavailable"
    : new Intl.NumberFormat("en-US", {
        style: "currency",
        currency: "USD",
        maximumFractionDigits: 2,
      }).format(Number(value));
export const number = (value) =>
  value == null
    ? "—"
    : new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(
        Number(value),
      );
export const date = (value) =>
  value ? new Date(value).toLocaleString() : "Unavailable";
export const label = (value) =>
  String(value || "")
    .replace(/_/g, " ")
    .replace(/ Agent$/, "");
export function status(value) {
  const color = /failed|rejected|expired|blocked/.test(value)
    ? "loss"
    : /complete|approved|filled|accept/.test(value)
      ? "gain"
      : /pending|unknown|running|queued|interrupt/.test(value)
        ? "warn"
        : "cyan";
  return `<span class="badge ${color}">${escape(label(value).toUpperCase())}</span>`;
}
export function json(value) {
  return `<pre>${escape(JSON.stringify(value, null, 2))}</pre>`;
}
export function empty(title, text = "") {
  return `<div class="empty"><strong>${escape(title)}</strong><p>${escape(text)}</p></div>`;
}
export function lineChart(records) {
  if (!records.length)
    return empty(
      "Your portfolio history starts here",
      "Capture a snapshot to record the current account equity.",
    );
  const values = records.map((r) => Number(r.equity)),
    min = Math.min(...values) * 0.99,
    max = Math.max(...values) * 1.01;
  const x = (i) => 52 + (i / Math.max(1, values.length - 1)) * 700;
  const y = (v) => 240 - ((v - min) / Math.max(1, max - min)) * 210;
  const points = values.map((v, i) => `${x(i)},${y(v)}`).join(" ");
  return `<svg class="chart" role="img" aria-label="Captured account equity" viewBox="0 0 780 280">${[0, 1, 2, 3].map((i) => `<line class="gridline" x1="50" x2="760" y1="${30 + i * 70}" y2="${30 + i * 70}"/><text x="2" y="${34 + i * 70}">${escape(number(max - (i * (max - min)) / 3))}</text>`).join("")}<polyline points="${points}" fill="none" stroke="#22d3ee" stroke-width="2"/>${values.map((v, i) => `<circle cx="${x(i)}" cy="${y(v)}" r="3" fill="#22d3ee"><title>${escape(date(records[i].captured_at))}: ${escape(money(v))}</title></circle>`).join("")}</svg>`;
}
export function candleChart(bars) {
  if (!bars?.length)
    return empty(
      "No price history available",
      "Load a symbol supported by the configured market provider.",
    );
  const rows = bars.slice(-28),
    lo = Math.min(...rows.map((r) => Number(r.low))),
    hi = Math.max(...rows.map((r) => Number(r.high)));
  const y = (v) => 240 - ((Number(v) - lo) / Math.max(0.01, hi - lo)) * 210;
  return `<svg class="chart" role="img" aria-label="Completed daily price bars" viewBox="0 0 780 280">${[0, 1, 2, 3].map((i) => `<line class="gridline" x1="20" x2="730" y1="${30 + i * 70}" y2="${30 + i * 70}"/><text x="736" y="${34 + i * 70}">${(hi - (i * (hi - lo)) / 3).toFixed(2)}</text>`).join("")}${rows
    .map((r, i) => {
      const x = 30 + (i * 690) / rows.length,
        c = Number(r.close) >= Number(r.open) ? "#2dd4bf" : "#fb7185";
      return `<g><title>${escape(date(r.timestamp))} · O ${escape(r.open)} H ${escape(r.high)} L ${escape(r.low)} C ${escape(r.close)}</title><line x1="${x}" x2="${x}" y1="${y(r.high)}" y2="${y(r.low)}" stroke="${c}"/><rect x="${x - 4}" width="8" y="${Math.min(y(r.open), y(r.close))}" height="${Math.max(2, Math.abs(y(r.open) - y(r.close)))}" fill="${c}"/></g>`;
    })
    .join("")}</svg>`;
}
