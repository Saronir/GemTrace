# Diamond fluorescence

The optional N3 model couples a separate 365 nm UV lamp to a blue volume
source. It works with `diamond`, `yellow-diamond` and `blue-diamond`, all
eleven cuts and convex OBJ stones. It runs in isotropic beauty mode, with
or without polarization, on CPU and HIP. See the [viewer walkthrough](viewer.md#diamond-fluorescence)
and [release checks](validation-v0.7.0.md).

## Try it

```bash
./build/gemtrace analyze --cut old-european --material diamond \
    --fluorescence n3 --uv-power .25 --light soft-window --background dark \
    --light-size 1.1 --light-rotation 20 --light-fill .25 --exposure .4 \
    --width 160 --spp 192 --output renders/local/mixed.json

./build/gemtrace render --cut round --material diamond \
    --fluorescence n3 --uv-power 1 --visible-scale 0 \
    --width 384 --height 384 --spp 512 --linear --output renders/local/uv.png
```

The first experiment writes `mixed.png`, `mixed-uv-off.png` and
`mixed-emission.png` alongside the standard JSON and directional maps.
It holds all visible settings fixed and changes only the UV lamp. The
second isolates fluorescence against black. Try `--quenching .5` or
`--quenching 1` with a new output name. A UV-only frame goes completely
black at full quenching. With visible light present the passive image remains.

## Parameters

`--fluorescence off` is the default. Select `--fluorescence n3` on
`render`, `analyze` or `optimize` to activate the following settings.
The viewer's sliders show the two photon fractions as percentages.

| Flag | Default | Range | Interpretation |
| --- | ---: | ---: | --- |
| `--uv-power` | 0.1 | 0–10 | Diffuse UV radiance relative to integrated unit equal-energy visible radiance |
| `--visible-scale` | 1 | 0–1 | Multiplier on the visible environment, including the background |
| `--n3-absorption` | 0.4 | 0–100 | UV absorption by emitting centres, mm⁻¹ |
| `--uv-loss` | 0 | 0–100 | Competing UV absorption with no emission, mm⁻¹ |
| `--quantum-yield` | 0.5 | 0–1 | Blue photons per absorbed N3 pump photon before quenching |
| `--quenching` | 0 | 0–1 | Fraction of that yield suppressed by non-radiative loss |
| `--visible-extinction` | 0 | 0–100 | Additional neutral visible attenuation, mm⁻¹ |

**Brightening** comes from added blue radiance. A yellow body colour may
look less saturated. Light emitted on paths that would have returned
little external light can lift dark facets and reduce contrast. Different
paths collect different amounts of emission, so percentile contrast can
also increase. GemTrace measures the change for each scene.

**Extinguishing the glow** can happen by removing the pump, removing N3
absorption, adding competing UV loss or suppressing the photon yield. Only
the first removes the incoming UV. Quenching preserves the UV absorbed by
N3. Body absorption and extra visible extinction can then absorb photons
on their way out. Extra extinction is a separate loss term with no
scattering back into the image. It also attenuates ordinary transmitted
light. Reflections at the first surface travel no distance in the stone.

The established **extinction metric** is different. It measures how much
of the projected stone is dark relative to its own mean Y. It is neither
an attenuation coefficient nor a quenching fraction.

## Energy model

1. **UV budget.** A uniform, unpolarized external lamp illuminates the entire convex surface. With area `A` in mm² and UV setting `u` the incident power is `π A × 400 u` in relative radiometric units. The factor 400 is the 380–780 nm bandwidth of the unit equal-energy reference. The UV channel is independent of the visible spectrum, directional rig, visible polarizer and fill. D65 or a custom visible spectrum does not silently supply UV.
2. **Pump transport.** On the host, 4,096 fixed-sequence rays sample triangle area and cosine-weighted directions. At each encounter the tracer splits scalar Fresnel power and follows the internal branch, including total internal reflection. It uses the 380 nm diamond index as a fixed proxy for the 365 nm pump. The visible spectral API remains limited to 380–780 nm. A pump path stops at 128 internal hits or below `10⁻¹⁰` of its initial power. Unresolved weight remains separate.
3. **UV absorption.** For segment length `d` and total coefficient `μ = μ_N3 + μ_loss` the lost fraction is `1 − exp(−μd)`. The N3 share of the loss is `μ_N3 / μ` for positive μ. Both losses vanish at zero μ. The JSON `pump_budget` reports incident, first reflected, escaped, N3 absorbed, otherwise absorbed and residual power. Those last five terms sum to the incident power up to roundoff.
4. **Photon conversion.** Effective yield is `η = quantum_yield × (1 − quenching)`. An illustrative photon spectrum `p(λ)` uses a broadened 415 nm line, structure around 429 and 439 nm, a dominant band near 450 nm and a longer-wavelength tail. The 1 nm samples sum to one. Generated energy density per wavelength is proportional to `p(λ) × 365 / λ`. This Stokes shift bounds total generated power below `η × absorbed_n3`. The `emitted` field is part of the absorbed energy budget, before escape losses. Never add it as a sixth outgoing UV term.
5. **Visible transport.** The approximation spreads that power uniformly over volume `V` and solid angle `4π`. At wavelength λ the isotropic source is `j = absorbed_n3 × η × p(λ) × (365 / λ) / (4π V)`. On every in-stone camera segment the tracer integrates `j × (1 − exp(−σd)) / σ` before attenuating the path. At σ = 0 the integral is `j d`. The implementation uses `expm1` near zero. Here σ is the scaled material absorption plus extra visible extinction. There is no secondary emission from reabsorption.
6. **Collection.** Each contribution starts unpolarized and passes through the existing direction-dependent throughput, including the in-medium radiance factor `1/n²`, applicable Mueller matrices and camera analyzer. The spectral camera paths use the original random streams. CPU double and HIP float/double share host source construction and integrate emission on the chosen backend.

## Reading the results

The [performance measurements](performance.md) use linear radiance before
exposure or clipping. With N3 enabled, the matched UV-off pass preserves
visible extinction, visible light scale, polarization, camera and seed.
Subtracting this reference before tone mapping produces the isolated
emission PNG. Displayed PNG values are nonlinear and can clip.

`performance.fluorescence` stores the UV-off brightness, contrast and
dark fraction, their signed changes, change in the tenth percentile of
Y, and distance between the two mean chromaticities. Colour shift is
`null` when either view is black. A percentage gain is undefined with a
black reference. The viewer displays a dash for those comparisons.
The return probe counts passive energy only. A [cut search](optimization.md)
recomputes excitation for every proposed geometry and reports the base
stone's pump budget plus paired spectral deltas per candidate. [Fluorescence objectives](optimization.md#fluorescence-objectives) use these pairs to optimize the UV contribution or lift in dark facets while limiting contrast loss.

## Scope and references

This steady-state experiment omits spatial zoning, directional pump
patterns, saturation, delayed emission, thermal kinetics, secondary
fluorescence and structural haze. Uniform excitation can overestimate
deep emission under strong absorption. The blue curve, UV coefficients
and yield are illustrative. A numerical power setting is neither an
irradiance measurement nor a fluorescence grade. A real stone requires
measured excitation, emission, absorption and lamp spectra.

- [GIA, 2013, Fluorescence Produced by Optical Defects in Diamond](https://my.gia.edu/gems-gemology/summer-2013-luo-fluorescence-optical-defects) describes N3 spectral structure and quenching by other defects.
- [GIA, 2021, Measurement and Characterization of the Effects of Blue Fluorescence on Diamond Appearance](https://doi.org/10.5741/GEMS.57.2.102) discusses UV-dependent brightness, colour and contrast.
- [GIA, 2024, Glowing Gems](https://www.gia.edu/gems-gemology/winter-2024-fluorescence-phosphorescence) describes the 415 nm N3 line and room-temperature blue band.
- [GIA, fluorescence and appearance](https://www.gia.edu/FAQ/gia-faq-effect-of-fluorescence-on-diamond-appearance) distinguishes fluorescence from structural scattering.
