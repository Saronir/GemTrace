# Flash events and measurements

A flash here is a connected bright region that changes relative to the lower brightness level at those detector pixels over the recorded sweep. This operational definition gives repeatable statistics for a specified path, light, detector and threshold. It does not identify a physical facet, predict perception or turn a simulation into an experimental observation.

## Read the tracks

In the work profile, GemTrace samples positive tilt angles from 0.125° to 16.125° at 25° yaw. Each of the 129 frames has 48 × 48 pixels. The simulation uses a 30° field and a Gaussian point spread function with 60 arcminutes full width at half maximum (FWHM). Time is inferred at a constant 8°/s. The fine increment of 0.125° corresponds to 15.625 ms per interval. Coarser steps retain subsets of those same frames and therefore share data.

Write $Y_{ip}$ for linear luminance at detector pixel $p$ of frame $i$. NaN denotes an unobserved pixel outside the visible gem. Take the mean over visible pixels in each frame, then average frame means with trapezoidal angular weights to obtain $\mu$. At each detector pixel let $B_p$ be the lower 20th percentile of the valid observations, using zero-based sorted index $\lfloor 0.2(n_p-1)\rfloor$.

For a multiplier $k$, a sample belongs to a bright region when both inequalities hold

$$
Y_{ip}>k\mu,\qquad
C_{ip}=\frac{Y_{ip}-B_p}{Y_{ip}+B_p}\ge 0.20.
$$

A zero denominator gives zero contrast. The contrast condition requires an increase of at least 50% above a positive baseline. A permanently bright pixel does not count as a flash. The study sweeps $k=1.5,2,3$. All thresholds apply to **linear** light before display mapping.

Use 26-neighbour connectivity in the volume of frame, row and column indices. Within a frame, horizontal, vertical and diagonal neighbours connect. Across adjacent frames, a bright sample connects to the same position and its eight immediate neighbours. Each connected component is one track. A single bright sample that is isolated in both time and space is excluded and contributes to the isolated count. A short event can still be retained if two neighbouring pixels light up in a single frame.

| Output | Meaning |
| --- | --- |
| **events** | Count of accepted tracks, including partially observed tracks |
| **onsets** | Number with an observed beginning |
| **frequency** | Onsets divided by the angular span, in events per degree |
| **rate_hz** | Onsets per second at the stated rotation speed |
| **area** | Maximum fraction of visible gem pixels covered by each track in one frame, averaged across tracks |
| **intensity** | Maximum spatial mean luminance of each track in one frame divided by $\mu$, averaged across tracks |
| **contrast** | Mean local temporal Michelson contrast of a track at its intensity peak, averaged across tracks |
| **duration** | Mean angular width of complete tracks in degrees |
| **duration_s** | Mean angular width of complete tracks divided by angular speed |

Reported timestamps in **events.csv** are angles in degrees. The start and end boundaries lie midway between consecutive frames. A track touching the first or last frame is censored at that edge. The same applies when any opening or closing pixel was outside the mask in the adjoining frame. In that case the closest observed angle supplies the edge and the observed duration can underestimate the full duration. Left-censored events contribute no onset. Right-censored events with a known beginning count toward frequency. Event records keep observed lengths, while aggregate durations use only complete events. Empty means are null and an empty sequence of events has zero frequency.

A positive change at a detector pixel may arise from facet motion across that pixel. A moving flash that travels more than one pixel per frame can split into several tracks. Touching tracks can merge, especially at low thresholds. Finer time steps can change the inferred background, the number of detected onsets and their connectivity. Missing single samples, finite movie boundaries and angular sampling limit the duration estimate. Compare all three thresholds and several steps on the same optical system.

A truly repeated, noiseless frame gives zero events, even if it contains bright highlights. The independent-repeat stationary comparison in **temporal.csv** measures the sampling floor of the facet-motion metric. It does not subtract false onsets from the flash rate. Check detector noise, residual registration error and false onsets separately on a physical stationary clip acquired with the same settings.

## Compare a calibrated physical recording

