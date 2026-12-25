#include "gemtrace/gpu_core.hpp"
#include "gemtrace/geometry.hpp"
#include "gemtrace/polarization.hpp"
#include "gemtrace/spectrum.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <vector>

namespace g=gemtrace::gpu;
namespace {
std::uint64_t checks=0;
void require(bool condition,const std::string& message) {
    ++checks;
    if (!condition) throw std::runtime_error(message);
}
void near(double actual,double expected,double tolerance,const std::string& message) {
    if (!std::isfinite(actual)||std::abs(actual-expected)>tolerance) {
        std::cerr<<std::setprecision(17)<<message<<": actual="<<actual<<", expected="<<expected
                 <<", tolerance="<<tolerance<<'\n';
        require(false,message);
    }
    require(true,message);
}
template<class Real> g::Vec3<Real> device(gemtrace::Vec3 value) {
    return {Real(value.x),Real(value.y),Real(value.z)};
}
template<class Real> gemtrace::Vec3 host(g::Vec3<Real> value) {
    return {double(value.x),double(value.y),double(value.z)};
}
template<class Real> void near(g::Vec3<Real> actual,gemtrace::Vec3 expected,double tolerance,const std::string& message) {
    for (int i=0;i<3;++i) near(actual[i],expected[i],tolerance,message);
}
template<class Real> void near(const g::Stokes<Real>& actual,const gemtrace::Stokes& expected,double tolerance,const std::string& message) {
    for (int i=0;i<4;++i) near(actual[i],expected[i],tolerance,message);
}
template<class Real> double matrix_error(const g::Mueller<Real>& actual,const gemtrace::Mueller& expected) {
    double maximum=0;
    for (int i=0;i<16;++i) maximum=std::max(maximum,std::abs(double(actual.m[i])-expected.m[std::size_t(i)]));
    return maximum;
}
template<class Real> void near(const g::Mueller<Real>& actual,const gemtrace::Mueller& expected,double tolerance,const std::string& message) {
    require(g::finite(actual),message+" is finite");
    near(matrix_error(actual,expected),0,tolerance,message);
}

void rng_tests() {
    constexpr std::array<std::uint64_t,3> golden{
        UINT64_C(0xe220a8397b1dcdaf),UINT64_C(0x6e789e6aa1b965f4),UINT64_C(0x06c45d188009454f)};
    g::Rng known(0);
    for (const auto value:golden) require(known.next()==value,"SplitMix64 published zero-seed sequence");
    for (const std::uint64_t seed:{UINT64_C(0),UINT64_C(1),UINT64_C(20261224),UINT64_MAX}) {
        gemtrace::Rng cpu(seed),cpu_uniform(seed);
        g::Rng portable(seed),portable_uniform(seed),floats(seed);
        for (std::uint64_t draw=0;draw<4096;++draw) {
            const auto value=portable.next();
            require(value==cpu.next(),"SplitMix64 integer stream matches CPU");
            require(value==g::Rng::at(seed,draw),"Counter addressing matches sequential draws");
            near(portable_uniform.uniform(),cpu_uniform.uniform(),0,"Double uniform exactly matches CPU");
            const float sample=floats.uniform_as<float>();
            require(sample>=0 && sample<1,"Float uniform remains in the half-open unit interval");
            require(sample==g::Rng::uniform_at_as<float>(seed,draw),"Float counter addressing matches sequential draws");
            if (draw%127==0) {
                g::Rng jump(seed);
                jump.advance(draw);
                require(jump.next()==value,"O(1) advance matches sequential draws");
                near(g::Rng::uniform_at(seed,draw),g::Rng::uniform_bits<double>(value),0,"Counter double uniform");
            }
        }
        g::Rng wrap(seed);
        wrap.advance(UINT64_MAX);
        require(wrap.next()==g::Rng::at(seed,UINT64_MAX),"Counter wrap uses defined unsigned arithmetic");
        require(wrap.state()==seed,"A complete modulo-2^64 draw cycle restores state");
    }
    near(g::Rng::uniform_bits<float>(UINT64_MAX),1.0-0x1p-24,0,"Float uniform cannot round up to one");
    near(g::Rng::uniform_bits<double>(UINT64_MAX),1.0-0x1p-53,0,"Double uniform upper endpoint");
}

template<class Real> void optics_tests() {
    using Vec=g::Vec3<Real>;
    using Stokes=g::Stokes<Real>;
    using Mueller=g::Mueller<Real>;
    constexpr bool single=std::is_same_v<Real,float>;
    const double unit_tolerance=single ? 2e-6 : 2e-15;
    const double optics_tolerance=single ? 4e-5 : 4e-13;
    const double frame_tolerance=single ? 8e-5 : 4e-12;
    const Real cone_tolerance=single ? Real(64)*g::epsilon<Real>() : Real(1e-12);
    static_assert(std::is_trivially_copyable_v<Vec> && std::is_standard_layout_v<Vec>);
    static_assert(std::is_trivially_copyable_v<Stokes> && std::is_trivially_copyable_v<Mueller>);
    static_assert(std::is_trivially_copyable_v<g::Ray<Real>> && std::is_trivially_copyable_v<g::Node<Real>>);
    static_assert(std::is_trivially_copyable_v<g::Triangle<Real>> && std::is_trivially_copyable_v<g::Hit<Real>>);
    static_assert(sizeof(Mueller)==16*sizeof(Real));

    near(g::normalize(Vec{}),{},0,"Zero normalization is a defined device sentinel");
    const Real large=std::numeric_limits<Real>::max()/Real(4);
    near(g::length(g::normalize(Vec{large,large,large})),1,unit_tolerance,"Normalize finite large vectors without overflow");
    near(g::normalize(Vec{std::numeric_limits<Real>::denorm_min(),0,0}),{1,0,0},0,
         "Normalize finite subnormal vectors without reciprocal overflow");
    near(g::length(g::stokes_basis(Vec{large,large,large})),1,unit_tolerance,"World Stokes basis safely normalizes large directions");
    near(g::stokes_basis(Vec{std::numeric_limits<Real>::denorm_min(),0,0}),{0,1,0},0,
         "World Stokes basis safely normalizes subnormal directions");
    near(g::stokes_rotation(g::pi<Real>()/Real(4))*Stokes{1,1,0,0},{1,0,-1,0},unit_tolerance,
         "Positive basis rotation has the CPU Q/U sign");
    near(g::mueller_from_amplitudes(g::Complex<Real>{1,0},g::Complex<Real>{0,1})*Stokes{1,0,1,0},
         {1,0,0,-1},0,"Quarter-wave phase delay has the CPU signed V convention");
    near(g::frame_rotation(Vec{0,0,4},Vec{2,0,3},Vec{0,7,5}),
         gemtrace::stokes_rotation(gemtrace::pi/2),unit_tolerance,"Frame axes are projected and normalized");
    near(g::frame_rotation(Vec{0,0,-1},Vec{1,0,0},Vec{0,-1,0}),
         gemtrace::stokes_rotation(gemtrace::pi/2),unit_tolerance,"Basis handedness follows physical propagation");

    const std::array<Stokes,8> states{{{1,0,0,0},{1,1,0,0},{1,-1,0,0},{1,0,1,0},
                                    {1,0,-1,0},{1,0,0,1},{1,0,0,-1},{2,Real(.4),Real(-.5),Real(.6)}}};
    double max_parity_error=0,max_energy_error=0,max_frame_error=0;
    constexpr std::array<std::array<double,2>,7> pairs{{{1,1.5},{1.5,1},{1,2.4},{2.4,1},
                                                      {1.33,1.77},{1.77,1.33},{1.5,1.5}}};
    for (const auto& indices:pairs) {
        const Real ni=Real(indices[0]),nt=Real(indices[1]);
        for (int half_degree=0;half_degree<=180;++half_degree) {
            const Real ci=half_degree==180 ? Real(0) : Real(std::cos(gemtrace::radians(half_degree*.5)));
            const auto amplitudes=g::dielectric_amplitudes(ci,ni,nt);
            const auto reflection=g::reflection_mueller(ci,ni,nt),transmission=g::transmission_mueller(ci,ni,nt);
            const auto reference=gemtrace::reflection_mueller(double(ci),double(ni),double(nt));
            max_parity_error=std::max(max_parity_error,matrix_error(reflection,reference));
            near(reflection,reference,optics_tolerance,"Reflection Mueller matrix matches existing CPU optics");
            near(transmission,gemtrace::transmission_mueller(double(ci),double(ni),double(nt)),optics_tolerance,
                 "Transmission Mueller matrix matches existing CPU optics");
            near(g::fresnel_dielectric(ci,ni,nt),gemtrace::fresnel_dielectric(double(ci),double(ni),double(nt)),
                 optics_tolerance,"Unpolarized Fresnel agrees with independent CPU scalar formula");
            near(g::norm(amplitudes.rs)+amplitudes.ts*amplitudes.ts,1,single ? 8e-7 : 1e-15,"s-channel conserves flux");
            near(g::norm(amplitudes.rp)+amplitudes.tp*amplitudes.tp,1,single ? 8e-7 : 1e-15,"p-channel conserves flux");
            for (const auto& state:states) {
                const auto reflected=reflection*state,transmitted=transmission*state;
                max_energy_error=std::max(max_energy_error,std::abs(double(reflected.i+transmitted.i-state.i)));
                near(reflected.i+transmitted.i,state.i,single ? 2e-6 : 3e-15,"Arbitrary Stokes input conserves reflected plus transmitted intensity");
                require(g::physical_stokes(reflected,cone_tolerance)&&g::physical_stokes(transmitted,cone_tolerance),
                        "Fresnel maps preserve the physical Stokes cone");
            }
            if (amplitudes.total_internal_reflection) {
                near(amplitudes.ts,0,0,"TIR has no propagating s transmission");
                near(amplitudes.tp,0,0,"TIR has no propagating p transmission");
                near(reflection(0,0),1,single ? 8e-7 : 1e-15,"TIR retains unit reflected power");
            }
        }
    }

    for (int degrees=0;degrees<90;++degrees) {
        const Real angle=Real(gemtrace::radians(degrees));
        const Vec incident{g::sin(angle),-g::cos(angle),0};
        Vec transmitted{},reverse{};
        require(g::refract(incident,Vec{0,1,0},Real(1),Real(1.5),transmitted),"Air-to-glass ray refracts");
        near(g::length(transmitted),1,unit_tolerance,"Refraction preserves a unit direction");
        near(Real(1.5)*transmitted.x,g::sin(angle),single ? 2e-6 : 3e-15,"Independent Snell law");
        require(g::refract(-transmitted,Vec{0,-1,0},Real(1.5),Real(1),reverse),"Reverse ray refracts below critical angle");
        near(g::length(reverse+incident),0,single ? 3e-5 : 2e-13,"Refraction direction is reversible");
    }
    Vec transmitted{};
    require(g::refract(Vec{1,0,0},Vec{0,1,0},Real(1),Real(1),transmitted),"Equal-index grazing limit transmits");
    near(transmitted,{1,0,0},0,"Equal-index grazing direction remains unchanged");
    near(g::fresnel_dielectric(Real(0),Real(1),Real(1)),0,0,"Equal-index grazing limit has no reflection");
    const Real small_angle=g::sqrt(g::epsilon<Real>())/Real(8);
    const Vec almost_normal=g::normalize(Vec{small_angle,-1,0});
    require(g::refract(almost_normal,Vec{0,1,0},Real(1),Real(1.5),transmitted),
            "A resolved tiny incident angle refracts when its cosine rounds to one");
    near(Real(1.5)*transmitted.x,almost_normal.x,Real(32)*g::epsilon<Real>()*small_angle,
         "Near-normal refraction retains the resolved tangential direction");
    require(!g::refract(Vec{0,1,0},Vec{0,1,0},Real(1),Real(1.5),transmitted),"Device refraction rejects a reversed normal");
    require(!g::refract(Vec{},Vec{0,1,0},Real(1),Real(1.5),transmitted),"Device refraction rejects a zero direction");
    require(!g::finite(g::fresnel_dielectric(Real(1),Real(0),Real(1.5))),"Invalid indices have a detectable nonfinite Fresnel result");

    const Real critical=Real(std::sqrt(1.0-1.0/2.25));
    const Real margin=single ? Real(256)*g::epsilon<Real>() : Real(1e-8);
    for (const int side:{-1,1}) {
        const Real ci=critical+Real(side)*margin;
        const Vec incident{g::sqrt(Real(1)-ci*ci),-ci,0};
        const auto a=g::dielectric_amplitudes(ci,Real(1.5),Real(1));
        require(a.total_internal_reflection==(side<0),"Critical-angle classification on both resolved sides");
        require(g::refract(incident,Vec{0,1,0},Real(1.5),Real(1),transmitted)==(side>0),
                "Critical-angle direction classification agrees away from the rounding boundary");
    }
    // At the nearest representable critical-angle cosines the branch can depend
    // on arithmetic rounding. Require finite, conservative physical output,
    // rather than inventing an exact-real classification for a rounded input.
    for (const Real ci:{std::nextafter(critical,Real(0)),critical,std::nextafter(critical,Real(1))}) {
        const auto r=g::reflection_mueller(ci,Real(1.5),Real(1));
        const auto t=g::transmission_mueller(ci,Real(1.5),Real(1));
        require(g::finite(r)&&g::finite(t),"Critical-angle neighborhood remains finite");
        near(r(0,0)+t(0,0),1,single ? 1e-6 : 1e-15,"Critical-angle neighborhood conserves energy");
        require(g::physical_stokes(r*Stokes{1,0,1,0},cone_tolerance),"Critical-angle phase remains physical");
    }

    const Real brewster_cos=Real(std::cos(std::atan(1.5)));
    const auto brewster=g::reflection_mueller(brewster_cos,Real(1),Real(1.5))*Stokes{1,0,0,0};
    near(g::degree_of_linear_polarization(brewster),1,single ? 1e-6 : 3e-15,"Brewster reflection has unit linear polarization");
    near(g::analyzer_intensity(brewster,Real(90)),0,single ? 1e-7 : 1e-17,"Crossed analyzer extinguishes Brewster reflection");
    for (int degrees=-360;degrees<=360;degrees+=7) {
        const Real angle=Real(degrees);
        for (const auto& state:states) {
            near(g::analyzer_intensity(state,angle)+g::analyzer_intensity(state,angle+Real(90)),state.i,
                 single ? 2e-6 : 2e-15,"Orthogonal analyzers recover total intensity");
            near((g::linear_polarizer(angle)*state).i,g::analyzer_intensity(state,angle),unit_tolerance,
                 "Analyzer scalar and Mueller outputs agree");
        }
    }
    near(g::degree_of_linear_polarization(Stokes{1,Real(.3),Real(.4),Real(.2)}),.5,unit_tolerance,"DoLP uses the Q/U norm");
    near(g::degree_of_circular_polarization(Stokes{2,0,0,-1}),-.5,0,"DoCP retains the sign of V");
    require(!g::physical_stokes(Stokes{1,1,1,0}),"Superphysical Stokes input is detected");
    require(!g::physical_stokes(Stokes{-1,0,0,0}),"Negative intensity is detected");
    require(!g::physical_stokes(Stokes{1,0,0,g::infinity<Real>()}),"Nonfinite polarization is detected");

    gemtrace::Rng random(20270103);
    Stokes mixture{};
    for (int sample=0;sample<500;++sample) {
        const Vec normal=g::normalize(Vec{Real(random.uniform()-.5),Real(random.uniform()-.5),Real(random.uniform()-.5)});
        const Vec tangent=g::stokes_basis(normal);
        const Real theta=Real(gemtrace::radians(sample==0 ? 0.0 : 89.0*random.uniform()));
        const Vec incident=g::normalize(tangent*g::sin(theta)-normal*g::cos(theta));
        const Vec reflected=g::reflect(incident,normal);
        const Real ni=sample%2 ? Real(1.5) : Real(1),nt=sample%2 ? Real(1) : Real(1.5);
        const auto r=g::interface_mueller(incident,reflected,normal,ni,nt,true);
        const auto r_reference=gemtrace::interface_mueller(host(incident),host(reflected),host(normal),double(ni),double(nt),true);
        max_frame_error=std::max(max_frame_error,matrix_error(r,r_reference));
        near(r,r_reference,frame_tolerance,"Camera reflection matrix follows the CPU physical-frame convention");
        if (g::refract(incident,normal,ni,nt,transmitted)) {
            const auto t=g::interface_mueller(incident,transmitted,normal,ni,nt,false);
            const auto t_reference=gemtrace::interface_mueller(host(incident),host(transmitted),host(normal),double(ni),double(nt),false);
            max_frame_error=std::max(max_frame_error,matrix_error(t,t_reference));
            near(t,t_reference,frame_tolerance,"Camera transmission uses reciprocal flux and world frames");
        }
        const auto axis=g::stokes_basis(incident),opposite=g::stokes_basis(-incident);
        near(axis,host(opposite),unit_tolerance,"k and -k have identical deterministic first axes");
        near(g::dot(axis,incident),0,unit_tolerance,"World first axis is transverse");
        const Real angle=Real(180*random.uniform());
        const auto contribution=r*g::linear_polarizer(angle)*Stokes{Real(random.uniform()),0,0,0};
        mixture+=contribution;
        require(g::physical_stokes(contribution,cone_tolerance)&&g::physical_stokes(mixture,cone_tolerance),
                "Positive incoherent path mixtures preserve physical Stokes states");
    }
    const auto quarter=g::mueller_from_amplitudes(g::Complex<Real>{1},g::Complex<Real>{0,1});
    const auto polarizer=g::linear_polarizer(Real(45));
    const Mueller camera_throughput=Mueller::identity()*quarter*polarizer;
    near(g::unpolarized_column(camera_throughput),{.5,0,0,-.5},unit_tolerance,
         "Right multiplication preserves physical order of noncommuting camera-path elements");
    near((polarizer*quarter*Stokes{1,0,0,0}).v,0,0,"Reversing noncommuting optical elements changes the result");
    std::cout<<(single ? "float" : "double")<<" host optics: max CPU matrix error="<<max_parity_error
             <<", max energy error="<<max_energy_error<<", max interface-frame error="<<max_frame_error<<'\n';
}

template<class Real> struct TestTree {
    std::vector<g::Triangle<Real>> triangles;
    std::vector<g::Node<Real>> nodes;
    explicit TestTree(const gemtrace::Mesh& mesh) {
        for (std::uint32_t i=0;i<mesh.triangles.size();++i) {
            const auto& t=mesh.triangles[i];
            const auto a=mesh.vertices[t[0]],b=mesh.vertices[t[1]],c=mesh.vertices[t[2]],e1=b-a,e2=c-a;
            triangles.push_back({device<Real>(a),device<Real>(e1),device<Real>(e2),device<Real>(gemtrace::normalize(gemtrace::cross(e1,e2))),i,
                                 device<Real>(b),device<Real>(c)});
        }
        if (!triangles.empty()) build(0,static_cast<std::uint32_t>(triangles.size()));
    }
    std::uint32_t build(std::uint32_t first,std::uint32_t count) {
        const auto index=static_cast<std::uint32_t>(nodes.size());
        nodes.push_back({});
        g::Aabb<Real> bounds;
        for (std::uint32_t i=first;i<first+count;++i) {
            const auto& p=triangles[i];
            bounds.lo=g::min_components(bounds.lo,g::min_components(p.a,g::min_components(p.b,p.c)));
            bounds.hi=g::max_components(bounds.hi,g::max_components(p.a,g::max_components(p.b,p.c)));
        }
        const Real scale=g::max(Real(1),g::max(g::length(bounds.lo),g::length(bounds.hi)));
        const Real pad=std::is_same_v<Real,float> ? Real(64)*g::epsilon<Real>()*scale : Real(1e-12)*scale;
        nodes[index].lo=bounds.lo-g::Vec3<Real>{pad}; nodes[index].hi=bounds.hi+g::Vec3<Real>{pad};
        // Contiguous halves deliberately avoid reproducing production BVH
        // centroid sorting, while exercising nested preorder escape links.
        if (count<=3) { nodes[index].first=first; nodes[index].count=count; }
        else { build(first,count/2); build(first+count/2,count-count/2); }
        nodes[index].escape=static_cast<std::uint32_t>(nodes.size());
        return index;
    }
};

// Independent plane/edge half-space test, rather than Moller-Trumbore or the
// portable BVH. Original mesh vertices stay double precision in this oracle.
bool plane_reference(const gemtrace::Mesh& mesh,const gemtrace::Ray& ray,double tmin,double& closest) {
    bool found=false;
    for (const auto& tri:mesh.triangles) {
        const auto a=mesh.vertices[tri[0]],b=mesh.vertices[tri[1]],c=mesh.vertices[tri[2]];
        const auto n=gemtrace::normalize(gemtrace::cross(b-a,c-a));
        const double denominator=gemtrace::dot(n,ray.direction);
        if (std::abs(denominator)<1e-12) continue;
        const double t=gemtrace::dot(n,a-ray.origin)/denominator;
        if (t<tmin || t>closest) continue;
        const auto p=ray.origin+ray.direction*t;
        if (gemtrace::dot(gemtrace::cross(b-a,p-a),n)<-1e-11 ||
            gemtrace::dot(gemtrace::cross(c-b,p-b),n)<-1e-11 ||
            gemtrace::dot(gemtrace::cross(a-c,p-c),n)<-1e-11) continue;
        closest=t; found=true;
    }
    return found;
}

gemtrace::Mesh cube_fixture() {
    gemtrace::Mesh mesh;
    mesh.vertices={{-1,-1,-1},{1,-1,-1},{1,1,-1},{-1,1,-1},
                   {-1,-1,1},{1,-1,1},{1,1,1},{-1,1,1}};
    mesh.triangles={{0,2,1},{0,3,2},{4,5,6},{4,6,7},{0,1,5},{0,5,4},
                    {3,7,6},{3,6,2},{0,4,7},{0,7,3},{1,2,6},{1,6,5}};
    return mesh;
}

template<class Real> void geometry_tests() {
    using Vec=g::Vec3<Real>;
    using Ray=g::Ray<Real>;
    using Triangle=g::Triangle<Real>;
    using Node=g::Node<Real>;
    constexpr bool single=std::is_same_v<Real,float>;
    const Real zero=0,inf=g::infinity<Real>();
    g::Hit<Real> hit;
    const Triangle planes[]{{{0,0,0},{1,0,0},{0,1,0},{0,0,1},17},
                             {{0,0,1},{1,0,0},{0,1,0},{0,0,1},29}};
    const Node leaf{{0,0,0},{1,1,1},0,2,1};
    const Ray axial{{Real(.25),Real(.25),2},{0,0,-1}};
    require(g::intersect(axial,&leaf,1,planes,zero,inf,hit),"Nearest among multiple leaf triangles is hit");
    near(hit.t,1,0,"Nearest hit distance");
    require(hit.triangle_index==29 && hit.front_face,"Original triangle identity and front-face flag survive flattening");
    near(hit.position,{.25,.25,1},0,"Hit position is in world coordinates");
    require(g::intersect(axial,&leaf,1,planes,Real(1.5),inf,hit),"Caller tmin skips the nearer triangle");
    near(hit.t,2,0,"Caller tmin retains the farther triangle");
    require(!g::intersect(axial,&leaf,1,planes,zero,Real(.5),hit),"Caller tmax rejects a farther hit");
    require(g::intersect(Ray{{Real(.25),Real(.25),-1},{0,0,1}},&leaf,1,planes,zero,inf,hit)&&!hit.front_face,
            "Interior-facing ray preserves the outward normal");
    require(!g::intersect(Ray{{2,0,2},{0,0,-1}},&leaf,1,planes,zero,inf,hit),"Parallel slab miss is handled without reciprocal infinity");
    require(!g::intersect(Ray{{0,0,2},{0,0,0}},&leaf,1,planes,zero,inf,hit),"Zero-direction ray misses");
    require(!g::intersect(Ray{{0,0,2},{g::quiet_nan<Real>(),0,-1}},&leaf,1,planes,zero,inf,hit),"Nonfinite ray misses");
    require(!g::intersect(axial,static_cast<const Node*>(nullptr),0,planes,zero,inf,hit),"Empty BVH misses");
    require(!g::intersect(axial,&leaf,1,planes,Real(3),Real(2),hit),"Reversed distance interval misses");

    const Triangle branches[]{{{10,0,0},{1,0,0},{0,1,0},{0,0,1},71},
                              {{10,0,1},{1,0,0},{0,1,0},{0,0,1},72},planes[0]};
    const Node nested[]{{{0,0,0},{11,1,1},0,0,5},{{10,0,0},{11,1,1},0,0,4},
                        {{10,0,0},{11,1,0},0,1,3},{{10,0,1},{11,1,1},1,1,4},
                        {{0,0,0},{1,1,0},2,1,5}};
    require(g::intersect(axial,nested,5,branches,zero,inf,hit),"Internal miss escapes the entire subtree to its sibling");
    require(hit.triangle_index==17,"Stackless escape reaches the correct original primitive");
    std::vector<Node> deep(257,Node{{0,0,0},{1,1,1},0,0,257});
    deep.back().count=1;
    require(g::intersect(axial,deep.data(),static_cast<std::uint32_t>(deep.size()),planes,zero,inf,hit),
            "Stackless traversal supports depth greater than the CPU fixed stack");
    near(hit.t,2,0,"Deep preorder traversal reaches its leaf");

    const Node flat{{0,0,0},{1,1,0},0,1,1};
    const Real shallow=Real(8)*g::epsilon<Real>();
    const Ray grazing{{Real(-.75),Real(.25),shallow},{1,0,-shallow}};
    if constexpr (single) {
        require(g::intersect(grazing,&flat,1,planes,zero,inf,hit),
                "Float near-parallel plane refinement retains a resolved geometric hit");
    } else {
        require(!g::intersect(grazing,&flat,1,planes,zero,inf,hit),"Double retains the CPU parallel cutoff");
    }
    require(g::intersect(grazing,&flat,1,planes,zero,inf,hit,g::IntersectionTolerance<Real>{0,0}),
            "Caller can explicitly choose strict geometric tolerances");
    near(hit.t,1,single ? 1e-6 : 1e-15,"Strict grazing intersection remains geometrically correct");

    {
        // Exact failure rays from the larger furnace regression. A barycentric
        // halo used to admit an exiting face before the near-silhouette entry,
        // and an already-exited ray could hit a neighboring extended face.
        const auto cube=cube_fixture();
        TestTree<Real> tree(cube);
        const Ray misses[]{
            {{Real(1.2979238033294678),Real(6.5861010551452637),Real(2.7834064960479736)},
             {Real(-.34518402814865112),Real(-.89948898553848267),Real(-.26789471507072449)}},
            {{Real(-.044419676065444946),Real(-.9999774694442749),Real(-1.0000064373016357)},
             {Real(-.16861763596534729),Real(-.95292055606842041),Real(-.25201320648193359)}}};
        for (const auto& ray:misses) {
            double expected=gemtrace::infinity;
            require(!plane_reference(cube,{host(ray.origin),host(ray.direction)},1e-7,expected),
                    "Silhouette and post-exit regression rays independently miss the closed cube");
            require(!g::intersect(ray,tree.nodes.data(),static_cast<std::uint32_t>(tree.nodes.size()),tree.triangles.data(),
                                  Real(1e-7),inf,hit),"Triangle membership does not expand the solid at a silhouette");
        }
        const Ray shallow{{Real(-1)-Real(5e-7),0,0},g::normalize(Vec{Real(1e-6),Real(.1),Real(.99)})};
        double entry=gemtrace::infinity;
        require(plane_reference(cube,{host(shallow.origin),host(shallow.direction)},1e-8,entry),
                "Independent geometry resolves a shallow entering cube face");
        require(g::intersect(shallow,tree.nodes.data(),static_cast<std::uint32_t>(tree.nodes.size()),tree.triangles.data(),
                             Real(1e-8),inf,hit)&&hit.front_face,
                "Near-parallel refinement preserves entry before a later nonparallel exit");
        near(hit.t,entry,single ? 2e-7 : 2e-15,"Shallow entry distance agrees with the plane reference");
        require(g::intersect(shallow,tree.nodes.data(),static_cast<std::uint32_t>(tree.nodes.size()),tree.triangles.data(),
                             Real(entry)+Real(.01),inf,hit)&&!hit.front_face,
                "Shallow cube ray has an ordered exiting hit after its entering face");
    }
    if constexpr (single) {
        const float left=1e-7f;
        const Vec a{1,0,0},b{1,1,0},c{left,1,0},d{left,0,0};
        const Triangle shared[]{{a,b-a,c-a,{0,0,1},1,b,c},{a,c-a,d-a,{0,0,1},2,c,d}};
        require((shared[0].a+shared[0].e2).x!=shared[0].c.x,
                "Shared-endpoint fixture exercises independently rounded edge reconstruction");
        const Node padded{{-Real(.001),-Real(.001),-Real(.001)},
                          {Real(1.001),Real(1.001),Real(.001)},0,2,1};
        for (const float x:{std::nextafter(left,0.0f),left,std::nextafter(left,1.0f)}) {
            const bool found=g::intersect(Ray{{x,Real(.5),1},{0,0,-1}},&padded,1,shared,zero,inf,hit);
            require(found==(x>=left),"Canonical rounded vertex determines inside/outside at the silhouette");
        }
        const float diagonal=(1+left)*.5f;
        for (const float x:{std::nextafter(diagonal,0.0f),diagonal,std::nextafter(diagonal,1.0f)}) {
            require(g::intersect(Ray{{x,Real(.5),1},{0,0,-1}},&padded,1,shared,zero,inf,hit),
                    "Consistent shared-edge signs leave no hole on either side of a triangle seam");
            near(hit.t,1,0,"Shared-edge intersection has the correct plane distance");
        }
        // Distinct entry/exit distances can have the same returned float t.
        // Candidate selection must happen before that representational loss.
        const float gap=0x1p-23f;
        const Triangle near_plane{{0,0,gap},{1,0,0},{0,1,0},{0,0,1},101};
        const Triangle far_plane{{0,0,0},{0,1,0},{1,0,0},{0,0,-1},102};
        const Node slab{{0,0,0},{1,1,gap},0,2,1};
        const Ray far_origin{{Real(.25),Real(.25),16},{0,0,-1}};
        require(float(16.0-double(gap))==16.0f,"Thin-chord fixture has equal rounded float distances");
        for (const bool reversed:{false,true}) {
            const Triangle ordered[]{reversed ? far_plane : near_plane,reversed ? near_plane : far_plane};
            require(g::intersect(far_origin,&slab,1,ordered,zero,inf,hit)&&hit.front_face&&hit.triangle_index==101,
                    "Sub-ULP entry/exit ordering is independent of triangle traversal order");
            near(hit.t,16,0,"The chosen sub-ULP hit still uses the documented float result type");
            require(g::intersect(far_origin,&slab,1,ordered,Real(16),inf,hit)&&!hit.front_face&&hit.triangle_index==102,
                    "Caller tmin compares with unrounded geometry rather than rounded hit storage");
            require(!g::intersect(far_origin,&slab,1,ordered,zero,std::nextafter(Real(16),Real(0)),hit),
                    "Caller tmax excludes a sub-ULP hit outside its exact float interval");
        }
        const Triangle beyond_limit{{0,0,-gap},{1,0,0},{0,1,0},{0,0,1},103};
        const Node padded_limit{{0,0,-gap},{1,1,0},0,1,1};
        require(float(16.0+double(gap))==16.0f,"Upper-bound fixture rounds an excluded distance to tmax");
        require(!g::intersect(far_origin,&padded_limit,1,&beyond_limit,zero,Real(16),hit),
                "Exact candidate tmax comparison rejects a rounded-in hit after padded-box acceptance");

        // A real nearer node can have a float slab-entry value above the
        // downward-rounded previous hit distance. Its conservative ceiling
        // must remain eligible while exact candidate distances are compared.
        const float far_z=1+3*0x1p-23f,near_z=1+4*0x1p-23f;
        const Triangle close_planes[]{{{0,0,far_z},{1,0,0},{0,1,0},{0,0,1},201},
                                       {{0,0,near_z},{1,0,0},{0,1,0},{0,0,1},202}};
        const Node close_tree[]{{{0,0,far_z},{1,1,near_z},0,0,3},
                                {{0,0,far_z},{1,1,far_z},0,1,2},
                                {{0,0,near_z},{1,1,near_z},1,1,3}};
        const Ray close_ray{{Real(.25),Real(.25),10},{0,0,Real(-.7)}};
        const double far_distance=(double(far_z)-10)/double(close_ray.direction.z);
        const float nearer_box_entry=(near_z-10)/close_ray.direction.z;
        require(nearer_box_entry>float(far_distance),"Pruning fixture exercises a rounded slab-entry conflict");
        require(g::intersect(close_ray,close_tree,3,close_planes,zero,inf,hit)&&hit.triangle_index==202,
                "Conservative float BVH ceiling cannot prune a closer precise candidate");
    }

    {
        // Exact primary rays from the RX 9070 benchmark failure. Each ray
        // clipped a short crown/girdle chord; ordinary float plane distances
        // reversed its entering and exiting surfaces before any optics ran.
        const auto mesh=gemtrace::make_cut("round");
        auto reference_mesh=mesh;
        for (auto& vertex:reference_mesh.vertices) vertex=host(device<Real>(vertex));
        TestTree<Real> tree(mesh);
        const Ray rays[]{
            {{Real(2.641087532043457),Real(12.491646766662598),Real(5.6638302803039551)},
             {Real(-.04672694206237793),Real(-.83316999673843384),Real(-.55103939771652222)}},
            {{Real(2.641087532043457),Real(12.491646766662598),Real(5.6638302803039551)},
             {Real(.038349419832229614),Real(-.8976205587387085),Real(-.43909746408462524)}}};
        const std::uint32_t entering[]{175,189};
        for (int i=0;i<2;++i) {
            double expected=gemtrace::infinity;
            require(plane_reference(reference_mesh,{host(rays[i].origin),host(rays[i].direction)},1e-7,expected),
                    "Independent canonical geometry resolves the benchmark's entering surface");
            require(g::intersect(rays[i],tree.nodes.data(),static_cast<std::uint32_t>(tree.nodes.size()),tree.triangles.data(),
                                 Real(1e-7),inf,hit)&&hit.front_face&&hit.triangle_index==entering[i],
                    "Benchmark crown/girdle rays select the genuine entry before the nearby exit");
            near(hit.t,static_cast<Real>(expected),single ? 0 : 2e-12,
                 "Benchmark hit distance agrees with the independent canonical plane reference");
        }
    }

    gemtrace::Rng random(340981);
    double maximum_distance_error=0;
    for (const std::string style:{"round","emerald","cushion"}) {
        const auto mesh=gemtrace::make_cut(style);
        TestTree<Real> tree(mesh);
        gemtrace::Bvh cpu(mesh);
        const auto box=gemtrace::bounds(mesh);
        const double size=gemtrace::length(box.hi-box.lo);
        for (int sample=0;sample<1200;++sample) {
            const gemtrace::Vec3 origin{(random.uniform()-.5)*3*size,(random.uniform()-.5)*3*size,(random.uniform()-.5)*3*size};
            const gemtrace::Vec3 target{(random.uniform()-.5)*size*.4,(random.uniform()-.5)*size*.4,(random.uniform()-.5)*size*.4};
            const auto direction=sample%2 ? gemtrace::normalize(target-origin)
                : gemtrace::normalize(gemtrace::Vec3{random.uniform()-.5,random.uniform()-.5,random.uniform()-.5});
            const Ray ray{device<Real>(origin),device<Real>(direction)};
            const gemtrace::Ray oracle_ray{host(ray.origin),host(ray.direction)};
            double expected=gemtrace::infinity;
            const bool reference=plane_reference(mesh,oracle_ray,1e-7,expected);
            const bool actual=g::intersect(ray,tree.nodes.data(),static_cast<std::uint32_t>(tree.nodes.size()),tree.triangles.data(),Real(1e-7),inf,hit);
            require(actual==reference,style+" stackless hit/miss agrees with independent plane reference");
            gemtrace::Hit cpu_hit;
            require(cpu.intersect(oracle_ray,1e-7,gemtrace::infinity,cpu_hit)==reference,style+" existing CPU BVH agrees with the independent reference");
            if (actual) {
                maximum_distance_error=std::max(maximum_distance_error,std::abs(double(hit.t)-expected));
                near(hit.t,expected,(single ? 8e-5 : 2e-10)*size,style+" stackless distance agrees with independent geometry");
                near(g::length(hit.outward_normal),1,single ? 2e-6 : 2e-15,"Uploaded outward normal remains unit length");
                require(hit.front_face==(g::dot(ray.direction,hit.outward_normal)<Real(0)),"Intersection side uses the outward normal");
            }
        }
    }
    for (const Real scale:{Real(.0001),Real(1),Real(10000)}) {
        const Vec a{10*scale,20*scale,30*scale};
        const Triangle triangle{a,{scale,0,0},{0,scale,0},{0,0,1},123};
        const Node node{a,a+Vec{scale,scale,0},0,1,1};
        const Ray ray{a+Vec{Real(.25)*scale,Real(.25)*scale,scale},{0,0,-1}};
        require(g::intersect(ray,&node,1,&triangle,zero,inf,hit),"Scaled and translated geometry retains a hit");
        near(hit.t/scale,1,single ? 2e-5 : 3e-14,"Ray distance covaries with geometric scale");
    }
    {
        // Transport regression: a thin radiant facet amplified float Moller
        // distance error enough to put the reflected ray outside the same
        // surface after a 16-epsilon scene-scale inward offset.
        const auto mesh=gemtrace::make_cut("radiant");
        TestTree<Real> tree(mesh);
        const Ray incident{{Real(2.0020835399627686),Real(.9004383683204651),Real(1.7720011472702026)},
                           {Real(-.7054362297058105),Real(-.697802722454071),Real(-.12422178685665131)}};
        double expected=gemtrace::infinity;
        require(plane_reference(mesh,{host(incident.origin),host(incident.direction)},1e-7,expected),
                "Thin radiant-facet regression has an independent reference hit");
        require(g::intersect(incident,tree.nodes.data(),static_cast<std::uint32_t>(tree.nodes.size()),tree.triangles.data(),
                             Real(1e-7),inf,hit)&&!hit.front_face,"Thin radiant facet is an exiting hit");
        near(hit.t,expected,single ? 2e-6 : 2e-12,"Thin-facet hit distance avoids determinant error amplification");
        const auto box=gemtrace::bounds(mesh);
        const Real offset=Real(gemtrace::length(box.hi-box.lo))*(single ? Real(16)*g::epsilon<Real>() : Real(1e-8));
        const Ray reflected{hit.position-hit.outward_normal*offset,
                            g::normalize(g::reflect(incident.direction,hit.outward_normal))};
        require(g::intersect(reflected,tree.nodes.data(),static_cast<std::uint32_t>(tree.nodes.size()),tree.triangles.data(),
                             offset*Real(.1),inf,hit)&&!hit.front_face,
                "Thin-facet reflection stays inside the closed medium after offset");
    }
    std::cout<<(single ? "float" : "double")<<" host geometry: max independent distance error="<<maximum_distance_error<<" mm\n";
}
} // namespace

int main() {
    try {
        rng_tests();
        optics_tests<double>();
        optics_tests<float>();
        geometry_tests<double>();
        geometry_tests<float>();
        std::cout<<"Portable GPU-core HOST checks passed: "<<checks<<" (no GPU execution claimed)\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr<<"Portable GPU-core host test failed after "<<checks<<" checks: "<<error.what()<<'\n';
        return 1;
    }
}
