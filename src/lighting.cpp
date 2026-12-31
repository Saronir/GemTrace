#include "gemtrace/lighting.hpp"
#include "gemtrace/source_polarization.hpp"
#include "gemtrace/renderer.hpp"
#include <cmath>
#include <stdexcept>

namespace gemtrace {
namespace {
gpu::Vec3<double> vector(Vec3 value) { return {value.x,value.y,value.z}; }
Vec3 rotate_y(Vec3 value,double cosine,double sine) {
    return {cosine*value.x+sine*value.z,value.y,-sine*value.x+cosine*value.z};
}

lighting::Softbox<double> make_box(Vec3 axis,double width,double height,double intensity,
                                 const RenderConfig& config) {
    // These are deliberately the original CPU vector operations. In
    // particular, normalization divides through a shared reciprocal, which is
    // not always bit-identical to three independent component divisions.
    axis=normalize(axis);
    auto right=normalize(cross(Vec3{0,1,0},axis));
    auto up=cross(axis,right);
    const double angle=std::remainder(config.light_rotation_deg,360.0);
    if(angle!=0) {
        const double cosine=std::cos(radians(angle)),sine=std::sin(radians(angle));
        axis=rotate_y(axis,cosine,sine);right=rotate_y(right,cosine,sine);up=rotate_y(up,cosine,sine);
    }
    return {vector(axis),vector(right),vector(up),width*config.light_size,height*config.light_size,intensity};
}
} // namespace

// Integrate angular radiance over a feathered rectangle. Smoothstep is the
// CDF of 6t(1-t). Average the exact hard-rectangle solid angle over two
// independent edge insets using symmetric 16-point Gauss-Legendre quadrature.
double box_solid_angle(double w,double h,double softness) {
    const auto omega=[](double x,double y){return 4*std::atan2(x*y,std::sqrt(1+x*x+y*y));};
    if(softness==0) return omega(w,h);
    constexpr double x[]={.09501250983763744,.2816035507792589,.4580167776572274,.6178762444026438,
                          .755404408355003,.8656312023878318,.9445750230732326,.9894009349916499};
    constexpr double q[]={.1894506104550685,.1826034150449236,.16915651939500254,.14959598881657673,
                          .12462897125553387,.09515851168249279,.06225352393864789,.027152459411754095};
    double total=0;
    for(int i=0;i<16;i++) for(int j=0;j<16;j++) {
        const double a=(1+(i<8?-1:1)*x[i%8])*.5,b=(1+(j<8?-1:1)*x[j%8])*.5;
        total+=q[i%8]*q[j%8]*9*a*(1-a)*b*(1-b)*omega(w*(1-softness*a),h*(1-softness*b));
    }
    return total;
}

void validate_lighting_config(const RenderConfig& c) {
    for(double x:{c.box_width,c.box_height,c.box_balance})
        if(!(x>=.25 && x<=4)) throw std::invalid_argument("Panel factors must be in [0.25,4]");
    if(c.box_power!="native"&&c.box_power!="fixed")
        throw std::invalid_argument("--box-power requires native or fixed");
    if((c.box_power!="native"||c.box_width!=1||c.box_height!=1||c.box_balance!=1)
        && c.light!="studio" && c.light!="soft-window" && c.light!="stripboxes")
        throw std::invalid_argument("Panel controls require studio, soft-window or stripboxes");
    if(!(c.observer_deg>=0 && c.observer_deg<=60 && c.observer_opacity>=0 && c.observer_opacity<=1))
        throw std::invalid_argument("Observer radius must be 0..60 degrees and opacity 0..1");
    if(c.light!="studio"&&c.light!="daylight"&&c.light!="warm"&&c.light!="office"&&c.light!="uniform"&&
       c.light!="soft-window"&&c.light!="light-tent"&&c.light!="stripboxes"&&c.light!="dark-field")
        throw std::invalid_argument("Unknown lighting rig");
    if(c.background!="dark"&&c.background!="light"&&c.background!="backlit")
        throw std::invalid_argument("Unknown background");
    if(c.background=="backlit"&&c.birefringence!="uniaxial")
        throw std::invalid_argument("Backlit background requires uniaxial transport");
    if(!std::isfinite(c.light_rotation_deg)||c.light_rotation_deg < -3600||c.light_rotation_deg>3600)
        throw std::invalid_argument("--light-rotation must be between -3600 and 3600 degrees");
    if(!std::isfinite(c.light_size)||c.light_size<.25||c.light_size>4)
        throw std::invalid_argument("--light-size must be between 0.25 and 4");
    if(!std::isfinite(c.light_fill)||c.light_fill<0||c.light_fill>4)
        throw std::invalid_argument("--light-fill must be between 0 and 4");
    if(!std::isfinite(c.light_softness)||(c.light_softness!=-1 && (c.light_softness<0||c.light_softness>1)))
        throw std::invalid_argument("--light-softness must be auto or between 0 and 1");
    if((c.light=="light-tent"||c.light=="dark-field") &&
       (!std::isfinite(c.yaw_deg)||!std::isfinite(c.elevation_deg)||std::abs(c.elevation_deg)>89.9))
        throw std::invalid_argument("Camera-relative lighting requires a finite camera yaw and an elevation between -89.9 and 89.9 degrees");
}

void validate_source_polarizer_config(const RenderConfig& c) {
    if(!std::isfinite(c.source_polarizer_angle_deg) || c.source_polarizer_angle_deg < -3600 ||
       c.source_polarizer_angle_deg>3600)
        throw std::invalid_argument("--source-polarizer must be none or an angle between -3600 and 3600 degrees");
    if(c.source_polarizer_enabled && !c.polarization)
        throw std::invalid_argument("A source polarizer requires --polarization on");
    if(c.source_polarizer_enabled && (!std::isfinite(c.yaw_deg)||!std::isfinite(c.elevation_deg)||std::abs(c.elevation_deg)>89.9))
        throw std::invalid_argument("A source polarizer requires a finite camera yaw and an elevation between -89.9 and 89.9 degrees");
}

lighting::SourcePolarizer<double> make_source_polarizer(const RenderConfig& c) {
    validate_source_polarizer_config(c);
    if(!c.source_polarizer_enabled) return {};
    // Match Camera's right/up convention. Angles are measured in that plane;
    // the selected global axis is projected for each actual incoming ray.
    const double yaw=radians(c.yaw_deg),elevation=radians(c.elevation_deg);
    const Vec3 out{std::cos(elevation)*std::sin(yaw),std::sin(elevation),
                   std::cos(elevation)*std::cos(yaw)};
    const auto right=normalize(cross(-out,Vec3{0,1,0}));
    const auto up=cross(right,-out);
    const double angle=radians(std::remainder(c.source_polarizer_angle_deg,180.0));
    return {1,vector(normalize(right*std::cos(angle)+up*std::sin(angle))),vector(out)};
}

lighting::Environment<double> make_lighting(const RenderConfig& c) {
    validate_lighting_config(c);
    using Mode=lighting::EnvironmentMode;
    lighting::Environment<double> result;
    if(c.observer_deg>0) {
        const double yaw=radians(c.yaw_deg),e=radians(c.elevation_deg);
        result.observer_axis=vector({std::cos(e)*std::sin(yaw),std::sin(e),std::cos(e)*std::cos(yaw)});
        result.observer_outer=std::cos(radians(c.observer_deg));
        result.observer_inner=std::cos(radians(.9*c.observer_deg));
        result.observer_opacity=c.observer_opacity;
    }
    result.fill=c.light_fill;
    const bool bright=c.background=="light"||c.background=="backlit";
    result.lower_fill=bright ? .65 : .025;
    const auto add=[&](Vec3 axis,double width,double height,double intensity) {
        result.boxes[result.box_count++]=make_box(axis,width,height,intensity,c);
    };
    double default_softness=0;
    if(c.light=="uniform") {
        result.mode=Mode::Uniform;
    } else if(c.light=="daylight") {
        result.mode=Mode::Daylight;
        auto axis=normalize(Vec3{-.4,.8,.35});
        const double angle=std::remainder(c.light_rotation_deg,360.0);
        if(angle!=0) axis=rotate_y(axis,std::cos(radians(angle)),std::sin(radians(angle)));
        result.daylight_axis=vector(axis);
    } else if(c.light=="dark-field") {
        result.mode=Mode::DarkField;
        default_softness=.25;
        const double yaw=radians(std::remainder(c.yaw_deg,360.0)),elevation=radians(c.elevation_deg);
        result.darkfield_axis=vector(-Vec3{std::cos(elevation)*std::sin(yaw),std::sin(elevation),
                                           std::cos(elevation)*std::cos(yaw)});
        // A transmitted dark-field cone surrounds the direct viewing axis on
        // the far side of the stone. Size widens its tangent-plane radial band
        // outward while retaining a fixed 35-degree dark central opening.
        const double inner=std::tan(radians(35)),outer=std::tan(radians(65));
        const double radius=inner+c.light_size*(outer-inner);
        result.darkfield_inner_cosine=std::cos(radians(35));
        result.darkfield_outer_cosine=1/std::sqrt(1+radius*radius);
        result.darkfield_intensity=8;
        result.darkfield_fill=bright ? .002 : 0;
    } else if(c.light=="soft-window") {
        default_softness=.45;
        result.horizon_width=.2;
        result.lower_fill=bright ? .65 : .08;
        result.upper_fill=.3;result.upper_gradient=.22;
        add({-.55,.85,.35},.75,.48,3.8);
        add({.8,.45,-.25},.14,.68,1.8);
        add({-.3,.25,-.9},.36,.14,1.2);
    } else if(c.light=="light-tent") {
        result.mode=Mode::LightTent;
        default_softness=.55;
        result.horizon_width=.25;
        result.lower_fill=bright ? .85 : .55;
        result.upper_fill=1.15;result.upper_gradient=.25;
        add({-.6,.8,.3},.95,.7,.75);
        add({.75,.55,-.35},.8,.9,.5);
        add({-.25,.4,-.9},.75,.55,.35);
        const double yaw=radians(std::remainder(c.yaw_deg,360.0)),elevation=radians(c.elevation_deg);
        result.obstruction_axis=vector(Vec3{std::cos(elevation)*std::sin(yaw),std::sin(elevation),
                                          std::cos(elevation)*std::cos(yaw)});
        // A camera opening of twelve-degree angular radius with a soft edge.
        // Source-size/rotation controls leave this camera geometry in place.
        result.obstruction_outer_cosine=std::cos(radians(12));
        result.obstruction_inner_cosine=std::cos(radians(7));
        result.obstruction_transmission=.12;
    } else if(c.light=="stripboxes") {
        default_softness=.3;
        result.horizon_width=.2;
        result.lower_fill=bright ? .65 : .035;
        result.upper_fill=.14;result.upper_gradient=.16;
        add({-.65,.65,.4},.055,.7,8);
        add({.75,.4,-.3},.045,.8,7);
    } else {
        // studio, warm and office share the original four-source geometry;
        // illuminant_for_config still chooses their independent source SPD.
        add({-.55,.85,.35},.45,.26,11);
        add({.8,.45,-.25},.16,.58,7);
        add({-.3,.25,-.9},.32,.14,13);
        add({.3,.55,.8},.11,.4,4);
    }
    result.softness=c.light_softness==-1 ? default_softness : c.light_softness;
    if(c.box_power=="fixed"||c.box_width!=1||c.box_height!=1||c.box_balance!=1) {
        double base=0,changed=0;
        for(int i=0;i<result.box_count;++i) {
            auto& b=result.boxes[i];
            base+=b.intensity*box_solid_angle(b.half_w/c.light_size,b.half_h/c.light_size,default_softness);
            b.half_w*=c.box_width;
            b.half_h*=c.box_height;
            if(!i)b.intensity*=c.box_balance;
            changed+=b.intensity*box_solid_angle(b.half_w,b.half_h,result.softness);
        }
        // Normalize the sum of all emitters before ambient fill and obstruction.
        if(c.box_power=="fixed")
            for(int i=0;i<result.box_count;++i)result.boxes[i].intensity*=base/changed;
    }
    if(result.mode==Mode::Daylight) {
        // Scale the tangent of the original cap's angular radius, like panels.
        // Keep .995 literal at unit size for exact legacy boundary behavior.
        constexpr double original_cosine=.995;
        const double tangent_squared=(1-original_cosine*original_cosine)/(original_cosine*original_cosine);
        const double radius_squared=tangent_squared*c.light_size*c.light_size;
        result.daylight_outer_cosine=c.light_size==1 ? original_cosine : 1/std::sqrt(1+radius_squared);
        result.daylight_inner_cosine=result.softness==0 ? result.daylight_outer_cosine :
            1/std::sqrt(1+radius_squared*(1-result.softness)*(1-result.softness));
    }
    return result;
}
} // namespace gemtrace
