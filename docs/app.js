"use strict";

const DEMO = document.documentElement.dataset.mode === "demo";
const $ = (id) => document.getElementById(id);
const brl = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const dayLabel = (day) => day.split("-").reverse().join("/");
let state = { configured: false, connected: false, items: [] };

/* ---------- acesso aos dados: servidor local ou demonstração ---------- */

async function serverRequest(path, body) {
  const options = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Cotator": "1" },
    body: JSON.stringify(body),
  };
  const response = await fetch(path, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Algo deu errado.");
  return result;
}

const demo = (() => {
  const today = new Date();
  const day = (ago) => {
    const d = new Date(today.getFullYear(), today.getMonth(), today.getDate() - ago);
    return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map((n) => String(n).padStart(2, "0")).join("-");
  };
  const history = (steps) => Array.from({ length: 60 }, (_, i) => [day(59 - i), steps[Math.floor(i * steps.length / 60)]]);
  const make = (n, title, steps, stock, status, competition, min_price) => ({
    id: `MLB000000000${n}`, title, price: steps.at(-1), stock, status, permalink: "",
    has_variations: false, competition, min_price, history: history(steps),
  });
  const items = [
    make(1, "Caneca de cerâmica 350 ml (exemplo)", [44.9, 42.9, 39.9, 42.9], 18, "active", { status: "winning", price_to_win: 42.9 }, 34),
    make(2, "Luminária de mesa articulada (exemplo)", [119.9, 129.9, 124.9, 129.9], 7, "active", { status: "competing", price_to_win: 121.9 }, 110),
    make(3, "Suporte para notebook em alumínio (exemplo)", [99.9, 94.9, 89.9], 2, "active", { status: "competing", price_to_win: 79.9 }, 85),
    make(4, "Organizador de cabos, kit com 10 (exemplo)", [24.9, 27.9, 29.9], 54, "active", null, null),
    make(5, "Garrafa térmica 500 ml (exemplo)", [74.9, 69.9, 79.9], 0, "paused", null, 60),
  ];
  const snapshot = () => structuredClone({ configured: true, connected: true, items });
  return async (path, body) => {
    if (body === undefined || path === "/api/sync") return snapshot();
    const [, id, minimum] = path.match(/^\/api\/items\/(\w+)(\/minimum)?$/);
    const item = items.find((i) => i.id === id);
    if (minimum) {
      item.min_price = body.min_price;
      return snapshot();
    }
    if (body.price !== undefined) {
      if (item.min_price && body.price < item.min_price) throw new Error("O preço está abaixo do mínimo que você definiu.");
      item.price = body.price;
      item.history.at(-1)[1] = body.price;
      if (item.competition) item.competition.status = body.price <= item.competition.price_to_win ? "winning" : "competing";
    }
    if (body.stock !== undefined) {
      item.stock = body.stock;
      item.status = body.stock ? "active" : "paused";
    }
    if (body.status === "active" && !item.stock) throw new Error("Informe o estoque para reativar o anúncio.");
    if (body.status) item.status = body.status;
    return snapshot();
  };
})();

const request = DEMO ? demo : serverRequest;

/* ---------- regras ---------- */

function notes(item) {
  const list = [];
  const c = item.competition;
  if (item.stock === 0) list.push(["bad", "✕ Sem estoque"]);
  else if (item.stock <= 3) list.push(["warn", `! Estoque baixo: ${item.stock}`]);
  if (item.min_price && item.price < item.min_price) list.push(["bad", "✕ Abaixo do seu preço mínimo"]);
  if (c?.status === "winning") list.push(["good", "✓ Ganhando no catálogo"]);
  if (c?.status === "sharing_first_place") list.push(["good", "✓ Dividindo o primeiro lugar no catálogo"]);
  if (c?.status === "competing") {
    const target = c.price_to_win;
    if (!target) list.push(["warn", "! Perdendo no catálogo"]);
    else if (item.min_price && target < item.min_price) list.push(["warn", `! Perdendo no catálogo. Para ganhar: ${brl.format(target)}, abaixo do seu mínimo`]);
    else list.push(["warn", `! Perdendo no catálogo. Para ganhar: ${brl.format(target)}`]);
  }
  if (c?.status === "listed") list.push(["warn", "! No catálogo, mas sem competir"]);
  if (item.history.length > 1) {
    const average = item.history.reduce((sum, [, p]) => sum + p, 0) / item.history.length;
    const diff = Math.round((item.price / average - 1) * 100);
    list.push(["muted", diff === 0 ? "Preço igual à média do histórico" : `Preço ${Math.abs(diff)}% ${diff > 0 ? "acima" : "abaixo"} da média do histórico`]);
  }
  return list;
}
const needsAttention = (item) => notes(item).some(([kind]) => kind === "bad" || kind === "warn");

