// Small helpers shared by all screens.

/** Build a DOM element: h("button", {class: "x", onclick: f}, "text", child, [more]) */
export function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (k === "key") el.dataset.key = v;
    else if (k === "style" && typeof v === "object") for (const [p, x] of Object.entries(v)) el.style.setProperty(p, x);
    else if (k in el && k !== "list" && k !== "form" && typeof v !== "string") el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  add(el, children);
  return el;
}

function add(el, children) {
  for (const c of children) {
    if (c === null || c === undefined || c === false) continue;
    if (Array.isArray(c)) add(el, c);
    else el.append(c instanceof Node ? c : document.createTextNode(c));
  }
}

/** Replace what is in `root`, keeping the cursor in the field it was in. */
export function show(root, ...children) {
  const active = document.activeElement;
  const key = active && root.contains(active) ? active.dataset.key : null;
  const top = root.scrollTop;
  root.replaceChildren();
  add(root, children);
  root.scrollTop = top;
  if (key) {
    const again = root.querySelector(`[data-key="${CSS.escape(key)}"]`);
    if (again) {
      again.focus({ preventScroll: true });
      if (again.tagName === "INPUT" && again.type !== "range") again.select?.();
    }
  }
}

const SVG = "http://www.w3.org/2000/svg";
export function s(tag, props, ...children) {
  const el = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(props || {})) if (v !== null && v !== undefined && v !== false) el.setAttribute(k, v);
  add(el, children);
  return el;
}

/** Seconds as m:ss */
export function clock(sec) {
  if (sec === null || sec === undefined) return "–";
  const t = Math.round(sec);
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
}

/** A range of times or counts; one number is never shown on its own when there are several runs. */
export function range(r, f = clock) {
  if (!r) return "–";
  const a = f(r.low), b = f(r.high);
  return a === b ? a : `${a} to ${b}`;
}

/** The plan is drawn on a canvas, which does not wait for fonts by itself. */
export const fonts = () => Promise.all(["500 12px 'Barlow Semi Condensed'", "600 12px 'Barlow Semi Condensed'", "600 12px Barlow"].map((f) => document.fonts.load(f, "Aé"))).catch(() => {});

export const whole = (n) => Math.round(n).toLocaleString("en-GB");
export const hour = (t) => `${Math.floor(t + 1e-6)}:${String(Math.round((t - Math.floor(t + 1e-6)) * 60) % 60).padStart(2, "0")}`;
export const plural = (n, one, many = one + "s") => `${whole(n)} ${n === 1 ? one : many}`;
export const copy = (o) => JSON.parse(JSON.stringify(o));
export const clamp = (v, a, b) => Math.min(Math.max(v, a), b);

let counter = 0;
export const newId = (prefix) => `${prefix}${Date.now().toString(36)}${(counter++).toString(36)}${Math.floor(Math.random() * 1296).toString(36)}`;

export async function api(method, path, body) {
  let res;
  try {
    res = await fetch(path, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body ? JSON.stringify(body) : undefined });
  } catch {
    throw Object.assign(new Error("ClowdSafe is not running. Start it again with start.sh, then reload this page."), { status: 0 });
  }
  if (!res.ok) {
    let text = `Something went wrong (${res.status}).`;
    try { text = (await res.json()).detail || text; } catch { /* keep the general text */ }
    throw Object.assign(new Error(text), { status: res.status });
  }
  return res;
}
export const get = async (path) => (await api("GET", path)).json();
export const post = async (path, body) => (await api("POST", path, body)).json();

let noteTimer;
export function note(text, kind = "info") {
  const box = document.getElementById("note");
  box.textContent = text;
  box.className = `note ${kind} on`;
  clearTimeout(noteTimer);
  noteTimer = setTimeout(() => box.classList.remove("on"), kind === "error" ? 9000 : 4000);
}

/** Ask before something that cannot be undone. Resolves to true or false. */
export function ask(title, text, yes) {
  return new Promise((done) => {
    const d = h("dialog", { class: "ask", "aria-labelledby": "ask-title" },
      h("h2", { id: "ask-title" }, title), h("p", {}, text),
      h("div", { class: "row end" },
        h("button", { onclick: () => d.close("no") }, "Keep it"),
        h("button", { class: "danger", onclick: () => d.close("yes") }, yes)));
    d.addEventListener("close", () => { d.remove(); done(d.returnValue === "yes"); });
    document.body.append(d);
    d.showModal();
  });
}
