/* Our own street map. Streets are in metres from the north-west corner and scale with the view;
   names, stops and buses are drawn in pixels, so they stay the same size at every zoom. */
const StreetMap = (() => {
  const { el, drop, place } = Dial;
  const NEAREST = 1.4, CLOSE = 0.42; // pixels per metre
  const calm = matchMedia("(prefers-reduced-motion: reduce)");

  /* `on.stop` hears about tapped stops, `on.view` about which of the preset views is showing. */
  function mount(sheet, svg, data, on) {
    const metres = (p) => [(p.lon - data.west) * data.perLon, (data.north - p.lat) * data.perLat];

    const defs = el("defs", {}, svg);
    const trees = el("pattern", { id: "map-trees", width: 8, height: 8, patternUnits: "userSpaceOnUse" }, defs);
    for (const [cx, cy] of [[2, 2], [6, 6]]) el("circle", { cx, cy, r: 1.4 }, trees);

    const ground = el("g", { class: "ground" }, svg);
    for (const name of ["field", "town", "campus", "park", "orchard"]) el("path", { class: `land ${name}`, d: data.land[name] }, ground);
    el("path", { class: "land", fill: "url(#map-trees)", d: data.land.orchard }, ground);
    for (const name of ["minor", "middle", "rail", "major"]) el("path", { class: `street ${name}`, d: data.roads[name] }, ground);
    const casing = el("path", { class: "line casing" }, ground), line = el("path", { class: "line" }, ground);

    const over = el("g", {}, svg);
    const [arrows, names, dots, buses, you] = ["arrows", "names", "stops", "buses", "you"].map((c) => el("g", { class: c }, over));
    el("path", { class: "leaf", d: "M0 -8C-5 -30 -30 -44 -58 -38C-52 -14 -28 -3 0 -8Z" }, you);
    el("circle", { r: 11 }, you);
    el("circle", { class: "pin", r: 4.5 }, you);

    const self = el("g", { class: "me", visibility: "hidden" }, over);
    el("circle", { r: 8 }, self);
    el("text", { x: 13, y: 4.5 }, self).textContent = "You";

    let me = null;
    let size = { w: 1, h: 1 }, view = { x: data.width / 2, y: data.height / 2, k: 0.1 };
    let mode = "loop", dir = null, stop = null, picked = null, lead = null, spots = [], stopDots = [], drawnAt = 0, frame = 0, naming = 0, namedAt = null;
    const drawn = new Map();

    const smallest = () => Math.max(size.w / data.width, size.h / data.height);
    function keepInside(v) {
      const k = Math.min(NEAREST, Math.max(smallest(), v.k)), halfW = size.w / 2 / k, halfH = size.h / 2 / k;
      const inside = (n, half, whole) => (half * 2 >= whole ? whole / 2 : Math.min(whole - half, Math.max(half, n)));
      return { k, x: inside(v.x, halfW, data.width), y: inside(v.y, halfH, data.height) };
    }

    function frameOf(points) {
      const xs = points.map((p) => p[0]), ys = points.map((p) => p[1]), pad = Math.min(56, size.w * 0.09);
      const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
      const k = Math.min((size.w - 2 * pad) / Math.max(1, x1 - x0), (size.h - 2 * pad) / Math.max(1, y1 - y0), 0.6);
      return keepInside({ k, x: (x0 + x1) / 2, y: (y0 + y1) / 2 });
    }

    function wanted() {
      if (mode === "loop") return frameOf(dir.pts.map(metres));
      if (mode === "bus" && lead != null) {
        const between = dir.pts.filter((p) => p.d >= lead && p.d <= stop.d).map(metres);
        return frameOf([metres(Engine.pointAt(dir, lead)), ...between, metres(stop)]);
      }
      if (mode === "stop") {
        const [x, y] = metres(stop), [mx, my] = me ? metres(me) : [x, y];
        if (me && Math.hypot(mx - x, my - y) < 3000) {
          const both = frameOf([[x, y], [mx, my]]);
          return keepInside({ ...both, k: Math.min(both.k, CLOSE) });
        }
        return keepInside({ x, y, k: CLOSE });
      }
      return null;
    }

    /* Label placement: a name is treated as a row of small circles. Each name tries a few spots, never
       covers another name or leaves the view, and stays clear of the route if it can. */
    function placeNames() {
      const { k } = view, left = view.x * k - size.w / 2, top = view.y * k - size.h / 2;
      const at = (p) => metres(p).map((n) => n * k);
      const [sx, sy] = at(stop), leaf = [[sx - 9, sy - 11, 8], [sx - 20, sy - 18, 9], [sx - 31, sy - 22, 7], [sx, sy, 8]];
      const taken = [...leaf, ...dir.stops.filter(() => k > 0.2).map((s) => [...at(s), 5])], road = [];
      for (let d = 0; d <= dir.length; d += 8 / k) {
        const [x, y] = at(Engine.pointAt(dir, d));
        if (x > left - 9 && x < left + size.w + 9 && y > top - 9 && y < top + size.h + 9) road.push([x, y, 4]);
      }
      const hits = (circles, others) => circles.filter(([x, y, r]) => others.some(([a, b, q]) => (x - a) ** 2 + (y - b) ** 2 < (r + q) ** 2)).length;
      const hidden = ([x, y]) => x < left + 6 || x > left + size.w - 6 || y < top + 9 || y > top + size.h - 9 || (x < left + 62 && y > top + size.h - 114);
      names.replaceChildren();
      namedAt = view;

      function put(text, className, height, perLetter, places, strict) {
        const long = text.length * perLetter;
        let best = null;
        for (const [x, y, anchor = "middle", angle = 0] of places) {
          const a = (angle * Math.PI) / 180, from = { start: 0, middle: -long / 2, end: -long }[anchor], circles = [];
          for (let s = from; s <= from + long; s += height * 0.8) circles.push([x + s * Math.cos(a), y + s * Math.sin(a), height / 2 + 1]);
          if (circles.some(hidden) || hits(circles, taken)) continue;
          const cost = hits(circles, road);
          if (!best || cost < best.cost) best = { x, y, anchor, angle, circles, cost };
          if (!cost) break;
        }
        if (!best || (strict && best.cost)) return;
        taken.push(...best.circles);
        el("text", { class: className, "text-anchor": best.anchor, transform: `translate(${best.x.toFixed(1)} ${best.y.toFixed(1)}) rotate(${best.angle})`, dy: "0.35em" }, names, text);
      }
      const around = ([x, y], gap) => [
        [x + gap, y, "start"], [x - gap, y, "end"], [x, y - gap - 5], [x, y + gap + 6],
        [x + gap, y - gap - 2, "start"], [x - gap, y - gap - 2, "end"], [x + gap, y + gap + 3, "start"], [x - gap, y + gap + 3, "end"],
      ];
      const close = k > 0.3; // close up, every stop carries its own name
      for (const s of spots) if (s.exact || !close) put(s.name, "spot", 14, 6.7, s.exact ? [at(s), ...around(at(s), 14)] : around(at(s), 11));
      if (close) for (const s of dir.stops.slice(0, -1)) put(s.en.split("/")[0], "stop-name", 13, 6.3, around(at(s), 12));
      for (const [mx, my, angle, rank, en, he] of data.labels) {
        if (rank && k < 0.15) continue;
        const a = (angle * Math.PI) / 180, beside = (n) => [mx * k - n * Math.sin(a), my * k + n * Math.cos(a), "middle", angle];
        put(en || he, rank ? "road-name small" : "road-name", 12, rank ? 5.7 : 6.3, [beside(0), beside(-13), beside(13)], true);
      }
    }

    /* Everything whose place in pixels depends on the zoom. Panning only moves the group. */
    function rescale(k) {
      drawnAt = k;
      namedAt = null;
      names.replaceChildren();
      trees.setAttribute("patternTransform", `scale(${1 / k})`);
      svg.dataset.zoom = k < 0.09 ? "far" : k < 0.3 ? "middle" : "near";
      const r = k < 0.09 ? 2.4 : k < 0.3 ? 3.4 : 5.5;
      dots.replaceChildren();
      stopDots = dir.stops.slice(0, -1).map((s) => {
        const [x, y] = metres(s).map((n) => n * k);
        el("circle", { cx: x.toFixed(1), cy: y.toFixed(1), r: s === picked ? r + 4 : r, class: s === picked ? "picked" : "" }, dots);
        return { s, x, y };
      });
      arrows.replaceChildren();
      for (let d = 60 / k; d < dir.length; d += 120 / k) {
        const p = Engine.pointAt(dir, d), [x, y] = metres(p).map((n) => n * k);
        el("path", { d: "M-3.2 2L0 -2.2L3.2 2", transform: `translate(${x.toFixed(1)} ${y.toFixed(1)}) rotate(${p.heading.toFixed(0)})` }, arrows);
      }
      const [x, y] = metres(stop).map((n) => n * k);
      you.setAttribute("transform", `translate(${x.toFixed(1)} ${y.toFixed(1)}) scale(.62)`);
      placeMe();
      placeBuses();
    }

    function placeMe() {
      self.setAttribute("visibility", me ? "visible" : "hidden");
      if (me) self.setAttribute("transform", `translate(${metres(me).map((n) => (n * view.k).toFixed(1)).join(" ")})`);
    }

    let markers = [];
    function placeBuses() {
      const seen = new Set();
      for (const m of markers) {
        seen.add(m.id);
        if (!drawn.has(m.id)) drawn.set(m.id, drop(buses, dir.sign));
        const p = Engine.pointAt(dir, m.d), [x, y] = metres(p).map((n) => n * view.k);
        place(drawn.get(m.id), m.look, x, y, p.heading, 0.82);
        if (m.look === "next") buses.append(drawn.get(m.id));
      }
      for (const [id, g] of drawn) if (!seen.has(id)) { g.remove(); drawn.delete(id); }
    }

    function paint() {
      const { x, y, k } = view, tx = size.w / 2 - x * k, ty = size.h / 2 - y * k;
      ground.setAttribute("transform", `translate(${tx} ${ty}) scale(${k})`);
      over.setAttribute("transform", `translate(${tx} ${ty})`);
      if (drawnAt !== k) rescale(k);
      if (namedAt === view) return;
      clearTimeout(naming); // names wait until the map holds still
      naming = setTimeout(placeNames, 90);
    }

    function fly(to) {
      cancelAnimationFrame(frame);
      if (!to) return;
      const from = view, began = performance.now();
      const far = Math.abs(Math.log(to.k / from.k)) > 0.01 || Math.hypot(to.x - from.x, to.y - from.y) * to.k > 1;
      if (!far || calm.matches || document.hidden) { view = to; paint(); return; }
      const step = (t) => {
        const u = Math.min(1, Math.max(0, (t - began) / 320)), e = 1 - (1 - u) ** 3;
        const k = from.k * (to.k / from.k) ** e;
        /* Move the centre in step with the scale, so the zoom heads straight for its target. */
        const f = Math.abs(to.k - from.k) < 1e-6 ? e : (1 / from.k - 1 / k) / (1 / from.k - 1 / to.k);
        view = u === 1 ? to : { k, x: from.x + (to.x - from.x) * f, y: from.y + (to.y - from.y) * f };
        paint();
        if (u < 1) frame = requestAnimationFrame(step);
      };
      frame = requestAnimationFrame(step);
    }

    function setMode(next) {
      mode = next;
      on.view(mode);
      fly(wanted());
    }

    /* The rider takes over: stop following anything. */
    function free() {
      cancelAnimationFrame(frame);
      if (mode === null) return;
      mode = null;
      on.view(null);
    }

    function zoomBy(factor, at = [size.w / 2, size.h / 2], smooth = true) {
      free();
      const k = Math.min(NEAREST, Math.max(smallest(), view.k * factor)), [px, py] = [at[0] - size.w / 2, at[1] - size.h / 2];
      const to = keepInside({ k, x: view.x + px / view.k - px / k, y: view.y + py / view.k - py / k });
      if (smooth) fly(to); else { view = to; paint(); }
    }

    function pan(dx, dy, smooth) {
      free();
      const to = keepInside({ ...view, x: view.x - dx / view.k, y: view.y - dy / view.k });
      if (smooth) fly(to); else { view = to; paint(); }
    }

    function stopAt([px, py]) {
      const x = px - size.w / 2 + view.x * view.k, y = py - size.h / 2 + view.y * view.k;
      let best = null;
      for (const c of stopDots) {
        const away = Math.hypot(c.x - x, c.y - y);
        if (away < 24 && (!best || away < best.away)) best = { s: c.s, away };
      }
      return best?.s ?? null;
    }

    const fingers = new Map();
    let moved = 0;
    const local = (e) => { const b = svg.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
    const middle = () => { const p = [...fingers.values()]; return [0, 1].map((i) => p.reduce((s, q) => s + q[i], 0) / p.length); };
    const spread = () => { const [a, b] = [...fingers.values()]; return b ? Math.hypot(a[0] - b[0], a[1] - b[1]) : 0; };

    svg.addEventListener("pointerdown", (e) => {
      if (e.button) return;
      if (!fingers.size) moved = 0;
      fingers.set(e.pointerId, local(e));
    });
    svg.addEventListener("pointermove", (e) => {
      if (!fingers.has(e.pointerId)) return;
      const before = middle(), wide = spread();
      fingers.set(e.pointerId, local(e));
      const after = middle(), dx = after[0] - before[0], dy = after[1] - before[1];
      moved += Math.hypot(dx, dy) + Math.abs(spread() - wide);
      if (moved < 5) return;
      if (!svg.hasPointerCapture(e.pointerId)) svg.setPointerCapture(e.pointerId);
      sheet.classList.add("dragging");
      pan(dx, dy, false);
      if (wide && spread()) zoomBy(spread() / wide, after, false);
    });
    const lift = (e) => {
      if (!fingers.delete(e.pointerId)) return;
      if (!fingers.size) sheet.classList.remove("dragging");
      if (e.type === "pointerup" && moved < 5 && !fingers.size) on.stop(stopAt(local(e)));
    };
    svg.addEventListener("pointerup", lift);
    svg.addEventListener("pointercancel", lift);
    svg.addEventListener("dblclick", (e) => zoomBy(2, local(e)));
    svg.addEventListener("wheel", (e) => {
      if (!e.ctrlKey && !e.metaKey) return; // a plain wheel keeps scrolling the page
      e.preventDefault();
      zoomBy(Math.exp(-e.deltaY / 180), local(e), false);
    }, { passive: false });
    sheet.addEventListener("keydown", (e) => {
      if (e.target !== sheet || e.altKey || e.ctrlKey || e.metaKey) return;
      const go = { ArrowLeft: [70, 0], ArrowRight: [-70, 0], ArrowUp: [0, 70], ArrowDown: [0, -70] }[e.key];
      if (go) pan(...go, true);
      else if (e.key === "+" || e.key === "=") zoomBy(1.6);
      else if (e.key === "-") zoomBy(1 / 1.6);
      else return;
      e.preventDefault();
    });

    new ResizeObserver(() => {
      const w = sheet.clientWidth, h = sheet.clientHeight;
      if (!w || !h || !dir || (w === size.w && h === size.h)) return;
      size = { w, h };
      svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
      view = wanted() ?? keepInside(view);
      drawnAt = 0;
      paint();
    }).observe(sheet);

    return {
      setMode,
      zoomBy,
      /* A new direction or stop. `named` are the places worth writing on the map. */
      show(nextDir, nextStop, named) {
        const turned = nextDir !== dir;
        [dir, stop, spots, picked, lead, markers] = [nextDir, nextStop, named, null, null, []];
        if (turned) {
          for (const g of drawn.values()) g.remove();
          drawn.clear();
          const d = `M${dir.pts.map((p) => metres(p).map((n) => n.toFixed(1)).join(" ")).join("L")}`;
          line.setAttribute("d", d);
          casing.setAttribute("d", d);
        }
        if (mode === "bus") mode = "loop";
        on.view(mode);
        size = { w: sheet.clientWidth || 1, h: sheet.clientHeight || 1 };
        svg.setAttribute("viewBox", `0 0 ${size.w} ${size.h}`);
        drawnAt = 0;
        const to = wanted();
        if (turned || !to) { view = to ?? keepInside(view); paint(); } else { paint(); fly(to); }
      },
      /* Where the rider is, or null. */
      here(spot) {
        me = spot;
        placeMe();
      },
      pick(next) {
        if (picked === next) return;
        picked = next;
        drawnAt = 0;
        paint();
      },
      /* Buses moved. `at` is how far round the loop the bus you are waiting for is, or null. */
      move(next, at) {
        markers = next;
        lead = at;
        placeBuses();
        if (mode === "bus") { if (lead == null) setMode("loop"); else fly(wanted()); }
      },
    };
  }

  return { mount };
})();
