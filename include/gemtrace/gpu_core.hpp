#pragma once

// Portable value types and numerics shared by host tests and HIP kernels.
// No allocation, exceptions, host containers, or std::complex enter this file.
#include <cmath>
#include <cstdint>
#include <limits>
#include <type_traits>

#ifndef GPU_HD
#if defined(__HIPCC__)
#define GPU_HD __host__ __device__
#else
#define GPU_HD
#endif
#endif

namespace gemtrace::gpu {

template<class Real> GPU_HD constexpr Real epsilon() {
    static_assert(std::is_same_v<Real,float> || std::is_same_v<Real,double>);
    return std::numeric_limits<Real>::epsilon();
}
template<class Real> GPU_HD constexpr Real infinity() { return std::numeric_limits<Real>::infinity(); }
template<class Real> GPU_HD constexpr Real quiet_nan() { return std::numeric_limits<Real>::quiet_NaN(); }
template<class Real> GPU_HD constexpr Real pi() { return Real(3.141592653589793238462643383279502884L); }
template<class Real> GPU_HD constexpr Real radians(Real degrees) { return degrees*pi<Real>()/Real(180); }
template<class Real> GPU_HD constexpr Real min(Real a,Real b) { return b<a ? b : a; }
template<class Real> GPU_HD constexpr Real max(Real a,Real b) { return a<b ? b : a; }
template<class Real> GPU_HD constexpr Real clamp(Real value,Real low,Real high) {
    return min(max(value,low),high);
}
template<class Real> GPU_HD constexpr Real abs(Real value) { return value<Real(0) ? -value : value; }
template<class Real> GPU_HD constexpr bool finite(Real value) {
    return value==value && value<=std::numeric_limits<Real>::max() && value>=-std::numeric_limits<Real>::max();
}
template<class Real> GPU_HD inline Real sqrt(Real value) {
    if constexpr (std::is_same_v<Real,float>) return ::sqrtf(value);
    else return ::sqrt(value);
}
template<class Real> GPU_HD inline Real sin(Real value) {
    if constexpr (std::is_same_v<Real,float>) return ::sinf(value);
    else return ::sin(value);
}
template<class Real> GPU_HD inline Real cos(Real value) {
    if constexpr (std::is_same_v<Real,float>) return ::cosf(value);
    else return ::cos(value);
}
template<class Real> GPU_HD inline Real exp(Real value) {
    if constexpr (std::is_same_v<Real,float>) return ::expf(value);
    else return ::exp(value);
}
template<class Real> GPU_HD inline Real log(Real value) {
    if constexpr (std::is_same_v<Real,float>) return ::logf(value);
    else return ::log(value);
}
template<class Real> GPU_HD inline Real pow(Real value,Real power) {
    if constexpr (std::is_same_v<Real,float>) return ::powf(value,power);
    else return ::pow(value,power);
}
template<class Real> GPU_HD inline Real remainder(Real value,Real divisor) {
    if constexpr (std::is_same_v<Real,float>) return ::remainderf(value,divisor);
    else return ::remainder(value,divisor);
}
template<class Real> GPU_HD inline Real hypot(Real a,Real b) {
    if constexpr (std::is_same_v<Real,float>) return ::hypotf(a,b);
    else return ::hypot(a,b);
}
template<class Real> GPU_HD inline Real hypot(Real a,Real b,Real c) {
    const Real scale=max(abs(a),max(abs(b),abs(c)));
    if (!(scale>Real(0))) return scale;
    a/=scale; b/=scale; c/=scale;
    return scale*sqrt(a*a+b*b+c*c);
}

template<class Real> struct Vec3 {
    Real x=0,y=0,z=0;
    GPU_HD constexpr Vec3() = default;
    GPU_HD constexpr explicit Vec3(Real value) : x(value),y(value),z(value) {}
    GPU_HD constexpr Vec3(Real xx,Real yy,Real zz) : x(xx),y(yy),z(zz) {}
    GPU_HD constexpr Real& operator[](int index) { return index==0 ? x : (index==1 ? y : z); }
    GPU_HD constexpr Real operator[](int index) const { return index==0 ? x : (index==1 ? y : z); }
    GPU_HD constexpr Vec3& operator+=(Vec3 other) { x+=other.x; y+=other.y; z+=other.z; return *this; }
    GPU_HD constexpr Vec3& operator-=(Vec3 other) { x-=other.x; y-=other.y; z-=other.z; return *this; }
    GPU_HD constexpr Vec3& operator*=(Real scale) { x*=scale; y*=scale; z*=scale; return *this; }
};
template<class Real> GPU_HD constexpr Vec3<Real> operator+(Vec3<Real> a,Vec3<Real> b) {
    return {a.x+b.x,a.y+b.y,a.z+b.z};
}
template<class Real> GPU_HD constexpr Vec3<Real> operator-(Vec3<Real> a,Vec3<Real> b) {
    return {a.x-b.x,a.y-b.y,a.z-b.z};
}
template<class Real> GPU_HD constexpr Vec3<Real> operator-(Vec3<Real> a) { return {-a.x,-a.y,-a.z}; }
template<class Real> GPU_HD constexpr Vec3<Real> operator*(Vec3<Real> a,std::type_identity_t<Real> b) {
    return {a.x*b,a.y*b,a.z*b};
}
template<class Real> GPU_HD constexpr Vec3<Real> operator*(std::type_identity_t<Real> a,Vec3<Real> b) { return b*a; }
template<class Real> GPU_HD constexpr Vec3<Real> operator*(Vec3<Real> a,Vec3<Real> b) {
    return {a.x*b.x,a.y*b.y,a.z*b.z};
}
template<class Real> GPU_HD constexpr Vec3<Real> operator/(Vec3<Real> a,std::type_identity_t<Real> b) {
    return {a.x/b,a.y/b,a.z/b};
}
template<class Real> GPU_HD constexpr Real dot(Vec3<Real> a,Vec3<Real> b) { return a.x*b.x+a.y*b.y+a.z*b.z; }
template<class Real> GPU_HD constexpr Vec3<Real> cross(Vec3<Real> a,Vec3<Real> b) {
    return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};
}
template<class Real> GPU_HD inline Real length(Vec3<Real> a) { return sqrt(dot(a,a)); }
template<class Real> GPU_HD constexpr bool finite(Vec3<Real> a) { return finite(a.x)&&finite(a.y)&&finite(a.z); }
template<class Real> GPU_HD inline Vec3<Real> normalize(Vec3<Real> a) {
    if (!finite(a)) return {};
    const Real scale=max(abs(a.x),max(abs(a.y),abs(a.z)));
    if (!(scale>Real(0))) return {};
    // Component division is intentional: 1/scale may overflow for subnormals.
    a={a.x/scale,a.y/scale,a.z/scale};
    return a/length(a);
}
template<class Real> GPU_HD constexpr Vec3<Real> min_components(Vec3<Real> a,Vec3<Real> b) {
    return {min(a.x,b.x),min(a.y,b.y),min(a.z,b.z)};
}
template<class Real> GPU_HD constexpr Vec3<Real> max_components(Vec3<Real> a,Vec3<Real> b) {
    return {max(a.x,b.x),max(a.y,b.y),max(a.z,b.z)};
}
template<class Real> GPU_HD constexpr Vec3<Real> reflect(Vec3<Real> incident,Vec3<Real> normal) {
    return incident-Real(2)*dot(incident,normal)*normal;
}
template<class Real> struct Ray { Vec3<Real> origin,direction; };

