#include "gemtrace/literature.hpp"
#include <iostream>
#include <numeric>
#include <stdexcept>
using namespace gemtrace;
namespace {
void check(bool ok,const char* message) {
    if(!ok) throw std::runtime_error(message);
}
void close(double a,double b,double tol=1.e-10) {
    if(!(std::abs(a-b)<=tol)) throw std::runtime_error("Unexpected values "+std::to_string(a)+" and "+std::to_string(b));
}
template<class T> double sum(T a){return std::accumulate(a.begin(),a.end(),0.);}
void check_area(const PaperView& m) {
    close(m.low+m.middle+m.high+m.leakage+m.unresolved,1);
    close(sum(m.forward)+m.invalid_forward+m.leakage+m.unresolved,1);
    close(sum(m.reverse)+m.invalid_reverse+m.leakage+m.unresolved,1);
    close(sum(m.radial),sum(m.azimuth));
    check(sum(m.radial)<=m.middle+1e-10 && m.hits>0 && !m.unresolved,"Incomplete projection");
}
} // namespace
int main() {
    try {
        CutParams p;
        p.table_ratio=.56;p.crown_angle_deg=34;p.pavilion_angle_deg=40.5;
        p.lower_half_ratio=.75;p.culet_ratio=.005;
        auto mesh=make_paper_round(p,.50);
        auto stats=inspect_mesh(mesh);
        check(stats.facets==122 && stats.watertight && stats.convex,"Reference geometry");
        PaperOptions camera;
        camera.width=36;camera.threads=1;
        auto basis=camera_basis(mesh,camera);
        check(basis.pixels.size()==36*36 && basis.sum.coverage>800,"Camera mask");
        for(const auto& pixel:basis.pixels) {
            close(sum(pixel.light)+pixel.residual,pixel.coverage,1e-9);
            check(pixel.residual>=0 && pixel.coverage<=1,"Camera budget");
        }
        check(basis.sum.residual/basis.sum.coverage<.0001,"Camera truncation");
        camera.threads=2;
        auto parallel=camera_basis(mesh,camera);
        for(std::size_t i=0;i<basis.pixels.size();++i)
            check(parallel.pixels[i].light==basis.pixels[i].light,"Camera thread dependence");
        camera.hood=0;
        auto unobstructed=camera_basis(mesh,camera);
        close(unobstructed.sum.light[0],0);
        close(unobstructed.sum.light[1],basis.sum.light[0]+basis.sum.light[1],1e-8);
        check(basis.sum.light[0]>0 && basis.sum.light[3]>0,"Missing lens or ground band");
        camera.camera_nm=420;
        check(camera_basis(mesh,camera).sum.light!=unobstructed.sum.light,"Missing camera dispersion");
        camera.camera_grid=9;
        bool rejected=false;
        try {(void)camera_basis(mesh,camera);} catch(const std::invalid_argument&) {rejected=true;}
        check(rejected,"Accepted excessive grid");
        check(inspect_mesh(make_cut("round",p)).facets==74,"Native geometry changed");
        const double t=p.table_ratio*std::cos(pi/8);
        const double tip=(t+(1-t)*.50)*p.diameter_mm/2;
        int tips=0;
        for(auto v:mesh.vertices) if(v.y>0 && std::abs(std::hypot(v.x,v.z)-tip)<1e-8) ++tips;
        check(tips==8,"Projected star tips");
        PaperOptions c;c.samples=32768;c.threads=1;c.width=128;
        auto w=weighted_return(mesh,c);
        close(w.wlr,.283,.004);close(w.glare+w.crown+w.other+w.residual,1);
        check(w.residual<.001 && w.standard_error>0 && w.wlr<w.crown,"WLR energy");
        c.threads=4;
        close(w.wlr,weighted_return(mesh,c).wlr,0);
        p.crown_angle_deg=45;
        close(weighted_return(make_paper_round(p,.5),c).wlr,.220,.004);
        auto f=streak_fire(mesh,c);
        check(f.index>0 && f.residual<.002 && f.streaks>0,"Empty streaks");
        close(f.peak,reference_peak,1e-12);
        close(f.index,47.7343894762,.001);
        close(f.legacy,769.41837785,.001);
        check(f.flares.empty(),"Flare collection should be optional");
        close(f.integral,22.086,.04); // also checked using unsymmetrized full-crown beams
        // Neither map dimensions nor worker counts should enter the metric.
        PaperOptions small=c;small.width=37;small.threads=1;
        small.spots=true;
        auto repeat=streak_fire(mesh,small);
        close(repeat.index,f.index,0);close(repeat.integral,f.integral,0);
        check(repeat.streaks==f.streaks,"Wrong streak count after resizing");
        check(!repeat.flares.empty(),"Flare collection is empty");
        for(const auto& a:repeat.flares) {
            close(length(a.dome),dome_radius);
            check(a.flux>0 && a.wavelength>=380 && a.wavelength<=780,"Lamp spectrum");
        }
        for(auto rgb:f.infinity_map.linear_rgb) check(finite(rgb),"Invalid VFI");
        for(auto [mm,k]:{std::pair{2.,0}, {2.01,1}, {4.2,1}, {4.21,2}, {6.4,2}, {6.41,3}})
            check(dispersion_bin(mm)==k,"Dispersion threshold");
        p.table_ratio=.53;p.crown_angle_deg=34.5;p.pavilion_angle_deg=40.7;p.lower_half_ratio=.8;p.culet_ratio=0;
        auto ref=make_paper_round(p,.50);
        check(inspect_mesh(ref).facets==121,"Pointed culet should have no extra facet");
        auto centre=primary_view(ref,c,0,0);
        check_area(centre);
        close(index_scale(),108.856624,.0001);
        PaperOptions alt=c;
        alt.spread_model="index";
        auto unfit=primary_view(ref,alt,0,0);
        check_area(unfit);
        close(unfit.forward[3],centre.index_forward);
        close(unfit.reverse[3],centre.index_reverse);
        check(centre.forward[3]>=unfit.forward[3] && unfit.forward[3]>0,"Scaled spread");
        alt.spread_model="legacy";
        auto legacy=primary_view(ref,alt,0,0);
        check_area(legacy);
        check(centre.forward[3]>legacy.forward[3],"New forward spread");
        auto series=aperture_study(ref,16,8,2,50);
        auto serial=aperture_study(ref,16,8,1,50);
        for(int i=0;i<4;++i) {
            auto& pixels=series.images[i].linear_rgb;
            check(pixels.size()==256,"Missing pupil image");
            double total=0;
            for(int j=0;j<256;++j) {
                close(length(pixels[j]-serial.images[i].linear_rgb[j]),0);
                total+=length(pixels[j]);
            }
            check(total>0,"Empty pupil response");
        }
        close(centre.middle,.67,.035);close(centre.leakage,.053,.015);
        for(double tilt:{-15.,5.,15.}) {
            auto a=primary_view(ref,c,tilt,0),b=primary_view(ref,c,-tilt,90);
            check_area(a);check_area(b);close(a.middle,b.middle);close(a.leakage,b.leakage);
        }
        // At this grid a long total-internal-reflection path exceeds 256 bounces.
        p.crown_angle_deg=26.5;p.pavilion_angle_deg=42.7;c.width=64;
        check_area(primary_view(make_paper_round(p,.5),c,0,0));
        std::cout<<"Literature geometry, polarized WLR, beams, ASET, tilts and dispersion passed\n";
    } catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
}
