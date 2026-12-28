# Reading order

1. [Modeling the Appearance of the Round Brilliant Cut Diamond: An Analysis of Brilliance](https://doi.org/10.5741/gems.34.3.158) — Hemphill et al. (1998), *Gems and Gemology*. Start with Box A and Table 4. Identify the illumination measure and which exits count toward WLR.

2. [Modeling the Appearance of the Round Brilliant Cut Diamond: An Analysis of Fire, and More About Brilliance](https://doi.org/10.5741/gems.37.3.174) — Reinitz et al. (2001), *Gems and Gemology*. Compare the calculated quantities in Table 2 with the photographs in Fig. 17. They answer different validation questions.

3. [Evaluation of brilliance, fire, and scintillation in round brilliant gemstones](https://doi.org/10.1117/1.2769018) — Sasián et al. (2007), *Optical Engineering*. Read Appendix C and inspect Fig. 19 for ray pairing, aperture and the scale ambiguity in our reconstruction.

4. [Virtual facet patterns and diamond design](https://doi.org/10.1080/17513472.2026.2729158) — Conant et al. (2026), *Journal of Mathematics and the Arts*. Closest design precedent. Look at virtual facet enumeration, multi-start COBYLA and the prototype grade function.

5. [Index of refraction from the near-ultraviolet to the near-infrared from a single crystal microwave-assisted CVD diamond](https://doi.org/10.1364/OME.7.000855) — Turri et al. (2017), *Optical Materials Express*. Measured type IIa CVD index and the one-pole dispersion fit. Use the stated precision to design a model sensitivity study.

6. [Optical design optimization for improved lamp-reflector units in high-flux solar simulators](https://doi.org/10.1364/AO.462088) — Martínez-Manuel et al. (2022), *Applied Optics*. An applied optical design problem outside gemstones. Compare the design variables and objective to ours.

7. [Multi-objective desensitization design method for optical systems based on an improved NSGA-II](https://doi.org/10.1364/AO.564725) — Wu et al. (2025), *Applied Optics*. Compare tolerance-aware optical optimization. Any novelty claim must go beyond using NSGA-II with manufacturing errors.

8. [Physically Based Rendering, fourth edition. Chapter 13, Light Transport I: Surface Reflection](https://pbr-book.org/4ed/Light_Transport_I_Surface_Reflection/Path_Tracing) — Pharr, Jakob and Humphreys (2023), *MIT Press*. Path space, branch probabilities, Russian roulette and camera-side transport. Check which assumptions differ for a convex dielectric.

9. [Randomization of Number Theoretic Methods for Multiple Integration](https://doi.org/10.1137/0713071) — Cranley and Patterson (1976), *SIAM Journal on Numerical Analysis*. Why random translations let us treat whole shifted estimates as replicates.

10. [A randomized Halton algorithm in R](https://arxiv.org/abs/1706.02808) — Owen (2017), *arXiv*. Compare digit randomization with our additive shifts. This is background on randomized integration.

11. [Some Guidelines and Guarantees for Common Random Numbers](https://doi.org/10.1287/mnsc.38.6.884) — Glasserman and Yao (1992), *Management Science*. Read before reporting variance reduction. Shared draws help when induced covariance is positive.

12. [The Sample Average Approximation Method for Stochastic Discrete Optimization](https://doi.org/10.1137/S1052623499363220) — Kleywegt, Shapiro and Homem-de-Mello (2002), *SIAM Journal on Optimization*. Motivates independent evaluation after searching a noisy sample average. The discrete convergence theorem does not certify this heuristic.

13. [A fast and elitist multiobjective genetic algorithm: NSGA-II](https://doi.org/10.1109/4235.996017) — Deb et al. (2002), *IEEE Transactions on Evolutionary Computation*. Non-dominated sorting, crowding and elitist selection. Compare our real-valued operators and feasibility ordering.

14. [Multiobjective evolutionary algorithms: a comparative case study and the strength Pareto approach](https://doi.org/10.1109/4235.797969) — Zitzler and Thiele (1999), *IEEE Transactions on Evolutionary Computation*. Read about dominated volume. State the normalization and reference point before comparing fronts.

15. [The use of confidence or fiducial limits illustrated in the case of the binomial](https://doi.org/10.1093/biomet/26.4.404) — Clopper and Pearson (1934), *Biometrika*. Invert a binomial tail for a one-sided bound. The simultaneous adjustment here is an additional step.

16. [Bootstrap Methods: Another Look at the Jackknife](https://doi.org/10.1214/aos/1176344552) — Efron (1979), *The Annals of Statistics*. Resample independent scene indices together across designs. Repeated views belong inside each index.

17. [Smart “Predict, then Optimize”](https://doi.org/10.1287/mnsc.2020.3922) — Elmachtoub and Grigas (2022), *Management Science*. Motivation for measuring downstream decision loss. We fit no predictive model or SPO surrogate.

18. [Verification, validation, and predictive capability in computational engineering and physics](https://doi.org/10.1115/1.1767847) — Oberkampf, Trucano and Hirsch (2004), *Applied Mechanics Reviews*. Separate solution verification, parameter calibration and predictive evidence when drafting the paper.

19. [EMVA Standard 1288, Release 4.0 Linear](https://www.emva.org/standards-technology/emva-1288/emva-standard-1288-downloads/) — EMVA (2021), *EMVA*. Plan a linearity, noise, dark-response and nonuniformity check before collecting a camera validation set.

## Spectral sampling uncertainty and nonlinear optical performance estimators

- [Hero Wavelength Spectral Sampling](https://doi.org/10.1111/cgf.12419) — Wilkie et al. (2014). Compare the source of correlation between wavelengths. GemTrace reuses random variates while each wavelength can follow its own refracted path.
- [Unbiased and consistent rendering using biased estimators](https://cs.dartmouth.edu/~wjarosz/publications/misso22unbiased.html) — Misso et al. (2022). Start with the discussion of functions of expectations. Our pair gap measures how the order of operations matters. We have not implemented an unbiased estimator of the limiting score.
- [Bootstrap Methods](https://doi.org/10.1214/aos/1176344552) — Efron (1979). Identify the independent draw before resampling. In this study that unit changes from the transport seed to a disjoint pair or an entire optimization block.
