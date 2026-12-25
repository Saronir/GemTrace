#include "gemtrace/polarization.hpp"
#include "gemtrace/spectrum.hpp"

#include <array>
#include <complex>
#include <functional>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>

using namespace gemtrace;
namespace {
int checks=0;
void require(bool condition,const std::string& message) {
    ++checks;
    if (!condition) throw std::runtime_error(message);
}
void near(double actual,double expected,double tolerance,const std::string& message) {
    if (!std::isfinite(actual)||std::abs(actual-expected)>tolerance) {
        std::cerr<<std::setprecision(17)<<"actual="<<actual<<", expected="<<expected
                 <<", tolerance="<<tolerance<<'\n';
        require(false,message);
    }
    require(true,message);
}
void near(const Stokes& actual,const Stokes& expected,double tolerance,const std::string& message) {
    for (int i=0;i<4;++i) near(actual[i],expected[i],tolerance,message+" component "+std::to_string(i));
}
void near(const Mueller& actual,const Mueller& expected,double tolerance,const std::string& message) {
    for (int row=0;row<4;++row)
        for (int column=0;column<4;++column)
            near(actual(row,column),expected(row,column),tolerance,message);
}
void throws(const std::function<void()>& function,const std::string& message) {
    bool rejected=false;
    try { function(); } catch (const std::exception&) { rejected=true; }
    require(rejected,message);
}

using Complex=std::complex<double>;
struct Field { Complex x{},y{},z{}; };
Field operator+(Field a,Field b) { return {a.x+b.x,a.y+b.y,a.z+b.z}; }
Field operator*(Vec3 axis,Complex value) { return {axis.x*value,axis.y*value,axis.z*value}; }
Complex project(Field field,Vec3 axis) { return field.x*axis.x+field.y*axis.y+field.z*axis.z; }
Stokes stokes_of(Complex first,Complex second) {
    const Complex coherence=first*std::conj(second);
    return {std::norm(first)+std::norm(second),std::norm(first)-std::norm(second),
            2*coherence.real(),2*coherence.imag()};
}
Vec3 rotate(Vec3 vector,Vec3 axis,double angle) {
    axis=normalize(axis);
    return vector*std::cos(angle)+cross(axis,vector)*std::sin(angle)
           +axis*(dot(axis,vector)*(1-std::cos(angle)));
}

// Independent field-space reference: boundary-condition E-field Fresnel
// amplitudes, physical incident angle and swapped indices for reverse
// transmission, geometric vector projection, and direct Stokes construction.
// This deliberately uses neither the production amplitude routine nor Mueller
// matrices/reference rotations, so it can detect basis or phase sign errors.
Stokes field_reference(Vec3 backward_in,Vec3 backward_out,Vec3 normal,
                       double eta_i,double eta_t,bool reflected,
                       Complex first,Complex second) {
    const Vec3 ki=-backward_out, ko=-backward_in;
    const Vec3 ni=reflected ? normal : -normal;
    const double n1=reflected ? eta_i : eta_t, n2=reflected ? eta_t : eta_i;
    const double ci=std::clamp(-dot(ki,ni),0.0,1.0);
    const double sin2_t=(n1/n2)*(n1/n2)*(1-ci*ci);
    const Complex ct=std::sqrt(Complex{1-sin2_t,0});
    Complex as,ap;
    if (reflected) {
        as=(n1*ci-n2*ct)/(n1*ci+n2*ct);
        ap=(n2*ci-n1*ct)/(n2*ci+n1*ct);
    } else {
        require(ct.imag()==0 && ci>0,"Reference transmission is propagating");
        const double flux=std::sqrt(n2*ct.real()/(n1*ci));
        as=flux*2*n1*ci/(n1*ci+n2*ct);
        ap=flux*2*n1*ci/(n2*ci+n1*ct);
    }
    Vec3 s=cross(ni,ki);
    if (length(s)<1e-12) {
        // A different normal-incidence fallback from the implementation.
        const Vec3 candidate=std::abs(ki.y)<0.9 ? Vec3{0,1,0} : Vec3{0,0,1};
        s=candidate-dot(candidate,ki)*ki;
    }
    s=normalize(s);
    const Vec3 ei=stokes_basis(ki), eo=stokes_basis(ko);
    const Field input=ei*first+cross(ki,ei)*second;
    const Field output=s*(as*project(input,s))+cross(ko,s)*(ap*project(input,cross(ki,s)));
    return stokes_of(project(output,eo),project(output,cross(ko,eo)));
}

const std::array<Stokes,8> states{{
    {1,0,0,0},{1,1,0,0},{1,-1,0,0},{1,0,1,0},
    {1,0,-1,0},{1,0,0,1},{1,0,0,-1},{2,0.4,-0.5,0.6}
}};
} // namespace

