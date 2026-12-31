sections.thresholds = {
  tab: "02  Feasibility",
  title: "Which designs cross the limits?",
  lead: "Each design sees the same scene at both budgets. Two independent repeats at each budget measure background disagreement. The near-boundary group uses a separate low-budget screen.",
  filters: () => [
    ["family", "Design", ["both", ...cuts], cut],
    ["light", "Light", lights, "studio"],
    [
      "sample",
      "Design sample",
      [
        ["random", "Unselected"],
        ["boundary", "Closest in screen"],
      ],
      "random",
    ],
    [
      "limits",
      "Limits",
      [
        ["primary", "Primary"],
        ["strict", "Strict"],
      ],
      "primary",
    ],
  ],
  evidence:
    "For a low–high comparison, both repeats are paired by seed. Each same-budget comparison uses the two independent repeats. All uncertainty intervals resample complete blocks. The near-boundary group is enriched by screening and cannot estimate population prevalence.",
  display(d) {
    const [l, h] = d.protocol.settings.levels;
    const all = d.rows.filter(
      (q) =>
        q.family === cut &&
        q.light === pick("light") &&
        q.sample === pick("sample") &&
        q.limits === pick("limits"),
    );
    const rows = ["low-low", "low-high", "high-high"].map((k) => all.find((q) => q.pair === k));
    const tag = (r) => r.pair.replaceAll("low", l).replaceAll("high", h).replace("-", " vs ");
    const chart = (k, name, fn, foot) =>
      bars(
        name,
        rows.map((r) => ({
          label: tag(r),
          v: r[k],
          lo: r[k + "_low"],
          hi: r[k + "_high"],
          color: r.pair === "low-high" ? "#bf6639" : null,
        })),
        fn,
        foot,
      );
    chart(
      "flip",
      "Different pass decisions",
      pct,
      "The orange bar compares budgets. Green bars compare repeats.",
    );
    chart(
      "extinction_change",
      "Extinction · second minus first",
      fmt,
      "Negative values indicate lower measured extinction in the second sample.",
    );
    const r = rows[1];
    result(
      rows,
      [
        "Paths/pixel",
        "Pairs",
        "First passes",
        "Second passes",
        "Fail → pass",
        "Pass → fail",
        "Disagree",
        "95% interval",
      ],
      rows.map((q) => [
        tag(q),
        q.pairs,
        pct(q.pass_a),
        pct(q.pass_b),
        pct(q.gain),
        pct(q.loss),
        pct(q.flip),
        interval(q, "flip", pct),
      ]),
      Math.round(r.gain * r.pairs) +
        " of " +
        r.pairs +
        " paired comparisons went from fail to pass. " +
        Math.round(r.loss * r.pairs) +
        " changed in the other direction. These observations come from " +
        r.blocks +
        " independent blocks.",
    );
    const lim = pick("limits") === "primary" ? d.protocol.limits : d.strict;
    detail(
      "Joint feasibility",
      "<p>Return ≥ " +
        pct(lim[0]) +
        " · extinction ≤ " +
        pct(lim[1]) +
        " · worst window ≤ " +
        pct(lim[2]) +
        "</p><p>Between budgets the mean pass rate changed by " +
        fmt(100 * r.change, 2) +
        " percentage points. The 95% interval for the change is " +
        interval(r, "change", pct) +
        '.</p><p class="small">The independent pilot keeps the closest of ' +
        d.protocol.settings.screen +
        " random designs to the primary extinction limit per scene. The original screen stays fixed if you switch to strict limits.</p>",
    );
  },
};
