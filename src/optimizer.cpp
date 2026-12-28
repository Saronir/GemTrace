#include "gemtrace/optimizer.hpp"
#include "gemtrace/literature.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <numeric>
#include <stdexcept>
#include <string_view>

namespace gemtrace {
namespace {
constexpr std::size_t glow_index=10, lift_index=11;
static_assert(std::string_view(objective_names[glow_index])=="glow"&&
              std::string_view(objective_names[lift_index])=="lift");
}
Objectives preset_weights(const std::string& name) {
    // return, brightness, contrast, fire, scintillation, colour, low extinction,
    // low worst-case window, volume, shallow depth, added Y, dark lift and facet motion.
    if(name=="glow"||name=="lift") {
        Objectives weights{};
        weights[name=="glow"?glow_index:lift_index]=100;
        return weights;
    }
    if(name=="multi" || name=="wlr" || name=="dispersion") {
        Objectives w{};
        if(name=="multi") w[3]=w[12]=w[13]=w[14]=25;
        else w[name=="wlr"?13:14]=100;
        return w;
    }
    if(name=="motion")return {0,0,0,0,0,0,0,0,0,0,0,0,100};
    if(name=="robust")return {15,10,0,60,0,0,0,0,0,0,0,0,15};
    if(name=="balanced")return {30,15,10,10,10,0,5,15,5,0};
    if(name=="return")return {100,0,0,0,0,0,0,0,0,0};
    if(name=="fire")return {0,0,0,100,0,0,0,0,0,0};
    if(name=="window")return {0,0,0,0,0,0,0,100,0,0};
    if(name=="sparkle")return {15,10,15,30,30,0,0,0,0,0};
    if(name=="colour")return {10,10,5,0,0,45,5,20,5,0};
    throw std::invalid_argument("Unknown optimization objective: "+name);
}
void validate_optics(const std::string& cut,const Material& mat,const RenderConfig& c,
                     const ProbeSettings& p,int samples,int width,bool confirm) {
    if((cut!="round" && cut!="old-european") || mat.name!="diamond" ||
       mat.index_model!=IndexModel::DiamondSellmeier || c.fluorescence.enabled() ||
       c.dispersion_scale!=1 || c.birefringence!="off")
        throw std::invalid_argument("Optical metrics require a clear round or Old European diamond, native dispersion and no fluorescence");
    if(samples<256 || samples%8 || samples>(confirm?4194304:16777216))
        throw std::invalid_argument("Use 256..16777216 WLR samples in multiples of 8 (up to 4194304 with confirmation)");
    if(width<12 || width>(confirm?512:1024))
        throw std::invalid_argument("Use a dispersion width of 12..1024 (up to 512 with confirmation)");
    if(p.frames>1 && !(p.tilt_deg<=30))
        throw std::invalid_argument("Forward dispersion supports up to 30 degrees of tilt");
    if(c.elevation_deg!=89.9)
        throw std::invalid_argument("Start at face-up elevation 89.9 for optical metrics");
}

OpticalMetrics optical_metrics(const Mesh& mesh,const RenderConfig& c,const ProbeSettings& probe,
                               int samples,int width) {
    PaperOptions opt;
    opt.samples=samples; opt.width=width; opt.seed=c.seed; opt.threads=c.threads; opt.images=false;
    const auto light=weighted_return(mesh,opt);
    OpticalMetrics out;
    out.wlr=light.wlr; out.wlr_se=light.standard_error;
    out.samples=samples; out.width=width; out.seed=c.seed;
    // Scene lights share one primary geometry. Count each tilt once per
    // arc, including the centre in both arcs just like the rocking study.
    for(int axis=0;axis<probe.axes;++axis) for(int i=0;i<probe.frames;++i) {
        double tilt=probe.frames==1?0:probe.tilt_deg*(2.*i/(probe.frames-1)-1.);
        double yaw=std::remainder(c.yaw_deg+90*axis,360.);
        const auto v=primary_view(mesh,opt,tilt,yaw);
        if(v.unresolved>0) throw std::runtime_error("Unresolved primary path during optical scoring");
        out.views.push_back({tilt,yaw,v.forward[3],v.invalid_forward,v.leakage,v.hits,v.index_forward});
        out.index_forward+=v.index_forward;
        out.forward+=v.forward[3];
        out.min_forward=std::min(out.min_forward,v.forward[3]);
    }
    if(out.views.empty()) throw std::invalid_argument("Missing optical views");
    out.forward/=out.views.size();
    out.index_forward/=out.views.size();
    return out;
}
Objectives utilities(const Performance& m,double volume_ratio,double depth_ratio) {
    // Absolute differences stay defined under UV-only light. A signed,
    // monotone soft scale keeps the ordering even for tiny negative deltas.
    auto gain=[](double x){return x/(.01+std::abs(x));};
    return {m.upper,m.brightness/(1+m.brightness),m.contrast,m.fire/(.01+m.fire),
            m.scintillation,m.chroma/(.05+m.chroma),1-m.extinction,1-m.worst_window,
            volume_ratio/(1+volume_ratio),1/(1+depth_ratio),
            m.fluorescence?gain(m.fluorescence->delta_y):0,
            m.fluorescence?gain(m.fluorescence->dark_lift):0,m.rocking?m.rocking->motion:0,
            m.optics?m.optics->wlr:0,m.optics?m.optics->forward:0};
}
double weighted_score(const Objectives& values,const Objectives& weights) {
    double sum=0;
    for(double w:weights) {
        if(!std::isfinite(w)||w<0||w>1e6) throw std::invalid_argument("Weights must be finite in [0,1000000]");
        sum+=w;
    }
    if(!(sum>0))throw std::invalid_argument("At least one weight must be positive");
    return std::inner_product(values.begin(),values.end(),weights.begin(),0.)/sum;
}
bool dominates(const Objectives& lhs,const Objectives& rhs,const Objectives& weights) {
    bool better=false;
    for(std::size_t i=0;i<lhs.size();++i)if(weights[i]>0) {
        if(lhs[i]<rhs[i]) return false;
        if(lhs[i]>rhs[i])better=true;
    }
    return better;
}
namespace {
// The baseline is always evaluated first, once. Never clamp an infeasible cut
// into the search box: preserve it in the report with a rejection reason.
std::vector<Candidate> grid(const CutParams& base,const SearchSettings& s) {
    if(!(s.min_return>=0&&s.min_return<=1))
        throw std::invalid_argument("--min-return must be a fraction from 0 to 1 (e.g. 0.65 for 65%)");
    if(!(s.max_extinction>=0&&s.max_extinction<=1&&s.max_window>=0&&s.max_window<=1))
        throw std::invalid_argument("--max-extinction and --max-window must be fractions in [0,1]");
    if(s.lower_half_span>0&&!base.lower_half_ratio)
        throw std::invalid_argument("This cut has no adjustable lower halves");
    if(s.steps<3||s.steps>7||s.steps%2==0||s.confirm<0||s.confirm>10)
        throw std::invalid_argument("Use 3, 5 or 7 steps and 0..10 confirmation candidates");
    if(!(s.table_span>=0&&s.table_span<=.65&&s.crown_span>=0&&s.crown_span<=40&&
         s.pavilion_span>=0&&s.pavilion_span<=35&&s.culet_span>=0&&s.culet_span<=.25&&
         s.lower_half_span>=0&&s.lower_half_span<=.65&&s.max_depth_mm>=0&&s.min_carat>=0&&
         std::isfinite(s.min_carat)&&std::isfinite(s.max_depth_mm)))
        throw std::invalid_argument("Invalid search span or geometry constraint");
    if(s.table_span==0&&s.crown_span==0&&s.pavilion_span==0&&s.culet_span==0&&s.lower_half_span==0)
        throw std::invalid_argument("Set at least one nonzero search span");
    auto axis=[&](double center,double span) {
        std::vector<double> values{center};
        if(span>0)for(int i=1;i<=s.steps/2;++i) {
            const double d=span*i/(s.steps/2);
            for(double x:{center-d,center+d}) {
                if(std::find(values.begin(),values.end(),x)!=values.end())
                    throw std::invalid_argument("Span too small to represent distinct samples");
                values.push_back(x);
            }
        }
        return values;
    };
    std::vector<Candidate> rows;
    const auto tables=axis(base.table_ratio,s.table_span);
    const auto crowns=axis(base.crown_angle_deg,s.crown_span);
    const auto pavilions=axis(base.pavilion_angle_deg,s.pavilion_span);
    const auto culets=axis(base.culet_ratio,s.culet_span);
    const auto halves=axis(base.lower_half_ratio.value_or(0),s.lower_half_span);
    for(double t:tables) for(double c:crowns) for(double p:pavilions)
        for(double u:culets) for(double h:halves) {
            Candidate row;
            row.id=int(rows.size()); row.cut=base;
            row.cut.table_ratio=t; row.cut.crown_angle_deg=c; row.cut.pavilion_angle_deg=p;
            row.cut.culet_ratio=u;
            if(base.lower_half_ratio)row.cut.lower_half_ratio=h;
            rows.push_back(row);
        }
    return rows;
}
void describe(Candidate& row,const Mesh& mesh,const Material& mat,const SearchSettings& s) {
    const auto b=bounds(mesh);
    row.depth=b.hi.y-b.lo.y;
    row.volume=inspect_mesh(mesh).volume_mm3;
    row.carats=row.volume*mat.density_g_cm3/200.;
    if(s.max_depth_mm>0&&row.depth>s.max_depth_mm)row.rejection="Exceeds depth limit";
    else if(row.carats<s.min_carat)row.rejection="Below minimum carat weight";
}
}
SearchResult optimize(const std::string& cut,const CutParams& base,const Material& mat,
                      const RenderConfig& c,const ProbeSettings& probe,const SearchSettings& s,
                      const std::function<void(int)>& progress,const PreviewWriter& previews) {
    const auto start=std::chrono::steady_clock::now();
    validate_render_config(c);
    if(s.confirm&&probe.grid!=2&&probe.grid!=4)
        throw std::invalid_argument("Choose a grid of 2 or 4 per axis for confirmation");
    if(s.confirm&&c.spp>1048576/4)throw std::invalid_argument("Confirmation needs 4x spp within renderer limits");
    if(s.min_carat>0&&!(mat.density_g_cm3>0))
        throw std::invalid_argument("A minimum carat constraint requires known material density");
    weighted_score({},s.weights);
    if(!(s.min_wlr>=0 && s.min_wlr<=1 && s.min_dispersion>=0 && s.min_dispersion<=1))
        throw std::invalid_argument("WLR and forward dispersion limits are fractions in [0,1]");
    if(s.optical()) {
        validate_optics(cut,mat,c,probe,s.wlr_samples,s.dispersion_width,s.confirm!=0);
        if(base.diameter_mm>25) throw std::invalid_argument("Optical measurements support diameters up to 25 mm");
    }
    if(!(s.risk>=0 && s.risk<=1))throw std::invalid_argument("Risk must be a fraction in [0,1]");
    if((s.risk>0||s.worst_limits)&&!probe.ensemble())
        throw std::invalid_argument("Risk and worst-pane limits require multiple views or lights");
    if(s.weights[12]>0 && probe.frames<3)throw std::invalid_argument("Motion scoring requires --frames >= 3");
    if(!(s.max_contrast_loss>=0&&s.max_contrast_loss<=1))
        throw std::invalid_argument("--max-contrast-loss must be a fraction from 0 to 1");
    const auto& uv=c.fluorescence;
    if((s.weights[glow_index]>0||s.weights[lift_index]>0||s.max_contrast_loss<1)&&
       (!uv.enabled()||uv.uv_power<=0||uv.yield()<=0||uv.n3_absorption<=0))
        throw std::invalid_argument("Glow, lift and contrast loss require active N3 fluorescence, positive UV, N3 absorption and effective yield");
    SearchResult out;
    auto center=base;
    if(!center.lower_half_ratio)center.lower_half_ratio=default_cut_parameters(cut).lower_half_ratio;
    out.rows=grid(center,s);
    const auto& original=out.rows.front();
    const int count=int(out.rows.size());
    const int budget=count+(s.confirm?std::min(count,s.confirm+1):0);
    int done=0,reported=-1;
    // A failed confirmation leaves its slot open for the next challenger.
    // Keep progress monotonic while a replacement uses that same slot.
    auto advance=[&](int percent){
        const int p=std::min(99,(done*100+percent)/budget);
        if(progress&&p>reported) {reported=p;progress(p);}
    };
    auto value=[&](const Candidate& row,const Performance& m) {
        auto v=utilities(m,row.volume/original.volume,row.depth/original.depth);
        if(m.rocking && s.risk) {
            const auto& r=*m.rocking;
            auto mix=[&](double x,double y){return x+s.risk*(y-x);};
            v[0]=mix(m.upper,r.min_return);
            const auto b=mix(m.brightness,r.min_brightness),f=mix(m.fire,r.min_fire);
            v[1]=b/(1+b);
            v[3]=f/(.01+f);
            v[6]=1-mix(m.extinction,r.max_extinction);
            v[12]=mix(r.motion,r.min_motion);
        }
        // Fixed half-saturation values preserve comparable scores across
        // families and confirmation passes. Do not rescale legacy searches.
        if(s.weights[13]>0 || s.weights[14]>0) {
            if(!m.optics) throw std::logic_error("Missing optical measurements");
            v[14]+=s.risk*(m.optics->min_forward-v[14]);
            v[12]=v[12]/(.10+v[12]);
            v[13]=v[13]/(.25+v[13]);
            v[14]=v[14]/(.15+v[14]);
        }
        return v;
    };
    auto evaluate=[&](Candidate& row,const Mesh& mesh,bool second) {
        auto rc=c;
        auto directional=probe;
        if(second) {
            rc.seed+=1;
            rc.spp*=4;
            // Extra spectral samples cannot refine the deterministic probe.
            // Quadruple its subray count on the same projected pixels.
            directional.grid*=2;
        }
        // Transport or consistency errors are fatal. Do not optimize by
        // dropping paths or by silently skipping numerical failures.
        auto result=measure(mesh,mat,rc,directional,advance);
        if(s.optical()) {
            result.metrics.optics=optical_metrics(mesh,rc,directional,
                s.wlr_samples*(second?4:1),s.dispersion_width*(second?2:1));
            const auto& m=*result.metrics.optics;
            out.wlr_paths+=m.samples;
            out.optical_pixels+=std::uint64_t(m.width)*m.width*m.views.size();
        }
        if(previews)previews(row.id,second,result);
        auto& r=result.beauty;
        if(!row.id&&!second)out.base=std::move(r);
        else if(r.backend!=out.base.backend||r.precision!=out.base.precision||r.device_id!=out.base.device_id)
            throw std::runtime_error("Compute backend changed during optimization");
        const auto& m=result.metrics;
        out.paths+=m.paths;
        out.depth_terminated+=m.depth_terminated;
        // Test the unrounded internal return in both passes. A denser probe
        // can exclude a finalist, but cannot reinstate a rejected baseline.
        const auto* limits=s.worst_limits && m.rocking ? &*m.rocking : nullptr;
        if(row.rejection.empty()&&(limits?limits->min_return:m.upper)<s.min_return)
            row.rejection=second?"Below minimum light return on recheck":"Below minimum light return";
        if(row.rejection.empty()&&(limits?limits->max_extinction:m.extinction)>s.max_extinction)
            row.rejection=second?"Exceeds extinction limit on recheck":"Exceeds extinction limit";
        if(row.rejection.empty()&&std::max(m.view.window(),m.worst_window)>s.max_window)
            row.rejection=second?"Exceeds window limit on recheck":"Exceeds window limit";
        if(row.rejection.empty()&&s.max_contrast_loss<1&&
           (limits?limits->max_contrast_loss:-m.fluorescence.value().delta_contrast)>s.max_contrast_loss)
            row.rejection=second?"Exceeds contrast loss on recheck":"Exceeds contrast loss";
        if(row.rejection.empty() && m.optics && m.optics->wlr<s.min_wlr)
            row.rejection=second?"Below minimum WLR on recheck":"Below minimum WLR";
        if(row.rejection.empty() && m.optics &&
           (s.worst_limits?m.optics->min_forward:m.optics->forward)<s.min_dispersion)
            row.rejection=second?"Below minimum forward dispersion on recheck":"Below minimum forward dispersion";
        const double score=weighted_score(value(row,m),s.weights);
        if(second) {row.confirmation=m;row.confirmed_score=score;}
        else {row.metrics=m;row.score=score;}
    };
    std::vector<int> ranking;
    for(auto& row:out.rows) {
        Mesh mesh;
        try {
            mesh=make_cut(cut,row.cut);
        } catch(const std::invalid_argument& e) {
            if(!row.id)throw;
            row.rejection=e.what();
        } catch(const std::runtime_error& e) {
            if(!row.id)throw;
            row.rejection=e.what();
        }
        if(row.rejection.empty()) {
            describe(row,mesh,mat,s);
            if(row.rejection.empty()||!row.id)evaluate(row,mesh,false);
            if(row.rejection.empty())ranking.push_back(row.id);
        }
        ++done;advance(0);
    }
    out.grid_feasible=int(ranking.size());
    std::stable_sort(ranking.begin(),ranking.end(),[&](int a,int b){return out.rows[a].score>out.rows[b].score;});
    for(int i=0;i<out.grid_feasible;++i)out.rows[ranking[i]].grid_rank=i+1;
    if(!ranking.empty()&&s.confirm) {
        auto recheck=[&](int id) {
            auto& row=out.rows[id];
            evaluate(row,make_cut(cut,row.cut),true);
            const bool eligible=row.rejection.empty();
            if(eligible&&(out.winner<0||row.confirmed_score>out.rows[out.winner].confirmed_score))
                out.winner=id;
            if(!id||eligible) {++done;advance(0);}
            return eligible;
        };
        // Always remeasure the baseline for a paired comparison. Replace
        // failed challengers in grid order until we fill the requested count
        // or exhaust the grid. Never fall back to a failed or unchecked cut.
        recheck(0);
        int accepted=0;
        for(int id:ranking) {
            if(accepted>=s.confirm)break;
            if(id&&recheck(id))++accepted;
        }
        std::erase_if(ranking,[&](int id){return !out.rows[id].rejection.empty();});
    } else if(!ranking.empty())out.winner=ranking.front();
    // The candidate table ranks surviving designs using comparable grid
    // measurements. Keep the original grid ranks for reproducible audits.
    out.feasible=int(ranking.size());
    int rank=0;
    for(int i:ranking) {
        auto& row=out.rows[i];
        row.rank=++rank;
        row.pareto=true;
        const auto here=value(row,*row.metrics);
        for(int j:ranking) {
            const auto& other=out.rows[j];
            if(dominates(value(other,*other.metrics),here,s.weights)) {row.pareto=false;break;}
        }
    }
    // Never compare low-sample values to confirmation measurements.
    for(int i:ranking) {
        auto& row=out.rows[i];
        if(!row.confirmation) continue;
        const auto here=value(row,*row.confirmation);
        row.confirmed_pareto=std::none_of(ranking.begin(),ranking.end(),[&](int j) {
            const auto& other=out.rows[j];
            return other.confirmation && dominates(value(other,*other.confirmation),here,s.weights);
        });
    }
    out.seconds=std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();
    if(progress)progress(100);
    return out;
}
} // namespace gemtrace
