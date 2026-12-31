# Uniaxial pleochroism

A crystal can absorb different parts of the spectrum according to the polarization of the light inside it. In the uniaxial case there are two independent absorption spectra. This is called **dichroism**. **Birefringence** is the corresponding difference in real refractive indices. It can change paths and polarization even with absorption disabled. GemTrace lets you compare these contributions with the same shape and lighting.

## A controlled first look

Build once, then run either preset in its own terminal.

```bash
make -j"$(nproc)"
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset pink-sapphire
```

```bash
python3 tools/viewer.py --binary build/gemtrace --port 0 --preset tourmaline
```

Both show a round brilliant under a D65 light tent at camera elevation 89°, with an unpolarized source and the camera analyzer fixed at 0°. The sapphire is 6.5 mm across. The tourmaline is 1 mm across because the sampled overgrowth absorbs strongly. These dimensions are **cut widths**. The source specimens were wafers of different thicknesses. Selecting a material in the drop-down preserves your current width and lighting.

1. Under **The stone → Crystal orientation**, set **Across**, then **Table normal**. Compare the central facets. The first orientation favours the parallel curve for nearly straight paths through the table. Looking along the axis leaves only the transverse response. Internal reflections can redirect a ray and change its mode, so individual facets need not match a simple plate.
2. Return to **Across**, set **Pleochroism → Off** and compare again at that identical orientation. Both modes now use the perpendicular spectrum. The paths still follow the two real refractive indices. This comparison isolates the effect of differential absorption. Rotating the crystal alone changes both path geometry and absorption.
3. Restore **Auto** and set the analyzer to **None** for ordinary viewing. Both modes can contribute with different path lengths. Adjust yaw or elevation while watching the preview. **To lens** takes the camera direction at the moment you press the button. The axis then stays fixed if you orbit the camera.
4. Probe the two **Through 1 mm** curves. These are bulk intensity transmissions at the current concentration multiplier. They omit surfaces, the illumination spectrum and the camera response. Moving the wavelength probe only reads the graph. It does not filter or rerender the image.

At 550 nm with the multiplier at one, the reference values are

| Profile | α perpendicular (mm⁻¹) | α parallel (mm⁻¹) | Perpendicular transmission, 1 mm | Parallel transmission, 1 mm |
| --- | ---: | ---: | ---: | ---: |
| `pink-sapphire` | 0.223 | 0.075 | 80.0% | 92.8% |
| `tourmaline` | 1.897 | 0.501 | 15.0% | 60.6% |

The original `sapphire` is the illustrative blue stone. It and `ruby` retain their previous absorption and default transport. The [source notes](../data/pleochroism/README.md) document the samples, conversions, approximations and index choices.

## Reproduce the experiment

```bash
python3 tools/compare_axes.py --binary build/gemtrace --threads 6
# Optional figure requires Matplotlib and NumPy.
python3 tools/plot_axes.py
```

The first command traces six 256 × 256 renders at 384 samples per pixel. It writes PNGs, JSON sidecars and `sweep.csv` in `results/axes/`. It checks the renderer version, active model, CPU double selection, path accounting, mode conversion, medium errors and depth terminations. The second command places the same PNGs next to the spectra in `results/axes/comparison.png`. See the [release results](validation-v0.22.0.md).

For a single render, change `--pleochroism on` to `off` and the output name for a matched control.

```bash
mkdir -p renders/local
./build/gemtrace render --cut round --diameter 6.5 --material pink-sapphire \
  --birefringence uniaxial --pleochroism on --optic-axis-yaw 90 --optic-axis-elevation 0 \
  --yaw 0 --elevation 89 --analyzer 0 --light light-tent --illuminant d65 \
  --background dark --exposure 0.2 --max-depth 256 --seed 42 --width 256 --height 256 \
  --spp 384 --backend cpu --precision double --output renders/local/across.png

./build/gemtrace spectrum --material tourmaline --output renders/local/tourmaline.csv
./build/gemtrace inspect --material pink-sapphire
```

The CLI automatically selects `--birefringence uniaxial` for the two new profiles if the option is omitted. From C++, set `RenderConfig::birefringence` to `"uniaxial"` explicitly. This path requires polarized spectral beauty on CPU double. Automatic device selection is supported. Explicit HIP, GPU-device or float choices are rejected for this path.

