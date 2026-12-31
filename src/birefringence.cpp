#include "gemtrace/birefringence.hpp"
#include <algorithm>
#include <limits>
#include <stdexcept>
#include <sstream>
#include <iomanip>

namespace gemtrace::crystal {
namespace {
Field add(const Field& a,const Field& b) { return {a[0]+b[0],a[1]+b[1],a[2]+b[2]}; }
Field sub(const Field& a,const Field& b) { return {a[0]-b[0],a[1]-b[1],a[2]-b[2]}; }
Field scale(const Field& a,Complex s) { return {a[0]*s,a[1]*s,a[2]*s}; }
bool finite_field(const Field& a) {
    for(auto z:a) if(!std::isfinite(z.real())||!std::isfinite(z.imag())) return false;
    return true;
}
Field unit_field(const Field& a) {
    const double n=std::sqrt(norm2(a));
    if(!(n>0)||!std::isfinite(n)) throw std::runtime_error("Degenerate crystal electric field");
    return scale(a,1/n);
}
Vec3 real_vector(const Field& a) { return {a[0].real(),a[1].real(),a[2].real()}; }
double imaginary_norm(const Field& a) {
    return std::sqrt(a[0].imag()*a[0].imag()+a[1].imag()*a[1].imag()+a[2].imag()*a[2].imag());
}
Vec3 tangent_axis(Vec3 n) {
    return normalize(cross(n,std::abs(n.x)<.8 ? Vec3{1,0,0} : Vec3{0,1,0}));
}
Medium checked(Medium m) {
    if(!std::isfinite(m.ordinary)||!std::isfinite(m.extraordinary)||m.ordinary<=0||m.extraordinary<=0||
       !finite(m.axis)||!(length(m.axis)>0)) throw std::invalid_argument("Invalid uniaxial medium");
    m.axis=normalize(m.axis); return m;
}
bool isotropic(const Medium& m) { return m.ordinary==m.extraordinary; }
Vec3 metric(const Medium& m,Vec3 q) {
    return q/(m.extraordinary*m.extraordinary)+m.axis*(dot(q,m.axis)*
        (1/(m.ordinary*m.ordinary)-1/(m.extraordinary*m.extraordinary)));
}
struct ModeField {
    Field q{},e{},h{};
    Mode mode=Mode::Isotropic;
    bool propagating=false;
};
ModeField make_mode(const Medium& m,Field q,Mode mode,Vec3 fallback) {
    Field e;
    if(mode==Mode::Isotropic) {
        e=field(fallback);
    } else if(mode==Mode::Ordinary) {
        e=cross(q,field(m.axis));
        if(norm2(e)<1e-30*std::max(1.0,norm2(q))) e=field(fallback);
    } else {
        // An extraordinary D is in the q/axis plane and transverse to q.
        // E = axis - q (q.axis)/no^2 is the associated Maxwell eigenvector.
        // Equivalent form using the dispersion relation, avoiding subtraction
        // of nearly parallel unit vectors at the optic axis. q_perp is
        // formed by cross products rather than q - axis*(axis.q).
        const Field axis=field(m.axis);
        const Field q_perp=cross(axis,cross(q,axis));
        e=sub(scale(axis,dot(q_perp,q_perp)/(m.extraordinary*m.extraordinary)),
              scale(q_perp,dot(q,m.axis)/(m.ordinary*m.ordinary)));
        if(norm2(e)<1e-30*std::max(1.0,norm2(q))) e=cross(q,field(fallback));
    }
    e=unit_field(e);
    return {q,e,cross(q,e),mode,imaginary_norm(q)<1e-12};
}
std::array<ModeField,2> outgoing_modes(const Medium& m,Vec3 qt,Vec3 normal,int sign,const Wave* incoming=nullptr) {
    Complex ordinary_z=static_cast<double>(sign)*std::sqrt(Complex(m.ordinary*m.ordinary-dot(qt,qt),0));
    // In the reflected half-space use the known incident dispersion
    // surface to compute the mismatch between the two mode polynomials.
    // This avoids subtracting nearly equal squared indices at grazing
    // incidence, including conversion into the other eigenmode.
    if(incoming) {
        const double qn=dot(incoming->wavevector,normal);
        const double perp2=dot(cross(incoming->wavevector,m.axis),cross(incoming->wavevector,m.axis));
        const double mismatch=incoming->mode==Mode::Extraordinary ?
            (1-m.ordinary*m.ordinary/(m.extraordinary*m.extraordinary))*perp2 : 0;
        ordinary_z=-std::sqrt(Complex(qn*qn-mismatch,0));
    }
    const Field qo=add(field(qt),scale(field(normal),ordinary_z));
    Vec3 s=normalize(cross(normal,qt));
    if(length(s)==0) s=tangent_axis(normal);
    if(isotropic(m)) {
        auto a=make_mode(m,qo,Mode::Isotropic,s);
        auto b=a; b.e=unit_field(cross(qo,field(s)));b.h=cross(qo,b.e);
        return {a,b};
    }
    const double a=dot(normal,metric(m,normal));
    const double b=2*dot(qt,metric(m,normal));
    const double c=dot(qt,metric(m,qt))-1;
    double discriminant=b*b-4*a*c;
    // Exact tangencies can round by a few ulps. Preserve genuinely negative
    // discriminants as decaying waves rather than forcing transmission.
    const double scale_d=std::abs(b*b)+std::abs(4*a*c);
    if(discriminant<0 && discriminant>-32*std::numeric_limits<double>::epsilon()*scale_d) discriminant=0;
    Complex extraordinary_z=(-b+static_cast<double>(sign)*std::sqrt(Complex(discriminant,0)))/(2*a);
    if(incoming) {
        // Solve in the offset from the known incident root; the negative
        // derivative root has outward energy or decays into this half-space.
        const double qn=dot(incoming->wavevector,normal);
        const double perp2=dot(cross(incoming->wavevector,m.axis),cross(incoming->wavevector,m.axis));
        const double mismatch=incoming->mode==Mode::Ordinary ?
            (1/(m.extraordinary*m.extraordinary)-1/(m.ordinary*m.ordinary))*perp2 : 0;
        const double derivative=2*dot(normal,metric(m,incoming->wavevector));
        extraordinary_z=qn+(-derivative-std::sqrt(Complex(derivative*derivative-4*a*mismatch,0)))/(2*a);
    }
    const Field qe=add(field(qt),scale(field(normal),extraordinary_z));
    return {make_mode(m,qo,Mode::Ordinary,s),make_mode(m,qe,Mode::Extraordinary,s)};
}
Wave propagated_wave(const ModeField& m,const Field& electric,Mode mode) {
    Wave out;
    out.wavevector=real_vector(m.q);out.electric=unit_field(electric);
    out.magnetic=cross(field(out.wavevector),out.electric);
    out.direction=normalize(poynting(out.electric,out.magnetic));out.mode=mode;
    if(!finite(out.wavevector)||!finite(out.direction)||!finite_field(out.electric)||!finite_field(out.magnetic)||
       !(length(out.direction)>.99)) throw std::runtime_error("Invalid crystal outgoing wave");
    return out;
}
std::array<Complex,4> solve(std::array<std::array<Complex,4>,4> a,std::array<Complex,4> b) {
    double magnitude=0;
    for(const auto& row:a) for(auto z:row) magnitude=std::max(magnitude,std::abs(z));
    for(int k=0;k<4;++k) {
        int pivot=k;
        for(int row=k+1;row<4;++row) if(std::abs(a[row][k])>std::abs(a[pivot][k])) pivot=row;
        if(!(std::abs(a[pivot][k])>1e-13*magnitude)) throw std::runtime_error("Singular crystal boundary system");
        std::swap(a[k],a[pivot]);std::swap(b[k],b[pivot]);
        for(int row=k+1;row<4;++row) {
            const Complex ratio=a[row][k]/a[k][k];a[row][k]=0;
            for(int column=k+1;column<4;++column) a[row][column]-=ratio*a[k][column];
            b[row]-=ratio*b[k];
        }
    }
    std::array<Complex,4> x{};
    for(int row=3;row>=0;--row) {
        Complex value=b[row];
        for(int column=row+1;column<4;++column) value-=a[row][column]*x[column];
        x[row]=value/a[row][row];
    }
    return x;
}
} // namespace

Field field(Vec3 v) { return {v.x,v.y,v.z}; }
Complex dot(const Field& a,const Field& b) { return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]; }
Complex dot(const Field& a,Vec3 b) { return a[0]*b.x+a[1]*b.y+a[2]*b.z; }
Field cross(const Field& a,const Field& b) { return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]}; }
Field conjugate(const Field& a) { return {std::conj(a[0]),std::conj(a[1]),std::conj(a[2])}; }
double norm2(const Field& a) { return std::norm(a[0])+std::norm(a[1])+std::norm(a[2]); }
Vec3 poynting(const Field& e,const Field& h) { return real_vector(cross(e,conjugate(h))); }
Vec3 dielectric_displacement(const Medium& input,Vec3 e) {
    const auto m=checked(input);
    return e*(m.ordinary*m.ordinary)+m.axis*((m.extraordinary*m.extraordinary-m.ordinary*m.ordinary)*dot(m.axis,e));
}
double dispersion_residual(const Medium& input,const Wave& w) {
    const auto m=checked(input);
    const auto qe=cross(field(w.wavevector),cross(field(w.wavevector),w.electric));
    const auto de=add(scale(w.electric,m.ordinary*m.ordinary),
                     scale(field(m.axis),(m.extraordinary*m.extraordinary-m.ordinary*m.ordinary)*dot(w.electric,m.axis)));
    return std::sqrt(norm2(add(qe,de)))/std::max(1.0,m.ordinary*m.ordinary);
}
Wave isotropic_wave(Vec3 direction,Field electric,double index) {
    if(!finite(direction)||!(length(direction)>0)||!std::isfinite(index)||index<=0||!finite_field(electric))
        throw std::invalid_argument("Invalid isotropic wave");
    const Vec3 d=normalize(direction);
    electric=sub(electric,scale(field(d),dot(electric,d)));
    ModeField mode;mode.q=field(d*index);
    return propagated_wave(mode,electric,Mode::Isotropic);
}
double segment_absorption(const Wave& wave,Vec3 axis,double perpendicular,double parallel) {
    // For axial propagation both transverse polarizations see E perpendicular
    // to c. Away from the axis the extraordinary field generally has BOTH
    // components. Use the Hermitian intensity projection, not the wave normal.
    if(perpendicular==parallel || wave.mode==Mode::Ordinary || wave.mode==Mode::Degenerate)
        return perpendicular;
    const double overlap=std::norm(dot(wave.electric,axis))/norm2(wave.electric);
    return std::lerp(perpendicular,parallel,std::clamp(overlap,0.0,1.0));
}

