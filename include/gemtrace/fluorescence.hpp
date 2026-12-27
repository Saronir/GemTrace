#pragma once
#include <array>
#include <string>

namespace gemtrace {
struct Mesh;
struct Material;

// Independent, diffuse, monochromatic pump. All coefficients are illustrative.
struct FluorescenceSettings {
    std::string model="off";
    double uv_power=.1, visible_scale=1;
    double n3_absorption=.4, uv_loss=0, visible_extinction=0; // mm^-1
    double quantum_yield=.5, quenching=0;
    bool enabled() const { return model=="n3"; }
    double visible() const { return enabled() ? visible_scale : 1.; }
    double extinction() const { return enabled() ? visible_extinction : 0.; }
    double yield() const { return quantum_yield*(1-quenching); }
};
inline constexpr double pump_nm=365;
struct PumpBudget {
    int rays=0;
    // All powers are in the renderer's relative radiometric units.
    double incident=0, reflected=0, escaped=0, absorbed_n3=0, absorbed_other=0;
    double residual=0, emitted=0;
};
struct FluorescenceSource {
    PumpBudget budget;
    // Isotropic source per mm per nm per steradian at 380..780 nm.
    std::array<double,401> emission{};
};
void validate_fluorescence(const FluorescenceSettings&);
FluorescenceSource make_fluorescence(const Mesh&,const Material&,const FluorescenceSettings&);
} // namespace gemtrace
