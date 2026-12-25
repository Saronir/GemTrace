#include "gemtrace/polarization.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>

namespace gemtrace {
namespace {
Vec3 checked_unit(Vec3 vector,const char* message) {
    if (!finite(vector)) throw std::invalid_argument(message);
    const double scale=std::max({std::abs(vector.x),std::abs(vector.y),std::abs(vector.z)});
    if (!(scale>0)) throw std::invalid_argument(message);
    // Component division avoids forming an overflowing reciprocal for finite
    // subnormal input directions.
    vector={vector.x/scale,vector.y/scale,vector.z/scale};
    return vector/length(vector);
}

Vec3 transverse_axis(Vec3 unit_direction,Vec3 axis) {
    axis=checked_unit(axis,"A Stokes reference axis must be finite and nonzero");
    axis=axis-dot(axis,unit_direction)*unit_direction;
    if (length(axis)<32*std::numeric_limits<double>::epsilon())
        throw std::invalid_argument("A Stokes reference axis cannot be parallel to propagation");
    return checked_unit(axis,"A Stokes reference axis must have a transverse component");
}

Mueller rotation_from_sin_cos(double sine,double cosine) {
    Mueller result=Mueller::identity();
    const double cosine2=cosine*cosine-sine*sine;
    const double sine2=2*sine*cosine;
    result(1,1)=cosine2; result(1,2)=sine2;
    result(2,1)=-sine2; result(2,2)=cosine2;
    return result;
}
} // namespace

Stokes& Stokes::operator+=(const Stokes& other) {
    i+=other.i; q+=other.q; u+=other.u; v+=other.v;
    return *this;
}
Stokes& Stokes::operator*=(double scale) {
    i*=scale; q*=scale; u*=scale; v*=scale;
    return *this;
}
Stokes operator+(Stokes a,const Stokes& b) { return a+=b; }
Stokes operator-(Stokes a,const Stokes& b) { return {a.i-b.i,a.q-b.q,a.u-b.u,a.v-b.v}; }
Stokes operator*(Stokes value,double scale) { return value*=scale; }
Stokes operator*(double scale,Stokes value) { return value*=scale; }
Stokes operator/(Stokes value,double scale) { return value*=1/scale; }
bool finite(const Stokes& value) {
    return std::isfinite(value.i)&&std::isfinite(value.q)&&std::isfinite(value.u)&&std::isfinite(value.v);
}

Mueller Mueller::identity() {
    Mueller result;
    for (int i=0;i<4;++i) result(i,i)=1;
    return result;
}
Mueller operator+(const Mueller& a,const Mueller& b) {
    Mueller result;
    for (std::size_t i=0;i<result.m.size();++i) result.m[i]=a.m[i]+b.m[i];
    return result;
}
Mueller operator*(const Mueller& a,const Mueller& b) {
    Mueller result;
    for (int row=0;row<4;++row)
        for (int column=0;column<4;++column)
            for (int inner=0;inner<4;++inner) result(row,column)+=a(row,inner)*b(inner,column);
    return result;
}
Stokes operator*(const Mueller& matrix,const Stokes& vector) {
    Stokes result;
    for (int row=0;row<4;++row)
        for (int column=0;column<4;++column) result[row]+=matrix(row,column)*vector[column];
    return result;
}
Mueller operator*(Mueller matrix,double scale) {
    for (auto& value:matrix.m) value*=scale;
    return matrix;
}
Mueller operator*(double scale,Mueller matrix) { return matrix*scale; }
Mueller operator/(Mueller matrix,double scale) { return matrix*(1/scale); }
bool finite(const Mueller& value) {
    return std::all_of(value.m.begin(),value.m.end(),[](double x){return std::isfinite(x);});
}
Stokes unpolarized_column(const Mueller& matrix) {
    return {matrix(0,0),matrix(1,0),matrix(2,0),matrix(3,0)};
}

Vec3 stokes_basis(Vec3 physical_direction) {
    const Vec3 k=checked_unit(physical_direction,"A propagation direction must be finite and nonzero");
    // This deterministic world frame is deliberately independent of ray history.
    // k and -k have the same e1, and hence opposite e2=cross(k,e1).
    return transverse_axis(k,std::abs(k.x)<0.9 ? Vec3{1,0,0} : Vec3{0,1,0});
}
Mueller frame_rotation(Vec3 physical_direction,Vec3 from_axis,Vec3 to_axis) {
    const Vec3 k=checked_unit(physical_direction,"A propagation direction must be finite and nonzero");
    const Vec3 from=transverse_axis(k,from_axis), to=transverse_axis(k,to_axis);
    double cosine=std::clamp(dot(from,to),-1.0,1.0);
    double sine=std::clamp(dot(k,cross(from,to)),-1.0,1.0);
    const double norm=std::hypot(sine,cosine);
    sine/=norm; cosine/=norm;
    return rotation_from_sin_cos(sine,cosine);
}
Mueller stokes_rotation(double angle_radians) {
    if (!std::isfinite(angle_radians)) throw std::invalid_argument("A Stokes rotation must be finite");
    return rotation_from_sin_cos(std::sin(angle_radians),std::cos(angle_radians));
}

DielectricAmplitudes dielectric_amplitudes(double cos_incident,double eta_i,double eta_t) {
    if (!std::isfinite(cos_incident)||!std::isfinite(eta_i)||!std::isfinite(eta_t)||eta_i<=0||eta_t<=0)
        throw std::invalid_argument("Dielectric Fresnel inputs require finite cosine and positive finite indices");
    DielectricAmplitudes result;
    // The equal-index limit has no interface, including exactly grazing rays.
    if (eta_i==eta_t) return result;
    const double ci=std::clamp(std::abs(cos_incident),0.0,1.0);
    // Dividing both indices by their maximum avoids unnecessary overflow in
    // the field-amplitude quotients without changing their physical meaning.
    const double index_scale=std::max(eta_i,eta_t);
    const double ni=eta_i/index_scale, nt=eta_t/index_scale;
    if (ci==1) {
        const double r=(ni-nt)/(ni+nt);
        result.rs=r; result.rp=-r;
        result.ts=result.tp=std::sqrt(std::max(0.0,1-r*r));
        return result;
    }
    if (ci==0) {
        result.rs=result.rp=-1;
        result.ts=result.tp=0;
        result.total_internal_reflection=eta_i>eta_t;
        return result;
    }
    const double si=std::sqrt(std::max(0.0,1-ci*ci));
    const double nt_ct_squared=nt*nt-ni*ni*si*si;
    result.total_internal_reflection=(nt_ct_squared<=0);
    // nt_ct is n_t cos(theta_t). In total internal reflection its positive
    // imaginary part gives the decaying evanescent field for exp(-i omega t).
    const std::complex<double> nt_ct=nt_ct_squared>=0
        ? std::complex<double>{std::sqrt(nt_ct_squared),0}
        : std::complex<double>{0,std::sqrt(-nt_ct_squared)};
    const std::complex<double> ni_ci{ni*ci,0};
    result.rs=(ni_ci-nt_ct)/(ni_ci+nt_ct);
    // Multiply numerator and denominator by n_t to avoid a second ratio.
    const std::complex<double> nt2_ci{nt*nt*ci,0};
    const auto ni_nt_ct=ni*nt_ct;
    result.rp=(nt2_ci-ni_nt_ct)/(nt2_ci+ni_nt_ct);
    if (result.total_internal_reflection) {
        result.ts=0; result.tp=0;
    } else {
        // For a real, lossless dielectric these are the positive, flux-
        // normalized transmission amplitudes, including n_t cos_t/n_i cos_i.
        // The separate radiance eta^2 factor is intentionally absent here.
        result.ts=std::sqrt(std::max(0.0,1-std::norm(result.rs)));
        result.tp=std::sqrt(std::max(0.0,1-std::norm(result.rp)));
    }
    return result;
}
Mueller mueller_from_amplitudes(std::complex<double> first,std::complex<double> second) {
    if (!std::isfinite(first.real())||!std::isfinite(first.imag())||
        !std::isfinite(second.real())||!std::isfinite(second.imag()))
        throw std::invalid_argument("Jones amplitudes must be finite");
    const double a=std::norm(first), b=std::norm(second);
    const auto coherence=first*std::conj(second);
    Mueller result;
    result(0,0)=result(1,1)=0.5*(a+b);
    result(0,1)=result(1,0)=0.5*(a-b);
    result(2,2)=result(3,3)=coherence.real();
    result(2,3)=-coherence.imag(); result(3,2)=coherence.imag();
    return result;
}
Mueller reflection_mueller(double cos_incident,double eta_i,double eta_t) {
    const auto amplitude=dielectric_amplitudes(cos_incident,eta_i,eta_t);
    return mueller_from_amplitudes(amplitude.rs,amplitude.rp);
}
Mueller transmission_mueller(double cos_incident,double eta_i,double eta_t) {
    const auto amplitude=dielectric_amplitudes(cos_incident,eta_i,eta_t);
    return mueller_from_amplitudes(amplitude.ts,amplitude.tp);
}
Mueller interface_mueller(Vec3 backward_incident,Vec3 backward_outgoing,
                         Vec3 normal_facing_backward_incident,
                         double eta_i_backward,double eta_t_backward,bool reflection) {
    const Vec3 incident=checked_unit(backward_incident,"The incident ray must be finite and nonzero");
    const Vec3 outgoing=checked_unit(backward_outgoing,"The outgoing ray must be finite and nonzero");
    const Vec3 normal=checked_unit(normal_facing_backward_incident,"An interface normal must be finite and nonzero");
    const double ci=-dot(incident,normal);
    if (ci<-1e-12) throw std::invalid_argument("The interface normal must face the backward incident ray");
    const double out_cos=dot(outgoing,normal);
    if ((reflection && out_cos<-1e-12)||(!reflection && out_cos>1e-12))
        throw std::invalid_argument("The outgoing ray lies on the wrong side of the interface");

    const Vec3 physical_in=-outgoing, physical_out=-incident;
    const Vec3 physical_normal=reflection ? normal : -normal;
    // A transmitted physical ray reverses the backward ray: its incidence
    // angle is theta_t and its indices are (eta_t,eta_i). The flux amplitudes
    // sqrt(Ts),sqrt(Tp) are reciprocal, so evaluating them from (theta_i,
    // eta_i,eta_t) avoids falsely rounding a near-grazing reverse ray into TIR.
    const Mueller local=reflection ? reflection_mueller(ci,eta_i_backward,eta_t_backward)
                                   : transmission_mueller(ci,eta_i_backward,eta_t_backward);
    Vec3 s=cross(physical_normal,physical_in);
    if (length(s)<1e-12) s=stokes_basis(physical_in);
    else s=normalize(s);
    const Vec3 s_in=transverse_axis(physical_in,s);
    const Vec3 s_out=transverse_axis(physical_out,s);
    const Mueller input_frame=frame_rotation(physical_in,stokes_basis(physical_in),s_in);
    const Mueller output_frame=frame_rotation(physical_out,s_out,stokes_basis(physical_out));
    // Our local p axis is cross(k,s) on both sides. Its change under reflection
    // already accounts for mirror handedness; no additional reversal is needed.
    return output_frame*local*input_frame;
}

Mueller linear_polarizer(double angle_deg) {
    if (!std::isfinite(angle_deg)) throw std::invalid_argument("An analyzer angle must be finite");
    // Reducing degrees first also accepts very large finite user input safely.
    const double theta=radians(std::remainder(angle_deg,180.0));
    const double c=std::cos(2*theta), s=std::sin(2*theta);
    Mueller result;
    result(0,0)=0.5; result(0,1)=result(1,0)=0.5*c;
    result(0,2)=result(2,0)=0.5*s;
    result(1,1)=0.5*c*c; result(1,2)=result(2,1)=0.5*c*s;
    result(2,2)=0.5*s*s;
    return result;
}
double analyzer_intensity(const Stokes& light,double angle_deg) {
    if (!std::isfinite(angle_deg)) throw std::invalid_argument("An analyzer angle must be finite");
    const double theta=radians(std::remainder(angle_deg,180.0));
    return 0.5*(light.i+light.q*std::cos(2*theta)+light.u*std::sin(2*theta));
}
double degree_of_linear_polarization(const Stokes& light) {
    return light.i>0 ? std::hypot(light.q,light.u)/light.i : 0;
}
double degree_of_circular_polarization(const Stokes& light) {
    return light.i>0 ? light.v/light.i : 0;
}
bool physical_stokes(const Stokes& light,double tolerance) {
    if (!finite(light)||!std::isfinite(tolerance)||tolerance<0) return false;
    const double slack=tolerance*std::max(1.0,std::abs(light.i));
    return light.i>=-slack && std::hypot(light.q,light.u,light.v)<=light.i+slack;
}
} // namespace gemtrace
