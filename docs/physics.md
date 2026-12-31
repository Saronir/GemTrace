# Optical model and data provenance

GemTrace follows individual visible wavelengths through a polished, homogeneous
gemstone. Its interface model includes specular reflection, Snell refraction,
full Stokes/Mueller polarization and total internal reflection with phase.
Scalar Fresnel probabilities sample the reflection/transmission branches, while
Mueller matrices preserve their polarization-dependent weights. Bulk absorption
acts along the physical distance travelled **inside** the stone. The renderer
then integrates the spectral result into CIE XYZ and converts it to display RGB.

This description covers the default **isotropic** transport path. Version 0.5
introduced a CPU uniaxial geometric renderer, documented separately
in [birefringence.md](birefringence.md). It uses Maxwell boundary modes and
Poynting directions instead of scalar Snell branches. New principal-index
equations and material provenance are in [materials-v0.5.md](materials-v0.5.md).

## Units and wavelength range

Geometry and ray distances are in **millimetres**. Wavelength arguments are in
**nanometres**, and the simulated interval is **380–780 nm**. Absorption
coefficients are in **inverse millimetres**, so a segment of length `d` has

\[
T(\lambda,d)=\exp[-\sigma_a(\lambda)d].
\]

The transmission through two equal absorbing segments is the square of the
transmission through one. Doubling a stone's dimensions therefore changes colour
as well as size. To import an absorption coefficient reported in cm^-1, divide
it by 10. If a source reports base-10 absorbance `A` through thickness `d_mm`,
use `sigma_a = ln(10) * A / d_mm`; do not treat absorbance as an inverse length.
Measured transmission may also contain surface reflection and scattering, which
must be separated before interpreting it as bulk absorption.

Material methods reject wavelength requests outside the simulated interval.
The tabulated CIE observer returns zero outside that interval. The optional
[diamond fluorescence model](fluorescence.md) uses a separate 365 nm energy
budget and the 380 nm index as a proxy. Only the resulting visible emission
enters the observer integral.

## Refractive-index models

### Diamond

The clear, yellow and blue diamond presets share the one-term Sellmeier relation
reported by Turri and colleagues:

\[
n^2(\lambda)=1+\frac{4.658\lambda^2}{\lambda^2-(112.5)^2},
\qquad \lambda\text{ in nm}.
\]

The authors fitted measurements of a type IIa CVD single crystal over
300–1650 nm, reporting approximately ±0.002 index accuracy. Its use here is a
bulk-diamond approximation, including for the illustrative coloured presets.
The formula gives approximately 2.46132 at 400 nm and 2.41407 at 600 nm.