/* ---------- interface ---------- */

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

function chart(item) {
  const box = el("div", { className: "chart" });
  const points = item.history;
  if (points.length < 2) {
    box.append(el("p", { className: "muted", textContent: "O gráfico aparece a partir do segundo dia de histórico." }));
    return box;
  }
  const prices = points.map(([, p]) => p);
  const low = Math.min(...prices), high = Math.max(...prices), range = high - low || 1;
  const times = points.map(([d]) => Date.parse(d));
  const x = (i) => (times[i] - times[0]) / (times.at(-1) - times[0]) * 100;
  const y = (p) => high === low ? 50 : 92 - (p - low) / range * 84;
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 100 100");
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `Preço de ${brl.format(low)} a ${brl.format(high)}`);
  // O preço vale até a próxima leitura, por isso a linha é em degraus.
  const path = points.flatMap(([, p], i) => i ? [`${x(i)},${y(prices[i - 1])}`, `${x(i)},${y(p)}`] : [`0,${y(p)}`]);
  const line = document.createElementNS(ns, "polyline");
  line.setAttribute("points", path.join(" "));
  svg.append(line);

  const caption = el("p", { className: "muted", textContent: `Seu preço: mínimo ${brl.format(low)}, máximo ${brl.format(high)}` });
  const tip = el("div", { className: "tip", hidden: true });
  const cursor = el("div", { className: "cursor", hidden: true });
  svg.addEventListener("pointermove", (event) => {
    const rect = svg.getBoundingClientRect();
    const at = (event.clientX - rect.left) / rect.width * 100;
    let i = 0;
    points.forEach((_, n) => { if (Math.abs(x(n) - at) < Math.abs(x(i) - at)) i = n; });
    tip.textContent = `${dayLabel(points[i][0])}: ${brl.format(prices[i])}`;
    tip.style.left = `${Math.min(80, Math.max(20, x(i)))}%`;
    cursor.style.left = `${x(i)}%`;
    tip.hidden = cursor.hidden = false;
  });
  svg.addEventListener("pointerleave", () => { tip.hidden = cursor.hidden = true; });

  const changes = points.filter(([, p], i) => !i || p !== prices[i - 1]).reverse();
  const table = el("table", {}, el("tr", {}, el("th", { textContent: "Desde" }), el("th", { textContent: "Preço" })),
    ...changes.map(([d, p]) => el("tr", {}, el("td", { textContent: dayLabel(d) }), el("td", { textContent: brl.format(p) }))));
  box.append(caption, svg, cursor, tip,
    el("p", { className: "muted", textContent: `${dayLabel(points[0][0])} a ${dayLabel(points.at(-1)[0])}` }),
    el("details", {}, el("summary", { textContent: "Ver mudanças de preço" }), el("div", { className: "scroll" }, table)));
  return box;
}

function field(label, name, value, step) {
  return el("label", {}, label, el("input", { name, type: "number", min: name === "stock" ? "0" : "0.01", step, value: value ?? "", required: name !== "min_price", disabled: value === undefined }));
}

