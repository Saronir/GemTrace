#pragma once
#include "gemtrace/renderer.hpp"
#include <array>
#include <optional>

namespace gemtrace {
// Spectral measurements use the requested transport. Directional measurements
// use a separate scalar, unpolarized, air/stone/air reference experiment.
struct ProbeSettings {
    double wavelength_nm=550;
    double tilt_deg=8;
    double rotation_deg=10;
    int grid=2; // subrays per axis for each pixel
    int frames=1, axes=1;
    std::vector<std::string> lights{};
    // Interior pixels in native camera order, before tone mapping or playback roll.
    // Arguments: pane, linear pixel index, physical facet ID, XYZ and fixed-index XYZ.
    std::function<void(int,std::size_t,int,Vec3,Vec3)> signal_writer{};
    // Angular FWHM of a Gaussian detector PSF in arcminutes. Zero is identity.
    double detector_fwhm=0;
    bool ensemble() const {return frames>1 || !lights.empty();}
};
double detector_pitch(double vertical_fov_deg, int height);
void apply_detector(RenderResult&, double vertical_fov_deg, double fwhm_arcmin);
struct DirectionalSample {
    bool hit=false, table=false, direct=false;
    double upper=0, lower=0, glare=0, absorbed=0, residual=0;
};
struct WindowView {
    double yaw=0, elevation=0;
    std::uint64_t hits=0, direct=0, table_hits=0, table_direct=0;
    double window() const {return hits ? double(direct)/hits : 0;}
    std::optional<double> table_window() const {
        if(!table_hits) return {};
        return double(table_direct)/table_hits;
    }
};
struct FluorescenceComparison {
    double uv_off_brightness=0, uv_off_contrast=0, uv_off_extinction=0;
    double delta_y=0, delta_contrast=0, delta_extinction=0;
    double dark_lift=0, color_shift=0;
};
struct FacetSignal {
    Vec3 xyz;
    int pixels=0;
};
struct Transition {
    double motion=0, colour=0, flash_area=0;
    int matched=0;
};
using Signals=std::vector<FacetSignal>;
Transition compare_facets(const Signals&,const Signals&);
struct Influence {
    int x=0, y=0, sample=0, hits=0, tir=0;
    double wavelength_nm=0, path_mm=0, inverse_survival=1;
    double share=0, squared_share_sum=0, effective_paths=0;
    double omitted_brightness=0, omitted_extinction=0, omitted_fire=0, omitted_motion=0;
    std::size_t interior_pixels=0, changed_pixels=0, dark_flips=0;
};
struct Pane {
    std::string rig;
    int axis=0, frame=0;
    double tilt=0, yaw=0, elevation=0;
    double upper=0, window=0, extinction=0, brightness=0, fire=0, scintillation=0;
    std::optional<Transition> change;
    std::optional<Influence> influence;
};
struct MotionStudy {
    int frames=0,axes=0,transitions=0;
    double motion=0,colour=0,flash_area=0,min_motion=1;
    double min_return=1,max_extinction=0,min_fire=infinity,min_brightness=infinity,max_contrast_loss=-1;
    std::vector<Pane> panes;
};
// Independent of the spectral scene, sampled once per geometry and per
// viewing direction respectively. The forward bins count projected area.
struct OpticalView {
    double tilt=0, yaw=0, spread=0, unpaired=0, leakage=0;
    int hits=0;
    double index_spread=0;
};
struct OpticalMetrics {
    double wlr=0, wlr_se=0, forward=0, min_forward=1, index_forward=0;
    int samples=0, width=0;
    std::uint64_t seed=0;
    std::vector<OpticalView> views;
};
struct Performance {
    std::optional<OpticalMetrics> optics;
    std::optional<MotionStudy> rocking;
    std::optional<FluorescenceComparison> fluorescence;
    std::size_t interior_pixels=0;
    int probe_grid=2;
    double brightness=0, contrast=0, extinction=0, chroma=0, fire=0, scintillation=0;
    Vec3 mean_xyz;
    double upper=0, lower=0, glare=0, absorbed=0, residual=0;
    WindowView view;
    std::array<WindowView,5> sweep;
    double worst_window=0;
    std::uint64_t paths=0, depth_terminated=0;
    std::uint64_t surface_hits=0, tir_events=0, roulette_terminated=0;
    double render_seconds=0;
    std::uint64_t replayed_pixels=0, float_medium_errors=0;
    double seconds=0;
};
// Single-view maps share one deterministic set of rays. The artistic
// lighting is only a display channel and never contributes to a score.
struct MapSet {
    RenderResult paths, window, pride, aset;
    Vec3 bands; // energy fractions for mid, low and high angles
    double below=0,unresolved=0;
    std::uint64_t primary_rays=0, hits=0;
    int threads=0;
    double seconds=0;
};
// Linear RGB encodes 0..45, 45..75 and 75..90 degree source elevations. Below the viewing hemisphere is black.
Vec3 aset_band(double cosine_from_observer);
MapSet render_maps(const Mesh&,const Material&,const RenderConfig&,const ProbeSettings&,
                   const std::function<void(int)>& progress={});

struct Measurement {
    Performance metrics;
    RenderResult beauty, paths, window, uv_off, emission;
    // Transient counterfactual for one pane. Consumed by the rocking reducer.
    RenderResult omitted;
    std::optional<Influence> influence;
};
DirectionalSample trace_directional(const Bvh&,Ray,double index,double sigma,
                                    double epsilon,int max_depth,bool window_only=false);
// Receives an aligned spectral frame and its facet change heatmap.
using FrameWriter=std::function<void(int,const RenderResult&,const RenderResult&)>;
Measurement measure(const Mesh&,const Material&,const RenderConfig&,const ProbeSettings&,
                    const std::function<void(int)>& progress={},const FrameWriter& frames={});
} // namespace gemtrace
