#include "gemtrace/renderer.hpp"
#include "gemtrace/hip_backend.hpp"
#include <stdexcept>

namespace gemtrace {
RenderResult render(const Mesh& mesh,const Material& material,const RenderConfig& config,
                    const std::function<void(int)>& progress) {
    validate_render_config(config);
    if(config.birefringence=="uniaxial") {
        auto result=render_crystal_cpu(mesh,material,config,progress);
        result.backend_message="Experimental uniaxial crystal transport uses CPU double; incoherent ordinary/extraordinary modes";
        return result;
    }
    if(config.backend=="cpu") return render_cpu(mesh,material,config,progress);
    if(config.backend=="hip") return render_hip(mesh,material,config,progress);

    // Automatic fallback applies only to device discovery. A failing GPU
    // allocation or kernel is reported rather than disguised as a CPU success.
    bool available=false;
    std::string explanation;
    if(!hip_backend_compiled()) explanation="HIP was not compiled into this executable; used CPU";
    else {
        try { available=!hip_devices().empty(); }
        catch(const std::exception& error) { explanation=std::string("HIP discovery unavailable: ")+error.what()+"; used CPU"; }
        if(!available&&explanation.empty()) explanation="No HIP device found; used CPU";
    }
    if(available) return render_hip(mesh,material,config,progress);
    if(config.device>=0)
        throw std::runtime_error("A specific GPU was requested but HIP is unavailable: "+explanation);
    auto result=render_cpu(mesh,material,config,progress);
    result.backend_message=explanation;
    return result;
}
} // namespace gemtrace