function card(item) {
  const title = el("h2", { textContent: item.title });
  const status = { active: "Ativo", paused: "Pausado", closed: "Encerrado", under_review: "Em revisão" }[item.status] || item.status;
  const meta = el("p", { className: "muted", textContent: `${status} · ${item.stock} em estoque · ${item.id}` });
  if (/^https:\/\//.test(item.permalink)) meta.append(" · ", el("a", { href: item.permalink, target: "_blank", rel: "noreferrer", textContent: "Ver anúncio" }));
  const info = el("div", {}, title, el("p", { className: "price", textContent: item.price == null ? "Sem preço" : brl.format(item.price) }), meta,
    el("ul", { className: "notes" }, ...notes(item).map(([kind, text]) => el("li", { className: kind, textContent: text }))));

  const form = el("form", {});
  const editable = ["active", "paused"].includes(item.status);
  if (editable && !item.has_variations) form.append(field("Preço (R$)", "price", item.price, "0.01"), field("Estoque", "stock", item.stock, "1"));
  form.append(field("Preço mínimo (R$)", "min_price", item.min_price, "0.01"), el("button", { className: "button", textContent: "Salvar" }));
  if (editable) {
    const next = item.status === "active" ? "paused" : "active";
    form.append(el("button", {
      type: "button", className: "quiet", textContent: next === "paused" ? "Pausar anúncio" : "Reativar anúncio",
      onclick: () => run(form, () => request(`/api/items/${item.id}`, { status: next }), next === "paused" ? "Anúncio pausado." : "Anúncio reativado."),
    }));
  }
  if (item.has_variations) form.append(el("p", { className: "muted", textContent: "Preço e estoque deste anúncio têm variações e devem ser editados no Mercado Livre." }));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const read = (name) => form.elements[name]?.value ? Number(form.elements[name].value) : null;
    const changes = {};
    if (form.elements.price && read("price") !== item.price) changes.price = read("price");
    if (form.elements.stock && read("stock") !== item.stock) changes.stock = read("stock");
    const minimum = read("min_price");
    if (!Object.keys(changes).length && minimum === (item.min_price ?? null)) return say("Nenhuma alteração para salvar.");
    if (changes.price && !DEMO && !confirm(`Alterar o preço de "${item.title}" para ${brl.format(changes.price)}?`)) return;
    run(form, async () => {
      let result;
      if (minimum !== (item.min_price ?? null)) result = await request(`/api/items/${item.id}/minimum`, { min_price: minimum });
      if (Object.keys(changes).length) result = await request(`/api/items/${item.id}`, changes);
      return result;
    }, "Alterações salvas.");
  });
  return el("article", { className: "item" }, info, chart(item), form);
}

function say(text, error = false) {
  $("message").textContent = text;
  $("message").className = error ? "error" : "";
}

async function run(scope, action, success) {
  const buttons = [...(scope.matches("button") ? [scope] : scope.querySelectorAll("button"))];
  buttons.forEach((b) => { b.disabled = true; });
  say("Aguarde…");
  try {
    state = await action();
    render();
    say(state.warning || success, Boolean(state.warning));
  } catch (error) {
    say(error.message, true);
  } finally {
    buttons.forEach((b) => { b.disabled = false; });
  }
}

function render() {
  $("demo-note").hidden = !DEMO;
  $("connect").hidden = DEMO || state.connected || !state.configured;
  $("sync").hidden = !state.connected;
  $("disconnect").hidden = DEMO || !state.connected;
  const count = (test) => state.items.filter(test).length;
  $("summary").replaceChildren(...[
    [state.items.length, "anúncios"],
    [count((i) => ["winning", "sharing_first_place"].includes(i.competition?.status)), "ganhando no catálogo"],
    [count(needsAttention), "precisam de atenção"],
  ].map(([n, label]) => el("p", {}, el("strong", { textContent: n }), label)));

  const text = $("search").value.trim().toLowerCase(), filter = $("filter").value;
  const shown = state.items.filter((i) => (`${i.title} ${i.id}`).toLowerCase().includes(text)
    && (filter === "all" || (filter === "attention" ? needsAttention(i) : i.status === filter)));
  let empty = "Nenhum anúncio corresponde à busca.";
  if (!state.items.length) {
    if (!state.configured) empty = "Preencha ML_CLIENT_ID e ML_CLIENT_SECRET no arquivo .env e reinicie o Cotator.";
    else if (!state.connected) empty = "Conecte sua conta para ver seus anúncios.";
    else empty = "Sincronize para carregar seus anúncios.";
  }
  $("items").replaceChildren(...(shown.length ? shown.map(card) : [el("p", { className: "empty muted", textContent: empty })]));
}

$("search").addEventListener("input", render);
$("filter").addEventListener("change", render);
$("sync").addEventListener("click", () => run($("sync"), () => request("/api/sync", {}), "Anúncios sincronizados."));
$("disconnect").addEventListener("click", () => {
  if (confirm("Desconectar e apagar os dados e o histórico guardados neste computador?")) run($("disconnect"), () => request("/api/disconnect", {}), "Conta desconectada.");
});
request("/api/state").then((result) => { state = result; render(); }, (error) => say(error.message, true));
