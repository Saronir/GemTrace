#include "gemtrace/hip_backend.hpp"
#include <stdexcept>

namespace gemtrace {
bool hip_backend_compiled() { return false; }
std::vector<HipDeviceInfo> hip_devices() { return {}; }
RenderResult render_hip(const Mesh&,const Material&,const RenderConfig&,
                       const std::function<void(int)>&) {
    throw std::runtime_error(
        "This GemTrace binary was built without HIP support. Use --backend cpu, "
        "or rebuild with -DGEMTRACE_ENABLE_HIP=ON and an installed AMD HIP SDK/ROCm toolchain.");
}
} // namespace gemtrace
