#include "gemtrace/optimizer.hpp"
#include <cmath>
#include <iostream>
#include <limits>
#include <stdexcept>

using namespace gemtrace;
namespace {
int checks=0;
void expect(bool ok,const char* message) {
    ++checks;
    if(!ok)throw std::runtime_error(message);
}
template<class Func>void reject(Func fn) {
    ++checks;
    try {fn();}catch(const std::invalid_argument&) {return;}
    throw std::runtime_error("Invalid request accepted");
}
}
int main(){
    try {
        auto c=RenderConfig{};
        c.width=c.height=16;c.spp=8;c.elevation_deg=89.9;c.threads=3;c.max_depth=192;
        const auto base=default_cut_parameters("round");
        auto material=make_material("diamond");
        auto run=[&](SearchSettings s) {
            int last=-1;
            auto r=optimize("round",base,material,c,{},s,[&](int p){
                expect(p>=last&&p<=100,"Progress regression");
                last=p;
            });
            expect(last==100,"Missing completion");
            return r;
        };
        SearchSettings s;
        {
            SearchSettings four;
            four.weights=preset_weights("multi");
            four.crown_span=four.pavilion_span=0;
            four.confirm=2; four.wlr_samples=2048; four.dispersion_width=24;
            ProbeSettings arc;
            arc.frames=3; arc.axes=2; arc.rotation_deg=0;
            auto trial=[&]{return optimize("round",base,material,c,arc,four);};
            reject([&]{run(four);});
            four.risk=.25;
            const auto result=trial();
            expect(result.wlr_paths==3*2048*5&&result.optical_pixels==3*6*24*24*5,
                   "Recheck work counters");
            expect(result.winner>=0&&result.rows[result.winner].confirmed_pareto,"Dominated winner");
            for(const auto& cand:result.rows) {
                expect(cand.metrics&&cand.confirmation,"Missing optical recheck");
                for(bool second:{false,true}) {
                    const auto& m=*(second?cand.confirmation:cand.metrics);
                    const auto& o=m.optics.value();
                    const auto& a=m.rocking.value();
                    expect(o.seed==c.seed+second&&o.samples==(second?8192:2048)&&o.views.size()==6,
                           "Wrong optical seed or budget");
                    double total=0,minimum=1;
                    for(const auto& view:o.views) {
                        expect(view.spread+view.leakage+view.unpaired<=1.00000001,"Invalid projected area");
                        total+=view.spread;
                        minimum=std::min(minimum,view.spread);
                    }
                    expect(std::abs(total/6-o.forward)<1e-12&&o.min_forward==minimum,"View reduction");
                    auto gain=[](double mean,double low,double k){
                        double x=.75*mean+.25*low;
                        return x/(k+x);
                    };
                    double expected=.25*(gain(o.wlr,o.wlr,.25)+gain(o.forward,minimum,.15)+
                                         gain(m.fire,a.min_fire,.01)+gain(a.motion,a.min_motion,.1));
                    expect(std::abs(expected-(second?cand.confirmed_score:cand.score))<1e-12,"Four objectives");
                }
            }
            four.confirm=0;
            const auto& initial=result.rows.front().metrics->optics.value();
            four.min_wlr=initial.wlr;
            four.min_dispersion=initial.forward;
            expect(trial().rows.front().rejection.empty(),"Exact optical floors");
            four.worst_limits=true;
            expect(initial.forward>initial.min_forward&&!trial().rows.front().rejection.empty(),"Worst spread");
            four.min_dispersion=0; four.min_wlr=1;
            expect(trial().winner<0,"WLR floor inactive");
            four.min_wlr=0; four.min_dispersion=1;
            four.weights=preset_weights("fire");
            expect(trial().winner<0,"Floor without optical weights");
            four.min_dispersion=1.01;reject(trial);
            four.min_dispersion=.1;four.wlr_samples=257;reject(trial);
            four.wlr_samples=256;four.dispersion_width=11;reject(trial);
            four.dispersion_width=513;four.confirm=1;reject(trial);
            four.dispersion_width=12;arc.tilt_deg=31;reject(trial);
        }
        const auto r=run(s);
        expect(r.feasible==27&&r.rows.size()==27&&r.winner>=0,"3D grid");
        int ncheck=0;
        const auto& original=r.rows.front();
        expect(original.cut.table_ratio==base.table_ratio&&original.cut.crown_angle_deg==base.crown_angle_deg&&
               original.cut.pavilion_angle_deg==base.pavilion_angle_deg,"Baseline lost");
        for(const auto& a:r.rows) {
            bool front=true;
            expect(a.metrics.has_value()&&a.score>=0&&a.score<=1,"Invalid utility");
            if(a.confirmation) {
                ++ncheck;
                expect(a.confirmed_score<=r.rows[r.winner].confirmed_score,"Wrong confirmation winner");
                expect(a.confirmation->paths==4*a.metrics->paths,"Confirmation budget");
            }
            for(const auto& b:r.rows) {
                if(b.rank<a.rank)expect(b.score>=a.score,"Score order");
                if(dominates(utilities(*b.metrics,b.volume/original.volume,b.depth/original.depth),
                             utilities(*a.metrics,a.volume/original.volume,a.depth/original.depth),s.weights))front=false;
            }
            expect(front==a.pareto,"Pareto membership");
        }
        expect(ncheck==4&&original.confirmation.has_value(),"Confirmation shortlist");
        auto repeat=c;repeat.seed++;repeat.spp*=4;
        ProbeSettings dense;
        dense.grid=4;
        const auto reference=measure(make_cut("round",base),material,repeat,dense).metrics;
        expect(original.confirmation->view.hits>3*original.metrics->view.hits,"Confirmation grid not refined");
        expect(original.confirmation->upper==reference.upper&&original.confirmation->worst_window==reference.worst_window,
               "Confirmation rays differ from dense reference");
        expect(original.confirmation->brightness==reference.brightness,"Fresh confirmation stream");
        s.weights=preset_weights("return");
        s.table_span=0;s.crown_span=0;s.steps=5;s.confirm=0;
        auto one=run(s);
        expect(one.rows.size()==5,"Locked axes");
        for(const auto& a:one.rows) {
            expect(a.cut.table_ratio==base.table_ratio&&a.cut.crown_angle_deg==base.crown_angle_deg,"Lock violation");
            expect(a.metrics->upper==a.score&&a.score<=one.rows[one.winner].score,"Return-only optimum");
            expect(a.pareto==(a.score==one.rows[one.winner].score),"Single objective frontier");
        }
        s.max_depth_mm=original.depth-.001;
        auto limited=run(s);
        expect(!limited.rows.front().rejection.empty()&&limited.rows.front().metrics&&limited.winner>0,"Ineligible starting cut");
        expect(limited.rows[limited.winner].depth<=s.max_depth_mm,"Depth limit");
        s.min_carat=10;
        auto empty=run(s);
        expect(empty.feasible==0&&empty.winner==-1,"Infeasible grid");
        s={};s.weights.fill(0);reject([&](){run(s);});
        s={};s.steps=4;reject([&](){run(s);});
        s={};s.pavilion_span=s.crown_span=s.table_span=0;reject([&](){run(s);});
        s={};s.table_span=.4;s.crown_span=s.pavilion_span=0;
        auto invalid=run(s);
        expect(invalid.rows.size()==3&&!invalid.rows[2].rejection.empty()&&!invalid.rows[2].metrics,"Invalid geometry");
        s={};s.table_span=0;s.crown_span=0;s.steps=5;s.confirm=0;
        s.weights=preset_weights("fire");
        const auto fire=run(s);
        for(const auto& row:fire.rows) {
            const auto f=row.metrics->fire;
            expect(std::abs(row.score-f/(.01+f))<1e-14,"Fire-only score");
            expect(f<=fire.rows[fire.winner].metrics->fire,"Fire-only winner");
        }
        // Use the measured value itself and its next representable neighbour.
        const double threshold=fire.rows.front().metrics->upper;
        s.min_return=threshold;
        const auto inclusive=run(s);
        expect(inclusive.rows[0].rejection.empty(),"Return constraint should include equality");
        s.min_return=std::nextafter(threshold,1.);
        const auto strict=run(s);
        expect(strict.rows[0].metrics&&!strict.rows[0].rejection.empty(),"Rounded return was used");
        expect(strict.winner==-1&&strict.feasible==0,"Failed baseline cannot win");
        // The coarser grid makes #3 look attractive. Its refined return is
        // below 75%, so #1 must take the single challenger slot instead.
        s.min_return=.75;s.confirm=1;
        const auto checked=run(s);
        const auto& failed=checked.rows[3];
        expect(checked.grid_feasible==3&&checked.feasible==2,"Return-filtered counts");
        expect(failed.grid_rank==1&&!failed.rank&&!failed.pareto&&failed.confirmation&&
               failed.metrics->upper>=s.min_return&&failed.confirmation->upper<s.min_return,
               "Recheck did not exclude the grid leader");
        expect(!failed.rejection.empty()&&checked.rows[1].confirmation,"Missing replacement");
        expect(checked.winner>=0&&checked.rows[checked.winner].confirmation->upper>=s.min_return,
               "Recheck winner below return floor");
        for(const auto& row:checked.rows) {
            if(!row.rejection.empty())expect(!row.rank&&!row.pareto,"Excluded row is ranked");
            else {
                expect(row.metrics->upper>=s.min_return,"Ineligible grid point");
                expect(row.confirmation->fire<=checked.rows[checked.winner].confirmation->fire,
                       "Confirmed fire ordering");
            }
        }
        // A starting cut that misses on the grid cannot come back through
        // its comparison measurement, even if the refined value is higher.
        s.min_return=.756;
        s.steps=3;s.pavilion_span=.75;s.crown_span=2;
        const auto grid_rejected=run(s);
        expect(grid_rejected.rows[0].confirmation&&grid_rejected.rows[0].confirmation->upper>=s.min_return&&
               !grid_rejected.rows[0].rejection.empty()&&grid_rejected.winner!=0,
               "Rechecked baseline was reinstated");
        s={};s.weights=preset_weights("balanced");s.min_return=1;
        const auto none=run(s);
        expect(none.winner<0&&none.feasible==0&&!none.rows[0].confirmation,"Impossible light return");
        for(double limit:{-.1,1.01,std::numeric_limits<double>::quiet_NaN(),std::numeric_limits<double>::infinity()}) {
            s.min_return=limit;
            reject([&](){run(s);});
        }
        s={};s.weights=preset_weights("glow");
        s.table_span=s.crown_span=0;s.confirm=2;
        reject([&](){run(s);}); // A disabled pump must never win on ties.
        c.fluorescence.model="n3";
        c.fluorescence.uv_power=.3;c.fluorescence.quantum_yield=.8;
        c.fluorescence.visible_scale=.45;
        c.fluorescence.quenching=1;
        reject([&](){run(s);});
        c.fluorescence.quenching=0;
        for(auto objective:{"glow","lift"}) {
            s.weights=preset_weights(objective);
            const auto result=run(s);
            auto raw=[&](const Performance& m) {
                const auto& f=m.fluorescence.value();
                return std::string(objective)=="glow"?f.delta_y:f.dark_lift;
            };
            expect(result.winner>=0&&result.feasible==3,"Missing fluorescent results");
            const auto best=raw(result.rows[result.winner].confirmation.value());
            for(const auto& row:result.rows) {
                const auto delta=raw(row.metrics.value());
                expect(std::abs(row.score-delta/(.01+std::abs(delta)))<1e-14,"Fluorescent score");
                expect(raw(row.confirmation.value())<=best,"Wrong confirmed fluorescence winner");
            }
        }
        s.confirm=0;s.weights=preset_weights("glow");
        const auto ref=run(s);
        const double loss=-ref.rows[0].metrics->fluorescence->delta_contrast;
        expect(loss>0&&loss<1,"Need a nonzero UV contrast loss");
        s.max_contrast_loss=loss;
        expect(run(s).rows[0].rejection.empty(),"Contrast limit must allow equality");
        s.max_contrast_loss=std::nextafter(loss,0.);
        expect(!run(s).rows[0].rejection.empty(),"Contrast limit lost precision");
        for(double limit:{-.1,1.01,std::numeric_limits<double>::quiet_NaN()}) {
            s.max_contrast_loss=limit;
            reject([&](){run(s);});
        }
        c.fluorescence={};
        auto antique=default_cut_parameters("old-european");
        antique.culet_ratio=.06;antique.lower_half_ratio=.5;
        auto oec=[&](){return optimize("old-european",antique,material,c,{},s);};
        s={};s.table_span=s.crown_span=s.pavilion_span=0;
        s.culet_span=.04;s.lower_half_span=.1;s.weights=preset_weights("fire");s.confirm=0;
        const auto shaped=oec();
        expect(shaped.rows.size()==9&&shaped.feasible==9,"Culet and lower half axes");
        expect(shaped.rows.front().cut.culet_ratio==.06&&*shaped.rows.front().cut.lower_half_ratio==.5,
               "Lost starting pavilion");
        for(const auto& a:shaped.rows)for(const auto& b:shaped.rows)if(a.id!=b.id)
            expect(a.cut.culet_ratio!=b.cut.culet_ratio||a.cut.lower_half_ratio!=b.cut.lower_half_ratio,
                   "Duplicate shape");
        for(bool dark:{true,false}) {
            double& cap=dark?s.max_extinction:s.max_window;
            const auto& m=*shaped.rows.front().metrics;
            const double edge=dark?m.extinction:std::max(m.view.window(),m.worst_window);
            expect(edge>0&&edge<1,"Need nonzero measured cap");
            cap=edge;
            expect(oec().rows[0].rejection.empty(),"Cap must be inclusive");
            cap=std::nextafter(edge,0.);
            expect(!oec().rows[0].rejection.empty(),"A rounded cap was used");
            for(double bad:{-.01,1.01,std::numeric_limits<double>::quiet_NaN()}) {
                cap=bad;reject([&](){oec();});
            }
            cap=1;
        }
        // At this view the current window is worse than the tilt sweep.
        // Every qualifying cut fails the denser measurement.
        c.elevation_deg=61;
        s.max_window=.096;s.confirm=1;
        const auto exhausted=oec();
        expect(exhausted.grid_feasible>0&&exhausted.feasible==0&&exhausted.winner<0,
               "Failed confirmation must exhaust the shortlist");
        for(const auto& a:exhausted.rows)if(a.grid_rank)
            expect(a.confirmation&&a.confirmation->view.window()>s.max_window&&
                   a.confirmation->worst_window<s.max_window&&!a.pareto&&!a.rank,
                   "Current-view window lost on recheck");
        s.max_window=.099;
        const auto replacement=oec();
        expect(replacement.winner>=0&&replacement.feasible<replacement.grid_feasible&&
               replacement.rows[replacement.winner].confirmation->view.window()<=s.max_window,
               "Did not backfill a failed window recheck");
        c.elevation_deg=89.9;
        s.confirm=0;s.max_window=1;s.max_extinction=0;
        expect(oec().winner==-1,"Zero extinction cap disabled");
        s.max_extinction=1;s.culet_span=.10;
        const auto invalid_culet=oec();
        expect(!invalid_culet.rows[3].metrics&&!invalid_culet.rows[3].rejection.empty(),
               "Invalid culet silently clamped");
        reject([&](){optimize("emerald",default_cut_parameters("emerald"),material,c,{},s);});
        s={};material.density_g_cm3=0;s.min_carat=.1;reject([&](){run(s);});
        std::cout<<"PASS "<<checks<<" optimizer checks, grid, Pareto, constraints, seed and confirmation\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<"FAIL: "<<e.what()<<'\n';return 1;}
}
