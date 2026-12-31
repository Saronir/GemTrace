#include "gemtrace/material.hpp"
#include <array>
#include <cmath>
#include <iostream>
#include <limits>
#include <set>
#include <stdexcept>
#include <string>

using namespace gemtrace;
namespace {
void require(bool value,const std::string& message) {
    if(!value) throw std::runtime_error(message);
}
void reference(const std::string& name,double ordinary,double extraordinary) {
    const auto material=make_material(name);
    // Decimal-arithmetic evaluations of the published coefficient tables,
    // rounded to double here. The test does not call the production formula.
    require(std::abs(material.ior_ordinary(550)-ordinary)<2e-14,name+" ordinary reference");
    require(std::abs(material.ior_extraordinary(550)-extraordinary)<2e-14,name+" extraordinary reference");
}
}
int main() {
    try {
        const auto names=material_names();
        require(names.size()==23 && std::set<std::string>(names.begin(),names.end()).size()==names.size(),"Material catalogue missing names or contains duplicates");
        const std::set<std::string> uniaxial{"sapphire","pink-sapphire","tourmaline","ruby","quartz","amethyst","citrine","smoky-quartz","calcite","moissanite","moissanite-6h","emerald","aquamarine","zircon"};
        for(const auto& name:names) {
            const auto m=make_material(name);
            require(m.name==name && !m.description.empty(),"Missing material metadata");
            require(m.is_uniaxial()==uniaxial.contains(name),name+" crystal support classification");
            for(int wavelength=380;wavelength<=780;++wavelength) {
                const double n=m.ior(wavelength),no=m.ior_ordinary(wavelength),ne=m.ior_extraordinary(wavelength),a=m.absorption(wavelength);
                require(std::isfinite(n)&&std::isfinite(no)&&std::isfinite(ne)&&n>=1&&no>=1&&ne>=1,name+" invalid visible index");
                require(std::isfinite(a)&&a>=0,name+" invalid visible absorption");
                if(!m.is_uniaxial()) require(no==n&&ne==n,name+" isotropic principal-index limit");
                if(name=="quartz"||name=="moissanite"||name=="moissanite-6h"||name=="zircon") require(ne>no,name+" expected positive model");
                if(m.is_pleochroic()||name=="calcite"||name=="sapphire"||name=="ruby"||name=="emerald"||name=="aquamarine") require(ne<no,name+" expected negative model");
                if(name=="quartz"||name=="calcite"||name=="moissanite"||name=="moissanite-6h"||name=="zircon") require(a==0,name+" clear-reference absorption");
            }
            for(double invalid:{379.,781.,std::numeric_limits<double>::infinity(),std::numeric_limits<double>::quiet_NaN()}) {
                bool a=false,b=false;
                try {(void)m.ior_ordinary(invalid);} catch(const std::out_of_range&) {a=true;}
                try {(void)m.ior_extraordinary(invalid);} catch(const std::out_of_range&) {b=true;}
                require(a&&b,name+" invalid principal-index wavelength accepted");
            }
        }
        // Powell table III, measured values, rounded to four places.
        const auto sic=make_material("moissanite-6h");
        require(std::abs(sic.ior(435.8)-2.7306)<.0006 &&
                std::abs(sic.ior_extraordinary(435.8)-2.7831)<.0009 &&
                std::abs(sic.ior(650.9)-2.6309)<.0006 &&
                std::abs(sic.ior_extraordinary(650.9)-2.6714)<.0009,
                "6H prism data disagrees with the selected model");
        reference("quartz",1.5459484481315818,1.5551082200196580);
        reference("calcite",1.6612745038471789,1.4874962565253184);
        reference("sapphire",1.7704463534923410,1.7623254676990849);
        reference("ruby",1.7704463534923410,1.7623254676990849);
        for(const auto& name:{"amethyst","citrine","smoky-quartz"}) {
            const auto m=make_material(name),q=make_material("quartz");
            require(m.ior(486.1)==q.ior(486.1)&&m.ior_extraordinary(656.3)==q.ior_extraordinary(656.3),std::string(name)+" quartz host index");
            require(m.absorption(550)>0,std::string(name)+" missing colour absorption");
        }
        require(make_material("fused-silica").ior(550)!=make_material("quartz").ior(550),"Fused silica confused with crystalline quartz");
        require(make_material("sapphire").ior(550)!=make_material("sapphire").ior_ordinary(550),"Legacy sapphire curve was replaced");
        std::cout<<"PASS 23 materials: full visible finite/passive coefficients, principal-index signs, support classification and domain rejection\n"
                 <<"PASS independent decimal reference values for quartz, calcite and paired sapphire/ruby\n"
                 <<"PASS quartz variants, fused-silica distinction and retained legacy sapphire index\n";
        return 0;
    } catch(const std::exception& error) {
        std::cerr<<"Materials test failed: "<<error.what()<<'\n';return 1;
    }
}