Wave eigenwave(const Medium& input,Vec3 wave_normal,Mode mode) {
    const auto m=checked(input);
    if(mode!=Mode::Ordinary&&mode!=Mode::Extraordinary) throw std::invalid_argument("Choose a crystal eigenmode");
    if(!finite(wave_normal)||!(length(wave_normal)>0)) throw std::invalid_argument("Invalid crystal wave normal");
    const Vec3 k=normalize(wave_normal);
    const double n=mode==Mode::Ordinary ? m.ordinary : 1/std::sqrt(dot(k,metric(m,k)));
    const auto mf=make_mode(m,field(k*n),mode,tangent_axis(k));
    return propagated_wave(mf,mf.e,mode);
}
Wave reversed(const Wave& w) {
    Wave r=w;r.wavevector=-r.wavevector;r.direction=-r.direction;
    r.electric=conjugate(w.electric);r.magnetic=scale(conjugate(w.magnetic),-1);return r;
}

BoundaryResult scatter_boundary(const Wave& input,Vec3 normal,const Medium& incident_input,const Medium& transmitted_input) {
    const auto incident=checked(incident_input),transmitted=checked(transmitted_input);
    if(!finite(normal)||!(length(normal)>0)) throw std::invalid_argument("Invalid crystal boundary normal");
    normal=normalize(normal);
    const double incoming=dot(poynting(input.electric,input.magnetic),normal);
    if(!std::isfinite(incoming)||!(incoming>1e-14)||dispersion_residual(incident,input)>1e-8)
        throw std::runtime_error("Invalid incident mode or grazing crystal boundary");
    const Vec3 qt=input.wavevector-normal*dot(input.wavevector,normal);
    const auto reflected=outgoing_modes(incident,qt,normal,-1,&input);
    const auto refracted=outgoing_modes(transmitted,qt,normal,1);
    const std::array<ModeField,4> modes{reflected[0],reflected[1],refracted[0],refracted[1]};
    const Vec3 t1=tangent_axis(normal),t2=cross(normal,t1);
    std::array<std::array<Complex,4>,4> matrix{};
    std::array<Complex,4> rhs{-dot(input.electric,t1),-dot(input.electric,t2),-dot(input.magnetic,t1),-dot(input.magnetic,t2)};
    for(int j=0;j<4;++j) {
        const double sign=j<2 ? 1 : -1;
        matrix[0][j]=sign*dot(modes[j].e,t1);matrix[1][j]=sign*dot(modes[j].e,t2);
        matrix[2][j]=sign*dot(modes[j].h,t1);matrix[3][j]=sign*dot(modes[j].h,t2);
    }
    const auto amplitudes=solve(matrix,rhs);
    BoundaryResult result;
    for(int row=0;row<4;++row) {
        Complex residual=-rhs[row];for(int col=0;col<4;++col) residual+=matrix[row][col]*amplitudes[col];
        result.max_boundary_residual=std::max(result.max_boundary_residual,std::abs(residual));
    }
    for(int side=0;side<2;++side) {
        const int first=side*2;const double sign=side ? 1 : -1;
        const auto& medium=side ? transmitted : incident;
        bool merge=isotropic(medium);
        if(!merge && modes[first].propagating&&modes[first+1].propagating) {
            // Exactly axial modes have the same k and S. Preserve their
            // coherent polarization rather than dephasing an arbitrary basis.
            const Vec3 q0=real_vector(modes[first].q),q1=real_vector(modes[first+1].q);
            merge=length(q0-q1)<1e-15*std::max(1.0,length(q0))&&
                  length(cross(q0,medium.axis))<1e-15*std::max(1.0,length(q0));
        }
        if(merge) {
            if(!modes[first].propagating) {result.evanescent_modes+=2;continue;}
            const Field e=add(scale(modes[first].e,amplitudes[first]),scale(modes[first+1].e,amplitudes[first+1]));
            const Field h=cross(modes[first].q,e);
            const double power=sign*dot(poynting(e,h),normal)/incoming;
            if(power>0) {
                result.branches[result.count++]={propagated_wave(modes[first],e,isotropic(medium)?Mode::Isotropic:Mode::Degenerate),power,side==1};
                result.power_sum+=power;if(side)result.transmitted_power+=power;
            }
        } else {
            for(int j=first;j<first+2;++j) {
                if(!modes[j].propagating) {++result.evanescent_modes;continue;}
                const double power=std::norm(amplitudes[j])*sign*dot(poynting(modes[j].e,modes[j].h),normal)/incoming;
                if(power>0) {
                    result.branches[result.count++]={propagated_wave(modes[j],scale(modes[j].e,amplitudes[j]),modes[j].mode),power,side==1};
                    result.power_sum+=power;if(side)result.transmitted_power+=power;
                }
            }
        }
    }
    if(!std::isfinite(result.power_sum)||std::abs(result.power_sum-1)>2e-8||
       !std::isfinite(result.max_boundary_residual)||result.max_boundary_residual>1e-8*std::max(1.0,std::sqrt(incoming)))
        {
        std::ostringstream message;
        message << std::setprecision(17) << "Crystal Maxwell boundary energy or field continuity failure: power=" << result.power_sum
                << " residual=" << result.max_boundary_residual << " incoming=" << incoming;
        auto v=[&](const char* label,Vec3 x){message<<" "<<label<<"=("<<x.x<<","<<x.y<<","<<x.z<<")";};
        v("q",input.wavevector);v("normal",normal);v("axis_i",incident.axis);v("axis_t",transmitted.axis);
        message<<" no_i="<<incident.ordinary<<" ne_i="<<incident.extraordinary<<" no_t="<<transmitted.ordinary<<" ne_t="<<transmitted.extraordinary<<" mode="<<int(input.mode);
        for(auto e:input.electric)message<<" E="<<e;
        throw std::runtime_error(message.str());
    }
    return result;
}
} // namespace gemtrace::crystal
