#include "gemtrace/lighting.hpp"
#include "gemtrace/renderer.hpp"
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <utility>

using namespace gemtrace;
namespace {
using Direction=gpu::Vec3<double>;
void require(bool condition,const std::string& message) {
    if(!condition) throw std::runtime_error(message);
}
bool same_bits(double a,double b) {
    return std::bit_cast<std::uint64_t>(a)==std::bit_cast<std::uint64_t>(b);
}
Direction direction(int index,int count) {
    // Equal-area deterministic sphere sampling avoids an overrepresented pole.
    const double y=1-2*(index+.5)/count;
    const double radius=std::sqrt(1-y*y),angle=index*2.39996322972865332;
    return {radius*std::cos(angle),y,radius*std::sin(angle)};
}
Direction rotate_y(Direction d,double degrees) {
    const double c=std::cos(radians(degrees)),s=std::sin(radians(degrees));
    return {c*d.x+s*d.z,d.y,-s*d.x+c*d.z};
}

// An intentionally independent copy of the v0.3.1 CPU environment is the
// regression oracle. It protects legacy light shapes and operation order,
// rather than comparing two callers of the new shared implementation.
double legacy_radiance(Vec3 d,const std::string& preset,bool light_background) {
    struct Box { Vec3 axis,right,up;double half_w,half_h,intensity; };
    const auto box=[](Vec3 axis,double w,double h,double intensity) {
        axis=normalize(axis);
        const Vec3 right=normalize(cross(Vec3{0,1,0},axis));
        return Box{axis,right,cross(axis,right),w,h,intensity};
    };
    const std::array<Box,4> boxes={box({-.55,.85,.35},.45,.26,11),
        box({.8,.45,-.25},.16,.58,7),box({-.3,.25,-.9},.32,.14,13),box({.3,.55,.8},.11,.4,4)};
    if(preset=="uniform") return 1;
    const double upper=std::max(0.0,d.y);
    double result=d.y<0 ? (light_background ? .65 : .025) : .12+.18*upper;
    if(preset=="daylight") {
        result+=.4+.7*upper;
        if(dot(d,normalize(Vec3{-.4,.8,.35}))>.995) result+=35;
    } else {
        for(const auto& b:boxes) {
            const double projection=dot(d,b.axis);
            if(projection>0 && std::abs(dot(d,b.right))<b.half_w*projection &&
               std::abs(dot(d,b.up))<b.half_h*projection) result+=b.intensity;
        }
    }
    return result;
}

void legacy_checks() {
    for(const std::string preset:{"studio","warm","office","daylight","uniform"}) {
        for(const std::string background:{"dark","light"}) {
            RenderConfig c;c.light=preset;c.background=background;
            const auto environment=make_lighting(c);
            require(environment.softness==0,"Legacy auto softness must retain hard boundaries");
            for(int i=0;i<20000;++i) {
                const auto d=direction(i,20000);
                require(same_bits(environment.radiance(d),legacy_radiance({d.x,d.y,d.z},preset,background=="light")),
                    "Default "+preset+" environment changed from v0.3.1");
            }
        }
    }
    RenderConfig c;
    for(const auto& mapping:std::array<std::pair<const char*,const char*>,9>{{
        {"studio","d65"},{"warm","a"},{"office","office"},{"daylight","d65"},
        {"uniform","e"},{"soft-window","d65"},{"light-tent","d65"},{"stripboxes","d65"},{"dark-field","d65"}}}) {
        c.light=mapping.first;
        require(illuminant_for_config(c).name==mapping.second,"Lighting preset changed its automatic source spectrum");
    }
    c.light="uniform";c.light_size=4;c.light_rotation_deg=317;c.light_softness=1;
    const auto furnace=make_lighting(c);
    for(int i=0;i<1000;++i) require(same_bits(furnace.radiance(direction(i,1000)),1.0),
        "Uniform furnace is not exactly one at default fill");
    c.light_fill=.25;
    require(make_lighting(c).radiance({0,1,0})==.25,"Uniform fill does not scale the furnace radiance");
    std::cout<<"PASS legacy radiance bit patterns, automatic spectra and exact uniform furnace\n";
}

void coverage_checks() {
    const lighting::Softbox<double> box{{0,0,1},{1,0,0},{0,1,0},.5,.25,3};
    const auto coverage=[&](double x,double y,double softness) {
        return lighting::rectangular_coverage(box,gpu::normalize(Direction{x*.5,y*.25,1}),softness);
    };
    require(coverage(0,0,0)==1 && coverage(0,0,1)==1,"A source lost its central radiance");
    require(coverage(.99,.99,0)==1,"Hard rectangle did not include its interior");
    require(coverage(1.01,0,.5)==0 && coverage(0,1.01,.5)==0,"Feathering expanded rectangle support");
    require(lighting::rectangular_coverage(box,Direction{0,0,-1},.5)==0,"A panel emitted through its rear hemisphere");
    require(std::abs(coverage(.75,0,.5)-.5)<1e-14,"Rectangle edge feather is not centered as specified");
    require(std::abs(coverage(.75,.75,.5)-.25)<1e-14,"Rectangle corners do not combine both edge feathers");
    double previous=1;
    for(int i=0;i<=1000;++i) {
        const double weight=coverage(i/1000.0,0,.5);
        require(weight>=0 && weight<=1 && weight<=previous+1e-14,"Rectangle edge feather is not bounded and monotone");
        previous=weight;
    }
    require(coverage(1-1e-6,0,.5)<2e-11,"Rectangle support boundary is discontinuous");
    require(std::abs(coverage(.5-1e-6,0,.5)-coverage(.5+1e-6,0,.5))<2e-11,
        "Rectangle's full-intensity/feather join is discontinuous");
    require(lighting::circular_coverage(.9,.9,.95)==0 && lighting::circular_coverage(.95,.9,.95)==1,
        "Circular feather has incorrect support");
    require(std::abs(lighting::circular_coverage(.925,.9,.95)-.5)<1e-14,"Circular feather is not centered");
    require(lighting::circular_coverage(.91,.9,.9)==1,"Hard circular source changed its interior");
    std::cout<<"PASS panel/cone support, edge continuity, corner shape and monotonic feathering\n";
}

void controls_checks() {
    for(const std::string preset:{"studio","daylight","soft-window","light-tent","stripboxes"}) {
        RenderConfig c;c.light=preset;c.light_softness=.4;
        const auto original=make_lighting(c);
        c.light_rotation_deg=37;
        // Rotate the camera too, so the tent's camera opening follows the same
        // complete physical configuration in this covariance comparison.
        if(preset=="light-tent") c.yaw_deg+=37;
        const auto rotated=make_lighting(c);
        for(int i=0;i<4000;++i) {
            const auto d=direction(i,4000);
            require(std::abs(original.radiance(d)-rotated.radiance(rotate_y(d,37)))<2e-10,
                preset+" rotation did not transform the complete source frame around world +Y");
        }
        c.light_rotation_deg=0;c.yaw_deg=25;c.light_softness=0;c.light_fill=0;
        const auto small=make_lighting(c);
        c.light_size=2;
        const auto large=make_lighting(c);
        double small_sum=0,large_sum=0;
        for(int i=0;i<12000;++i) {
            const auto d=direction(i,12000);
            const double a=small.radiance(d),b=large.radiance(d);
            require(b+1e-12>=a,preset+" source size reduced angular support at a fixed direction");
            small_sum+=a;large_sum+=b;
        }
        require(large_sum>small_sum*1.2,preset+" larger sources did not occupy more solid angle");
        c.light_size=1;c.light_softness=.4;
        const auto no_fill=make_lighting(c);
        c.light_fill=1;const auto one_fill=make_lighting(c);
        c.light_fill=2;const auto two_fill=make_lighting(c);
        double source_sum=0;
        for(int i=0;i<4000;++i) {
            const auto d=direction(i,4000);
            const double a=no_fill.radiance(d),b=one_fill.radiance(d),e=two_fill.radiance(d);
            require(std::abs((e-a)-2*(b-a))<2e-13,preset+" fill is not a linear ambient-only control");
            source_sum+=a;
        }
        require(source_sum>0,preset+" fill zero disabled the actual light sources");
    }
    RenderConfig c;c.light="soft-window";
    const auto soft=make_lighting(c);
    c.light="light-tent";const auto tent=make_lighting(c);
    c.light="stripboxes";const auto strips=make_lighting(c);
    require(soft.softness==.45 && tent.softness==.55 && strips.softness==.3,"New rig auto softness changed");
    require(soft.boxes[0].half_w>strips.boxes[0].half_w*8,"Window and strip sources are not geometrically distinct");
    require(strips.boxes[0].half_h>strips.boxes[0].half_w*8,"Stripbox is not long and narrow");
    c.light="soft-window";c.light_rotation_deg=3600;
    const auto full_turn=make_lighting(c);
    for(int i=0;i<1000;++i) require(same_bits(soft.radiance(direction(i,1000)),full_turn.radiance(direction(i,1000))),
        "Whole-turn source rotation perturbed the default environment");
    std::cout<<"PASS rotation covariance, source size, ambient fill and distinct new rig shapes\n";
}

void tent_checks() {
    RenderConfig c;c.light="light-tent";c.yaw_deg=71;c.elevation_deg=24;
    const auto tent=make_lighting(c);
    auto open=tent;open.obstruction_transmission=1;
    const auto axis=tent.obstruction_axis;
    require(std::abs(tent.radiance(axis)/open.radiance(axis)-.12)<1e-13,"Tent camera opening lacks its intended dark center");
    const auto outside=gpu::normalize(axis+gpu::normalize(gpu::cross(Direction{0,1,0},axis))*.4);
    require(same_bits(tent.radiance(outside),open.radiance(outside)),"Tent camera obscuration leaks beyond its small angular support");
    c.light_rotation_deg=123;c.light_size=4;
    const auto changed_sources=make_lighting(c);
    require(gpu::length(changed_sources.obstruction_axis-axis)==0,"Source controls moved the camera opening");
    c.yaw_deg+=90;const auto moved_camera=make_lighting(c);
    require(gpu::length(moved_camera.obstruction_axis-rotate_y(axis,90))<1e-14,"Tent opening does not follow camera yaw");
    c.elevation_deg=-38;const auto lowered_camera=make_lighting(c);
    require(std::abs(lowered_camera.obstruction_axis.y-std::sin(radians(-38)))<1e-14,
        "Tent opening does not follow camera elevation");
    c.light_softness=0;
    const auto hard_sources=make_lighting(c);
    require(hard_sources.obstruction_inner_cosine>hard_sources.obstruction_outer_cosine,
        "Hardening emitters removed the tent camera opening's soft edge");
    std::cout<<"PASS light-tent camera opening location, angular support and independent controls\n";
}

void darkfield_checks() {
    RenderConfig c;c.light="dark-field";c.background="dark";c.yaw_deg=37;c.elevation_deg=28;
    const auto ring=make_lighting(c);
    const auto axis=ring.darkfield_axis;
    const auto right=gpu::normalize(gpu::cross(Direction{0,1,0},axis));
    const auto at=[&](double angle) { return axis*std::cos(radians(angle))+right*std::sin(radians(angle)); };
    require(ring.softness==.25 && ring.box_count==0,"Dark-field default profile is incorrect");
    require(std::abs(ring.darkfield_inner_cosine-std::cos(radians(35)))<1e-14 &&
            std::abs(ring.darkfield_outer_cosine-std::cos(radians(65)))<1e-14,"Dark-field angular support changed");
    require(ring.radiance(axis)==0 && ring.radiance(at(34.99))==0 && ring.radiance(at(65.01))==0 &&
            ring.radiance(-axis)==0,"Dark-field source leaks into central or opposite field");
    require(ring.radiance(at(50))==8,"Dark-field annular core lacks its intended peak radiance");
    require(ring.radiance(at(35+1e-6))<1e-10 && ring.radiance(at(65-1e-6))<1e-10,
            "Dark-field feather has a discontinuity at its outer support");
    c.light_rotation_deg=137;
    const auto spun=make_lighting(c);
    for(int i=0;i<4000;++i) require(same_bits(ring.radiance(direction(i,4000)),spun.radiance(direction(i,4000))),
        "Rotation changed an azimuthally symmetric dark-field ring");
    c.yaw_deg+=57;
    const auto moved=make_lighting(c);
    for(int i=0;i<4000;++i) {
        const auto d=direction(i,4000);
        require(std::abs(ring.radiance(d)-moved.radiance(rotate_y(d,57)))<5e-12,
                "Dark-field source does not follow camera orientation");
    }
    c.yaw_deg=37;c.light_softness=0;
    const auto sharp=make_lighting(c);
    c.light_size=4;const auto wide=make_lighting(c);
    require(wide.darkfield_inner_cosine==sharp.darkfield_inner_cosine,"Ring size shrank the central dark field");
    double sharp_sum=0,wide_sum=0;
    for(int i=0;i<12000;++i) {
        const auto d=direction(i,12000);const double a=sharp.radiance(d),b=wide.radiance(d);
        require(b>=a,"Increasing ring size reduced source support");sharp_sum+=a;wide_sum+=b;
    }
    require(wide_sum>sharp_sum*1.5,"Ring size does not increase illuminated solid angle");
    c.light_size=1;c.background="light";c.light_fill=1;
    const auto fill_one=make_lighting(c);
    c.light_fill=3;const auto fill_three=make_lighting(c);
    require(fill_one.radiance(axis)==.002 && fill_three.radiance(axis)==.006,
            "Dark-field Light surround/fill pedestal is incorrect");
    for(int i=0;i<4000;++i) {
        const auto d=direction(i,4000);
        require(std::abs(fill_one.radiance(d)-sharp.radiance(d)-.002)<2e-15 &&
                std::abs(fill_three.radiance(d)-sharp.radiance(d)-.006)<2e-15,
                "Dark-field fill scaled the ring instead of its ambient pedestal");
    }
    c.light_fill=0;
    require(make_lighting(c).radiance(axis)==0,"Zero fill does not restore a completely dark central field");
    const double outer=.4,inner=.8;
    require(lighting::annular_coverage(.3,outer,inner,.5)==0 &&
            lighting::annular_coverage(.9,outer,inner,.5)==0,"Annular feather widened its support");
    require(std::abs(lighting::annular_coverage(.45,outer,inner,.5)-.5)<1e-14 &&
            std::abs(lighting::annular_coverage(.75,outer,inner,.5)-.5)<1e-14,
            "Annular feathers are not symmetric in direction cosine");
    std::cout<<"PASS dark-field annular support, camera following, feather continuity, size and ambient pedestal\n";
}

void numeric_checks() {
    for(const std::string preset:{"studio","warm","office","daylight","uniform","soft-window","light-tent","stripboxes","dark-field"}) {
        RenderConfig c;c.light=preset;
        c.light_rotation_deg=37;c.light_size=1.35;c.light_fill=.4;c.light_softness=.4;
        const auto precise=make_lighting(c);
        const auto narrow=lighting::convert<float>(precise);
        const auto copied=lighting::convert<double>(precise);
        double max_error=0,peak=0;
        for(int i=0;i<20000;++i) {
            const auto d=direction(i,20000);
            const double a=precise.radiance(d);
            const double b=narrow.radiance({static_cast<float>(d.x),static_cast<float>(d.y),static_cast<float>(d.z)});
            require(same_bits(a,copied.radiance(d)),"Double lighting conversion changed data");
            require(std::isfinite(a)&&std::isfinite(b)&&a>=0&&b>=0,"Lighting produced invalid radiance");
            max_error=std::max(max_error,std::abs(a-b));peak=std::max(peak,a);
        }
        require(max_error<1e-4*std::max(1.0,peak),preset+" float/double lighting parity failed: "+std::to_string(max_error));
        for(const double size:{.25,1.,4.}) for(const double fill:{0.,1.,4.})
            for(const double softness:{-1.,0.,.01,1.}) for(const std::string background:{"dark","light"}) {
                c.light_size=size;c.light_fill=fill;c.light_softness=softness;c.background=background;
                const auto environment=make_lighting(c);
                const auto float_environment=lighting::convert<float>(environment);
                for(int i=0;i<300;++i) {
                    const auto d=direction(i,300);
                    const double a=environment.radiance(d);
                    const double b=float_environment.radiance({static_cast<float>(d.x),static_cast<float>(d.y),static_cast<float>(d.z)});
                    require(std::isfinite(a)&&std::isfinite(b)&&a>=0&&b>=0,"Control extremes produced invalid radiance");
                }
            }
    }
    std::cout<<"PASS float/double evaluator agreement and finite nonnegative radiance at control extremes\n";
}

void validation_checks() {
    const auto rejects=[](const RenderConfig& c) {
        bool renderer=false,lighting=false;
        try { validate_render_config(c); } catch(const std::invalid_argument&) { renderer=true; }
        try { (void)make_lighting(c); } catch(const std::invalid_argument&) { lighting=true; }
        require(renderer&&lighting,"Invalid lighting controls bypassed public API validation");
    };
    RenderConfig c;
    for(const double value:{-3600.01,3600.01,std::numeric_limits<double>::infinity(),std::numeric_limits<double>::quiet_NaN()}) {
        c.light_rotation_deg=value;rejects(c);
    }
    c=RenderConfig{};
    for(const double value:{0.,.24999,4.00001,std::numeric_limits<double>::infinity(),std::numeric_limits<double>::quiet_NaN()}) {
        c.light_size=value;rejects(c);
    }
    c=RenderConfig{};
    for(const double value:{-.00001,4.00001,std::numeric_limits<double>::infinity(),std::numeric_limits<double>::quiet_NaN()}) {
        c.light_fill=value;rejects(c);
    }
    c=RenderConfig{};
    for(const double value:{-2.,-.5,1.00001,std::numeric_limits<double>::infinity(),std::numeric_limits<double>::quiet_NaN()}) {
        c.light_softness=value;rejects(c);
    }
    c=RenderConfig{};c.light="unknown";rejects(c);
    c=RenderConfig{};c.background="unknown";rejects(c);
    c=RenderConfig{};c.light="light-tent";c.yaw_deg=std::numeric_limits<double>::quiet_NaN();rejects(c);
    c=RenderConfig{};c.light="dark-field";c.elevation_deg=90;rejects(c);
    for(const double rotation:{-3600.,3600.}) for(const double size:{.25,4.})
        for(const double fill:{0.,4.}) for(const double softness:{-1.,0.,1.}) {
            c=RenderConfig{};c.light_rotation_deg=rotation;c.light_size=size;c.light_fill=fill;c.light_softness=softness;
            validate_render_config(c);(void)make_lighting(c);
        }
    std::cout<<"PASS explicit validation of all controls, nonfinite inputs and allowed endpoints\n";
}
} // namespace

int main() {
    try {
        legacy_checks();coverage_checks();controls_checks();tent_checks();darkfield_checks();numeric_checks();validation_checks();
        std::cout<<"All shared lighting checks passed.\n";
        return 0;
    } catch(const std::exception& error) {
        std::cerr<<"Lighting test failed: "<<error.what()<<'\n';return 1;
    }
}
