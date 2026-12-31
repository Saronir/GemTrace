#pragma once

// Included by the experimental HIP translation unit only. Pin host and
// device headers together: the BVH layout is specific to the RT IP level.
#include <hip/hip_version.h>
#include <hiprt/hiprt.h>
#include <hiprt/impl/hiprt_device_impl.h>

#if HIPRT_API_VERSION != 3002 || HIPRT_HASH_VERSION != 0xceba893 || HIP_VERSION_MAJOR < 7
#error "Use tools/build_hiprt.sh with HIP RT 3.2.0.ceba893 and ROCm 7 or newer."
#endif
#if defined(__HIP_DEVICE_COMPILE__) && (!defined(__gfx1201__) || HIPRT_RTIP != 31)
#error "This benchmark targets gfx1201 with RT IP 3.1. No emulated fallback."
#endif

// HIP RT normally generates these hooks when compiling a kernel with HIPRTC.
// This AOT triangle-only kernel supplies no custom primitives or filters.
__device__ inline bool intersectFunc(uint32_t,uint32_t,const hiprtFuncTableHeader&,
                                     const hiprtRay&,void*,hiprtHit&) { return false; }
__device__ inline bool filterFunc(uint32_t,uint32_t,const hiprtFuncTableHeader&,
                                  const hiprtRay&,void*,const hiprtHit&) { return false; }

namespace gemtrace::gpu {
struct RtTraversal {
    hiprtGeometry geometry;
    std::uint32_t count;

    __device__ bool operator()(const Ray<float>& ray,const SceneView<float>& scene,Hit<float>& out) const {
        hiprtRay query;
        query.origin=make_float3(ray.origin.x,ray.origin.y,ray.origin.z);
        query.direction=make_float3(ray.direction.x,ray.direction.y,ray.direction.z);
        query.minT=scene.settings.epsilon*.1f;
        hiprtGeomTraversalClosest traversal(geometry,query);
        const auto hit=traversal.getNextHit();
        // A broken traversal must never look like an escape into the light.
        if(traversal.getCurrentState()==hiprtTraversalStateStackOverflow) __builtin_trap();
        if(!hit.hasHit()) return false;
        if(hit.primID>=count || !gpu::finite(hit.t) || hit.t<query.minT) __builtin_trap();
        // Primitive order is exactly the order uploaded by RtGeometry. Keep
        // GemTrace's facet orientation, including on internally reflected rays.
        const auto& triangle=scene.triangles[hit.primID];
        out={hit.t,ray.origin+ray.direction*hit.t,triangle.normal,triangle.original_index,
             dot(ray.direction,triangle.normal)<0.f};
        return true;
    }
};
} // namespace gemtrace::gpu
