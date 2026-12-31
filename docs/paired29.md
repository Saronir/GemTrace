# Measuring the same two designs

The v0.29.0 question is whether improving a nonlinear optical estimate changes the engineering decision. Choose the measurement protocol before reopening the geometry search. This release preserves the earlier search tools for reproducibility. The paired runner never invokes an optimizer.

| Fixed Old European diamond | Diameter | Table | Crown | Pavilion | Lower halves | Culet | Girdle |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original N2 | 6.5 mm | 48.0161% | 40.2167° | 39.3737° | 56.9452% | 3.985% | 3% |
| Steep | 6.5 mm | 48.0161% | 40.2167° | 39.5737° | 53.7500% | 3.985% | 3% |

The manifest and renderer links use unrounded dimensions. A scene uses a 30° field and 60 arcminute Gaussian full width at half maximum. All optical results are simulated. Cutting errors in the decision study represent a sensitivity model. The other studies always use the two nominal geometries.

## Start in a fresh release directory

Linux needs a C++20 compiler, Make and Python 3.10 or newer with NumPy. The wrapper looks for NumPy in the active environment, a local .venv-deep and several sibling GemTrace releases. Set GEMTRACE_PYTHON to an absolute Python path to choose a different environment. The viewer and plan use only the standard library.

```bash
bash examples/paired-overnight.sh plan
GEMTRACE_JOBS=8 bash examples/paired-overnight.sh launch
bash examples/paired-overnight.sh status
bash examples/paired-overnight.sh view
```

Launch builds the CPU executable if necessary, prints the plan and starts the worker in a separate session. An equivalent shortcut is `bash examples/workday.sh paired`. The eight-worker default uses one native thread per job. The study uses CPU double precision even when a HIP build is available. The process survives closing the viewer and its terminal. Sleep suspends progress. On systems that support it, prefix the launch command with `GEMTRACE_INHIBIT=1` to request a systemd sleep and idle inhibitor. Logging out or shutting down may terminate the session.

Plan for **25 GiB of free disk space**. The estimate includes room for approximately 98,500 compressed linear films and the output tables. The measured file size varies with the signal. Runtime depends on CPU, storage, surface interactions, analysis and replay. The previous work run traced 11.96 billion paths in 2 h 25 min. Scaling that rate alone to this ceiling gives about six hours. Allow extra time, especially on a different machine.

### Monitor and resume

```bash
tail -f results/paired-overnight.log
# Ctrl+C stops tail. Recheck the worker independently.
bash examples/paired-overnight.sh status
# If paused or interrupted, run the same launch command again.
GEMTRACE_JOBS=8 bash examples/paired-overnight.sh launch
```

The profile sets the sample budget. The unlimited default allows the full study to finish. Use `launch --hours 8` for an optional acquisition time limit per invocation. Limits are checked between capture waves. Reduction, a final wave and verification can extend beyond the limit. Resuming rereads earlier cached measurements. Leave the code, binary, seed, Python environment and output directory unchanged. Worker count can change. A new seed needs a new directory, for example `GEMTRACE_OUT=results/repeat-2902 bash examples/paired-overnight.sh launch --seed 2902`. Keep that output override when monitoring. No previous release or uploaded archive is required.

The live dashboard reads progress and the most recent complete summaries. The study plan links to both designs in Measure. The **Earlier evidence** tab remains fixed. The three acquisition stages complete in order of pooling and transport, then decisions, then movies. Some panels will be empty during a run. A completed acquisition may fall below the ceiling because small matched transport budgets can coincide with the equal-ray arm.

Wait for **verified** and the archive. The automatic replay recomputes tables from every retained native measurement, checks inventory, and compares the report and tables byte for byte. The study then publishes `results/paired-overnight-review.zip`. The archive includes the compact tables, checksums and self-contained report. Keep the local raw and directions folders for replay. Manual commands are available if the last step was interrupted.

```bash
bash examples/paired-overnight.sh verify
bash examples/paired-overnight.sh pack
```

