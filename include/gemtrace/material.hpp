#pragma once

#include <string>
#include <vector>

namespace gemtrace {
struct AbsorptionBand {
    double center_nm;
    double sigma_nm;
    double amplitude_per_mm;
};
struct MaterialSample {
    double wavelength_nm;
    double n;
    double absorption_per_mm;
};
enum class IndexModel { DiamondSellmeier, SapphireSellmeier, SpinelCauchy,
                        SilicaSellmeier, QuartzGhosh, CalciteGhosh,
                        IllustrativeCauchy, SiC6H, Tabulated };
enum class UniaxialModel { None, Sapphire1972, QuartzGhosh, CalciteGhosh,
                          IllustrativeCauchy, SiC6H };

enum class PolarizedProfile { None, PinkSapphire, RosinaOGR };
struct PrincipalAbsorption {
    double perpendicular, parallel; // intensity coefficients in mm^-1, E relative to c
};

struct Material {
    std::string name = "diamond";
    std::string description = "Clear diamond: Turri et al. Sellmeier index";
    // Nominal bulk density used only for a mass estimate; never light transport.
    // Unknown density (custom CSV) is 0 and must not be presented as measured mass.
    double density_g_cm3 = 3.515;
    IndexModel index_model = IndexModel::DiamondSellmeier;
    UniaxialModel uniaxial_model = UniaxialModel::None;
    // Optional educational Cauchy model n=A+B/lambda_um^2; never a measured fit.
    double cauchy_a=1.5, cauchy_b_um2=0.004;
    double extraordinary_cauchy_a=1.5, extraordinary_cauchy_b_um2=0.004;
    double absorption_base_per_mm = 0.0;
    std::vector<AbsorptionBand> absorption_bands;
    std::vector<MaterialSample> samples;
    double ior(double wavelength_nm) const;
    // Paired principal indices for crystal transport. The sapphire ordinary
    // pair uses the 1972 model; legacy ior() retains the original 1962 model.
    double ior_ordinary(double wavelength_nm) const;
    double ior_extraordinary(double wavelength_nm) const;
    bool is_uniaxial() const { return uniaxial_model!=UniaxialModel::None; }
    PolarizedProfile polarized_profile=PolarizedProfile::None;
    bool is_pleochroic() const { return polarized_profile!=PolarizedProfile::None; }
    const char* absorption_source() const;
    PrincipalAbsorption principal_absorption(double wavelength_nm) const;
    // Scalar rendering and the ordinary directional probes use E perpendicular to c.
    double absorption(double wavelength_nm) const;
};

Material make_material(const std::string& name);
Material load_material_csv(const std::string& path);
std::vector<std::string> material_names();
} // namespace gemtrace
