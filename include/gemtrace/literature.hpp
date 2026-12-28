#pragma once
#include "gemtrace/renderer.hpp"
#include <array>
#include <functional>

namespace gemtrace {
// Controlled, passive, clear-diamond experiments. Deliberately independent
// of the scene renderer, camera auto-framing and display transforms.
// The authors do not publish the multiplier. The figure setting is
// calibrated to Fig. 19. The index setting uses only the Sellmeier law.
inline constexpr double figure_scale=113.;
double index_scale();
struct PaperOptions {
    std::string spread_model="figure";
    std::string lower_reference="center";
    bool images=true, spots=false;
    int pupil_samples=0;
    double lens_mm=50;
    int camera_grid=2;
    double hood=15,camera_nm=550;
    int samples=131072, threads=0, width=144, frames=1, axes=1;
    double tilt=15, yaw=0;
    std::uint64_t seed=42;
};
struct CameraPixel {
    // Directional fractions in air, in order of increasing zenith angle.
    std::array<double,4> light{};
    double coverage=0,residual=0;
};
struct CameraBasis {
    std::vector<CameraPixel> pixels;
    CameraPixel sum;
};
CameraBasis camera_basis(const Mesh&,const PaperOptions&);
struct WeightedReturn {
    double wlr=0, glare=0, crown=0, other=0, residual=0, standard_error=0;
};
// Peak spectral spot on a finite observation hemisphere, for the
// photographic experiment only. Coordinates and radius are in mm.
inline constexpr double dome_radius=203.;
struct Flare {
    Vec3 direction, dome;
    double flux=0;
    int wavelength=0;
};
// Peak white-light spot of the 34/40.5/56 GIA reference in this transport
// model. A fixed exposure keeps a changing peak from redefining visibility.
inline constexpr double reference_peak=.00958788813359828;
struct StreakFire {
    std::vector<Flare> flares;
    double legacy=0, lamp_peak=0;
    double index=0, integral=0, residual=0, peak=0;
    std::size_t streaks=0;
    RenderResult infinity_map;
};
struct PaperView {
    double tilt=0, yaw=0;
    int hits=0;
    // Projected-area fractions. Leakage and failed colour pairs are
    // included in the denominator and kept out of the fire bins.
    double low=0, middle=0, high=0, leakage=0, unresolved=0, invalid_forward=0, invalid_reverse=0;
    std::array<double,4> forward{}, reverse{};
    std::array<double,6> radial{}, azimuth{};
    double index_forward=0,index_reverse=0;
    RenderResult aset, fire, source, rings, sectors;
};
inline constexpr std::array<int,4> aperture_stops{10,20,30,40};
struct ApertureSeries {std::array<RenderResult,4> images;};
ApertureSeries aperture_study(const Mesh&,int side,int samples,int threads,double focal);
WeightedReturn weighted_return(const Mesh&,const PaperOptions&);
StreakFire streak_fire(const Mesh&,const PaperOptions&);
PaperView primary_view(const Mesh&,const PaperOptions&,double tilt,double yaw);
int dispersion_bin(double mm);
void paper_study(const std::string& output,const std::string& profile,const std::string& method,
                 const std::string& cut,const CutParams& parameters,double star,const PaperOptions&,
                 const std::function<void(int)>& progress={});
} // namespace gemtrace
