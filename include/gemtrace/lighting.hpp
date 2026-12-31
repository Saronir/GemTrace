#pragma once

// Directional environment-lighting data are built once on the host, then
// evaluated identically by the CPU reference and float/double HIP transport.
// No strings, pointers, allocation, or host math enter the device evaluator.
#include "gemtrace/gpu_core.hpp"
#include <type_traits>

namespace gemtrace {
struct RenderConfig;
double box_solid_angle(double half_width,double half_height,double softness);

namespace lighting {
enum class EnvironmentMode : int { Studio, Daylight, Uniform, LightTent, DarkField };
inline constexpr int max_softboxes=4;

template<class Real> struct Softbox {
    gpu::Vec3<Real> axis, right, up;
    Real half_w=0, half_h=0, intensity=0;
};

template<class Real> GPU_HD inline Real smoothstep(Real value) {
    const Real t=gpu::clamp(value,Real(0),Real(1));
    return t*t*(Real(3)-Real(2)*t);
}

// Softness is the fraction of each half extent reserved for an inward cubic
// edge feather. The outer support never grows when softness is increased.
template<class Real>
GPU_HD inline Real rectangular_coverage(const Softbox<Real>& box,gpu::Vec3<Real> direction,Real softness) {
    const Real projection=gpu::dot(direction,box.axis);
    if(!(projection>Real(0))) return Real(0);
    const Real x=gpu::abs(gpu::dot(direction,box.right));
    const Real y=gpu::abs(gpu::dot(direction,box.up));
    const Real bound_x=box.half_w*projection,bound_y=box.half_h*projection;
    if(!(x<bound_x && y<bound_y)) return Real(0);
    if(softness==Real(0)) return Real(1);
    return smoothstep((Real(1)-x/bound_x)/softness)*
           smoothstep((Real(1)-y/bound_y)/softness);
}

// Both cosine thresholds are host prepared. Equal thresholds mean a hard
// circular edge; otherwise the interpolation is continuous at both ends.
template<class Real>
GPU_HD inline Real circular_coverage(Real cosine,Real outer_cosine,Real inner_cosine) {
    if(!(cosine>outer_cosine)) return Real(0);
    if(!(inner_cosine>outer_cosine)) return Real(1);
    return smoothstep((cosine-outer_cosine)/(inner_cosine-outer_cosine));
}

// The annular source occupies outer_cosine < cosine < inner_cosine.
// Each edge feathers inward across softness/2 of the cosine support width;
// softness=1 meets at the radial midpoint without extending the dark hole.
template<class Real>
GPU_HD inline Real annular_coverage(Real cosine,Real outer_cosine,Real inner_cosine,Real softness) {
    if(!(cosine>outer_cosine && cosine<inner_cosine)) return Real(0);
    if(softness==Real(0)) return Real(1);
    const Real edge=Real(.5)*softness*(inner_cosine-outer_cosine);
    return smoothstep((cosine-outer_cosine)/edge)*smoothstep((inner_cosine-cosine)/edge);
}

template<class Real> struct Environment {
    EnvironmentMode mode=EnvironmentMode::Studio;
    int box_count=0;
    Softbox<Real> boxes[max_softboxes];
    Real fill=1, softness=0;
    Real lower_fill=Real(.025), upper_fill=Real(.12), upper_gradient=Real(.18);
    Real horizon_width=0;
    Real daylight_fill=Real(.4), daylight_gradient=Real(.7), daylight_intensity=Real(35);
    gpu::Vec3<Real> daylight_axis;
    Real daylight_outer_cosine=Real(.995), daylight_inner_cosine=Real(.995);
    gpu::Vec3<Real> obstruction_axis;
    Real obstruction_outer_cosine=1, obstruction_inner_cosine=1, obstruction_transmission=1;
    gpu::Vec3<Real> darkfield_axis;
    Real darkfield_outer_cosine=0, darkfield_inner_cosine=1;
    Real darkfield_intensity=0, darkfield_fill=0;

    gpu::Vec3<Real> observer_axis;
    Real observer_outer=1, observer_inner=1, observer_opacity=0;

    GPU_HD Real radiance(gpu::Vec3<Real> direction) const {
        const Real value=unobstructed(direction);
        if(observer_opacity==Real(0))return value;
        const Real coverage=circular_coverage(gpu::dot(direction,observer_axis),observer_outer,observer_inner);
        return value*(Real(1)-observer_opacity*coverage);
    }
    GPU_HD Real unobstructed(gpu::Vec3<Real> direction) const {
        if(mode==EnvironmentMode::Uniform) return fill;
        if(mode==EnvironmentMode::DarkField) {
            const Real weight=annular_coverage(gpu::dot(direction,darkfield_axis),
                darkfield_outer_cosine,darkfield_inner_cosine,softness);
            return darkfield_fill*fill+darkfield_intensity*weight;
        }
        const Real upper=gpu::max(Real(0),direction.y);
        Real result;
        if(horizon_width>Real(0)) {
            // New rigs have a smooth transition between the backing surface
            // and the upper environment. Legacy rigs retain their exact step.
            const Real blend=smoothstep((direction.y+horizon_width)/(Real(2)*horizon_width));
            const Real sky=upper_fill+upper_gradient*upper;
            result=lower_fill+(sky-lower_fill)*blend;
        } else {
            result=direction.y<Real(0) ? lower_fill : upper_fill+upper_gradient*upper;
        }
        if(mode==EnvironmentMode::Daylight) result+=daylight_fill+daylight_gradient*upper;
        // Keep the legacy arithmetic order at the default controls.
        if(fill!=Real(1)) result*=fill;
        if(mode==EnvironmentMode::Daylight) {
            const Real weight=circular_coverage(gpu::dot(direction,daylight_axis),
                                                daylight_outer_cosine,daylight_inner_cosine);
            if(weight>Real(0)) result+=daylight_intensity*weight;
        } else {
            for(int i=0;i<box_count;++i) {
                const Real weight=rectangular_coverage(boxes[i],direction,softness);
                if(weight>Real(0)) result+=boxes[i].intensity*weight;
            }
        }
        if(mode==EnvironmentMode::LightTent) {
            // Approximate the small lens/camera opening in a surrounding tent.
            // It follows the viewing direction, independently of rig rotation.
            const Real weight=circular_coverage(gpu::dot(direction,obstruction_axis),
                                                obstruction_outer_cosine,obstruction_inner_cosine);
            result*=Real(1)-(Real(1)-obstruction_transmission)*weight;
        }
        return result;
    }
};

template<class Real,class Other>
inline Environment<Real> convert(const Environment<Other>& source) {
    static_assert((std::is_same_v<Real,float> || std::is_same_v<Real,double>) &&
                  (std::is_same_v<Other,float> || std::is_same_v<Other,double>));
    const auto vector=[](gpu::Vec3<Other> v) {
        return gpu::Vec3<Real>{static_cast<Real>(v.x),static_cast<Real>(v.y),static_cast<Real>(v.z)};
    };
    Environment<Real> result;
    result.mode=source.mode;result.box_count=source.box_count;
    for(int i=0;i<max_softboxes;++i) {
        const auto& b=source.boxes[i];
        result.boxes[i]={vector(b.axis),vector(b.right),vector(b.up),
                        static_cast<Real>(b.half_w),static_cast<Real>(b.half_h),static_cast<Real>(b.intensity)};
    }
    result.observer_axis=vector(source.observer_axis);
    result.observer_outer=static_cast<Real>(source.observer_outer);
    result.observer_inner=static_cast<Real>(source.observer_inner);
    result.observer_opacity=static_cast<Real>(source.observer_opacity);
    result.fill=static_cast<Real>(source.fill);result.softness=static_cast<Real>(source.softness);
    result.lower_fill=static_cast<Real>(source.lower_fill);
    result.upper_fill=static_cast<Real>(source.upper_fill);
    result.upper_gradient=static_cast<Real>(source.upper_gradient);
    result.horizon_width=static_cast<Real>(source.horizon_width);
    result.daylight_fill=static_cast<Real>(source.daylight_fill);
    result.daylight_gradient=static_cast<Real>(source.daylight_gradient);
    result.daylight_intensity=static_cast<Real>(source.daylight_intensity);
    result.daylight_axis=vector(source.daylight_axis);
    result.daylight_outer_cosine=static_cast<Real>(source.daylight_outer_cosine);
    result.daylight_inner_cosine=static_cast<Real>(source.daylight_inner_cosine);
    result.obstruction_axis=vector(source.obstruction_axis);
    result.obstruction_outer_cosine=static_cast<Real>(source.obstruction_outer_cosine);
    result.obstruction_inner_cosine=static_cast<Real>(source.obstruction_inner_cosine);
    result.obstruction_transmission=static_cast<Real>(source.obstruction_transmission);
    result.darkfield_axis=vector(source.darkfield_axis);
    result.darkfield_outer_cosine=static_cast<Real>(source.darkfield_outer_cosine);
    result.darkfield_inner_cosine=static_cast<Real>(source.darkfield_inner_cosine);
    result.darkfield_intensity=static_cast<Real>(source.darkfield_intensity);
    result.darkfield_fill=static_cast<Real>(source.darkfield_fill);
    return result;
}

static_assert(std::is_trivially_copyable_v<Environment<float>> && std::is_standard_layout_v<Environment<float>>);
static_assert(std::is_trivially_copyable_v<Environment<double>> && std::is_standard_layout_v<Environment<double>>);
} // namespace lighting

void validate_lighting_config(const RenderConfig&);
lighting::Environment<double> make_lighting(const RenderConfig&);
} // namespace gemtrace
