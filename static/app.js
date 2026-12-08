/* ---- letters that jump on hover ---- */
document.querySelectorAll(".jump").forEach(function (el) {
  var text = el.textContent;
  el.setAttribute("aria-label", text);
  el.textContent = "";
  Array.from(text).forEach(function (ch) {
    var s = document.createElement("span");
    s.setAttribute("aria-hidden", "true");
    s.textContent = ch === " " ? "\u00a0" : ch;
    el.appendChild(s);
  });
});

/* ---- settings + address helpers ---- */
var ENGINES = {
  ddg: "https://html.duckduckgo.com/html/?q=",
  bing: "https://www.bing.com/search?q=",
  brave: "https://search.brave.com/search?q="
};
function store(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) {} return null; }
function engineUrl() { return ENGINES[store("evade.engine")] || ENGINES.ddg; }
function toUrl(q) {
  q = q.trim();
  if (/^https?:\/\//i.test(q)) return q;
  if (!/\s/.test(q) && q.indexOf(".") > 0 && !/\.$/.test(q)) return "https://" + q;
  return engineUrl() + encodeURIComponent(q);
}
function proxied(u) { return "/go?url=" + encodeURIComponent(u); }

/* ---- home search ---- */
(function () {
  var f = document.getElementById("homeSearch");
  if (!f) return;
  f.addEventListener("submit", function (e) {
    e.preventDefault();
    var q = document.getElementById("q").value.trim();
    if (q) location.href = "/browser?q=" + encodeURIComponent(q);
  });
})();

/* ---- browser page ---- */
(function () {
  var view = document.getElementById("view");
  if (!view) return;
  var addr = document.getElementById("addr"), empty = document.getElementById("empty");
  function open(u) {
    empty.style.display = "none";
    view.style.display = "block";
    addr.value = u;
    view.src = proxied(u);
  }
  document.getElementById("bar").addEventListener("submit", function (e) {
    e.preventDefault();
    if (addr.value.trim()) open(toUrl(addr.value));
  });
  function w(fn) { return function () { try { fn(view.contentWindow); } catch (e) {} }; }
  document.getElementById("back").addEventListener("click", w(function (c) { c.history.back(); }));
  document.getElementById("fwd").addEventListener("click", w(function (c) { c.history.forward(); }));
  document.getElementById("reload").addEventListener("click", w(function (c) { c.location.reload(); }));
  view.addEventListener("load", function () {
    try {
      var l = view.contentWindow.location;
      if (l.pathname === "/go") {
        var p = new URLSearchParams(l.search);
        var u = p.get("url") || p.get("__action");
        if (u) addr.value = u;
      }
    } catch (e) {}
  });
  var p = new URLSearchParams(location.search);
  if (p.get("url")) open(p.get("url"));
  else if (p.get("q")) open(toUrl(p.get("q")));
  else addr.focus();
})();

/* ---- settings page ---- */
(function () {
  var eng = document.getElementById("engine"), th = document.getElementById("theme");
  if (!eng || !th) return;
  eng.value = store("evade.engine") || "ddg";
  th.value = store("evade.theme") || "dark";
  eng.addEventListener("change", function () { store("evade.engine", eng.value); });
  th.addEventListener("change", function () {
    store("evade.theme", th.value);
    document.documentElement.dataset.theme = th.value;
  });
})();

/* ---- snake (games page) ---- */
(function () {
  var c = document.getElementById("snake");
  if (!c) return;
  var x = c.getContext("2d"), N = 20, S = c.width / N, scoreEl = document.getElementById("score");
  var s, d, n, f, over;
  function food() { return { x: Math.floor(Math.random() * N), y: Math.floor(Math.random() * N) }; }
  function reset() { s = [{ x: 10, y: 10 }]; d = { x: 1, y: 0 }; n = d; f = food(); over = false; scoreEl.textContent = 0; }
  function step() {
    if (over) return;
    d = n;
    var h = { x: (s[0].x + d.x + N) % N, y: (s[0].y + d.y + N) % N };
    if (s.some(function (p) { return p.x === h.x && p.y === h.y; })) { over = true; return; }
    s.unshift(h);
    if (h.x === f.x && h.y === f.y) { f = food(); scoreEl.textContent = s.length - 1; } else s.pop();
  }
  function draw() {
    var cs = getComputedStyle(document.documentElement);
    var fg = cs.getPropertyValue("--fg").trim(), bg = cs.getPropertyValue("--bg").trim();
    x.fillStyle = bg; x.fillRect(0, 0, c.width, c.height);
    x.fillStyle = fg;
    s.forEach(function (p) { x.fillRect(p.x * S + 1, p.y * S + 1, S - 2, S - 2); });
    x.strokeStyle = fg; x.strokeRect(f.x * S + 4, f.y * S + 4, S - 8, S - 8);
    if (over) { x.font = "bold 18px sans-serif"; x.textAlign = "center"; x.fillText("Game over - press an arrow key", c.width / 2, c.height / 2); }
  }
  var keys = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0], w: [0, -1], s: [0, 1], a: [-1, 0], d: [1, 0] };
  addEventListener("keydown", function (e) {
    var k = keys[e.key];
    if (!k) return;
    e.preventDefault();
    if (over) reset();
    if (k[0] !== -d.x || k[1] !== -d.y) n = { x: k[0], y: k[1] };
  });
  reset();
  setInterval(function () { step(); draw(); }, 110);
})();
