#include "gemtrace/renderer.hpp"
#include <bit>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <string>

using namespace gemtrace;

namespace {
void require(bool condition,const std::string& message) {
    if(!condition) throw std::runtime_error(message);
}
double luminance(Vec3 rgb) {
    // The Y row of the inverse of the renderer's linear sRGB conversion.
    return dot(rgb,Vec3{.2126729,.7151522,.0721750});
}
double mean_luminance(const RenderResult& image) {
    double sum=0;
    for(const auto& pixel:image.linear_rgb) {
        require(finite(pixel),"Image contains a nonfinite pixel");
        sum+=luminance(pixel);
    }
    return sum/image.linear_rgb.size();
}
Mesh cube(double scale=1) {
    Mesh mesh;
    mesh.name="Transport-test cube";
    mesh.vertices={{-1,-1,-1},{1,-1,-1},{1,1,-1},{-1,1,-1},
                   {-1,-1,1},{1,-1,1},{1,1,1},{-1,1,1}};
    for(auto& v:mesh.vertices)v*=scale;
    mesh.triangles={{0,2,1},{0,3,2},{4,5,6},{4,6,7},
                    {0,1,5},{0,5,4},{3,7,6},{3,6,2},
                    {0,4,7},{0,7,3},{1,2,6},{1,6,5}};
    for(std::uint32_t i=0;i<mesh.triangles.size();++i)mesh.facet_ids.push_back(i/2);
    return mesh;
}
void check_termination_accounting(const RenderResult& image) {
    const auto& s=image.stats;
    require(s.medium_errors==0,"A valid solid produced a medium-state error");
    require(s.escaped+s.roulette_terminated+s.depth_terminated+s.absorbed+s.medium_errors==s.paths,
            "Every traced path must have exactly one terminal outcome");
}
bool bitwise_equal(const RenderResult& a,const RenderResult& b) {
    if(a.width!=b.width||a.height!=b.height)return false;
    for(std::size_t i=0;i<a.linear_rgb.size();++i)for(int axis=0;axis<3;++axis)
        if(std::bit_cast<std::uint64_t>(a.linear_rgb[i][axis])!=
           std::bit_cast<std::uint64_t>(b.linear_rgb[i][axis]))return false;
    return true;
}
} // namespace

