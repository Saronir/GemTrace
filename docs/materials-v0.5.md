# Material catalogue and paired-index provenance — updated for v0.22.0

GemTrace has **23 presets**. Fourteen expose an ordinary/extraordinary index
pair for the CPU uniaxial renderer. Only `pink-sapphire` and `tourmaline`
default to uniaxial transport in the CLI and viewer.
`gemtrace materials` prints the legacy scalar index, both crystal indices and
the supported mode for every preset.

The [two paired absorption profiles](../data/pleochroism/README.md) use digitized
spectra from specific specimens. Other coloured presets have illustrative
absorption. Nominal densities only affect mass estimates. The additions
use 4.00 g/cm³ for pink sapphire and 3.05 g/cm³ for tourmaline.

## Catalogue

Values below are computed at **550 nm** by the C++ implementation. In an
isotropic preset the two displayed indices coincide. For sapphire/ruby, the
crystal pair and retained legacy scalar curve deliberately come from different
published fits, as explained below.

| Preset | Index model | n_o | n_e | Uniaxial mode | Colour model |
| --- | --- | ---: | ---: | --- | --- |
| `diamond` | Existing Turri relation | 2.421032 | 2.421032 | No | Clear |
| `yellow-diamond` | Existing Turri relation | 2.421032 | 2.421032 | No | Illustrative yellow |
| `blue-diamond` | Existing Turri relation | 2.421032 | 2.421032 | No | Illustrative blue |
| `sapphire` | Published sapphire pair | 1.770446 | 1.762325 | Yes | Illustrative blue |
| `ruby` | Same sapphire pair | 1.770446 | 1.762325 | Yes | Illustrative red |
| `pink-sapphire` | Same sapphire pair | 1.770446 | 1.762325 | Yes | Cr-bearing wafer, principal spectra |
| `tourmaline` | White-light elbaite proxy | 1.640000 | 1.620000 | Yes | Rosina OGR, apparent principal losses |
| `pink-spinel` | Existing approximate Cauchy | 1.722479 | 1.722479 | No | Illustrative pink |
| `grey-spinel` | Existing approximate Cauchy | 1.722479 | 1.722479 | No | Illustrative grey |
| `clear-spinel` | Existing approximate Cauchy | 1.722479 | 1.722479 | No | Clear |
| `fused-silica` | Existing Malitson glass relation | 1.459911 | 1.459911 | No | Clear |
| `quartz` | Ghosh quartz pair | 1.545948 | 1.555108 | Yes | Clear |
| `amethyst` | Same quartz pair | 1.545948 | 1.555108 | Yes | Illustrative purple |
| `citrine` | Same quartz pair | 1.545948 | 1.555108 | Yes | Illustrative yellow |
| `smoky-quartz` | Same quartz pair | 1.545948 | 1.555108 | Yes | Illustrative brown/grey |
| `calcite` | Ghosh calcite pair | 1.661275 | 1.487496 | Yes | Clear |
| `moissanite-6h` | Powell 6H fit | 2.661743 | 2.705302 | Yes | Assumed clear |
| `moissanite` | Illustrative Cauchy pair | 2.660083 | 2.702397 | Yes | Clear |
| `emerald` | Illustrative beryl pair | 1.580545 | 1.574215 | Yes | Illustrative green |
| `aquamarine` | Same illustrative beryl pair | 1.580545 | 1.574215 | Yes | Illustrative blue-green |
| `peridot` | Illustrative isotropic proxy | 1.663099 | 1.663099 | No | Illustrative yellow-green |
| `garnet` | Illustrative isotropic Cauchy | 1.784752 | 1.784752 | No | Illustrative red |
| `zircon` | Illustrative Cauchy pair | 1.929587 | 1.986198 | Yes | Clear |

