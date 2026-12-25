#pragma once

// An ideal linear polarizer applied to the environment before the light enters
// the scene. The output frame is the existing deterministic world Stokes frame
// for PHYSICAL propagation, opposite the backward-traced environment ray.
#include "gemtrace/gpu_core.hpp"
#include <type_traits>

namespace gemtrace {
struct RenderConfig;

namespace lighting {
template<class Real> struct SourcePolarizer {
    int enabled=0;
    gpu::Vec3<Real> pass_axis{1,0,0};
    gpu::Vec3<Real> fallback_axis{0,0,1};

    GPU_HD gpu::Stokes<Real> stokes(gpu::Vec3<Real> backward_direction) const {
        if(!enabled) return {1,0,0,0};
        if(!gpu::finite(backward_direction) || !(gpu::length(backward_direction)>Real(0)))
            return {gpu::quiet_nan<Real>(),0,0,0};
        const auto k=gpu::normalize(-backward_direction);
        auto axis=pass_axis-k*gpu::dot(pass_axis,k);
        // Projection is undefined when the propagation direction is parallel
        // to the global pass axis. Use a camera-relative orthogonal axis at
        // that pole, rather than introducing a coordinate-dependent world axis.
        const Real tolerance=Real(64)*gpu::epsilon<Real>();
        if(gpu::length(axis)<=tolerance)
            axis=fallback_axis-k*gpu::dot(fallback_axis,k);
        if(!(gpu::length(axis)>tolerance))
            return {gpu::quiet_nan<Real>(),0,0,0};
        axis=gpu::normalize(axis);
        const auto frame=gpu::frame_rotation(k,axis,gpu::stokes_basis(k));
        // Unit unpolarized source power loses exactly half its intensity.
        // No hidden renormalization compensates for the filter loss.
        return frame*gpu::Stokes<Real>{Real(.5),Real(.5),0,0};
    }
};

template<class Real,class Other>
inline SourcePolarizer<Real> convert(const SourcePolarizer<Other>& source) {
    static_assert((std::is_same_v<Real,float> || std::is_same_v<Real,double>) &&
                  (std::is_same_v<Other,float> || std::is_same_v<Other,double>));
    const auto vector=[](gpu::Vec3<Other> value) {
        return gpu::Vec3<Real>{static_cast<Real>(value.x),static_cast<Real>(value.y),static_cast<Real>(value.z)};
    };
    return {source.enabled,vector(source.pass_axis),vector(source.fallback_axis)};
}

static_assert(std::is_trivially_copyable_v<SourcePolarizer<float>> && std::is_standard_layout_v<SourcePolarizer<float>>);
static_assert(std::is_trivially_copyable_v<SourcePolarizer<double>> && std::is_standard_layout_v<SourcePolarizer<double>>);
} // namespace lighting

void validate_source_polarizer_config(const RenderConfig&);
lighting::SourcePolarizer<double> make_source_polarizer(const RenderConfig&);
} // namespace gemtrace
