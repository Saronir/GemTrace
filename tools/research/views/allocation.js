sections.allocation = {
  tab: "05  Allocation",
  title: "Where should the next rays go?",
  lead: "Start each design with two independent pilot renders. Spend the remaining paths uniformly, favour half the designs at random, or prioritize uncertain limits and close utility contests. Each method must spend the same number of rays.",
  filters: (p, d) => [
    ["family", "Design", cuts, cut],
    ...(d.replication
      ? [
          [
            "replicate",
            "Experiment",
            [
              ["primary", "First run"],
              ["repeat", "Independent repeat"],
            ],
            "primary",
          ],
        ]
      : []),
    ["method", "Inspect policy", ["uniform", "random", "adaptive"], "adaptive"],
    ["block", "Inspect block", Array.from({ length: p.blocks }, (_, i) => [i, i + 1]), 0],
  ],
  evidence:
    "This is a fixed-slate selection experiment. The two pilots and the final trace are pooled by path count before nonlinear scoring. Candidate priorities use training observations alone. The uniform baseline, random allocation and adaptive allocation have identical camera budgets, probe settings and numbers of measurements. The held-out values use independent scenes. Shared simulations are charged to every policy when comparing cost.",
  display(d) {
    const policies = ["uniform", "random", "adaptive"],
      rows = policies.map((m) => d.rows.find((q) => q.family === cut && q.method === m)),
      p = d.protocol.settings;
    const chart = (k, title, fn, hint) =>
      bars(
        title,
        rows.map((r) => ({
          label: n(r.method),
          v: r[k],
          lo: r[k + "_low"],
          hi: r[k + "_high"],
          color: r.method === "adaptive" ? "#b55a29" : null,
        })),
        fn,
        hint,
      );
    chart(
      "delta_score",
      "Held-out utility change",
      fmt,
      "Paired difference from uniform allocation. Higher is better.",
    );
    chart(
      "delta_pass",
      "Held-out pass-rate change",
      pct,
      "The same held-out scenarios are used within each block.",
    );
    const selected = rows.find((r) => r.method === pick("method"));
    result(
      rows,
      ["Policy", "Utility", "Pass rate", "Changed pick", "Training paths", "Render s", "95% utility change"],
      rows.map((r) => [
        n(r.method),
        fmt(r.score),
        pct(r.pass_rate),
        pct(r.changed),
        comma(r.train_paths),
        fmt(r.seconds, 2),
        interval(r, "delta_score"),
      ]),
      selected.method === "uniform"
        ? "Uniform allocation is the baseline. The other two policies redistribute half of the confirmation paths."
        : n(selected.method) +
            " changed the selected geometry in " +
            Math.round(selected.changed * p.blocks) +
            " of " +
            p.blocks +
            " blocks compared with uniform allocation. An interval spanning zero leaves the direction of an advantage unresolved.",
    );
    const w = d.blocks.find(
      (q) => q.family === cut && q.block === +pick("block") && q.method === pick("method"),
    );
    const geom = ["table", "crown", "pavilion", "culet", "lower-half", "girdle"].map((k) => w[k]);
    detail(
      "Selected geometry · " + n(w.method),
      "<p>Candidate " +
        (w.selected + 1) +
        " of " +
        p.count +
        " · training utility " +
        fmt(w.train_score) +
        " · held-out utility " +
        fmt(w.score) +
        "</p>" +
        chip(cut, geom) +
        '<p class="small">Each pilot spends ' +
        p.unit +
        " paths per pixel. The uniform confirmation adds " +
        2 * p.unit +
        ". A targeted confirmation adds " +
        p.unit +
        " or " +
        3 * p.unit +
        ". Every selected design is audited at " +
        p.audit +
        " paths per pixel over " +
        p.test +
        " held-out scenarios.</p>",
    );
  },
};