The peridot preset does not model a biaxial dielectric tensor. Requesting
uniaxial transport for it is an error, as it is for diamond, spinel, fused
silica, garnet and an ordinary three-column custom material. The original `moissanite` curve has no specified SiC polytype. The optional `moissanite-6h` preset uses [measured 6H optical constants](validation-v0.13.0.md#prism-measurements). Garnet composition and zircon
specimen condition are not fitted either.

## Quartz and calcite: Ghosh equations

With wavelength `l` in micrometres, the implemented relation is

```text
n(l)^2 = A + B*l^2/(l^2-C) + D*l^2/(l^2-E)
```

Here **C and E already have units of micrometres squared**; they must not be
squared again.

| Material / mode | A | B | C | D | E |
| --- | ---: | ---: | ---: | ---: | ---: |
| Quartz ordinary | 1.28604141 | 1.07044083 | 0.0100585997 | 1.10202242 | 100 |
| Quartz extraordinary | 1.28851804 | 1.09509924 | 0.0102101864 | 1.15662475 | 100 |
| Calcite ordinary | 1.73358749 | 0.96464345 | 0.0194325203 | 1.82831454 | 120 |
| Calcite extraordinary | 1.35859695 | 0.82427830 | 0.0106689543 | 0.14429128 | 120 |

Primary publication: G. Ghosh, *Dispersion-equation coefficients for the
refractive index and birefringence of calcite and quartz crystals*, Optics
Communications **163**, 95–102 (1999),
[DOI 10.1016/S0030-4018(99)00091-7](https://doi.org/10.1016/S0030-4018(99)00091-7).
The publication abstract was accessible during implementation. Coefficients
were transcribed from the maintainer's CC0 RefractiveIndex.INFO records:
[quartz ordinary](https://refractiveindex.info/?shelf=main&book=SiO2&page=Ghosh-o),
[quartz extraordinary](https://refractiveindex.info/?shelf=main&book=SiO2&page=Ghosh-e),
[calcite ordinary](https://refractiveindex.info/?shelf=main&book=CaCO3&page=Ghosh-o),
[calcite extraordinary](https://refractiveindex.info/?shelf=main&book=CaCO3&page=Ghosh-e).
Their stated ranges enclose GemTrace's entire 380–780 nm band; the quartz
record specifies room temperature.

Crystalline quartz is distinct from fused silica glass. The quartz model
includes linear uniaxial birefringence but **omits optical activity**, twinning,
stress and impurity-dependent changes. All four quartz colour presets use the
same real index pair. Calcite provides a strong negative-birefringence reference
with zero illustrative absorption, useful for checking axis-dependent ray
paths separately from colour.

## Sapphire and ruby: preserve the legacy fit, use a consistent crystal pair

With birefringence off, `.ior()` continues to use the **1962 Malitson ordinary
curve at 24 °C**, documented in [physics.md](physics.md). Its 550 nm value is
approximately **1.770511**. Existing scalar and Stokes images therefore retain
the original dispersion curve.

With `--birefringence uniaxial`, `.ior_ordinary()` and `.ior_extraordinary()` use
the paired **Malitson–Dodge 20 °C** relation. Both use

```text
n(l)^2 = 1 + sum_j B_j*l^2/(l^2-p_j^2)
```

where `l` and `p_j` are in micrometres:

| Mode | B_1 | B_2 | B_3 | p_1 | p_2 | p_3 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ordinary | 1.4313493 | 0.65054713 | 5.3414021 | 0.0726631 | 0.1193242 | 18.028251 |
| Extraordinary | 1.5039759 | 0.55069141 | 6.5927379 | 0.0740288 | 0.1216529 | 20.072248 |

The database traces this pair to I. H. Malitson and M. J. Dodge, *Refractive
index and birefringence of synthetic sapphire*, JOSA **62**, 1405 (1972), a
conference abstract. It notes that the formula was published by M. J. Dodge in
*Handbook of Laser Science and Technology*, Vol. IV, Optical Materials Part 2,
CRC Press (1986), p. 30. Coefficient records:
[ordinary](https://refractiveindex.info/?shelf=main&book=Al2O3&page=Malitson-o),
[extraordinary](https://refractiveindex.info/?shelf=main&book=Al2O3&page=Malitson-e).
The legacy ruby and blue sapphire models share the host index equations and
each has a single absorption curve. `pink-sapphire` uses a distinct pair of
absorption curves with the same index equations. All three omit
chromium-dependent changes to the real index.

## Tourmaline

`tourmaline` uses a constant 1.64 / 1.62 pair implemented as Cauchy models
with zero wavelength term. They approximate white-light measurements on
a different elbaite specimen from the same locality. This model supports
walk-off and [dichroism](pleochroism.md) but lacks index dispersion.

## Illustrative Cauchy models

These are explicit modelling choices, **not coefficients fitted to a cited
experiment**. `n(l)=A+B/l^2`, with `l` in micrometres and B in micrometres squared.

| Preset | A_o | B_o | A_e | B_e | Nominal density, g/cm³ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Moissanite | 2.55 | 0.0333 | 2.59 | 0.0340 | 3.21 |
| Emerald / aquamarine | 1.566 | 0.0044 | 1.560 | 0.0043 | 2.72 |
| Peridot proxy | 1.635 | 0.0085 | Same | Same | 3.32 |
| Garnet | 1.755 | 0.0090 | Same | Same | 3.90 |
| Zircon | 1.880 | 0.0150 | 1.930 | 0.0170 | 4.65 |

The new quartz-family and calcite densities are 2.65 and 2.71 g/cm³.
Independent index and colour controls are convenient for experiments but are
not a complete causal complex-permittivity material model.

## New illustrative absorption curves

For the illustrative presets below, absorption is a baseline plus Gaussian
bands: `sigma_a(l)=baseline+sum amplitude*exp(-0.5*((l-centre)/width)^2)`.
Wavelengths and widths in this table are in nm; baseline and amplitude are in
mm⁻¹. The same scalar absorption acts on both crystal modes; this is not
pleochroism.

| Preset | Baseline | Bands: centre / width / amplitude |
| --- | ---: | --- |
| Amethyst | 0.006 | 550 / 46 / 0.27; 640 / 95 / 0.035 |
| Citrine | 0.004 | 420 / 50 / 0.38; 460 / 40 / 0.12 |
| Smoky quartz | 0.10 | 430 / 110 / 0.08 |
| Emerald | 0.01 | 430 / 40 / 0.55; 640 / 55 / 0.50; 710 / 30 / 0.06 |
| Aquamarine | 0.007 | 640 / 80 / 0.16; 420 / 40 / 0.06 |
| Peridot | 0.007 | 435 / 50 / 0.45; 650 / 70 / 0.18 |
| Garnet | 0.015 | 450 / 50 / 0.85; 535 / 50 / 0.50 |
| Quartz, calcite, moissanite, zircon | 0 | None |

## Export and transport controls

```bash
./build/gemtrace materials
./build/gemtrace spectrum --material calcite --birefringence uniaxial \
  --output renders/local/calcite-principal-indices.csv
```

The calcite example exports `wavelength_nm,n_o,n_e,absorption_per_mm`.
The two paired absorption presets export a five-column diagnostic with
`alpha_perp_per_mm` and `alpha_parallel_per_mm` in place of the last column.
The `--material-csv` importer requires the three-column scalar format, which
`spectrum --birefringence off` provides.

`--dispersion-scale 0` freezes each principal index at its own 550 nm value
and preserves birefringence. Use `--birefringence off`
to select scalar-index transport. `--absorption-scale 0` removes bulk
attenuation in either mode. See [birefringence.md](birefringence.md) for axis
coordinates, interface physics, supported configurations and incoherence limits.

The material suite checks every nanometre over the simulated band, physical
index/absorption domains, supported-mode classifications and independent
high-precision 550 nm references for both modes of quartz, calcite and sapphire.
