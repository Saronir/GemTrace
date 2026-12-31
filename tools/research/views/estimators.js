sections.estimators = {
  tab: "01  Estimators",
  title: "When should we average the rays?",
  lead: "Spend the same camera budget on a single long render or on four shorter renders. Compare the order of averaging and scoring, then test an extrapolation based on two half-sized pools.",
  filters: (p) => [
    ["family", "Design", cuts, cut],
    ["light", "Light", lights, "studio"],
    ["metric", "Response", ["fire", "motion", "extinction", "brightness"], "fire"],
    ["spp", "Total paths per pixel", p.levels.map((x) => 4 * x), 4 * p.levels.at(-1)],
  ],
  evidence:
    "Bias here means mean error relative to a finite independent reference. Each interval resamples the short and long experiments together, conditional on that reference. The corrected estimate is twice the full-pool score minus the mean score of two half pools. It can leave the physical range. It is experimental and is excluded from feasibility decisions.",
  display(d) {
    const k = pick("metric"),
      light = pick("light"),
      budget = +pick("spp");
    const titles = {
      long: "One long render",
      average: "Mean of scores",
      pool: "Pooled XYZ",
      corrected: "Corrected",
    };
    const records = d.rows.filter(
      (r) => r.family === cut && r.light === light && r.metric === k && r.spp === budget,
    );
    const rows = Object.keys(titles).map((m) => records.find((r) => r.method === m));
    const long = rows[0],
      fixed = (v) => fmt(v, 6),
      ref = long.reference;
    bars(
      "Error in the mean · " + n(k),
      rows.map((r) => ({
        label: titles[r.method],
        v: r.bias,
        lo: r.low,
        hi: r.high,
        color: r.method === "corrected" ? "#bf6639" : null,
      })),
      fixed,
      "Signed error and 95% interval. Reference score " + fixed(ref) + ".",
    );
    bars(
      "Root mean squared error",
      rows.map((r) => ({
        label: titles[r.method],
        v: r.rmse,
        color: r.method === "corrected" ? "#bf6639" : null,
      })),
      fixed,
      "Each method uses " + budget + " paths per pixel for each of two dispersion passes.",
    );
    const best = rows.reduce((a, b) => (a.rmse < b.rmse ? a : b)),
      warn = rows[3].outside;
    const tip =
      k === "brightness"
        ? "The three methods based on the four short renders share the same linear estimate up to rounding."
        : titles[best.method] +
          " had the smallest observed error for this setting. The ranking is conditional on a finite reference.";
    result(
      rows,
      ["Estimator", "Mean", "Seed SD", "Mean error", "RMSE", "Outside range", "Render s"],
      rows.map((r) => [
        titles[r.method],
        ...["value", "sd", "bias", "rmse"].map((j) => fixed(r[j])),
        r.outside,
        fmt(r.seconds, 3),
      ]),
      tip + (warn ? " The corrected value was outside the physical range in " + warn + " trials." : ""),
    );
    const controls = d.controls.filter((q) => q.family === cut && q.light === light && q.spp === budget);
    const avg = (k) => mean(controls.map((r) => r[k]));
    detail(
      "Reference sensitivity and controls",
      "<p>The reference pools " +
        d.protocol.settings.references +
        " independent " +
        comma(d.protocol.settings.reference) +
        "-path images per pose. The two disjoint half pools score " +
        fixed(long.ref_a) +
        " and " +
        fixed(long.ref_b) +
        '.</p><div class="scroll">' +
        table(
          ["Stationary motion", "Two-image pools", "Threshold band · long", "Threshold band · pooled"],
          [
            [
              fmt(avg("stationary")),
              fmt(avg("stationary_pool")),
              pct(avg("threshold_long")),
              pct(avg("threshold_pool")),
            ],
          ],
        ) +
        '</div><p class="small">The stationary control compares fresh estimates at the same pose. The band counts pixels between 8% and 12% of pane luminance. The extinction boundary is 10%. Render times sum the component calls and exclude offline scoring.</p>' +
        chip(cut, d.protocol.cases[cut]),
    );
  },
};
