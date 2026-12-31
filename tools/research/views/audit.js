sections.audit = {
  tab: "04  Audit",
  title: "What survives independent evaluation?",
  lead: "Panel A chooses one comparator from the locked union of training fronts and representatives. Panel B evaluates every locked geometry on fresh conditions. A negative utility gap means the training winner scored higher than the comparator on B.",
  filters: (p, d) => [
    ["family", "Design", cuts, cut],
    ["budget", "Training paths/pixel", d.levels, d.levels.at(-1)],
    ["block", "Inspect block", Array.from({ length: d.rows[0].blocks }, (_, i) => [i, i + 1]), 0],
  ],
  evidence:
    "Feasible hypervolume uses only the original training front members that pass all B scenarios. Retention also requires nondominance in the full locked union on B. Empty training fronts contribute zero volume and undefined retention. Each B reference was chosen using A alone. The result estimates a signed utility contrast, without a known optimum.",
  display(d) {
    const rows = methods.map((m) =>
      d.rows.find((q) => q.method === m && q.family === cut && q.spp === +pick("budget")),
    );
    const chart = (key, title, format, hint) =>
      bars(
        title,
        rows.map((r) => ({ label: n(r.method), v: r[key], lo: r[key + "_low"], hi: r[key + "_high"] })),
        format,
        hint,
      );
    chart(
      "gap",
      "Panel B · comparator minus selected",
      fmt,
      "Signed utility difference and 95% block interval.",
    );
    chart(
      "retention",
      "Surviving front members",
      pct,
      "Mean within-block fraction, excluding empty training fronts.",
    );
    result(
      rows,
      ["Method", "Utility", "Pass rate", "Signed gap", "95% interval", "Retained", "Audited HV"],
      rows.map((r) => [
        n(r.method),
        fmt(r.score),
        pct(r.pass_rate),
        fmt(r.gap),
        interval(r, "gap"),
        pct(r.retention),
        fmt(r.hv),
      ]),
      "The audit used " +
        d.protocol.settings.spp +
        " paths per pixel. Each panel contains " +
        d.protocol.settings.scenes +
        " independent physical scenarios per block. The plot below uses all locked designs from both training budgets.",
    );
    const deltas = methods.map((m) => d.delta.find((v) => v.family === cut && v.method === m));
    const summary =
      "<p>Effect of raising training from " +
      d.levels[0] +
      " to " +
      d.levels[1] +
      ' paths per pixel on the same test panel. Positive values favour the higher budget.</p><div class="scroll">' +
      table(
        ["Method", "Utility change", "95% interval", "Pass-rate change", "HV change"],
        deltas.map((r) => [n(r.method), fmt(r.score), interval(r, "score"), pct(r.pass_rate), fmt(r.hv)]),
      ) +
      "</div>";
    const block = +pick("block"),
      c = d.catalog.filter((v) => v.family === cut && v.block === block),
      ref = c.find((v) => v.reference),
      locked = d.blocks.filter((q) => q.family === cut && q.block === block && q.spp === +pick("budget"));
    detail(
      "Panel B · inspect a locked geometry",
      summary +
        '<div class="controls" id="dimensions"></div><div id="plot"></div><p class="small">Green points are feasible and nondominated in the locked union. Grey points are dominated or infeasible. The ring marks your selection. The projection uses two of the four objectives.</p><div id="selection"></div>',
    );
    function scatter() {
      const x = pick("horizontal"),
        y = pick("vertical"),
        focus = +pick("candidate");
      function scale(k, start, end) {
        const vals = c.map((q) => q[k]),
          a = Math.min(...vals),
          b = Math.max(...vals);
        return (q) => start + (end - start) * (b === a ? 0.5 : (q[k] - a) / (b - a));
      }
      const X = scale(x, 96, 650),
        Y = scale(y, 220, 32);
      let svg = '<svg viewBox="0 0 690 290" role="img" aria-label="Panel B objective projection">';
      for (let i = 0; i <= 4; i++) {
        const t = i / 4,
          px = 96 + 554 * t,
          py = 220 - 188 * t,
          tick = (k) => {
            const v = c.map((z) => z[k]);
            return fmt(Math.min(...v) + (Math.max(...v) - Math.min(...v)) * t, 4);
          };
        svg +=
          '<path stroke="#d5e2dc" d="M96 ' +
          py +
          " H650 M" +
          px +
          ' 32 V220"/><text x="84" y="' +
          (py + 4) +
          '" text-anchor="end">' +
          tick(y) +
          '</text><text x="' +
          px +
          '" y="244" text-anchor="middle">' +
          tick(x) +
          "</text>";
      }
      svg +=
        '<text x="368" y="274" text-anchor="middle">' +
        n(x) +
        '</text><text transform="translate(18 130) rotate(-90)" text-anchor="middle">' +
        n(y) +
        "</text>";
      for (const q of c)
        svg +=
          '<circle data-id="' +
          q.id +
          '" cx="' +
          X(q) +
          '" cy="' +
          Y(q) +
          '" r="5" fill="' +
          (q.on_front ? "#007966" : "#90a5a9") +
          '" style="cursor:pointer"><title>Design ' +
          q.id +
          " · utility " +
          fmt(q.score) +
          "</title></circle>";
      const q = c.find((v) => v.id === focus);
      svg +=
        '<circle fill="none" stroke="#b84b16" stroke-width="2" pointer-events="none" cx="' +
        X(q) +
        '" cy="' +
        Y(q) +
        '" r="9"/></svg>';
      $("plot").innerHTML = svg;
      $("plot")
        .querySelectorAll("[data-id]")
        .forEach(
          (e) =>
            (e.onclick = () => {
              $("candidate").value = e.dataset.id;
              scatter();
            }),
        );
      $("selection").innerHTML =
        "<p>Design " +
        q.id +
        " · " +
        (q.reference ? "Comparator chosen on A · " : "") +
        q.failures +
        " failures in " +
        q.n +
        " scenarios · utility " +
        fmt(q.score) +
        "</p>" +
        chip(cut, q.geometry) +
        '<div class="scroll">' +
        table(
          ["Design", "WLR", "Spread", "Fire", "Motion", "Utility"],
          c.map((v) => [
            v.id + (v.reference ? " · ref" : "") + (v.on_front ? " · front" : ""),
            ...["wlr", "spread", "fire", "motion", "score"].map((k) => fmt(v[k])),
          ]),
        ) +
        "</div>";
    }
    const metrics = ["wlr", "spread", "fire", "motion"];
    select("dimensions", "horizontal", "Horizontal", metrics, "wlr", scatter);
    select("dimensions", "vertical", "Vertical", metrics, "fire", scatter);
    select(
      "dimensions",
      "candidate",
      "Design",
      c.map((q) => [
        q.id,
        "#" +
          q.id +
          (q.reference ? " · comparator" : "") +
          locked
            .filter((w) => w.selected === q.id)
            .map((w) => " · " + n(w.method))
            .join(""),
      ]),
      ref.id,
      scatter,
    );
    scatter();
  },
};