| Setting | Effect |
| --- | --- |
| `--pleochroism auto` | Use the pair when the profile supports it and uniaxial transport is active. |
| `--pleochroism on` | Require both conditions and reject incompatible requests. |
| `--pleochroism off` | Use the perpendicular coefficient for both modes. |
| `--birefringence off` | Use the scalar index and perpendicular absorption. The sapphire scalar index uses the legacy ordinary fit. |
| `--absorption-scale 0` | Remove bulk loss while retaining the selected interface physics. |
| `--dispersion-scale 0` | Freeze both principal indices separately at 550 nm. Absorption remains spectral. The tourmaline proxy already has constant indices. |

The `spectrum` export for these profiles contains `wavelength_nm,n_o,n_e,alpha_perp_per_mm,alpha_parallel_per_mm`. Use `--birefringence off` for the three-column scalar format. The scalar CSV importer only accepts three columns. Paired import is outside this release. Render JSON records the requested setting under `render.pleochroism`, the effective state under `crystal.pleochroism_active`, the source, model and **unscaled** 550 nm coefficients for the paired materials. Scale is recorded separately.

## Transport model

The axis is a unit vector in the stone's frame. For yaw $\psi$ and elevation $\eta$, converted from degrees to radians,

$$
\mathbf c = (\cos\eta\sin\psi,\ \sin\eta,\ \cos\eta\cos\psi).
$$

The table normal is $+Y$. Because $\mathbf c$ and $-\mathbf c$ are equivalent, the viewer shows $\arccos|\mathbf c\cdot\hat{\mathbf v}|$ for the central view direction $\hat{\mathbf v}$. That angle is only a guide for the camera. The renderer recomputes absorption for **each internal segment**.

For a real wavelength $\lambda$, interpolate the digitized principal intensity coefficients $\alpha_\perp(\lambda)$ and $\alpha_\parallel(\lambda)$ linearly in wavelength. The lossless uniaxial boundary solver gives a complex electric field $\mathbf E$ for each propagating mode. With concentration multiplier $s$ and energy-ray length $L$ in mm, the effective attenuation is

$$
f=\frac{|\mathbf c\cdot\mathbf E|^2}{\mathbf E^\dagger\mathbf E},
\qquad
\alpha_{\rm eff}=s\big[(1-f)\alpha_\perp+f\alpha_\parallel\big],
\qquad
W_{\rm out}=W_{\rm in}\exp(-\alpha_{\rm eff} L).
$$

This is a weak-loss, electric-field projection model. A common phase or amplitude factor cancels in $f$. The ordinary mode and the degenerate transverse field along the optic axis have $f=0$. When propagation is perpendicular to the optic axis, the extraordinary mode has $f=1$. At oblique incidence the extraordinary field generally has both components. Using its solved field accounts for the difference between the directions of electric field and displacement. Power follows the Poynting ray, including walk-off. After reflection or mode conversion the next segment uses the new field. The per-segment exponential composes under subdivision of a uniform path.

Separated modes contribute **incoherent powers**. For an unpolarized beam normal to a plate with the c-axis in its face, ignoring interfaces and setting $s=1$,

$$
T_{\rm unpol}(\lambda,L)=
\tfrac12\left[\exp(-\alpha_\perp L)+\exp(-\alpha_\parallel L)\right].
$$

Taking the exponential of the mean coefficient would understate transmission whenever the two coefficients differ. This plate check uses the principal directions in Shen et al. The paper's oblique wafer construction mixes transmittances. GemTrace instead propagates an effective coefficient for each local eigenwave. The agreement at a principal orientation does not establish oblique accuracy.

## Scope

The [crystal boundary model](birefringence.md) uses real indices with bulk loss applied separately. It omits a full complex-permittivity boundary solve, coherent interference, spatial zoning, scatter, strain, optical activity, biaxial crystals and Cr fluorescence. Nominal densities are 4.00 and 3.05 g/cm³ and affect estimated mass only.

The camera component of analysis and cut search can use the crystal renderer. Directional return, leakage and other geometric probes remain scalar and use perpendicular absorption. Their maps cannot validate pleochroism. Diamond-only literature metrics retain their existing restrictions. The viewer adjusts a single fixed orientation and does not optimize that orientation.