// SplitMix64 is bit-for-bit the CPU generator. Addressing and advance count
// draws (not bytes or paths), with unsigned wraparound as in repeated next().
class Rng {
public:
    GPU_HD constexpr explicit Rng(std::uint64_t seed=0) : state_(seed) {}
    GPU_HD static constexpr std::uint64_t mix(std::uint64_t z) {
        z=(z^(z>>30))*UINT64_C(0xbf58476d1ce4e5b9);
        z=(z^(z>>27))*UINT64_C(0x94d049bb133111eb);
        return z^(z>>31);
    }
    GPU_HD constexpr std::uint64_t next() {
        state_+=UINT64_C(0x9e3779b97f4a7c15);
        return mix(state_);
    }
    GPU_HD constexpr void advance(std::uint64_t draws) {
        state_+=UINT64_C(0x9e3779b97f4a7c15)*draws;
    }
    GPU_HD constexpr std::uint64_t state() const { return state_; }
    GPU_HD static constexpr std::uint64_t at(std::uint64_t seed,std::uint64_t zero_based_draw) {
        return mix(seed+UINT64_C(0x9e3779b97f4a7c15)*(zero_based_draw+UINT64_C(1)));
    }
    GPU_HD double uniform() { return static_cast<double>(next()>>11)*0x1.0p-53; }
    template<class Real> GPU_HD Real uniform_as() { return uniform_bits<Real>(next()); }
    GPU_HD static double uniform_at(std::uint64_t seed,std::uint64_t zero_based_draw) {
        return static_cast<double>(at(seed,zero_based_draw)>>11)*0x1.0p-53;
    }
    template<class Real> GPU_HD static Real uniform_at_as(std::uint64_t seed,std::uint64_t zero_based_draw) {
        return uniform_bits<Real>(at(seed,zero_based_draw));
    }
    template<class Real> GPU_HD static Real uniform_bits(std::uint64_t value) {
        static_assert(std::is_same_v<Real,float> || std::is_same_v<Real,double>);
        // Casting the double uniform directly to float can round it to 1.
        if constexpr (std::is_same_v<Real,float>) return static_cast<float>(value>>40)*0x1.0p-24f;
        else return static_cast<double>(value>>11)*0x1.0p-53;
    }
private:
    std::uint64_t state_;
};

