#pragma once

#include "gemtrace/renderer.hpp"
#include <cstdint>
#include <functional>
#include <string>
#include <vector>

namespace gemtrace {

struct HipDeviceInfo {
    int id=-1;
    std::string name, architecture, pci_bus_id;
    std::uint64_t total_memory_bytes=0;
    bool integrated=false;
};

// These symbols are available in both HIP and CPU-only builds. Enumeration
// returns an empty list when no HIP device exists; actual runtime failures are
// reported as exceptions rather than being mistaken for an absent device.
bool hip_backend_compiled();
std::vector<HipDeviceInfo> hip_devices();
RenderResult render_hip(const Mesh&, const Material&, const RenderConfig&,
                       const std::function<void(int)>& progress={});

#ifdef GEMTRACE_HIPRT_BENCH
void benchmark_hip_film(const Mesh&,const Material&,const RenderConfig&,const std::string& schedule,
                        const std::string& output,const std::string& traversal,int warmup);
#endif

} // namespace gemtrace
