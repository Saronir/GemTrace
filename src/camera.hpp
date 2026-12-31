#pragma once
#include "gemtrace/renderer.hpp"

namespace gemtrace::detail {
struct Camera {
    Vec3 eye, forward, right, up;
    double tan_half, aspect;
    Camera(const Mesh& m,const RenderConfig& c) {
        const auto bb=bounds(m);
        const Vec3 center=(bb.lo+bb.hi)*.5;
        const double yaw=radians(c.yaw_deg), elevation=radians(c.elevation_deg);
        const Vec3 out{std::cos(elevation)*std::sin(yaw),std::sin(elevation),std::cos(elevation)*std::cos(yaw)};
        forward=-out; right=normalize(cross(forward,Vec3{0,1,0})); up=cross(right,forward);
        tan_half=std::tan(radians(c.fov_deg)*.5); aspect=static_cast<double>(c.width)/c.height;
        double distance=0;
        for(Vec3 v:m.vertices) {
            const Vec3 p=v-center;
            distance=std::max(distance,dot(p,out)+1.14*std::max(std::abs(dot(p,right))/(tan_half*aspect),std::abs(dot(p,up))/tan_half));
        }
        eye=center+out*orbit_distance(distance,c);
    }
    Ray ray(double x,double y,int width,int height) const {
        return {eye,normalize(forward+right*((2*x/width-1)*aspect*tan_half)+up*((1-2*y/height)*tan_half))};
    }
};
} // namespace gemtrace::detail