A launcher runs only one profile. To test the workflow separately use `GEMTRACE_PROFILE=smoke bash examples/paired-overnight.sh launch` and use the same prefix for status and view. The foreground equivalent after building is `bash examples/paired-overnight.sh run`. Starting `python3 tools/viewer.py --binary build/gemtrace --port 0 --preset paired` without results opens the labelled smoke example. A custom live directory uses `--paired-results`.

## Four tests with a fixed stopping point

| Study | Primary comparison | Interpretation |
|---|---|---|
| [1. Pooling](fire29.md) | Mean of four separate fire scores minus score of pooled XYZ, per budget and scene | Inspect paired intervals, local powers and the mean-pane and worst-pane contributions. A universal correction needs replication across scenes and budgets. |
| [2. Transport](fire29.md) | Root mean square error ratio of continued total internal reflection versus standard termination at matched surface work | Start at 512 baseline samples per pixel (spp) and check the 4,096 endpoint. Compare hit and render time ratios. Recheck against each independent reference before attributing a benefit to the policy. |
| [3. Scintillation](movie29.md) | Simultaneous complete tracks at 1/64° minus 1/32° for continued TIR, inner arc and 2× threshold | Inspect paired changes and their standard errors for each cut and light. Repeat with alternative thresholds, spatial binning and a wider arc. Small changes do not establish perceptual equivalence. |
| [4. Decision stability](decision29.md) | Difference in disagreement rates for continued TIR with pooling versus standard score-first, over 64 fresh paired trials | A negative difference favours the new procedure. Inspect the paired interval, reversals, unresolved counts, reference-half disagreements, and actual work. A change in the winner is a stricter event than any disagreement. |

The two native continuation rules use the same optical model. TIR means total internal reflection. XYZ denotes linear tristimulus channels. Thresholds for return, windowing and extinction remain 68%, 2% and 35%. The four utility weights remain equal. A difference in utility no greater than 0.001 in magnitude counts as a tie when both designs qualify. That band is a working engineering choice. The decision reference is independent of trial spectral films conditional on the shared literature optics and geometric estimates. The dense movie activity measure is a candidate endpoint and does not replace the original three-view facet motion in utility.

Use the within-scene uncertainty first. Trial blocks share random streams across treatments, sibling subsets share frames, and multiple endpoints use the same reference. The intervals are descriptive and have no multiplicity correction. None quantify instrument error or population yield.

## The evidence behind the experiment

The source for the figures is `tools/reference/evidence28.json`. It contains numerical extracts from the verified focus-work-review.zip identified by its SHA-256 and the supplementary 192 × 192 return check. Rebuild both plot pages with `python3 tools/plot_evidence29.py` in an environment with Matplotlib. Default destination is `results/figures29`.

- The earlier 14.22% comparison is a ratio of six scene means using the same four 2,048 spp films in each scene. The six cells include the previous P093 control. All show the same sign. The 14.22% value cannot be used as a general correction.
- At 512 spp the matched-work error ratio was 0.800, with a paired 95% bootstrap interval of 0.784 to 0.817 against finite pooled references. The figure's tie point is the scalar reference at which the two methods have identical average squared error. For matched estimates M and standard estimates S it equals mean(S² − M²) divided by twice mean(S − M). It is a sensitivity boundary.
- The prior native movie produced 101.125 then 131.625 onsets per second over the last doubling. Simultaneous complete flashes went from 3.671 to 3.714. Each result used just four independent blocks per scene. The prior movie began beyond the original 8° audit. That motivates the two matched 7.5° arcs.
- The earlier mean utility gap was +0.001438, with a paired 95% interval of −0.000849 to +0.003724. The mean changes sign at 10.4% motion weight if the other three weights share the remainder equally. Return margins and utility answer different questions.

![Four findings from the v0.28 work run](figures/GemTrace-v0.29.0-findings.png)

![Four unresolved questions for the v0.29 tests](figures/GemTrace-v0.29.0-questions.png)

**Next decision.** Retain the two geometries until one estimator shows a repeatable reduction in decision error at acceptable work and reference instability is small enough to interpret it. If the reference halves often disagree, deepen the reference before any new search. If the movie ranking depends on the detector, characterize that dependence before changing the utility. Physical validation will require independently measured diamonds and a calibrated imaging setup.