Source: G. Turri et al., *Index of refraction from the near-ultraviolet to the
near-infrared from a single crystal microwave-assisted CVD diamond*, Optical
Materials Express **7**, 855–859 (2017),
[DOI: 10.1364/OME.7.000855](https://doi.org/10.1364/OME.7.000855).
An author-institution abstract is available at
[Embry-Riddle](https://commons.erau.edu/publication/666/), and the equation is also
printed in the manufacturer's
[Diamond Handbook, optical constants](https://e6cvd.com/media/wysiwyg/pdf/Diamond_Handbook_2024.pdf).

### Sapphire and ruby

These presets use Malitson's **ordinary-ray** sapphire index at 24 °C:

\[
n_o^2-1=\sum_{j=1}^3\frac{A_j\lambda^2}{\lambda^2-p_j^2},
\qquad \lambda,p_j\text{ in micrometres}.
\]

| Term | A | Pole p (µm) |
| --- | ---: | ---: |
| 1 | 1.023798 | 0.06144821 |
| 2 | 1.058264 | 0.1106997 |
| 3 | 5.280792 | 17.92656 |

These are the coefficients from Table I of the **1962** paper, not the different
20 °C coefficients commonly attributed to a later Malitson–Dodge handbook
formula. The implemented equation reproduces the paper's computed index
1.77077 at the 546.071 nm mercury line to its displayed precision.

Source: I. H. Malitson, *Refraction and Dispersion of Synthetic Sapphire*, JOSA
**52**, 1377–1379 (1962),
[paper and coefficient table](https://opg.optica.org/josa/abstract.cfm?uri=josa-52-12-1377).

With `--birefringence off`, sapphire and ruby use this ordinary curve as one
isotropic scalar index. With `--birefringence uniaxial`, v0.5 uses a matched
Malitson–Dodge pair and genuinely separate geometric modes; see
[materials-v0.5.md](materials-v0.5.md) for its distinct coefficient provenance.
Neither fit includes chromium-dependent index shifts. The legacy `sapphire`
and `ruby` presets retain scalar absorption. In v0.22 the separate
`pink-sapphire` and `tourmaline` presets implement [uniaxial pleochroism](pleochroism.md)
using the electric field on each segment and digitized polarized spectra.

### Spinel

All spinel presets use the intentionally approximate Cauchy curve

\[
n(\lambda)=1.7000+\frac{0.0068}{\lambda^2},
\qquad \lambda\text{ in micrometres}.
\]

The coefficients are chosen for this educational renderer; **they are not a fit
to a measured spinel specimen**. The model is useful for comparing geometry
under a lower index than diamond, but a material table should replace it for
quantitative work.

### Fused silica

The `fused-silica` preset is an isotropic reference material. It uses Malitson's
1965 three-term Sellmeier equation, with strengths
`0.6961663, 0.4079426, 0.8974794` and poles
`0.0684043, 0.1162414, 9.896161` µm. It describes fused silica glass, **not
crystalline quartz**.

Source: I. H. Malitson, *Interspecimen Comparison of the Refractive Index of
Fused Silica*, JOSA **55**, 1205–1209 (1965),
[paper and equation](https://opg.optica.org/josa/abstract.cfm?uri=josa-55-10-1205).

## Absorption and colour presets

The illustrative colours below use a nonnegative baseline plus Gaussian bands.

\[
\sigma_a(\lambda)=b+\sum_j a_j\exp\!\left[-\frac12
\left(\frac{\lambda-\mu_j}{s_j}\right)^2\right].
\]

Every coloured spectrum below is **illustrative**, not measured. Peak widths
and strengths control appearance; they do not encode a particular mine,
laboratory process, treatment, colour grade, or a stone the user owns. Index
and absorption are modelled independently over this narrow visible band.

| Preset | Baseline (mm^-1) | Bands: centre nm / sigma nm / amplitude mm^-1 |
| --- | ---: | --- |
| diamond | 0 | none |
| yellow-diamond | 0.002 | 415 / 50 / 0.70; 465 / 42 / 0.18 |
| blue-diamond | 0.006 | 670 / 95 / 0.22; 555 / 60 / 0.045 |
| sapphire | 0.012 | 575 / 55 / 0.35; 650 / 85 / 0.55; 420 / 30 / 0.22 |
| ruby | 0.008 | 540 / 65 / 0.65; 410 / 48 / 0.45 |
| pink-spinel | 0.008 | 535 / 45 / 0.32; 465 / 35 / 0.08 |
| grey-spinel | 0.12 | 550 / 100 / 0.018 |
| clear-spinel | 0 | none |
| fused-silica | 0 | none |

The eleven new v0.5 presets and their complete absorption/index coefficients
are tabulated in [materials-v0.5.md](materials-v0.5.md). Every new coloured band
introduced in v0.5 has the same illustrative status. Those presets use the same
scalar absorption on both modes, along their separate energy-ray distances.
For the paired profiles in v0.22, see the [source spectra](../data/pleochroism/README.md).

Preset densities are nominal bulk values used only for approximate mass:
diamond 3.515, sapphire/ruby 4.00, spinel 3.60 and fused silica 2.20 g/cm³.
Density does not affect light transport. A custom CSV has **unknown** density
(`0` as a sentinel), so its volume alone cannot establish its carat weight.

## Supplying a measured material

Use an ordinary UTF-8 CSV with this exact header:

```csv
wavelength_nm,n,absorption_per_mm
380,1.80,0.10
580,1.76,0.25
780,1.74,0.05
```

This short example is synthetic. The included `examples/custom-material.csv`
also contains synthetic demonstration data.

Blank lines and lines beginning with `#` are accepted. Every data row must have
exactly three finite values, with positive wavelength, `n >= 1`, and
nonnegative absorption. Wavelengths must increase strictly and the first and
last rows must enclose the entire 380–780 nm interval. Duplicate wavelengths,
incomplete coverage, malformed numbers and extra columns are rejected. Both
index and absorption are interpolated linearly; no extrapolation is performed.
Sample absorption finely enough to resolve narrow bands. Supply provenance and
measurement conditions with any real dataset.

For rendering speed, the integrator precomputes the smooth built-in index and
absorption curves, official illuminants and observer on a **1 nm** grid and
interpolates that grid. Custom CSV index and absorption values bypass this lookup table and
are interpolated directly at each sampled wavelength, preserving finer input
features. Custom source knots are also preserved; analytic blackbody and office
source spectra are evaluated directly so their rendered values match the
normalization function. Narrow spectral features still require enough wavelength
samples to resolve their contribution to the Monte Carlo integral.

## Interfaces and transport conventions

The optical helpers take an incident propagation direction that points toward
the interface, and a normal that points toward the incident medium. Snell's law
uses the incident and transmitted scalar indices. Fresnel reflectance is the
average of the s and p **power** reflectances. At a lossless interface their
unpolarized transmission fraction is `1 - R`; above the critical angle it is
zero. Equal-index media transmit without bending or reflection, including at
grazing incidence.

An importance-sampled camera path can choose reflection with scalar probability
`R` and refraction with probability `1-R`. In scalar mode these probabilities
cancel the branch weights. In polarized mode the matrix contribution is divided
by its selected scalar probability; the matrix still carries the s/p difference,
phase and reference-frame transformations. Using scalar probabilities is a
sampling choice, not a depolarization operation.

The first camera-visible interface is split deterministically: its reflected
branch immediately escapes the convex solid and is evaluated directly, while
the transmitted branch is traced. These branches retain their reflection and
transmission matrices without a sampling-probability divisor. Subsequent
interfaces use random Fresnel selection. This reduces surface-highlight noise
without changing the expected radiance.

Radiance transport additionally has an index
squared factor at transmission. Over a complete air→stone→air path those
factors cancel. A nested-medium or camera-inside-material extension must retain
the proper factors and medium bookkeeping.

Reference: Pharr, Jakob and Humphreys, *Physically Based Rendering*, 4th ed.,
[Specular Reflection and Transmission](https://pbr-book.org/4ed/Reflection_Models/Specular_Reflection_and_Transmission).

## Spectra, observer and display

`cie_xyz()` uses the official **CIE 1931 2° observer** at 1 nm spacing, linearly
interpolated within 380–780 nm. The integral of the implemented y-bar function
over this band is **106.85639928288 nm**. D65, D50 and A illumination use the
official CIE source tables, also compiled into the executable.

For an illuminant spectrum `S`, its rendered normalization is
`cie_y_integral() / integral(S * y_bar)`. The latter integral retains every
source and observer knot and integrates products of linear functions exactly.
Analytic sources use high-order quadrature. All source whites and comparisons
refer to this explicit band, not an assumed full-range standard coordinate.
See [colorimetry.md](colorimetry.md) for equations, white points and source URLs.
Original CIE CSVs, metadata and attribution are bundled in `data/cie/` under
**CC BY-SA 4.0**.

The former Wyman/Sloan/Shirley observer approximation remains available as
`cie_xyz_analytic()` for comparisons. It is no longer the rendering observer.

`blackbody_relative(lambda, kelvin)` evaluates Planck's wavelength spectrum
relative to its value at 560 nm. It is not an absolute radiance measurement.
The renderer normalizes the photopic integral to compare lighting spectra at
equal reference brightness. A 6500 K blackbody remains distinct from the
standard D65 table. The analytic office-light profile is not a measured fixture.
Choose `--illuminant` independently of the `--light` spatial arrangement, or
supply `--illuminant-csv` for a measured source spectrum.

XYZ converts to linear sRGB with the D65-primary matrix. That matrix alone does
not perform chromatic adaptation or white balance. The final display encoding
uses the sRGB transfer curve; exposure, tone mapping and display gamut clipping
change the appearance of high-intensity spectral flashes. Linear output is the
appropriate starting point for numerical comparisons, not the tone-mapped
preview. A monitor cannot reproduce every visible spectral colour.

## Polarization state and analyzer

The default transport state is Stokes `(I,Q,U,V)` at each wavelength. Isotropic
dielectric interfaces use the distinct complex s/p amplitudes, and reference
frames follow each physical propagation direction. At total internal reflection
the magnitudes remain one while the relative phase can transform existing
linear polarization into elliptical polarization. An initially unpolarized
beam is not polarized merely by TIR.

The camera analyzer returns
`0.5 * (I + Q*cos(2*theta) + U*sin(2*theta))`, with its angle referred to the
projected camera-horizontal axis. Two perpendicular analyzer settings sum to
the unfiltered intensity in linear space. `--polarization off` restores a
scalar Fresnel approximation for comparison or speed.

`dolp` and `docp` diagnostics evaluate the Stokes sum at **550 nm** before an
analyzer. Their outputs are respectively `hypot(Q,U)/I` and `abs(V)/I`; they
do not average per-path degrees. The latter is a magnitude, though the internal
Stokes state and library helper retain the sign of V. See
[polarization.md](polarization.md) for the exact handedness, phase convention,
matrix accumulation order and independent electric-field validation.

## What is not modelled

This version assumes homogeneous bulk material and perfectly polished
facets. Optional uniaxial geometric birefringence is available on CPU; its
separated modes are incoherent. There is no bulk intermode interference,
optical activity, biaxial solver, dichroic absorption, inclusions, volume
scattering, phosphorescence, thin films, diffraction or microscopic surface
roughness. A render is an experiment under the chosen geometry and lighting,
not a gemological certificate or a prediction of an individual stone's colour.

## Checks

`tests/test_physics.cpp` checks normal-incidence scalar Fresnel reflection, angular
reciprocity, grazing limits, total internal reflection, Snell's law and reverse
rays; published refractive-index values; nonnegative absorption and
Beer–Lambert composition; observer integration and D65-to-sRGB white; blackbody
normalization; and accepted/rejected material CSVs. The new polarization suite
checks power conservation for arbitrary Stokes inputs, independent Jones-vector
calculations, frame covariance, Brewster extinction and TIR retardance. The
colorimetry suite checks the official tables, source whites, exact source-knot
integration and CSV rejection. Renderer tests exercise these models together,
including analyzer conservation, Brewster reflection and TIR-generated circular
polarization. These checks remain active in Release builds. They establish
implementation consistency, not agreement of the illustrative coloured presets
with measured stones.

The v0.5 material, source-polarizer and birefringence suites add independent
principal-index references, Malus and field-vector checks, Maxwell boundary
continuity/energy, walk-off, reciprocity, crystal transport and paired-filter
tests. Executed scope and limitations are recorded in
[validation.md](validation.md).
