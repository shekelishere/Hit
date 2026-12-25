/* The loop dial. One turn of the ring is one full loop measured in time, with your stop at the top. */
const Dial = (() => {
  const C = 200, CY = 208, ROAD = 160, OUT = 140, IN = 78;
  const NS = "http://www.w3.org/2000/svg";
  const rad = (a) => (a * Math.PI) / 180;
  const xy = (r, a) => [C + r * Math.sin(rad(a)), CY - r * Math.cos(rad(a))];
  const at = (r, a) => xy(r, a).map((n) => n.toFixed(1)).join(" ");

  function el(name, attrs, parent, text) {
    const e = document.createElementNS(NS, name);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    parent?.append(e);
    return e;
  }

  const arc = (r, from, to) => {
    const sweep = to > from ? 1 : 0, large = Math.abs(to - from) > 180 ? 1 : 0;
    return `M${at(r, from)}A${r} ${r} 0 ${large} ${sweep} ${at(r, to)}`;
  };

  /* One orange segment: straight sides a constant gap apart, blunt corners. */
  function segment(from, to, gap) {
    const inset = (r) => (Math.asin(gap / 2 / r) * 180) / Math.PI;
    const deg = (length, r) => (length / r) * 57.3;
    const a = (r) => from + inset(r), b = (r) => to - inset(r), big = 13, small = 7;
    return `M${at(IN, a(IN) + deg(small, IN))}Q${at(IN, a(IN))} ${at(IN + small, a(IN + small))}`
      + `L${at(OUT - big, a(OUT - big))}Q${at(OUT, a(OUT))} ${at(OUT, a(OUT) + deg(big, OUT))}`
      + `A${OUT} ${OUT} 0 0 1 ${at(OUT, b(OUT) - deg(big, OUT))}Q${at(OUT, b(OUT))} ${at(OUT - big, b(OUT - big))}`
      + `L${at(IN + small, b(IN + small))}Q${at(IN, b(IN))} ${at(IN, b(IN) - deg(small, IN))}`
      + `A${IN} ${IN} 0 0 0 ${at(IN, a(IN) + deg(small, IN))}Z`;
  }

  /* A bus: a drop whose point shows the way it is driving. The number stays upright, and is set
     right to left like the sign on the bus, so the letter of 14א sits on the left. */
  function drop(parent, sign) {
    const r = sign.length > 2 ? 20 : 17, tip = r * 1.5, a = Math.acos(r / tip), x = r * Math.sin(a), y = -r * Math.cos(a);
    const g = el("g", {}, parent);
    el("path", { d: `M0 ${-tip}L${x} ${y}A${r} ${r} 0 1 1 ${-x} ${y}Z` }, g);
    el("text", { y: 6, "text-anchor": "middle", direction: "rtl" }, g, sign);
    return g;
  }

  function place(g, look, x, y, heading, scale = 1) {
    g.setAttribute("class", `bus ${look}`);
    g.setAttribute("transform", `translate(${x.toFixed(2)} ${y.toFixed(2)}) scale(${scale})`);
    g.firstChild.setAttribute("transform", `rotate(${heading.toFixed(1)})`);
  }

  /* Draws everything that only depends on the direction and the stop. Returns an `update` function. */
  function mount(svg, dir, stop) {
    svg.replaceChildren();
    const whole = dir.timeAt(dir.length), here = dir.timeAt(stop.d), s = dir.clockwise ? -1 : 1;
    const turn = (seconds) => (seconds / whole) * 360;
    const angleOf = (d) => s * turn(here - dir.timeAt(d));
    const count = Math.round(whole / 300), slice = 360 / count, startAngle = turn(here);

    const defs = el("defs", {}, svg);
    const wedge = el("path", {}, el("clipPath", { id: "dial-wait" }, defs));
    const cells = Array.from({ length: count }, (_, i) => segment(i * slice, (i + 1) * slice, 7));
    el("circle", { class: "rind", cx: C, cy: CY, r: OUT + 5 }, svg);
    const empty = el("g", { class: "empty" }, svg), full = el("g", { class: "full", "clip-path": "url(#dial-wait)" }, svg);
    cells.forEach((d, i) => {
      el("path", { d }, empty);
      el("path", { d }, full);
      for (const [turnBy, from, to] of [[-0.27, 102, 126], [-0.02, 88, 118], [0.25, 100, 129]]) {
        const a = (i + 0.5 + turnBy) * slice;
        el("path", { class: "pulp", d: `M${at(from, a)}L${at(to, a)}` }, full);
      }
    });
    el("circle", { class: "pith", cx: C, cy: CY, r: IN - 6 }, svg);

    const gap = 2.2;
    if (startAngle > gap * 2) el("path", { class: "road ahead", d: arc(ROAD, 0, s * (startAngle - gap)) }, svg);
    if (startAngle < 360 - gap * 2) el("path", { class: "road past", d: arc(ROAD, s * (startAngle + gap), s * 359.9) }, svg);
    dir.stops.forEach((p) => {
      if (p.index === stop.index || p.index === 0 || p.index === dir.stops.length - 1) return;
      const [x, y] = xy(ROAD, angleOf(p.d));
      el("circle", { class: p.index < stop.index ? "dot" : "dot past", cx: x.toFixed(1), cy: y.toFixed(1), r: 2.6 }, svg);
    });

    /* The label sits just past the gap, because buses waiting to leave are drawn on the gap itself. */
    if (stop.index !== 0) {
      const middle = (s * (startAngle + 28) + 720) % 360, low = middle > 95 && middle < 265;
      const r = ROAD + (low ? 33 : 22), half = 40;
      if (Math.min(middle, 360 - middle) > 48) {
        el("path", { id: "dial-start", d: low ? arc(r, middle + half, middle - half) : arc(r, middle - half, middle + half) }, defs);
        el("textPath", { href: "#dial-start", startOffset: "50%" }, el("text", { class: "start", "text-anchor": "middle" }, svg), "Weisgal Center");
      }
    }

    const buses = el("g", {}, svg), top = el("g", { class: "you", transform: `translate(${C} ${CY - ROAD})` }, svg);
    el("path", { class: "leaf", d: "M0 -8C-5 -30 -30 -44 -58 -38C-52 -14 -28 -3 0 -8Z", transform: dir.clockwise ? "scale(-1 1)" : "" }, top);
    el("path", { class: "vein", d: "M-5 -12C-16 -25 -32 -32 -47 -34", transform: dir.clockwise ? "scale(-1 1)" : "" }, top);
    el("circle", { r: 11 }, top);
    el("circle", { class: "pin", r: 4.5 }, top);
    el("text", { x: s * 9, y: -29, "text-anchor": s > 0 ? "start" : "end" }, top, "Your stop");

    const drawn = new Map();
    function update({ wait, solid, markers }) {
      const span = wait == null ? 0 : Math.min(359.9, turn(wait));
      wedge.setAttribute("d", span <= 0 ? "M0 0" : `M${C} ${CY}L${at(400, 0)}${[1, 2, 3, 4].map((q) => `L${at(400, (s * span * q) / 4)}`).join("")}Z`);
      full.classList.toggle("planned", !solid);
      const seen = new Set();
      for (const m of markers) {
        seen.add(m.id);
        if (!drawn.has(m.id)) drawn.set(m.id, drop(buses, dir.sign));
        const angle = m.atStart ? s * startAngle : angleOf(m.d);
        place(drawn.get(m.id), m.look, ...xy(ROAD, angle), angle - s * 90);
      }
      for (const [id, g] of drawn) if (!seen.has(id)) { g.remove(); drawn.delete(id); }
      const next = markers.find((m) => m.look === "next");
      if (next) buses.append(drawn.get(next.id));
    }
    return { update };
  }

  return { mount, el, drop, place };
})();