int main() {
    try {
        const auto mesh=cube();
        validate_mesh(mesh);
        RenderConfig config;
        config.width=16;config.height=16;config.spp=1024;config.threads=1;
        config.max_depth=128;config.light="uniform";
        config.yaw_deg=27;config.elevation_deg=47;
        auto clear=make_material("diamond");
        // The exposure must equal the arithmetic mean in linear RGB, including
        // negative out-of-gamut values, before the display tone curve.
        auto movie=config;
        movie.width=12; movie.height=10; movie.spp=32;
        movie.camera_distance_mm=12;
        const auto exposed=render_exposure(mesh,clear,movie,{42.,53.});
        auto sub=movie;
        sub.spp=16;sub.elevation_deg=42;
        const auto first=render(mesh,clear,sub);
        sub.elevation_deg=53;sub.seed+=0x9e3779b97f4a7c15ULL;
        const auto second=render(mesh,clear,sub);
        require(!bitwise_equal(first,second),"Shutter poses should differ");
        for(std::size_t i=0;i<exposed.linear_rgb.size();++i)
            require(length(exposed.linear_rgb[i]-(first.linear_rgb[i]+second.linear_rgb[i])*.5)<1e-14,
                    "Shutter did not integrate linear RGB");
        require(exposed.stats.paths==12*10*32 &&
                exposed.stats.surface_hits==first.stats.surface_hits+second.stats.surface_hits,
                "Shutter path accounting");
        check_termination_accounting(exposed);
        movie.threads=2;
        require(bitwise_equal(exposed,render_exposure(mesh,clear,movie,{42.,53.})),
                "Shutter depends on thread scheduling");
        for(const auto& poses:std::vector<std::vector<double>>{{},{0,40,0},{90},{47,92}}) {
            bool failed=false;
            try { (void)render_exposure(mesh,clear,movie,poses); }
            catch(const std::invalid_argument&) { failed=true; }
            require(failed,"Accepted an invalid shutter schedule");
        }
        movie.camera_distance_mm=.1;
        bool clipped=false;
        try { (void)render(mesh,clear,movie); }
        catch(const std::invalid_argument&) { clipped=true; }
        require(clipped,"Allowed an orbit inside the gem");
        std::cout<<"PASS linear shutter, fixed orbit and temporal path counts\n";
        const auto furnace=render(mesh,clear,config);
        check_termination_accounting(furnace);
        require(furnace.stats.primary_hits>furnace.stats.paths/3,"Furnace test did not illuminate enough of the solid");
        require(furnace.stats.surface_hits>furnace.stats.primary_hits,"Furnace test exercised no internal transport");
        require(furnace.stats.depth_terminated==0,"Furnace test was biased by the path-depth cap");
        const double furnace_y=mean_luminance(furnace);
        require(std::abs(furnace_y-1)<.005,"Clear dielectric fails the equal-energy white-furnace test");
        std::cout<<"PASS white furnace: mean Y="<<furnace_y<<" (expected 1, tolerance 0.005)\n";

        // Control the wavelength stream with a wavelength-independent optical path.
        // Primary jitter, branch choices and path counters must stay fixed.
        auto locked=config;
        locked.spp=32;
        locked.dispersion_scale=0;
        const auto original=render(mesh,clear,locked);
        locked.wavelength_seed=0;
        const auto independent=render(mesh,clear,locked);
        require(!bitwise_equal(original,independent),"Spectrum stream override ignored");
        require(original.stats.primary_hits==independent.stats.primary_hits &&
                original.stats.surface_hits==independent.stats.surface_hits &&
                original.stats.tir_events==independent.stats.tir_events &&
                original.stats.roulette_terminated==independent.stats.roulette_terminated,
                "Wavelength stream advanced camera or path random numbers");
        locked.threads=3;
        require(bitwise_equal(independent,render(mesh,clear,locked)),"Wavelength stream is schedule-dependent");
        locked.wavelength_seed=1;
        require(!bitwise_equal(independent,render(mesh,clear,locked)),"Different wavelength draws were identical");
        locked.backend="hip";
        bool refused=false;
        try { validate_render_config(locked); } catch(const std::invalid_argument&) { refused=true; }
        require(refused,"HIP silently accepted CPU-only independent stream");
        std::cout<<"PASS independent wavelength stream and fixed camera/path controls\n";

        // Fixed per-pixel streams must be unaffected by row scheduling.
        config.threads=3;
        const auto threaded=render(mesh,clear,config);
        require(bitwise_equal(furnace,threaded),"Pixels changed when worker count changed");
        require(furnace.stats.paths==threaded.stats.paths &&
                furnace.stats.surface_hits==threaded.stats.surface_hits &&
                furnace.stats.tir_events==threaded.stats.tir_events &&
                furnace.stats.escaped==threaded.stats.escaped &&
                furnace.stats.roulette_terminated==threaded.stats.roulette_terminated,
                "Transport statistics changed when worker count changed");
        std::cout<<"PASS deterministic pixels and path statistics with 1 versus 3 workers\n";

        // In a uniform source, adding passive absorption must reduce ensemble radiance.
        auto absorbing=clear;
        absorbing.absorption_base_per_mm=.35;
        const auto attenuated=render(mesh,absorbing,config);
        check_termination_accounting(attenuated);
        const double attenuated_y=mean_luminance(attenuated);
        require(attenuated_y>0 && attenuated_y<furnace_y-.10,
                "Bulk absorption did not reduce ensemble radiance");
        std::cout<<"PASS passive absorption: mean Y="<<attenuated_y<<" < "<<furnace_y<<"\n";

        // Geometry scales in mm. Doubling every dimension and halving sigma_a
        // preserves optical depth, projected framing, and the complete image.
        config.light="studio";config.spp=128;
        const auto reference=render(mesh,make_material("grey-spinel"),config);
        config.absorption_scale=.5;
        const auto scaled=render(cube(2),make_material("grey-spinel"),config);
        check_termination_accounting(reference);check_termination_accounting(scaled);
        double max_error=0;
        for(std::size_t i=0;i<reference.linear_rgb.size();++i)
            for(int axis=0;axis<3;++axis)
                max_error=std::max(max_error,std::abs(reference.linear_rgb[i][axis]-scaled.linear_rgb[i][axis]));
        require(max_error<1e-10,"Uniform geometry scaling and inverse absorption scaling changed transport");
        std::cout<<"PASS physical scale covariance: max linear RGB error="<<max_error<<"\n";

        // An index-matched slab isolates Beer-Lambert attenuation from Fresnel
        // branching. The central pixel is close to normal incidence and entirely
        // within a 2 mm thick slab. Small oblique jitter makes paths slightly longer.
        Material matched;
        matched.index_model=IndexModel::Tabulated;
        matched.samples={{380,1,0},{780,1,0}};
        config.width=3;config.height=3;config.spp=4096;config.light="uniform";
        config.yaw_deg=0;config.elevation_deg=0;config.fov_deg=5;config.absorption_scale=1;
        const auto slab_clear=render(mesh,matched,config);
        matched.samples={{380,1,.4},{780,1,.4}};
        const auto slab_absorbing=render(mesh,matched,config);
        check_termination_accounting(slab_clear);check_termination_accounting(slab_absorbing);
        const double transmission=luminance(slab_absorbing.linear_rgb[4])/luminance(slab_clear.linear_rgb[4]);
        const double expected=std::exp(-.4*2);
        require(std::abs(transmission-expected)<.0002,
                "Index-matched slab disagrees with exp(-absorption_per_mm * thickness_mm)");
        std::cout<<"PASS 2 mm slab: transmission="<<transmission<<", exp(-0.8)="<<expected<<"\n";

        // An unpolarized, index-matched scene is unchanged by tracking Stokes
        // components, regardless of the chosen reference frames.
        matched.samples={{380,1,0},{780,1,0}};
        config.spp=128;config.width=8;config.height=8;
        config.polarization=false;
        const auto scalar_matched=render(mesh,matched,config);
        config.polarization=true;
        const auto polarized_matched=render(mesh,matched,config);
        double matched_error=0;
        for(std::size_t i=0;i<scalar_matched.linear_rgb.size();++i)
            for(int axis=0;axis<3;++axis)
                matched_error=std::max(matched_error,std::abs(scalar_matched.linear_rgb[i][axis]-polarized_matched.linear_rgb[i][axis]));
        require(matched_error<1e-12,"Polarization frame bookkeeping changed an index-matched unpolarized scene");
        std::cout<<"PASS index-matched scalar/Stokes agreement: max error="<<matched_error<<"\n";

        // Orthogonal analyzer images must add to the incident image in linear
        // radiance. Shared paths isolate analyzer correctness from MC variance.
        config.width=16;config.height=16;config.spp=256;
        config.yaw_deg=25;config.elevation_deg=65;config.fov_deg=30;
        config.light="studio";config.illuminant="d65";
        const auto gem=make_cut("round");
        const auto unfiltered=render(gem,clear,config);
        config.analyzer_enabled=true;config.analyzer_angle_deg=17;
        const auto analyzer_a=render(gem,clear,config);
        config.analyzer_angle_deg=107;
        const auto analyzer_b=render(gem,clear,config);
        double analyzer_error=0,analyzer_contrast=0;
        for(std::size_t i=0;i<unfiltered.linear_rgb.size();++i) for(int axis=0;axis<3;++axis) {
            analyzer_error=std::max(analyzer_error,std::abs(analyzer_a.linear_rgb[i][axis]+analyzer_b.linear_rgb[i][axis]-unfiltered.linear_rgb[i][axis]));
            analyzer_contrast=std::max(analyzer_contrast,std::abs(analyzer_a.linear_rgb[i][axis]-analyzer_b.linear_rgb[i][axis]));
        }
        require(analyzer_error<1e-11,"Orthogonal analyzer images do not sum to unfiltered radiance");
        require(analyzer_contrast>.001,"Facet polarization did not produce analyzer contrast");
        std::cout<<"PASS orthogonal analyzers: max sum error="<<analyzer_error<<", contrast="<<analyzer_contrast<<"\n";

        // A very absorbing flat plate isolates reflected polarization near
        // Brewster's angle. For a horizontal plate, s polarization is horizontal
        // in the camera frame; averaging Stokes must precede computing DoLP.
        auto plate=cube();
        for(auto& v:plate.vertices){v.x*=10;v.z*=10;v.y*=.1;}
        Material black_glass;
        black_glass.index_model=IndexModel::Tabulated;
        black_glass.samples={{380,1.5,10000},{780,1.5,10000}};
        config.width=3;config.height=3;config.spp=1024;
        config.analyzer_enabled=false;config.mode="dolp";
        config.yaw_deg=0;config.elevation_deg=90-std::atan(1.5)*180/pi;config.fov_deg=5;
        config.light="uniform";config.illuminant="e";
        const auto brewster=render(plate,black_glass,config);
        require(brewster.linear_rgb[4].x>.995,"Brewster reflection is not almost fully linearly polarized");
        check_termination_accounting(brewster);
        std::cout<<"PASS reflected Brewster plate: central DoLP="<<brewster.linear_rgb[4].x<<"\n";

        config.width=12;config.height=12;config.spp=128;
        config.mode="docp";config.yaw_deg=25;config.elevation_deg=65;config.fov_deg=30;
        config.light="studio";config.illuminant="d65";
        const auto circular=render(gem,clear,config);
        double peak_circular=0;
        for(const auto& pixel:circular.linear_rgb) {
            require(pixel.x>=0&&pixel.x<=1,"Circular polarization diagnostic leaves [0,1]");
            peak_circular=std::max(peak_circular,pixel.x);
        }
        require(peak_circular>1e-4,"Internal reflections generated no circular polarization anywhere");
        std::cout<<"PASS multi-facet TIR ellipticity: peak |DoCP|="<<peak_circular<<"\n";
        std::cout<<"All renderer transport checks passed.\n";
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<"Renderer test failed: "<<e.what()<<'\n';
        return 1;
    }
}
