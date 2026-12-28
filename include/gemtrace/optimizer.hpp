#pragma once
#include "gemtrace/performance.hpp"
#include <array>
#include <string>
#include <vector>

namespace gemtrace {
inline constexpr std::array<const char*,15> objective_names={
    "return","brightness","contrast","fire","scintillation","colour","extinction","window","volume","depth","glow","lift","motion","wlr","dispersion"
};
using Objectives=std::array<double,objective_names.size()>;
Objectives preset_weights(const std::string& name);
struct SearchSettings {
    double table_span=.03, crown_span=2, pavilion_span=1.5;
    int steps=3, confirm=3;
    double min_carat=0, max_depth_mm=0;
    Objectives weights=preset_weights("balanced");
    double min_return=0; // Minimum internal upper-exit fraction, inclusive.
    double max_contrast_loss=1; // UV-off contrast minus combined contrast. One disables the limit.
    bool worst_limits=false;
    double min_wlr=0, min_dispersion=0;
    int wlr_samples=16384, dispersion_width=64;
    bool optical() const {return weights[13]>0 || weights[14]>0 || min_wlr>0 || min_dispersion>0;}
    double risk=0; // mix in the least favourable pane for selected optics
    double culet_span=0, lower_half_span=0;
    double max_extinction=1, max_window=1; // Inclusive caps. One disables the limit.
};
struct Candidate {
    int id=0,rank=0,grid_rank=0;
    CutParams cut;
    double volume=0,depth=0,carats=0;
    std::string rejection;
    bool pareto=false, confirmed_pareto=false;
    std::optional<Performance> metrics, confirmation;
    double score=0,confirmed_score=0;
};
struct SearchResult {
    std::vector<Candidate> rows;
    int winner=-1,feasible=0,grid_feasible=0;
    RenderResult base;
    std::uint64_t paths=0,depth_terminated=0;
    std::uint64_t wlr_paths=0, optical_pixels=0;
    double seconds=0;
};
void validate_optics(const std::string&,const Material&,const RenderConfig&,const ProbeSettings&,
                     int samples,int width,bool confirm);
OpticalMetrics optical_metrics(const Mesh&,const RenderConfig&,const ProbeSettings&,int samples,int width);
Objectives utilities(const Performance&,double volume_ratio,double depth_ratio);
double weighted_score(const Objectives& values,const Objectives& weights);
bool dominates(const Objectives& lhs,const Objectives& rhs,const Objectives& weights);
// A synchronous observer can save matched previews without retaining a film
// for every candidate or running transport a second time.
using PreviewWriter=std::function<void(int id,bool confirmation,const Measurement&)>;
SearchResult optimize(const std::string& cut,const CutParams&,const Material&,const RenderConfig&,
                      const ProbeSettings&,const SearchSettings&,const std::function<void(int)>& progress={},
                      const PreviewWriter& previews={});
} // namespace gemtrace