template<class Real> struct Stokes {
    Real i=0,q=0,u=0,v=0;
    GPU_HD constexpr Real& operator[](int index) { return index==0 ? i : (index==1 ? q : (index==2 ? u : v)); }
    GPU_HD constexpr Real operator[](int index) const { return index==0 ? i : (index==1 ? q : (index==2 ? u : v)); }
    GPU_HD constexpr Stokes& operator+=(const Stokes& other) {
        i+=other.i; q+=other.q; u+=other.u; v+=other.v; return *this;
    }
    GPU_HD constexpr Stokes& operator*=(Real value) { i*=value; q*=value; u*=value; v*=value; return *this; }
};
template<class Real> GPU_HD constexpr Stokes<Real> operator+(Stokes<Real> a,const Stokes<Real>& b) { return a+=b; }
template<class Real> GPU_HD constexpr Stokes<Real> operator-(Stokes<Real> a,const Stokes<Real>& b) {
    return {a.i-b.i,a.q-b.q,a.u-b.u,a.v-b.v};
}
template<class Real> GPU_HD constexpr Stokes<Real> operator*(Stokes<Real> a,std::type_identity_t<Real> scale) { return a*=scale; }
template<class Real> GPU_HD constexpr Stokes<Real> operator*(std::type_identity_t<Real> scale,Stokes<Real> a) { return a*=scale; }
template<class Real> GPU_HD constexpr Stokes<Real> operator/(Stokes<Real> a,std::type_identity_t<Real> scale) { return a*=Real(1)/scale; }
template<class Real> GPU_HD constexpr bool finite(const Stokes<Real>& a) {
    return finite(a.i)&&finite(a.q)&&finite(a.u)&&finite(a.v);
}
template<class Real> struct Mueller {
    Real m[16]{};
    GPU_HD constexpr Real& operator()(int row,int column) { return m[4*row+column]; }
    GPU_HD constexpr Real operator()(int row,int column) const { return m[4*row+column]; }
    GPU_HD static constexpr Mueller identity() {
        Mueller result;
        for (int i=0;i<4;++i) result(i,i)=Real(1);
        return result;
    }
};
template<class Real> GPU_HD constexpr Mueller<Real> operator+(const Mueller<Real>& a,const Mueller<Real>& b) {
    Mueller<Real> result;
    for (int i=0;i<16;++i) result.m[i]=a.m[i]+b.m[i];
    return result;
}
template<class Real> GPU_HD constexpr Mueller<Real> operator*(const Mueller<Real>& a,const Mueller<Real>& b) {
    Mueller<Real> result;
    for (int row=0;row<4;++row)
        for (int column=0;column<4;++column)
            for (int inner=0;inner<4;++inner) result(row,column)+=a(row,inner)*b(inner,column);
    return result;
}
template<class Real> GPU_HD constexpr Stokes<Real> operator*(const Mueller<Real>& a,const Stokes<Real>& b) {
    Stokes<Real> result;
    for (int row=0;row<4;++row)
        for (int column=0;column<4;++column) result[row]+=a(row,column)*b[column];
    return result;
}
template<class Real> GPU_HD constexpr Mueller<Real> operator*(Mueller<Real> a,std::type_identity_t<Real> scale) {
    for (int i=0;i<16;++i) a.m[i]*=scale;
    return a;
}
template<class Real> GPU_HD constexpr Mueller<Real> operator*(std::type_identity_t<Real> scale,Mueller<Real> a) { return a*scale; }
template<class Real> GPU_HD constexpr Mueller<Real> operator/(Mueller<Real> a,std::type_identity_t<Real> scale) { return a*(Real(1)/scale); }
template<class Real> GPU_HD constexpr bool finite(const Mueller<Real>& a) {
    for (int i=0;i<16;++i) if (!finite(a.m[i])) return false;
    return true;
}
template<class Real> GPU_HD constexpr Stokes<Real> unpolarized_column(const Mueller<Real>& a) {
    return {a(0,0),a(1,0),a(2,0),a(3,0)};
}

template<class Real> struct Complex {
    Real re=0,im=0;
    GPU_HD constexpr Complex() = default;
    GPU_HD constexpr Complex(Real real,Real imaginary=0) : re(real),im(imaginary) {}
    GPU_HD constexpr Real real() const { return re; }
    GPU_HD constexpr Real imag() const { return im; }
};
template<class Real> GPU_HD constexpr Complex<Real> operator+(Complex<Real> a,Complex<Real> b) { return {a.re+b.re,a.im+b.im}; }
template<class Real> GPU_HD constexpr Complex<Real> operator-(Complex<Real> a,Complex<Real> b) { return {a.re-b.re,a.im-b.im}; }
template<class Real> GPU_HD constexpr Complex<Real> operator*(Complex<Real> a,Complex<Real> b) {
    return {a.re*b.re-a.im*b.im,a.re*b.im+a.im*b.re};
}
template<class Real> GPU_HD constexpr Complex<Real> operator*(Complex<Real> a,std::type_identity_t<Real> b) { return {a.re*b,a.im*b}; }
template<class Real> GPU_HD constexpr Complex<Real> operator*(std::type_identity_t<Real> a,Complex<Real> b) { return b*a; }
template<class Real> GPU_HD inline Complex<Real> operator/(Complex<Real> a,Complex<Real> b) {
    const Real scale=max(abs(b.re),abs(b.im));
    if (!(scale>Real(0))) return {quiet_nan<Real>(),quiet_nan<Real>()};
    b.re/=scale; b.im/=scale;
    a.re/=scale; a.im/=scale;
    const Real denominator=b.re*b.re+b.im*b.im;
    return {(a.re*b.re+a.im*b.im)/denominator,(a.im*b.re-a.re*b.im)/denominator};
}
template<class Real> GPU_HD constexpr Complex<Real> conj(Complex<Real> value) { return {value.re,-value.im}; }
template<class Real> GPU_HD constexpr Real norm(Complex<Real> value) { return value.re*value.re+value.im*value.im; }
template<class Real> GPU_HD constexpr bool finite(Complex<Real> value) { return finite(value.re)&&finite(value.im); }

