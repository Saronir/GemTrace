# GemTrace Development Roadmap

## v0.30.0 — Current release

The geometry search is frozen at original N2 and Steep for the [paired studies](docs/paired29.md) and [motion comparison](docs/films.md). The next step is to compare the same optical flashes across acquisition budgets and observer settings. Keep the display movies separate from linear scientific measurements. The [changelog](CHANGELOG.md) records what shipped.

The roadmap below preserves the original v0.5 plan. Its proposed version numbers and milestones reflect that earlier plan.

## v0.5.0 — Historical baseline
- C++20 spectral ray tracing
- CPU and AMD HIP GPU acceleration
- Spectral dispersion and absorption
- Stokes/Mueller polarization
- Experimental uniaxial birefringence
- Dark-field and configurable studio illumination
- 11 cut families and 20 materials

## v0.6 — Performance optimization
- [ ] Establish CPU/GPU profiling baselines
- [ ] GPU block-size and occupancy tuning
- [ ] Spectral lookup tables
- [ ] Convex polyhedron intersection
- [ ] Sobol wavelength and spatial sampling
- [ ] Adaptive pixel sampling
- [ ] Persistent GPU rendering context
- [ ] Specialized transport kernels
- [ ] SIMD CPU transport
- [ ] Evaluate wavefront tracing and HIP RT

## v0.7 — Crystal physics
- [ ] Pleochroism
- [ ] Measured optical material database
- [ ] Coherent polarization and retardance
- [ ] Biaxial birefringence
- [ ] Optical activity
- [ ] GPU anisotropic transport

## v0.8 — Advanced geometry
- [ ] General-purpose faceting editor
- [ ] Pixel, Portuguese, old mine and fantasy cuts
- [ ] Rose, French, hexagonal and shield cuts
- [ ] Nonconvex geometry
- [ ] Concave facets and cabochons
- [ ] Faceting diagram import and export

## v0.9 — Studio photography
- [ ] HDRI environments
- [ ] Independently adjustable area lights
- [ ] Separate photographic backdrop
- [ ] Ground planes and contact shadows
- [ ] Depth of field
- [ ] Orthographic camera
- [ ] Progressive rendering and optional denoising

## v0.10 — Computational gemology
- [ ] Light return and windowing
- [ ] Extinction and leakage
- [ ] ASET-style and Ideal-Scope-style maps
- [ ] Fire and scintillation metrics
- [ ] Virtual facet analysis
- [ ] Spectral and polarization maps
- [ ] Interactive ray-path explorer
- [ ] Controlled diamond simulant comparisons

## v0.11 — Real gemstone imperfections
- [ ] Fluorescence
- [ ] Volumetric scattering
- [ ] Inclusions and fractures
- [ ] Colour zoning
- [ ] Surface roughness
- [ ] Stress birefringence
- [ ] Asterism and chatoyancy
- [ ] Structural colour

## v0.12 — Jewelry rendering
- [ ] Spectral metal materials
- [ ] Rose, yellow and white gold alloys
- [ ] Parametric ring and earring settings
- [ ] Prong and bezel settings
- [ ] Multiple gemstones
- [ ] Caustics
- [ ] Setting-dependent optical analysis

## v0.13 — Automated optical optimization
- [ ] Parameter sweeps
- [ ] Automated cut optimization
- [ ] Material-specific objective functions
- [ ] Multi-objective Pareto optimization
- [ ] Cutting tolerance and yield analysis

## v1.0 — Complete application
- [ ] Native GUI
- [ ] Scene and project management
- [ ] Turntable animations
- [ ] Scientific image and data export
- [ ] Comprehensive documentation
- [ ] Reproducible performance benchmarks
- [ ] Independent physics validation

## Development principles
- Retain CPU double precision as the numerical reference.
- Benchmark performance changes against previous releases.
- Maintain strict geometry and medium consistency checks.
- Distinguish measured optical data from illustrative models.
- Validate native GPU execution separately from host emulation.
- Update the changelog and documentation for each release.