The optional comparison needs a recorded sequence from a matched optical setup. No measured sequence is bundled. The files under **films/** are simulated controls. Use a dark correction, a linear luminance calibration, unsaturated frames and fixed exposure. Register the measured silhouette and camera coordinates to the simulated field and synchronize the tilt at each exposure centre. Use the same effective optical FWHM and nominal stone and lighting model. Keep calibration records and the original camera images. A metadata identifier records provenance without verifying the instrument.

The interchange format is a NumPy NPZ archive with three entries. Load with object pickles disabled. The measurement must contain the same frame count, detector shape and centre angles as the simulation.

| Key | Type and units |
| --- | --- |
| **luma** | Floating-point array of shape (frames, rows, columns) containing calibrated nonnegative linear luminance. Use NaN outside the gem. |
| **angles** | Strictly increasing one-dimensional array of exposure-centre tilt angles in degrees |
| **metadata** | Scalar string containing a JSON object |

The metadata object needs these fields.

| Field | Required value |
| --- | --- |
| source | measurement for the physical file, simulation for renderer output |
| calibration | Nonempty calibration record identifier for a measurement |
| geometry | Six nominal coordinates in order of table fraction, crown angle in degrees, pavilion angle in degrees, culet fraction, lower-half fraction and girdle fraction |
| light | Matching simulation lighting preset |
| field_deg, yaw_deg, diameter_mm | Vertical field, azimuth and gem diameter |
| fwhm_arcmin | Effective Gaussian optical width in arcminutes |
| speed_deg_s | Constant rotation speed in degrees per second |
| exposure_s | Physical exposure duration in seconds. Simulation uses instantaneous samples with zero exposure. |

Match the nominal geometry and optical settings to numerical precision. Instrument uncertainty and differences between the manufactured and nominal cut require separate sensitivity tests. Do not relabel a mismatched recording to force a comparison.

The following Python function writes data returned by a calibrated acquisition workflow. It requires the measured inputs and contains no fabricated readings.

~~~python
import json
import numpy as np

def save_recording(path, luminance, angles, acquisition_metadata):
    info = dict(acquisition_metadata)
    if info.get("source") != "measurement":
        raise ValueError("Supply physical measurement metadata")
    np.savez_compressed(
        path,
        luma=np.asarray(luminance, dtype=float),
        angles=np.asarray(angles, dtype=float),
        metadata=np.array(json.dumps(info, allow_nan=False)),
    )
~~~

To compare a physical observation with the first studio repeat for N2 at 53.75%, use the following command after the work profile has finished and passed replay verification. Supply your own camera archive. Choose a new output path for each comparison.

~~~bash
bash examples/scintillation-work.sh compare \
  --name oec-5375 --light studio --repeat 0 --threshold 2 \
  --measurement camera.npz \
  --comparison-out results/n2-studio-comparison.json
~~~

For direct comparison in Python, pass the physical archive and one saved simulation from the same scene.

~~~python
import json
import numpy as np
from tools.research.scintillation.flashes import compare_measurement

def compare(physical_archive, simulation_archive):
    with np.load(simulation_archive, allow_pickle=False) as sim:
        info = json.loads(sim["metadata"].item())
        return compare_measurement(
            physical_archive, sim["luma"], sim["angles"], info,
            threshold=2.0, speed=info["speed_deg_s"],
        )
~~~

### Finite exposure and common support

For a shutter duration $t_e$ and angular speed $\omega$, the simulated exposure width is $w=\omega t_e$. It must fit within the smallest angular sampling interval. A centred rectangular shutter on a piecewise-linear interpolant gives the following corrected interior sample

$$
\widetilde Y_i=Y_i+
\frac{w}{8\Delta_-}(Y_{i-1}-Y_i)+
\frac{w}{8\Delta_+}(Y_{i+1}-Y_i),
$$

where $\Delta_-$ and $\Delta_+$ are the angular distances to the previous and next frames. The end frames extend constantly beyond the recorded sweep. The approximation cannot recover unobserved sub-frame peaks.

Both movies use the intersection of visible support after exposure filtering. A missing neighbour during the shutter interval removes the affected pixel from that exposure. **min_overlap** is the smallest per-frame intersection divided by union. A frame with no overlap fails. Small overlap deserves a registration check. The comparison returns separate tracks, summary metrics and signed simulation-minus-measurement differences. Intensity is relative to each sequence's own mean. The comparison does not establish absolute radiometric agreement. A single clip provides no independent estimate of the variance across stones, rigs or acquisition sessions.
