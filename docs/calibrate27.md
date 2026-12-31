# Prepare a measured rocking sequence

This optional tool accepts a **registered linear luminance channel** with a corresponding detector mask and calibration frames. It corrects the dark offset and relative response of each pixel, then checks the output with the same reader used by the camera study. No physical measurements are supplied. A simulation-only run cannot establish experimental agreement.

## Acquire the data

1. Measure the specimen's proportions and diameter. Record the lighting arrangement, camera distance, field, detector orientation, effective point spread function and stage trajectory. Keep the calibration records and a link from their identifier to the original frames.
2. Lock the exposure time, lens, gain and lighting. Verify luminance linearity and spectral response independently. Inspect the sensor channels for clipping before demosaicing, registration, luminance conversion or binning. Saturation that occurred before those operations can be invisible in the final array.
3. Acquire dark frames with the sensor shielded and flat fields with spatially uniform illumination at the same exposure and gain. Keep the optics, detector coordinates and temperature stable. Use unsaturated flats with a signal comfortably above the dark background.
4. Register the gem's centre, scale, yaw and tilt to the simulated detector. Supply a binary silhouette for each frame unless the mask genuinely stays fixed. Use a fixed detector grid for the dark and flat maps. A changing warp requires sensor-coordinate calibration before resampling. In that case prepare the [calibrated interchange directly](flashes.md) with the additional v0.27.0 fields below.
5. Use a constant-speed sweep of increasing positive tilt and a common rectangular exposure. Record the tilt at the centre of each exposure. A rolling shutter, variable exposure or changing velocity needs a different model. Capture repeat sweeps and a stationary clip separately to characterize noise and drift.

The utility does not turn a display-encoded movie, a Bayer mosaic or an arbitrary grayscale image into photometric data. A luminance calibration is needed before interpreting a channel as relative luminance. Colour response and absolute photometry require extra measurements.

## Create the blank metadata file

Run these commands from the source root using Python with NumPy installed. Use a local acquisition folder outside the repository for real recordings.

~~~bash
session="$HOME/gemtrace-camera/session-01"
python3 -m tools.research.validation.calibrate template "$session/acquisition.json"
~~~

Fill in the JSON from the acquisition log. Blank values prevent conversion.

| Field | Meaning |
|---|---|
| source | Set to `"measurement"` only for real acquired data |
| calibration | Nonempty local calibration record identifier |
| linear_luminance | Set to `true` after verifying the linear luminance channel |
| saturation_dn | First unusable digital number in the raw input units |
| cut, material | `"old-european"` or `"round"`, with `"diamond"` |
| light | Matched model of the measured rig, one of `"studio"`, `"stripboxes"` or `"soft-window"` |
| field_deg | Vertical field of view, 5–60° |
| yaw_deg | Azimuth, 0–360° |
| diameter_mm | Measured diameter, 0.01–100 mm |
| fwhm_arcmin | Effective optical blur in arcminutes, 0–300. FWHM means full width at half maximum. |
| exposure_s | Positive exposure time in seconds |
| speed_deg_s | Positive angular speed in degrees per second |
| geometry | Named table fraction, crown and pavilion angles in degrees, and culet, lower-half and girdle fractions. A 53.75% lower half is entered as `0.5375`. |

Use the actual detector projection and lighting. A matching preset name alone cannot establish matched illumination. Arbitrary laboratory labels are omitted from the comparison report, but the prepared recording still contains the calibration identifier.

## Export registered arrays

Create `raw.npz` in the session directory from your own registered measurements. Use numeric arrays with object pickles disabled. Let F ≥ 3 denote the number of frames and N the detector side, 12–384 pixels.

| Key | Shape | Values |
|---|---|---|
| raw | F × N × N | Nonnegative uncorrected linear channel counts |
| angles | F | Strictly increasing exposure-centre tilts in degrees |
| mask | F × N × N or N × N | Boolean or integer, 1 inside the gem and 0 outside |
| dark | N × N or K × N × N | One dark map or repeated dark frames |
| flat | N × N or K × N × N | One uniform-field map or repeated flat fields before dark subtraction |

The following example requires arrays already obtained from the instrument.

~~~python
from pathlib import Path
import numpy as np

def export_registered(raw, angles, mask, dark, flat):
    path = Path.home() / "gemtrace-camera" / "session-01" / "raw.npz"
    with path.open("xb") as output:
        np.savez_compressed(output, raw=raw, angles=angles, mask=mask,
                            dark=dark, flat=flat)
~~~

Only corrected recordings belong inside the measurement directory. Keep raw arrays and calibration frames outside that directory.

~~~bash
python3 -m tools.research.validation.calibrate convert \
    "$session/raw.npz" "$session/acquisition.json" \
    "$session/measurements/stone.npz"

python3 -m tools.research.validation.calibrate check \
    "$session/measurements/stone.npz"

python3 -m tools.research.validation plan --profile camera \
    --measurements "$session/measurements"

python3 -m tools.research.validation start --profile camera \
    --measurements "$session/measurements" --jobs 4
~~~

The camera profile needs a matching CPU binary for rendering. Keep the measurement directory unchanged for resumption and replay. Use a fresh results directory with `--out` for a different set of recordings.

## What is corrected?

The tool checks all raw samples under the frame masks and every constituent dark and flat sample in the union of the masks. It rejects nonfinite or negative counts, saturation, empty silhouettes and nonpositive flat response. Repeated dark and flat exposures are averaged separately in floating point. With mean dark map $D$, mean uncorrected flat $F$, response $R=F-D$ and median response $R_*$ over the union of visible pixels, the corrected luminance is

$$
Y_{ip}=\max(0, X_{ip}-D_p)\frac{R_*}{R_p}.
$$

Pixels outside the gem are marked NaN. A single response map is used throughout the clip. The output records the minimum and maximum gain, the number of visible samples and the number clamped to zero after dark subtraction. Investigate large gains and frequent clamping. Clamping can bias dark-region measurements.

The corrected NPZ contains `luma`, `angles` and scalar JSON `metadata`. The converter orders the six geometry coordinates as table, crown, pavilion, culet, lower half and girdle. For an already calibrated interchange file, add `cut` and `material` to the earlier metadata fields and run the `check` command directly. Avoid applying dark and flat corrections a second time.

The exposure must fit inside the shortest frame interval and lie entirely within the tilt range [0.1°, 30°]. The camera study requires at least 90% silhouette intersection over union in each frame. It uses one global gain over the common visible support, preserving changes through the clip. This tests spatial and temporal signal shape under a specified model. It cannot verify absolute luminous efficiency.
