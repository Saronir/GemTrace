#pragma once
#include "gemtrace/performance.hpp"

namespace gemtrace::detail {
inline Vec3 xyz(Vec3 rgb) {
    // Inverse of the linear D65 matrix used by the renderer. Keep negative RGB.
    return {dot(rgb,{.4124564,.3575761,.1804375}),
            dot(rgb,{.2126729,.7151522,.0721750}),
            dot(rgb,{.0193339,.1191920,.9503041})};
}
inline Vec3 uv(Vec3 v) {
    double d=v.x+15*v.y+3*v.z;
    return d>1e-12 ? Vec3{4*v.x/d,9*v.y/d,0} : Vec3{};
}
Measurement measure_view(const Mesh&,const Material&,const RenderConfig&,const ProbeSettings&,
                         const std::function<void(int)>&,std::vector<bool>& mask,bool sweep,
                         const Performance* cached=nullptr,RenderResult* frozen=nullptr);
} // namespace gemtrace::detail
