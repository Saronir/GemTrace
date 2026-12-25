# v0.5.1 crystal boundary correction

A targeted zircon-like positive-uniaxial interface (ordinary index 1.93,
extraordinary 1.99; vertical axis) reproduced the v0.5.0 Maxwell power
failure when an extraordinary ray travelled almost along the optic axis and
met an almost tangential boundary. At angular perturbation 1e-5, the original
power sum was 0.99999956715651162, outside the 2e-8 gate.

The extraordinary E vector is now constructed from the transverse component
of the wavevector using the dispersion relation, avoiding cancellation of
nearly parallel vectors. Reflected modal roots use the known incident
wavevector and the difference between the modal dispersion polynomials.
This removes cancellation of nearly equal squared indices close to grazing
incidence, including conversion to the other mode. Coherent axial merging is
restricted to numerical degeneracy. The existing flux and field checks are
unchanged; no failed paths are discarded or normalized to conceal errors.

Errors now include pixel, wavelength, sample, seed, and boundary depth; flux
or field failures additionally include incident flux, indices, wavevector,
normal, axes and electric components.

The user's screenshot gives a 6.5 mm stone, aspect 1, soft-window lighting,
size 1.3, fill 1.2, rotation 20 degrees, D65, filters off, dispersion and
polarization on, and vertical optic axis. The cut, camera and sample count
were not visible. Original round-cut test renders at 256x256/128 spp and
320x320/64 spp at camera elevations 0, 35, 65, 89 completed without error;
therefore the targeted reproduced failure is not proof of the exact user
failure. If it persists, the new diagnostic should identify its interface.

CPU double remains the only uniaxial backend. No HIP device was available
for this hotfix, and no speedup or new material measurement is claimed.

Validation: all 12 Make host suites passed, including 96,686 crystal checks
(max power error 7.99e-15; max field residual 9.99e-16; max reciprocity
error 3.53e-14). All 30 viewer tests passed. A post-fix round zircon render
at 512x512, 64 spp, 65 degrees camera elevation, seed 42, max depth 192,
using the visible screenshot settings, completed 16,777,216 paths with
zero medium errors and zero depth-cap terminations. This is a representative
regression, not a recreation of the unknown cut/camera/sample settings.