namespace detail {
template<class Real> GPU_HD inline Vec3<Real> transverse_axis(Vec3<Real> k,Vec3<Real> axis) {
    axis=normalize(axis);
    axis=axis-dot(axis,k)*k;
    if (length(axis)<Real(32)*epsilon<Real>()) return {};
    return normalize(axis);
}
template<class Real> GPU_HD constexpr Mueller<Real> rotation_from_sin_cos(Real sine,Real cosine) {
    Mueller<Real> result=Mueller<Real>::identity();
    const Real cosine2=cosine*cosine-sine*sine,sine2=Real(2)*sine*cosine;
    result(1,1)=cosine2; result(1,2)=sine2;
    result(2,1)=-sine2; result(2,2)=cosine2;
    return result;
}
template<class Real> GPU_HD constexpr Real interface_tolerance() {
    if constexpr (std::is_same_v<Real,float>) return Real(32)*epsilon<Real>();
    else return Real(1e-12); // Retains the CPU double frame convention.
}
} // namespace detail

// The physical propagation frame is right-handed, e2=cross(k,e1), with
// V=2 Im(E1 conj(E2)) and exp(-i omega t), exactly as in polarization.hpp.
template<class Real> GPU_HD inline Vec3<Real> stokes_basis(Vec3<Real> physical_direction) {
    const Vec3<Real> k=normalize(physical_direction);
    if (!(dot(k,k)>Real(0))) return {};
    return detail::transverse_axis(k,abs(k.x)<Real(0.9) ? Vec3<Real>{1,0,0} : Vec3<Real>{0,1,0});
}
template<class Real> GPU_HD inline Mueller<Real> frame_rotation(Vec3<Real> physical_direction,Vec3<Real> from_axis,Vec3<Real> to_axis) {
    const Vec3<Real> k=normalize(physical_direction);
    const Vec3<Real> from=detail::transverse_axis(k,from_axis),to=detail::transverse_axis(k,to_axis);
    if (!(dot(k,k)>Real(0)) || !(dot(from,from)>Real(0)) || !(dot(to,to)>Real(0))) return {};
    Real cosine=clamp(dot(from,to),Real(-1),Real(1));
    Real sine=clamp(dot(k,cross(from,to)),Real(-1),Real(1));
    const Real magnitude=hypot(sine,cosine);
    if (!(magnitude>Real(0))) return {};
    sine/=magnitude; cosine/=magnitude;
    return detail::rotation_from_sin_cos(sine,cosine);
}
template<class Real> GPU_HD inline Mueller<Real> stokes_rotation(Real angle_radians) {
    if (!finite(angle_radians)) return {};
    return detail::rotation_from_sin_cos(sin(angle_radians),cos(angle_radians));
}
template<class Real> struct DielectricAmplitudes {
    Complex<Real> rs{},rp{};
    Real ts=1,tp=1; // Positive flux-normalized transmission amplitudes.
    bool total_internal_reflection=false;
    Real transmitted_cosine=0;
};
template<class Real> GPU_HD inline DielectricAmplitudes<Real> dielectric_amplitudes(Real cos_incident,Real eta_i,Real eta_t) {
    DielectricAmplitudes<Real> result;
    if (!finite(cos_incident)||!finite(eta_i)||!finite(eta_t)||!(eta_i>Real(0))||!(eta_t>Real(0))) {
        result.rs=result.rp={quiet_nan<Real>(),quiet_nan<Real>()};
        result.ts=result.tp=quiet_nan<Real>();
        return result;
    }
    const Real ci=clamp(abs(cos_incident),Real(0),Real(1));
    if (eta_i==eta_t) { result.transmitted_cosine=ci; return result; }
    const Real index_scale=max(eta_i,eta_t),ni=eta_i/index_scale,nt=eta_t/index_scale;
    if (ci==Real(1)) {
        const Real r=(ni-nt)/(ni+nt);
        result.rs={r,0}; result.rp={-r,0};
        result.ts=result.tp=sqrt(max(Real(0),Real(1)-r*r));
        result.transmitted_cosine=1;
        return result;
    }
    if (ci==Real(0)) {
        result.rs=result.rp={-1,0}; result.ts=result.tp=0;
        result.total_internal_reflection=eta_i>eta_t;
        return result;
    }
    const Real si=sqrt(max(Real(0),Real(1)-ci*ci));
    const Real nt_ct_squared=nt*nt-ni*ni*si*si;
    result.total_internal_reflection=nt_ct_squared<=Real(0);
    const Complex<Real> nt_ct=nt_ct_squared>=Real(0)
        ? Complex<Real>{sqrt(nt_ct_squared),0} : Complex<Real>{0,sqrt(-nt_ct_squared)};
    const Complex<Real> ni_ci{ni*ci,0},nt2_ci{nt*nt*ci,0};
    result.rs=(ni_ci-nt_ct)/(ni_ci+nt_ct);
    const Complex<Real> ni_nt_ct=ni*nt_ct;
    result.rp=(nt2_ci-ni_nt_ct)/(nt2_ci+ni_nt_ct);
    if (result.total_internal_reflection) {
        result.ts=result.tp=0;
    } else {
        result.transmitted_cosine=nt_ct.re/nt;
        result.ts=sqrt(max(Real(0),Real(1)-norm(result.rs)));
        result.tp=sqrt(max(Real(0),Real(1)-norm(result.rp)));
    }
    return result;
}
template<class Real> GPU_HD constexpr Mueller<Real> mueller_from_amplitudes(Complex<Real> first,Complex<Real> second) {
    const Real a=norm(first),b=norm(second);
    const Complex<Real> coherence=first*conj(second);
    Mueller<Real> result;
    result(0,0)=result(1,1)=Real(0.5)*(a+b);
    result(0,1)=result(1,0)=Real(0.5)*(a-b);
    result(2,2)=result(3,3)=coherence.re;
    result(2,3)=-coherence.im; result(3,2)=coherence.im;
    return result;
}
template<class Real> GPU_HD constexpr Mueller<Real> mueller_from_amplitudes(Real first,Real second) {
    return mueller_from_amplitudes(Complex<Real>{first},Complex<Real>{second});
}
template<class Real> GPU_HD inline Mueller<Real> reflection_mueller(Real cos_incident,Real eta_i,Real eta_t) {
    const auto a=dielectric_amplitudes(cos_incident,eta_i,eta_t);
    return mueller_from_amplitudes(a.rs,a.rp);
}
template<class Real> GPU_HD inline Mueller<Real> transmission_mueller(Real cos_incident,Real eta_i,Real eta_t) {
    const auto a=dielectric_amplitudes(cos_incident,eta_i,eta_t);
    return mueller_from_amplitudes(a.ts,a.tp);
}
template<class Real> GPU_HD inline Real fresnel_dielectric(Real cos_incident,Real eta_i,Real eta_t) {
    const auto a=dielectric_amplitudes(cos_incident,eta_i,eta_t);
    return clamp(Real(0.5)*(norm(a.rs)+norm(a.rp)),Real(0),Real(1));
}
template<class Real> GPU_HD inline bool refract(Vec3<Real> incident,Vec3<Real> normal_facing_incident,
                                              Real eta_i,Real eta_t,Vec3<Real>& transmitted) {
    if (!finite(eta_i)||!finite(eta_t)||!(eta_i>Real(0))||!(eta_t>Real(0))) return false;
    const Vec3<Real> wi=normalize(incident),n=normalize(normal_facing_incident);
    if (!(dot(wi,wi)>Real(0))||!(dot(n,n)>Real(0))) return false;
    const Real raw_ci=-dot(wi,n);
    const Real orientation_tolerance=std::is_same_v<Real,float> ? Real(32)*epsilon<Real>() : Real(1e-10);
    if (raw_ci < -orientation_tolerance) return false;
    if (eta_i==eta_t) { transmitted=wi; return true; }
    const Real ci=clamp(raw_ci,Real(0),Real(1)),eta=eta_i/eta_t;
    const Real si_squared=max(Real(0),Real(1)-ci*ci);
    if (si_squared==Real(0)) {
        // A cosine can round to one while a small transverse component is
        // still resolved. Retain that component instead of snapping to -n.
        // Form eta*sin(theta) only after the exact-normal endpoint so extreme
        // finite index ratios cannot produce an infinity*zero product.
        const Vec3<Real> tangent=wi+ci*n;
        const Real si=length(tangent);
        if (si==Real(0)) { transmitted=-n; return true; }
        const Real st=eta*si;
        if (!(st<Real(1))) return false;
        transmitted=normalize((tangent/si)*st-sqrt(Real(1)-st*st)*n);
        return dot(transmitted,transmitted)>Real(0);
    }
    const Real sin2_t=eta*eta*si_squared;
    if (!(sin2_t<Real(1))) return false;
    transmitted=normalize(eta*wi+(eta*ci-sqrt(Real(1)-sin2_t))*n);
    return dot(transmitted,transmitted)>Real(0);
}
template<class Real> GPU_HD inline Mueller<Real> interface_mueller(Vec3<Real> backward_incident,Vec3<Real> backward_outgoing,
        Vec3<Real> normal_facing_backward_incident,Real eta_i_backward,Real eta_t_backward,bool reflection,
        const DielectricAmplitudes<Real>* resolved=nullptr) {
    const Vec3<Real> incident=normalize(backward_incident),outgoing=normalize(backward_outgoing);
    const Vec3<Real> normal=normalize(normal_facing_backward_incident);
    if (!(dot(incident,incident)>Real(0))||!(dot(outgoing,outgoing)>Real(0))||!(dot(normal,normal)>Real(0))) return {};
    const Real ci=-dot(incident,normal),out_cos=dot(outgoing,normal),tolerance=detail::interface_tolerance<Real>();
    if (ci < -tolerance || (reflection && out_cos < -tolerance) || (!reflection && out_cos>tolerance)) return {};
    const Vec3<Real> physical_in=-outgoing,physical_out=-incident,physical_normal=reflection ? normal : -normal;
    const auto a=resolved ? *resolved : dielectric_amplitudes(ci,eta_i_backward,eta_t_backward);
    const Mueller<Real> local=reflection ? mueller_from_amplitudes(a.rs,a.rp)
                                        : mueller_from_amplitudes(a.ts,a.tp);
    Vec3<Real> s=cross(physical_normal,physical_in);
    s=length(s)<tolerance ? stokes_basis(physical_in) : normalize(s);
    const Vec3<Real> s_in=detail::transverse_axis(physical_in,s),s_out=detail::transverse_axis(physical_out,s);
    const Mueller<Real> input_frame=frame_rotation(physical_in,stokes_basis(physical_in),s_in);
    const Mueller<Real> output_frame=frame_rotation(physical_out,s_out,stokes_basis(physical_out));
    // Transmission has flux coefficients only; the transport applies eta^2.
    return output_frame*local*input_frame;
}
template<class Real> GPU_HD inline Mueller<Real> linear_polarizer(Real angle_deg) {
    if (!finite(angle_deg)) return {};
    const Real theta=radians(remainder(angle_deg,Real(180))),c=cos(Real(2)*theta),s=sin(Real(2)*theta);
    Mueller<Real> result;
    result(0,0)=Real(0.5); result(0,1)=result(1,0)=Real(0.5)*c;
    result(0,2)=result(2,0)=Real(0.5)*s;
    result(1,1)=Real(0.5)*c*c; result(1,2)=result(2,1)=Real(0.5)*c*s;
    result(2,2)=Real(0.5)*s*s;
    return result;
}
template<class Real> GPU_HD inline Real analyzer_intensity(const Stokes<Real>& light,std::type_identity_t<Real> angle_deg) {
    if (!finite(angle_deg)) return quiet_nan<Real>();
    const Real theta=radians(remainder(angle_deg,Real(180)));
    return Real(0.5)*(light.i+light.q*cos(Real(2)*theta)+light.u*sin(Real(2)*theta));
}
template<class Real> GPU_HD inline Real degree_of_linear_polarization(const Stokes<Real>& light) {
    return light.i>Real(0) ? hypot(light.q,light.u)/light.i : Real(0);
}
template<class Real> GPU_HD constexpr Real degree_of_circular_polarization(const Stokes<Real>& light) {
    return light.i>Real(0) ? light.v/light.i : Real(0);
}
template<class Real> GPU_HD inline bool physical_stokes(const Stokes<Real>& light,
        std::type_identity_t<Real> tolerance=std::is_same_v<Real,float> ? Real(64)*epsilon<Real>() : Real(1e-10)) {
    if (!finite(light)||!finite(tolerance)||tolerance<Real(0)) return false;
    const Real slack=tolerance*max(Real(1),abs(light.i));
    return light.i>=-slack && hypot(light.q,light.u,light.v)<=light.i+slack;
}

