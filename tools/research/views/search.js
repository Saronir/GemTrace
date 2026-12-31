sections.search = {
  tab: "03  Searches",
  title: "Does the optimizer choose a different cut?",
  lead: "Every pair of searches uses the same scene panel and proposal count. NSGA-II starts from the same population and can follow a different path after selection.",
  filters: (p, d) => [
    ["family", "Design", cuts, cut],
    ["method", "Inspect method", methods, "nsga2"],
    ["block", "Inspect block", Array.from({ length: p.blocks }, (_, i) => [i, i + 1]), 0],
  ],
  evidence:
    "A geometry counts as shared only if all its physical parameters match. Overlap is intersection size divided by union size. A pair of empty feasible fronts has undefined overlap and is omitted from that mean. Training scores do not provide an independent assessment.",
  display(d) {
    const p = d.protocol.settings,
      rows = methods.map((m) => d.rows.find((r) => r.family === cut && r.method === m));
    bars(
      "Different training winner",
      rows.map((q) => ({ label: n(q.method), v: q.changed, lo: q.changed_low, hi: q.changed_high })),
      pct,
      "Each block compares " + p.levels.join(" and ") + " paths per pixel.",
    );
    bars(
      "Overlap of feasible Pareto fronts",
      rows.map((q) => ({
        label: n(q.method),
        v: q.front_overlap,
        lo: q.front_overlap_low,
        hi: q.front_overlap_high,
        color: "#ba643b",
      })),
      pct,
      "A 100% overlap means identical sets of designs.",
    );
    const r = rows.find((q) => q.method === pick("method"));
    result(
      rows,
      ["Method", "Changed", "Proposal overlap", "Front overlap", "Defined blocks", "Low HV", "High HV"],
      rows.map((q) => [
        n(q.method),
        Math.round(q.changed * p.blocks) + " / " + p.blocks,
        pct(q.design_overlap),
        pct(q.front_overlap),
        q.front_overlap_n,
        fmt(q.low_hv),
        fmt(q.high_hv),
      ]),
      n(r.method) +
        " selected a different design in " +
        Math.round(r.changed * p.blocks) +
        " of " +
        p.blocks +
        " independent blocks. Both searches proposed " +
        p.population * p.generations +
        " geometries per block.",
    );
    const choices = d.locked.filter(
      (q) => q.family === cut && q.method === r.method && q.block === +pick("block"),
    );
    detail(
      "Locked training selections",
      choices
        .map(
          (q) =>
            "<p><b>" +
            q.spp +
            " paths/pixel</b> · " +
            q.front.length +
            " feasible designs on the front</p>" +
            chip(cut, q.best),
        )
        .join("") +
        '<p class="small">The selection rule minimizes failure count, then mean normalized violation, then maximizes mean utility. HV is feasible four-objective hypervolume with fixed scales.</p>',
    );
  },
};