int main() {
    try {
        const auto identity=Mueller::identity();
        const Stokes example{2,0.4,-0.5,0.6};
        near(identity*example,example,0,"Identity acts on a Stokes column");
        near((example+example)/2,example,0,"Stokes arithmetic");
        near(example-example,{},0,"Stokes subtraction");
        near((identity+identity)/2,identity,0,"Mueller arithmetic");
        near(unpolarized_column(identity),{1,0,0,0},0,"Unpolarized source column");
        require(finite(identity)&&finite(example),"Finite Stokes and Mueller values");
        require(!physical_stokes({1,1,1,0}),"Reject polarization exceeding total intensity");
        require(!physical_stokes({-1,0,0,0}),"Reject negative intensity");
        require(!physical_stokes({1,0,0,infinity}),"Reject nonfinite Stokes state");
        require(!physical_stokes({1,0,0,0},-1),"Reject negative physicality tolerance");
        near(degree_of_linear_polarization({1,0.3,0.4,0.2}),0.5,1e-15,"DoLP");
        near(degree_of_circular_polarization({2,0,0,-1}),-0.5,0,"Signed DoCP");
        near(degree_of_circular_polarization({}),0,0,"Dark DoCP is zero");
        near(degree_of_linear_polarization({}),0,0,"Dark DoLP is zero");

        // Re-expression rotates Q/U by twice the basis angle; the electric
        // field itself is unchanged. This checks the sign rather than just
        // composing two mutually inverse implementations.
        near(stokes_rotation(pi/4)*Stokes{1,1,0,0},{1,0,-1,0},3e-16,"Positive basis rotation sign");
        near(frame_rotation({0,0,1},{1,0,0},{0,1,0})*example,
             Stokes{example.i,-example.q,-example.u,example.v},3e-16,"Ninety-degree basis rotation");
        near(frame_rotation({0,0,-1},{1,0,0},{0,-1,0}),stokes_rotation(pi/2),3e-16,
             "Rotation follows the physical propagation direction");
        near(frame_rotation({0,0,4},{2,0,3},{0,7,5}),stokes_rotation(pi/2),3e-16,
             "Reference axes are projected and normalized");
        near(mueller_from_amplitudes(1,Complex{0,1})*Stokes{1,0,1,0},
             {1,0,0,-1},0,"Explicit Stokes V convention for quarter-wave phase delay");

        double max_energy_error=0, max_scalar_error=0, max_reciprocity_error=0;
        for (const auto indices:std::array<std::array<double,2>,7>{{
                {1,1.5},{1.5,1},{1,2.4},{2.4,1},{1.33,1.77},{1.77,1.33},{1.5,1.5}}}) {
            const double ni=indices[0], nt=indices[1];
            for (int tenth=0;tenth<=900;++tenth) {
                const double ci=std::cos(radians(tenth*0.1));
                const auto amplitudes=dielectric_amplitudes(ci,ni,nt);
                const auto mr=reflection_mueller(ci,ni,nt), mt=transmission_mueller(ci,ni,nt);
                require(finite(mr)&&finite(mt),"Finite dielectric Mueller matrices across angular domain");
                const double scalar=fresnel_dielectric(ci,ni,nt);
                max_scalar_error=std::max(max_scalar_error,std::abs(mr(0,0)-scalar));
                near(mr(0,0),scalar,2e-13,"Unpolarized Mueller reflection agrees with scalar Fresnel");
                near(mt(0,0),1-scalar,2e-13,"Unpolarized Mueller transmission agrees with scalar Fresnel");
                near(std::norm(amplitudes.rs)+amplitudes.ts*amplitudes.ts,1,8e-16,"s-polarized flux conservation");
                near(std::norm(amplitudes.rp)+amplitudes.tp*amplitudes.tp,1,8e-16,"p-polarized flux conservation");
                for (const auto& state:states) {
                    const auto reflected=mr*state, transmitted=mt*state;
                    const double total=reflected.i+transmitted.i;
                    max_energy_error=std::max(max_energy_error,std::abs(total-state.i));
                    near(total,state.i,2e-15,"Reflected plus transmitted intensity for arbitrary input polarization");
                    require(physical_stokes(reflected,1e-12)&&physical_stokes(transmitted,1e-12),
                            "Fresnel transformation preserves the physical Stokes cone");
                }
                if (!amplitudes.total_internal_reflection && ci>0.02) {
                    const double ct=std::sqrt(std::max(0.0,1-(ni/nt)*(ni/nt)*(1-ci*ci)));
                    const auto reverse=dielectric_amplitudes(ct,nt,ni);
                    const double difference=std::max(std::abs(amplitudes.ts-reverse.ts),std::abs(amplitudes.tp-reverse.tp));
                    max_reciprocity_error=std::max(max_reciprocity_error,difference);
                    near(amplitudes.ts,reverse.ts,2e-12,"Reciprocal flux transmission s amplitude");
                    near(amplitudes.tp,reverse.tp,2e-12,"Reciprocal flux transmission p amplitude");
                }
            }
        }

        const double brewster=std::atan(1.5);
        const auto brewster_amplitude=dielectric_amplitudes(std::cos(brewster),1,1.5);
        const auto brewster_light=reflection_mueller(std::cos(brewster),1,1.5)*Stokes{1,0,0,0};
        near(std::abs(brewster_amplitude.rp),0,1e-15,"Brewster p amplitude vanishes");
        require(std::norm(brewster_amplitude.rs)>0.14,"Brewster s reflection remains finite");
        near(degree_of_linear_polarization(brewster_light),1,2e-15,"Brewster reflection of unpolarized input has unit DoLP");
        near(analyzer_intensity(brewster_light,90),0,1e-17,"Crossed analyzer extinguishes Brewster reflection");

        for (int angle=-360;angle<=360;++angle) {
            const auto polarized=linear_polarizer(0)*Stokes{1,0,0,0};
            const double expected=0.5*std::pow(std::cos(radians(angle)),2);
            near(analyzer_intensity(polarized,angle),expected,1e-15,"Malus law");
            near((linear_polarizer(angle)*polarized).i,expected,1e-15,"Linear analyzer Mueller matrix follows Malus law");
            for (const auto& state:states) {
                near(analyzer_intensity(state,angle)+analyzer_intensity(state,angle+90),state.i,1e-15,
                     "Orthogonal analyzer intensities sum to total intensity");
                const auto measured=linear_polarizer(angle)*state;
                require(physical_stokes(measured,1e-12),"Linear polarizer preserves physical Stokes cone");
                near(measured.v,0,0,"Ideal linear analyzer removes circular polarization");
            }
        }
        near(analyzer_intensity(example,1e300),analyzer_intensity(example,std::remainder(1e300,180.0)),0,
             "Large finite analyzer angles are reduced before conversion to radians");

        const auto tir_amp=dielectric_amplitudes(std::cos(radians(50)),1.5,1);
        const auto tir=reflection_mueller(std::cos(radians(50)),1.5,1);
        require(tir_amp.total_internal_reflection,"High-to-low index ray above critical angle is TIR");
        near(std::abs(tir_amp.rs),1,3e-16,"TIR s amplitude has unit magnitude");
        near(std::abs(tir_amp.rp),1,3e-16,"TIR p amplitude has unit magnitude");
        near(transmission_mueller(std::cos(radians(50)),1.5,1),{},0,"TIR has no propagating transmission");
        const auto elliptical=tir*Stokes{1,0,1,0};
        require(elliptical.v>0.5,"TIR relative s/p phase creates ellipticity with documented V sign");
        near(std::hypot(elliptical.q,elliptical.u,elliptical.v),1,5e-16,"TIR preserves complete polarization");
        near(tir*Stokes{1,0,0,0},{1,0,0,0},5e-16,"A lossless TIR does not polarize unpolarized input");
        // Published Fresnel-rhomb design cited in docs/polarization.md:
        // n=1.49661, incidence=51.782 degrees, two approximately 45-degree
        // relative phase shifts produce a quarter-wave retarder.
        const auto rhomb_bounce=reflection_mueller(std::cos(radians(51.782)),1.49661,1);
        const auto rhomb=rhomb_bounce*rhomb_bounce*Stokes{1,0,1,0};
        near(rhomb.v,1,2e-9,"Two TIR Fresnel-rhomb bounces produce circular polarization");
        near(rhomb.u,0,7e-5,"Fresnel rhomb has a quarter-wave net relative phase");

        const auto normal_r=reflection_mueller(1,1,1.5);
        Mueller normal_expected;
        normal_expected(0,0)=normal_expected(1,1)=0.04;
        normal_expected(2,2)=normal_expected(3,3)=-0.04;
        near(normal_r,normal_expected,2e-17,"Normal reflection has the required mirror handedness");
        near(normal_r*normal_r,0.0016*identity,2e-18,"Two normal reflections restore the Stokes frame handedness");
        near(reflection_mueller(0,1,1),{},0,"Equal-index grazing reflection vanishes");
        near(transmission_mueller(0,1,1),identity,0,"Equal-index grazing transmission is identity");
        near(reflection_mueller(0,1,1.5),identity,0,"Exact grazing reflection limit");

        Rng random(0x91d4027);
        double max_field_error=0, max_covariance_error=0;
        for (int fixture=0;fixture<160;++fixture) {
            const double theta=radians(fixture==0 ? 0 : (0.5+88*random.uniform()));
            const double ni=fixture%2 ? 1.5 : 1, nt=fixture%2 ? 1 : 1.5;
            const Vec3 rotation_axis=normalize(Vec3{random.uniform()+0.1,random.uniform()+0.2,random.uniform()+0.3});
            const double angle=2*pi*random.uniform();
            const Vec3 n=rotate({0,0,1},rotation_axis,angle);
            const Vec3 bi=rotate({std::sin(theta),0,-std::cos(theta)},rotation_axis,angle);
            for (const bool reflection:{true,false}) {
                Vec3 bo;
                if (reflection) bo=reflect(bi,n);
                else if (!refract(bi,n,ni,nt,bo)) continue;
                const auto matrix=interface_mueller(bi,bo,n,ni,nt,reflection);
                near(matrix(0,0),reflection ? fresnel_dielectric(std::cos(theta),ni,nt)
                                          : 1-fresnel_dielectric(std::cos(theta),ni,nt),
                     1e-13,"World interface M00 matches the backward scalar branching probability");
                for (int input=0;input<12;++input) {
                    const Complex first{2*random.uniform()-1,2*random.uniform()-1};
                    const Complex second{2*random.uniform()-1,2*random.uniform()-1};
                    const auto source=stokes_of(first,second);
                    const auto actual=matrix*source;
                    const auto expected=field_reference(bi,bo,n,ni,nt,reflection,first,second);
                    for (int component=0;component<4;++component)
                        max_field_error=std::max(max_field_error,std::abs(actual[component]-expected[component]));
                    near(actual,expected,3e-12,"Camera-backward Mueller mapping agrees with independent physical electric fields");
                    require(physical_stokes(actual,1e-11),"World-frame interface preserves a fully polarized physical state");
                }

                // Rotate the entire experiment, including the physical electric
                // reference axes, and account only for the deterministic world
                // frame changes. Observable results must be covariant.
                const Vec3 axis=normalize(Vec3{0.7,-0.2,0.9});
                const double a=1.37;
                const auto rotate_all=[&](Vec3 vector){return rotate(vector,axis,a);};
                const auto rotated_matrix=interface_mueller(rotate_all(bi),rotate_all(bo),rotate_all(n),ni,nt,reflection);
                const auto input_change=frame_rotation(-rotate_all(bo),rotate_all(stokes_basis(-bo)),stokes_basis(-rotate_all(bo)));
                const auto output_change=frame_rotation(-rotate_all(bi),rotate_all(stokes_basis(-bi)),stokes_basis(-rotate_all(bi)));
                const auto lhs=rotated_matrix*input_change;
                const auto rhs=output_change*matrix;
                for (std::size_t element=0;element<lhs.m.size();++element)
                    max_covariance_error=std::max(max_covariance_error,std::abs(lhs.m[element]-rhs.m[element]));
                near(lhs,rhs,1e-12,"Global scene rotation leaves polarization observables invariant");
                const auto change_back=frame_rotation(-rotate_all(bi),stokes_basis(-rotate_all(bi)),rotate_all(stokes_basis(-bi)));
                near(change_back*output_change,identity,1e-15,"World reference frame changes invert correctly");

                // In a lossless interface the forward and backward flux maps
                // use opposite ray directions but agree with physical reverse
                // propagation, including the transverse handedness convention.
                if (!reflection) {
                    const auto reverse_matrix=interface_mueller(-bo,-bi,-n,nt,ni,false);
                    const auto reverse_expected=field_reference(-bo,-bi,-n,nt,ni,false,Complex{0.3,0.4},Complex{-0.2,0.7});
                    near(reverse_matrix*stokes_of({0.3,0.4},{-0.2,0.7}),reverse_expected,2e-12,
                         "Reverse interface independently satisfies reciprocal physical transmission");
                }
            }
        }

        // Matrix order matters: source light encounters a polarizer before a
        // retarder; a camera path encounters them in the opposite sequence.
        const auto quarter=mueller_from_amplitudes(1,Complex{0,1});
        const auto polarizer=linear_polarizer(45);
        const auto physical_result=quarter*(polarizer*Stokes{1,0,0,0});
        Mueller camera_throughput=identity;
        camera_throughput=camera_throughput*quarter;
        camera_throughput=camera_throughput*polarizer;
        near(unpolarized_column(camera_throughput),physical_result,0,"Right-multiplied camera throughput follows physical propagation order");
        near(physical_result.v,-0.5,1e-16,"Ordered polarizer-retarder sequence gives circular output");
        near((polarizer*quarter*Stokes{1,0,0,0}).v,0,0,"Reversing noncommuting optical elements changes output");

        // Positive sums of path contributions must remain valid partially
        // polarized light; coherently adding fields across paths is not used.
        Stokes mixture{};
        for (int i=0;i<1000;++i) {
            const double angle=180*random.uniform();
            const auto rotation=stokes_rotation(radians(angle));
            const auto bounce=reflection_mueller(std::cos(radians(20+65*random.uniform())),1.5,1);
            const auto contribution=rotation*bounce*linear_polarizer(angle)*Stokes{random.uniform(),0,0,0};
            mixture+=contribution;
            require(physical_stokes(contribution,1e-12)&&physical_stokes(mixture,1e-12),
                    "Positive incoherent sums of paths preserve physical Stokes cone");
        }
        near(length(stokes_basis({1e300,1e300,1e300})),1,3e-16,"World basis safely normalizes large finite directions");
        near(length(stokes_basis({1e-320,0,0})),1,0,"World basis safely normalizes finite subnormal directions");
        near(reflection_mueller(1,1e300,1e-300)(0,0),1,0,"Normal-incidence limit for an extreme finite index ratio");
        near(reflection_mueller(0,1e-300,1e300)(0,0),1,0,"Grazing-incidence limit for an extreme finite index ratio");
        throws([]{(void)stokes_basis({});},"Reject zero propagation direction");
        throws([]{(void)stokes_basis({infinity,0,0});},"Reject nonfinite propagation direction");
        throws([]{(void)frame_rotation({0,0,1},{0,0,1},{1,0,0});},"Reject longitudinal reference axis");
        throws([]{(void)dielectric_amplitudes(1,0,1.5);},"Reject nonpositive refractive index");
        throws([]{(void)dielectric_amplitudes(infinity,1,1.5);},"Reject nonfinite incidence cosine");
        throws([]{(void)linear_polarizer(infinity);},"Reject nonfinite analyzer angle");
        throws([]{(void)interface_mueller({0,0,1},{0,0,-1},{0,0,1},1,1.5,true);},"Reject normal facing away from backward incident ray");
        throws([]{(void)interface_mueller({0,0,-1},{0,0,-1},{0,0,1},1,1.5,true);},"Reject reflected ray on wrong side");

        std::cout<<std::setprecision(8)<<"Polarization checks passed: "<<checks
                 <<"; max energy error="<<max_energy_error
                 <<"; scalar Fresnel error="<<max_scalar_error
                 <<"; reciprocity error="<<max_reciprocity_error
                 <<"; independent Jones error="<<max_field_error
                 <<"; rotation covariance error="<<max_covariance_error
                 <<"; Fresnel-rhomb V/I="<<rhomb.v/rhomb.i<<'\n';
        return 0;
    } catch (const std::exception& error) {
        std::cerr<<"Polarization test failure after "<<checks<<" checks: "<<error.what()<<'\n';
        return 1;
    }
}