template<class Real> struct Aabb {
    Vec3<Real> lo{infinity<Real>()},hi{-infinity<Real>()};
};
template<class Real> struct Triangle {
    Vec3<Real> a,e1,e2,normal;
    std::uint32_t original_index=0;
    // Preserve shared rounded endpoints. Reconstructing b/c independently
    // from a+e1/a+e2 can open cracks even when the source mesh is watertight.
    // Five-field aggregate callers retain a useful edge-based default; mesh
    // uploaders must supply the shared vertex conversions explicitly.
    Vec3<Real> b=a+e1,c=a+e2;
};
// Preorder storage: internal count=0 descends to index+1; escape is the first
// node after this subtree (node_count at the end). Leaves index triangles.
template<class Real> struct Node {
    Vec3<Real> lo,hi;
    std::uint32_t first=0,count=0,escape=0;
};
template<class Real> using BvhNode=Node<Real>;
template<class Real> struct Hit {
    Real t=infinity<Real>();
    Vec3<Real> position,outward_normal;
    std::uint32_t triangle_index=0;
    bool front_face=false;
};
template<class Real> struct IntersectionTolerance {
    // Legacy double parallel cutoff. Float keeps this field for source
    // compatibility but always resolves accepted canonical planes in double;
    // it never discards a resolved nonzero denominator by an angular cutoff.
    Real parallel=std::is_same_v<Real,float> ? Real(32)*epsilon<Real>() : Real(1e-12);
    // Double: legacy barycentric acceptance slack. Float: an extra relative
    // edge-refinement band, never an expansion of triangle membership.
    Real barycentric=std::is_same_v<Real,float> ? Real(64)*epsilon<Real>() : Real(1e-11);
};
namespace detail {
struct ProjectedFloat {
    float x,y,x_error,y_error;
};
GPU_HD inline ProjectedFloat project_float_vertex(Vec3<float> point,const Ray<float>& ray,
        int kx,int ky,int kz,float sx,float sy) {
    const Vec3<float> p=point-ray.origin;
    // The coordinate-magnitude terms cover cancellation in translation and
    // shearing. This is an uncertainty estimate for triggering refinement,
    // not a world-space or barycentric acceptance tolerance.
    const float z_scale=abs(point[kz])+abs(ray.origin[kz]);
    const float error_scale=8*epsilon<float>();
    return {p[kx]-sx*p[kz],p[ky]-sy*p[kz],
        error_scale*(abs(point[kx])+abs(ray.origin[kx])+abs(sx)*z_scale),
        error_scale*(abs(point[ky])+abs(ray.origin[ky])+abs(sy)*z_scale)};
}
GPU_HD inline int float_edge_sign(Vec3<float> a,Vec3<float> b,ProjectedFloat pa,ProjectedFloat pb,
        const Ray<float>& ray,int kx,int ky,int kz,float refinement_band) {
    // Evaluate both orientations of a shared edge using the same ordered pair
    // and negate only afterwards. This also prevents FMA contraction from
    // giving neighboring triangles inconsistent signs at their common edge.
    const bool reverse=a.x>b.x || (a.x==b.x && (a.y>b.y || (a.y==b.y && a.z>b.z)));
    if (reverse) {
        const Vec3<float> vertex=a; a=b; b=vertex;
        const ProjectedFloat projected=pa; pa=pb; pb=projected;
    }
    const float first=pa.x*pb.y,second=pa.y*pb.x;
    const float edge=first-second,scale=abs(first)+abs(second);
    const float error=abs(pa.x)*pb.y_error+abs(pb.y)*pa.x_error+pa.x_error*pb.y_error+
        abs(pa.y)*pb.x_error+abs(pb.x)*pa.y_error+pa.y_error*pb.x_error+3*epsilon<float>()*scale;
    const float uncertainty=max(error,refinement_band*scale);
    int sign;
    if (finite(edge)&&finite(uncertainty)&&abs(edge)>uncertainty) {
        sign=edge>0 ? 1 : -1;
    } else {
        // Recompute translation, shear, and the edge expression from the
        // original shared float vertices, not already-rounded projections.
        const double sx=static_cast<double>(ray.direction[kx])/ray.direction[kz];
        const double sy=static_cast<double>(ray.direction[ky])/ray.direction[kz];
        const double az=static_cast<double>(a[kz])-ray.origin[kz];
        const double bz=static_cast<double>(b[kz])-ray.origin[kz];
        const double ax=(static_cast<double>(a[kx])-ray.origin[kx])-sx*az;
        const double ay=(static_cast<double>(a[ky])-ray.origin[ky])-sy*az;
        const double bx=(static_cast<double>(b[kx])-ray.origin[kx])-sx*bz;
        const double by=(static_cast<double>(b[ky])-ray.origin[ky])-sy*bz;
        const double precise=ax*by-ay*bx;
        sign=precise>0 ? 1 : (precise<0 ? -1 : 0);
    }
    return reverse ? -sign : sign;
}
GPU_HD inline bool float_triangle_membership(const Triangle<float>& triangle,const Ray<float>& ray,float refinement_band) {
    const Vec3<float> direction{abs(ray.direction.x),abs(ray.direction.y),abs(ray.direction.z)};
    const int kz=direction.x>=direction.y && direction.x>=direction.z ? 0 : (direction.y>=direction.z ? 1 : 2);
    int kx=(kz+1)%3,ky=(kx+1)%3;
    if (ray.direction[kz]<0) { const int temporary=kx; kx=ky; ky=temporary; }
    const float sx=ray.direction[kx]/ray.direction[kz],sy=ray.direction[ky]/ray.direction[kz];
    const auto a=project_float_vertex(triangle.a,ray,kx,ky,kz,sx,sy);
    const auto b=project_float_vertex(triangle.b,ray,kx,ky,kz,sx,sy);
    const auto c=project_float_vertex(triangle.c,ray,kx,ky,kz,sx,sy);
    const int ab=float_edge_sign(triangle.a,triangle.b,a,b,ray,kx,ky,kz,refinement_band);
    const int bc=float_edge_sign(triangle.b,triangle.c,b,c,ray,kx,ky,kz,refinement_band);
    const int ca=float_edge_sign(triangle.c,triangle.a,c,a,ray,kx,ky,kz,refinement_band);
    const bool negative=ab<0 || bc<0 || ca<0,positive=ab>0 || bc>0 || ca>0;
    return (negative || positive) && !(negative && positive);
}
} // namespace detail
template<class Real> GPU_HD inline bool box_intersection(const Aabb<Real>& box,const Ray<Real>& ray,Real tmin,Real tmax) {
    for (int axis=0;axis<3;++axis) {
        if (ray.direction[axis]==Real(0)) {
            if (ray.origin[axis]<box.lo[axis] || ray.origin[axis]>box.hi[axis]) return false;
            continue;
        }
        Real a=(box.lo[axis]-ray.origin[axis])/ray.direction[axis];
        Real b=(box.hi[axis]-ray.origin[axis])/ray.direction[axis];
        if (a>b) { const Real temporary=a; a=b; b=temporary; }
        tmin=max(tmin,a); tmax=min(tmax,b);
        if (tmax<tmin) return false;
    }
    return true;
}
template<class Real> GPU_HD inline bool intersect(const Ray<Real>& ray,const Node<Real>* nodes,std::uint32_t node_count,
        const Triangle<Real>* triangles,Real tmin,Real tmax,Hit<Real>& hit,
        IntersectionTolerance<Real> tolerance={}) {
    if (!nodes || !triangles || node_count==0 || !finite(ray.origin) || !finite(ray.direction) ||
        !(dot(ray.direction,ray.direction)>Real(0)) || tmin!=tmin || tmax!=tmax || tmax<tmin ||
        !finite(tolerance.parallel) || !finite(tolerance.barycentric) ||
        tolerance.parallel<Real(0) || tolerance.barycentric<Real(0)) return false;
    [[maybe_unused]] const Real direction_length=length(ray.direction);
    double closest=static_cast<double>(tmax);
    bool found=false;
    std::uint32_t index=0;
    while (index<node_count) {
        const Node<Real>& node=nodes[index];
        const bool in_box=box_intersection(Aabb<Real>{node.lo,node.hi},ray,tmin,tmax);
        if (in_box && node.count==0) { ++index; continue; }
        if (in_box) {
            const std::uint32_t end=node.first+node.count;
            if (end<node.first) return found;
            for (std::uint32_t i=node.first;i<end;++i) {
                const Triangle<Real>& p=triangles[i];
                bool front_face;
                double distance;
                if constexpr (std::is_same_v<Real,float>) {
                    if (!detail::float_triangle_membership(p,ray,tolerance.barycentric)) continue;
                    // Membership and distance use the same rounded vertices.
                    // Keep candidate ordering precise until the closest face
                    // has been selected, including chords smaller than an ULP.
                    const Vec3<double> e1{static_cast<double>(p.b.x)-p.a.x,
                        static_cast<double>(p.b.y)-p.a.y,static_cast<double>(p.b.z)-p.a.z};
                    const Vec3<double> e2{static_cast<double>(p.c.x)-p.a.x,
                        static_cast<double>(p.c.y)-p.a.y,static_cast<double>(p.c.z)-p.a.z};
                    const Vec3<double> precise_normal=cross(e1,e2);
                    const double denominator=dot(precise_normal,Vec3<double>{ray.direction.x,ray.direction.y,ray.direction.z});
                    if (denominator==0) continue;
                    const Vec3<double> offset{static_cast<double>(p.a.x)-ray.origin.x,
                        static_cast<double>(p.a.y)-ray.origin.y,static_cast<double>(p.a.z)-ray.origin.z};
                    distance=dot(precise_normal,offset)/denominator;
                    front_face=denominator<0;
                } else {
                    const Real normal_dot=dot(p.normal,ray.direction);
                    if (abs(normal_dot)<tolerance.parallel*direction_length) continue;
                    const Vec3<Real> tv=ray.origin-p.a;
                    const Vec3<Real> pv=cross(ray.direction,p.e2);
                    const Real det=dot(p.e1,pv);
                    if (det==Real(0) || !finite(det)) continue;
                    const Real inv=Real(1)/det;
                    const Real u=dot(tv,pv)*inv;
                    if (u < -tolerance.barycentric || u>Real(1)+tolerance.barycentric) continue;
                    const Vec3<Real> qv=cross(tv,p.e1);
                    const Real v=dot(ray.direction,qv)*inv;
                    if (v < -tolerance.barycentric || u+v>Real(1)+tolerance.barycentric) continue;
                    distance=dot(p.e2,qv)*inv; // Retain the CPU double arithmetic.
                    front_face=normal_dot<Real(0);
                }
                if (!finite(distance) || distance<static_cast<double>(tmin) || distance>closest) continue;
                const Real t=static_cast<Real>(distance);
                if (!finite(t)) continue;
                closest=distance;
                tmax=t;
                if constexpr (std::is_same_v<Real,float>) {
                    // The float BVH bound must not round down past a still
                    // eligible closer candidate. Preserve the exact caller's
                    // distance interval in the double comparison above.
                    if (static_cast<double>(tmax)<closest) tmax=::nextafterf(tmax,infinity<float>());
                }
                found=true;
                hit={t,ray.origin+ray.direction*t,p.normal,p.original_index,front_face};
            }
        }
        if (node.escape<=index || node.escape>node_count) return found;
        index=node.escape;
    }
    return found;
}
template<class Real> GPU_HD inline bool intersect(const Node<Real>* nodes,std::uint32_t node_count,
        const Triangle<Real>* triangles,const Ray<Real>& ray,Real tmin,Real tmax,Hit<Real>& hit,
        IntersectionTolerance<Real> tolerance={}) {
    return intersect(ray,nodes,node_count,triangles,tmin,tmax,hit,tolerance);
}

} // namespace gemtrace::gpu
