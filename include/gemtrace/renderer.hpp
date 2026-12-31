#pragma once
#include "gemtrace/geometry.hpp"
#include "gemtrace/fluorescence.hpp"
#include "gemtrace/material.hpp"
#include "gemtrace/illuminant.hpp"
#include <cstdint>
#include <functional>
#include <optional>
#include <string>
#include <vector>

namespace gemtrace {
struct RenderConfig {
    int width=640, height=640, spp=256, threads=0, max_depth=96;
    std::uint64_t seed=42;
    double yaw_deg=25, elevation_deg=65, fov_deg=30, exposure=0;
    double absorption_scale=1, dispersion_scale=1;
    bool polarization=true, analyzer_enabled=false;
    double analyzer_angle_deg=0, temperature_kelvin=6500;
    bool source_polarizer_enabled=false;
    double source_polarizer_angle_deg=0;
    // Experimental incoherent uniaxial transport is explicitly selected.
    // The optic axis uses the same world yaw/elevation convention as the camera.
    std::string birefringence="off";
    // auto uses paired spectra when available in uniaxial transport. "off"
    // holds the ordinary absorption fixed without changing boundary physics.
    std::string pleochroism="auto";
    double optic_axis_yaw_deg=0, optic_axis_elevation_deg=90;
    std::string light="studio", background="dark", mode="beauty";
    // Rotation is around world +Y; size scales source tangent-plane extents.
    // Fill scales ambient illumination. Softness -1 chooses each rig's default.
    double light_rotation_deg=0, light_size=1, light_fill=1, light_softness=-1;
    std::string illuminant="auto", illuminant_csv;
    std::string backend="cpu", precision="auto";
    int device=-1, gpu_batch_spp=64;
    FluorescenceSettings fluorescence;
    // Independent jitter within wavelength strata. Default retains the original stream.
    std::optional<std::uint64_t> wavelength_seed{};
    int packet_size=8;
    std::string pixel_sampler="iid", wave_sampler="packet";
    // Scale panel tangents and relative radiance of the first panel.
    double box_width=1, box_height=1, box_balance=1;
    std::string box_power="native";
    double observer_deg=0, observer_opacity=1; // angular radius of the observer around the lens
    // Optional illustrative growth zones and rutile bundles for sapphire beauty renders.
    bool trans_zoning=false;
    double silk=0;
    // Experimental CPU continuation rule. Influence collects per-pixel
    // diagnostics without modifying the ordinary image or random stream.
    bool keep_tir=false, influence=false;
    // Zero retains the per-pose auto-fit. A positive value fixes the orbit radius.
    double camera_distance_mm=0;
};
struct RenderStats {
    std::uint64_t paths=0, primary_hits=0, surface_hits=0, tir_events=0;
    std::uint64_t escaped=0, roulette_terminated=0, depth_terminated=0;
    std::uint64_t absorbed=0, medium_errors=0;
    // HIP Automatic precision only. These describe the discarded first
    // attempts and are never added to terminal counts for the final film.
    std::uint64_t replayed_pixels=0, float_medium_errors=0;
    std::uint64_t crystal_ordinary_segments=0, crystal_extraordinary_segments=0;
    std::uint64_t crystal_mode_conversions=0;
    double seconds=0;
    int threads=0;
};
struct PixelInfluence {
    int sample=-1, hits=0, tir=0;
    double wavelength_nm=0, path_mm=0, inverse_survival=1;
    double peak_y=0, squared_y=0;
    Vec3 omitted_rgb;
};
struct RenderResult {
    int width=0, height=0;
    std::vector<Vec3> linear_rgb;
    RenderStats stats;
    std::string illuminant_name, illuminant_description;
    Vec3 illuminant_white_xyz;
    std::string backend="cpu", precision="double", device_name, device_architecture;
    std::string backend_message;
    int device_id=-1;
    PumpBudget pump;
    // Empty on normal renders. Retain only one candidate per source pixel.
    std::vector<PixelInfluence> leaders;
};
Illuminant illuminant_for_config(const RenderConfig&);
void validate_render_config(const RenderConfig&);
double orbit_distance(double auto_fit,const RenderConfig&);
RenderResult render_exposure(const Mesh&,const Material&,const RenderConfig&,
                             const std::vector<double>& elevations,
                             const std::function<void(int)>& progress={});
// Each sample is a single-wavelength path. Groups of up to eight correlated
// paths share random numbers to reduce chromatic noise; wavelengths are
// stratified. Each pixel's RNG is independent of worker scheduling.
RenderResult render(const Mesh&, const Material&, const RenderConfig&,
                    const std::function<void(int)>& progress={});
RenderResult render_cpu(const Mesh&, const Material&, const RenderConfig&,
                        const std::function<void(int)>& progress={});
RenderResult render_crystal_cpu(const Mesh&, const Material&, const RenderConfig&,
                               const std::function<void(int)>& progress={});
void write_png(const std::string&, const RenderResult&, double exposure=0,
               bool tone_map=true);
void write_pfm(const std::string&, const RenderResult&);
} // namespace gemtrace
