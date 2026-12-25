#include "gemtrace/hip_backend.hpp"
#include <bit>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <string>

using namespace gemtrace;
namespace {
void require(bool ok,const char* text) { if(!ok) throw std::runtime_error(text); }
template<class F> void rejects(F&& fn,const char* text) {
    bool rejected=false;
    try {fn();} catch(const std::exception&) {rejected=true;}
    require(rejected,text);
}
bool identical(const RenderResult& a,const RenderResult& b) {
    if(a.linear_rgb.size()!=b.linear_rgb.size())return false;
    for(std::size_t i=0;i<a.linear_rgb.size();++i)for(int k=0;k<3;++k)
        if(std::bit_cast<std::uint64_t>(a.linear_rgb[i][k])!=std::bit_cast<std::uint64_t>(b.linear_rgb[i][k]))return false;
    return true;
}
}
int main() {
    try {
        const auto mesh=make_cut("round",CutParams{});
        const auto material=make_material("diamond");
        RenderConfig c;c.width=8;c.height=8;c.spp=32;c.threads=2;c.light="uniform";
        const auto reference=render_cpu(mesh,material,c);
        const auto dispatched=render(mesh,material,c);
        require(identical(reference,dispatched),"CPU dispatch changes the reference image");
        require(dispatched.backend=="cpu"&&dispatched.precision=="double"&&dispatched.device_id==-1,"Incorrect CPU metadata");
        auto bad=c;bad.backend="unknown";rejects([&]{render(mesh,material,bad);},"Unknown backend accepted");
        bad=c;bad.precision="half";rejects([&]{render(mesh,material,bad);},"Unknown precision accepted");
        bad=c;bad.precision="float";rejects([&]{render(mesh,material,bad);},"CPU silently accepted float precision");
        for(int batch:{0,7,9,4097}) {
            bad=c;bad.gpu_batch_spp=batch;rejects([&]{render(mesh,material,bad);},"Invalid GPU batch accepted");
        }
        bad=c;bad.device=-2;rejects([&]{render(mesh,material,bad);},"Invalid device accepted");
        auto crystal_config=c;
        crystal_config.birefringence="uniaxial";
        crystal_config.optic_axis_yaw_deg=37;
        crystal_config.optic_axis_elevation_deg=24;
        const auto calcite=make_material("calcite");
        const auto crystal_direct=render_crystal_cpu(mesh,calcite,crystal_config);
        const auto crystal_cpu=render_cpu(mesh,calcite,crystal_config);
        crystal_config.backend="auto";
        const auto crystal_auto=render(mesh,calcite,crystal_config);
        require(identical(crystal_direct,crystal_cpu)&&identical(crystal_direct,crystal_auto),
                "Crystal dispatcher changed the CPU reference film");
        require(crystal_auto.backend=="cpu"&&crystal_auto.precision=="double"&&
                crystal_auto.device_id==-1&&!crystal_auto.backend_message.empty(),
                "Crystal automatic CPU selection is not reported");
        require(crystal_auto.stats.medium_errors==0&&crystal_auto.stats.depth_terminated==0&&
                crystal_auto.stats.crystal_ordinary_segments>0&&crystal_auto.stats.crystal_extraordinary_segments>0,
                "Dispatched crystal fixture did not exercise both modes correctly");
        rejects([&]{render(mesh,material,crystal_config);},"Isotropic material accepted crystal transport");
        rejects([&]{render_crystal_cpu(mesh,material,crystal_config);},"Direct crystal entry accepted an isotropic material");
        auto invalid_crystal=crystal_config;
        invalid_crystal.backend="hip";
        rejects([&]{render(mesh,calcite,invalid_crystal);},"Explicit crystal HIP request silently used CPU");
        invalid_crystal=crystal_config;invalid_crystal.precision="float";
        rejects([&]{render(mesh,calcite,invalid_crystal);},"Crystal float request silently used double");
        invalid_crystal=crystal_config;invalid_crystal.device=0;
        rejects([&]{render(mesh,calcite,invalid_crystal);},"Crystal explicit GPU device silently used CPU");
        invalid_crystal=crystal_config;invalid_crystal.mode="dolp";
        rejects([&]{render(mesh,calcite,invalid_crystal);},"Unsupported crystal diagnostic was accepted");
        invalid_crystal=crystal_config;invalid_crystal.polarization=false;
        rejects([&]{render(mesh,calcite,invalid_crystal);},"Unpolarized crystal transport was accepted");
        invalid_crystal=crystal_config;invalid_crystal.optic_axis_elevation_deg=91;
        rejects([&]{render(mesh,calcite,invalid_crystal);},"Invalid crystal axis was accepted");
        invalid_crystal=crystal_config;invalid_crystal.birefringence="biaxial";
        rejects([&]{render(mesh,calcite,invalid_crystal);},"Unsupported biaxial transport was accepted");
        std::cout<<"PASS experimental crystal dispatch, paired-index validation and explicit CPU constraints\n";
        bool available=false;
        if(hip_backend_compiled())try{available=!hip_devices().empty();}catch(const std::exception&){}
        if(!available) {
            c.backend="auto";
            const auto automatic=render(mesh,material,c);
            require(identical(reference,automatic),"Unavailable HIP changed automatic CPU fallback");
            require(automatic.backend=="cpu"&&!automatic.backend_message.empty(),"Automatic fallback is not disclosed");
            c.device=0;rejects([&]{render(mesh,material,c);},"Explicit unavailable GPU silently fell back");
            c.device=-1;c.backend="hip";rejects([&]{render(mesh,material,c);},"Explicit HIP request silently fell back");
        }
        if(!hip_backend_compiled())require(hip_devices().empty(),"CPU-only build fabricated GPU devices");
        std::cout<<"PASS backend dispatch, precision/device/batch validation and explicit availability reporting\n";
        std::cout<<"HIP compiled: "<<(hip_backend_compiled()?"yes":"no")<<"; devices available: "<<(available?"yes":"no")<<'\n';
        return 0;
    } catch(const std::exception& e) { std::cerr<<"Backend test failed: "<<e.what()<<'\n';return 1; }
}
