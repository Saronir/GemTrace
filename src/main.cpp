#include "gemtrace/renderer.hpp"
#include "gemtrace/spectrum.hpp"
#include "gemtrace/hip_backend.hpp"
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>

namespace gt=gemtrace;
namespace {
std::string quote(const std::string& s) {
    std::ostringstream out;out<<'"';
    for(unsigned char c:s) {
        switch(c) {
            case '"': out<<"\\\"";break; case '\\':out<<"\\\\";break;
            case '\n':out<<"\\n";break;case '\r':out<<"\\r";break;case '\t':out<<"\\t";break;
            default: if(c<32) out<<"\\u"<<std::hex<<std::setw(4)<<std::setfill('0')<<static_cast<int>(c)<<std::dec;
                     else out<<static_cast<char>(c);
        }
    }
    out<<'"';return out.str();
}
struct Args {
    std::map<std::string,std::string> values;
    bool linear=false;
    Args(int argc,char** argv,int first) {
        const std::set<std::string> allowed={"cut","material","mesh","material-csv","output","width","height","spp","threads","max-depth","seed","yaw","elevation","fov","light","light-rotation","light-size","light-fill","light-softness","background","mode","exposure","absorption-scale","dispersion-scale","diameter","ratio","table","crown","pavilion","girdle","culet","corner","polarization","analyzer","source-polarizer","birefringence","optic-axis-yaw","optic-axis-elevation","illuminant","illuminant-csv","temperature","backend","precision","device","gpu-batch-spp"};
        for(int i=first;i<argc;++i) {
            std::string flag=argv[i];
            if(flag=="--linear") {linear=true;continue;}
            if(!flag.starts_with("--")||!allowed.contains(flag.substr(2))) throw std::invalid_argument("Unknown option: "+flag);
            if(i+1>=argc||std::string(argv[i+1]).starts_with("--")) throw std::invalid_argument("Missing value for "+flag);
            if(values.contains(flag.substr(2))) throw std::invalid_argument("Repeated option: "+flag);
            values[flag.substr(2)]=argv[++i];
        }
    }
    bool has(const std::string& k) const {return values.contains(k);}
    std::string text(const std::string& k,const std::string& fallback) const {
        const auto it=values.find(k);return it==values.end()?fallback:it->second;
    }
    double number(const std::string& k,double fallback) const {
        if(!has(k)) return fallback;
        std::size_t used=0;double v;
        try {v=std::stod(values.at(k),&used);} catch(...) {throw std::invalid_argument("Invalid number for --"+k);}
        if(used!=values.at(k).size()||!std::isfinite(v)) throw std::invalid_argument("Invalid finite number for --"+k);
        return v;
    }
    int integer(const std::string& k,int fallback) const {
        const double v=number(k,fallback);
        if(v!=std::floor(v)||v<std::numeric_limits<int>::min()||v>std::numeric_limits<int>::max()) throw std::invalid_argument("Invalid integer for --"+k);
        return static_cast<int>(v);
    }
    std::uint64_t seed() const {
        if(!has("seed"))return 42;
        const auto& s=values.at("seed");
        if(s.empty()||s.find_first_not_of("0123456789")!=std::string::npos) throw std::invalid_argument("Seed must be a nonnegative 64-bit integer");
        std::size_t n;const auto v=std::stoull(s,&n);
        if(n!=s.size()) throw std::invalid_argument("Invalid seed");
        return v;
    }
};
gt::CutParams cut_params(const Args& a) {
    const auto cut=a.text("cut","round");
    gt::CutParams p=gt::default_cut_parameters(cut);
    p.diameter_mm=a.number("diameter",p.diameter_mm);p.length_ratio=a.number("ratio",p.length_ratio);
    p.table_ratio=a.number("table",p.table_ratio);p.crown_angle_deg=a.number("crown",p.crown_angle_deg);
    p.pavilion_angle_deg=a.number("pavilion",p.pavilion_angle_deg);p.girdle_ratio=a.number("girdle",p.girdle_ratio);
    p.culet_ratio=a.number("culet",p.culet_ratio);p.corner_ratio=a.number("corner",p.corner_ratio);
    return p;
}
gt::RenderConfig render_config(const Args& a) {
    gt::RenderConfig c;
    c.width=a.integer("width",c.width);c.height=a.integer("height",c.height);c.spp=a.integer("spp",c.spp);
    c.threads=a.integer("threads",c.threads);c.max_depth=a.integer("max-depth",c.max_depth);c.seed=a.seed();
    c.yaw_deg=a.number("yaw",c.yaw_deg);c.elevation_deg=a.number("elevation",c.elevation_deg);
    c.fov_deg=a.number("fov",c.fov_deg);c.exposure=a.number("exposure",c.exposure);
    if(std::abs(c.exposure)>32)throw std::invalid_argument("Exposure must be within +/-32 stops");
    c.absorption_scale=a.number("absorption-scale",c.absorption_scale);c.dispersion_scale=a.number("dispersion-scale",c.dispersion_scale);
    c.light=a.text("light",c.light);c.background=a.text("background",c.background);c.mode=a.text("mode",c.mode);
    c.light_rotation_deg=a.number("light-rotation",c.light_rotation_deg);
    c.light_size=a.number("light-size",c.light_size);
    c.light_fill=a.number("light-fill",c.light_fill);
    if(std::abs(c.light_rotation_deg)>3600)throw std::invalid_argument("--light-rotation must be between -3600 and 3600 degrees");
    if(c.light_size<.25||c.light_size>4)throw std::invalid_argument("--light-size must be between 0.25 and 4");
    if(c.light_fill<0||c.light_fill>4)throw std::invalid_argument("--light-fill must be between 0 and 4");
    if(a.text("light-softness","auto")=="auto") c.light_softness=-1;
    else {
        c.light_softness=a.number("light-softness",-1);
        if(c.light_softness<0||c.light_softness>1)throw std::invalid_argument("--light-softness must be auto or a number between 0 and 1");
    }
    const auto polarization=a.text("polarization","on");
    if(polarization!="on"&&polarization!="off") throw std::invalid_argument("--polarization must be on or off");
    c.polarization=polarization=="on";
    c.analyzer_enabled=a.has("analyzer")&&a.text("analyzer","none")!="none";
    if(c.analyzer_enabled) c.analyzer_angle_deg=a.number("analyzer",0);
    c.source_polarizer_enabled=a.has("source-polarizer")&&a.text("source-polarizer","none")!="none";
    if(c.source_polarizer_enabled)c.source_polarizer_angle_deg=a.number("source-polarizer",0);
    c.birefringence=a.text("birefringence",c.birefringence);
    c.optic_axis_yaw_deg=a.number("optic-axis-yaw",c.optic_axis_yaw_deg);
    c.optic_axis_elevation_deg=a.number("optic-axis-elevation",c.optic_axis_elevation_deg);
    c.illuminant=a.text("illuminant",c.illuminant);
    c.illuminant_csv=a.text("illuminant-csv","");
    c.temperature_kelvin=a.number("temperature",c.temperature_kelvin);
    c.backend=a.text("backend",c.backend);
    c.precision=a.text("precision",c.precision);
    if(a.text("device","auto")!="auto") {
        c.device=a.integer("device",-1);
        if(c.device<0) throw std::invalid_argument("--device must be auto or a nonnegative device index");
    }
    c.gpu_batch_spp=a.integer("gpu-batch-spp",c.gpu_batch_spp);
    return c;
}
void help() {
    std::cout<<R"(GemTrace 0.5.1 — polarized spectral gemstone path tracer (C++20 + optional HIP)

Usage:
  gemtrace render [options]        Render PNG plus a reproducibility JSON sidecar
  gemtrace inspect [options]       Inspect geometry and optical properties
  gemtrace export [options]        Write a watertight faceted OBJ
  gemtrace spectrum [options]      Write material n(lambda), absorption CSV
  gemtrace materials              List optical material presets
  gemtrace illuminants            List spectral sources and reference whites
  gemtrace illuminant [options]    Export the selected source spectrum as CSV
  gemtrace devices [--output x.json]  Report CPU/HIP capabilities and GPU IDs

Geometry:
  --cut round|old-european|emerald|cushion|radiant|oval|pear|marquise|asscher|baguette|trillion
                    Default round; new cuts use their own documented proportions
  --diameter 6.5     Width in mm; --ratio 1.35 is length/width
  --table 0.58       Table/width ratio
  --crown 34.5      Crown angle in degrees; --pavilion 40.75
  --girdle 0.03     Girdle thickness/width; --culet 0.015
  --corner 0.22     Clipped-corner proportion for step/radiant outlines
  --mesh stone.obj  Import a closed, convex OBJ in mm instead of generating a cut

Material:
  --material diamond    See 'gemtrace materials'
  --material-csv x.csv  wavelength_nm,n,absorption_per_mm; must cover 380–780 nm
  --absorption-scale 1  Multiply volumetric absorption coefficients
  --dispersion-scale 1  Scale n(lambda)-n(550); 0 disables dispersion only
  --birefringence off|uniaxial  Experimental CPU geometric o/e transport; default off
  --optic-axis-yaw 0 --optic-axis-elevation 90  Fixed crystal axis, world degrees

Rendering:
  --width 640 --height 640 --spp 256 --threads 0 --seed 42
  --backend cpu|hip|auto              CPU default; HIP needs an optional build
  --precision auto|float|double       CPU always double; HIP auto selects float
  --device auto|N                     HIP device index; auto prefers discrete Navi 48
  --gpu-batch-spp 64                  Paths/pixel per launch; multiple of 8
  --yaw 25 --elevation 65 --fov 30      Camera orbit in degrees
  --light dark-field|soft-window|light-tent|stripboxes|studio|daylight|warm|office|uniform
                                      Directional environment; default studio
  --light-rotation 0                  Rotate sources about world +Y; -3600..3600 degrees
  --light-size 1                      Source size multiplier; 0.25..4
  --light-fill 1                      Ambient fill multiplier; 0..4
  --light-softness auto|0..1           Source edge feathering; auto uses preset default
  --illuminant auto|d65|d50|a|e|blackbody|office
  --illuminant-csv source.csv          wavelength_nm,relative_power
  --temperature 6500                  Temperature for blackbody source only
  --polarization on|off               Full Stokes transport; default on
  --analyzer none|DEGREES              Ideal camera polarizer; beauty mode only
  --source-polarizer none|DEGREES       Ideal illumination polarizer; loses half of unpolarized light
  --background dark|light             Lower-hemisphere environment brightness
  --exposure 0                        Display stops (PFM stays linear)
  --mode beauty|normals|pathlength|leakage|dolp|docp
  --max-depth 96                      Safety cap; truncations recorded in JSON
  --output renders/stone.png --linear  Also save unclipped linear sRGB PFM

Examples:
  gemtrace render --light soft-window --background light --spp 1024
  gemtrace render --cut emerald --material sapphire --output sapphire.png
  gemtrace render --cut radiant --material yellow-diamond --spp 1024
  gemtrace export --cut old-european --output old-european.obj
  python3 tools/viewer.py --binary build/gemtrace
  python3 tools/install.py            Install to ~/projects/dev/GemTrace
  make hip GPU_ARCH=gfx1201           Build AMD HIP executable in build-hip/
  python3 tools/viewer.py --binary build-hip/gemtrace

Official CIE observer and D65/D50/A spectra; office spectrum remains synthetic.
Coloured presets use illustrative absorption. Crystal mode requires a supported
uniaxial material, beauty mode, polarization on, and CPU double. It includes
geometric ordinary/extraordinary rays; bulk interference and pleochroism are omitted.
With birefringence off, anisotropic presets use their ordinary-index approximation.
HIP is an experimental backend. Validate and benchmark on your GPU; speedup is
not inferred from CPU-only tests. Use 'gemtrace devices' to inspect availability.
)";
}
void parent(const std::filesystem::path& p) {if(!p.parent_path().empty())std::filesystem::create_directories(p.parent_path());}
void report_json(const std::filesystem::path& path,const Args& a,const gt::Mesh& mesh,
                 const gt::Material& m,const gt::CutParams& p,const gt::RenderConfig& c,
                 const gt::RenderResult& r) {
    const auto ms=gt::inspect_mesh(mesh);const auto b=gt::bounds(mesh);const auto& s=r.stats;
    parent(path);std::ofstream out(path);out<<std::setprecision(12)<<std::boolalpha;
    out<<"{\n  \"version\": \"0.5.1\",\n  \"units\": \"mm, nm, mm^-1\",\n";
    out<<"  \"cut\": "<<quote(a.has("mesh")?"imported":a.text("cut","round"))<<",\n  \"mesh_input\": "<<quote(a.text("mesh",""))<<",\n";
    out<<"  \"material\": "<<quote(m.name)<<",\n  \"material_description\": "<<quote(m.description)<<",\n  \"material_csv\": "<<quote(a.text("material-csv",""))<<",\n";
    out<<"  \"geometry\": {\"vertices\": "<<ms.vertices<<", \"triangles\": "<<ms.triangles<<", \"facets\": "<<ms.facets
       <<", \"volume_mm3\": "<<ms.volume_mm3<<", \"nominal_carat_estimate\": ";
    if(m.density_g_cm3>0)out<<ms.volume_mm3*m.density_g_cm3/200;else out<<"null";
    out<<", \"width_mm\": "<<b.hi.x-b.lo.x<<", \"height_mm\": "<<b.hi.y-b.lo.y<<", \"length_mm\": "<<b.hi.z-b.lo.z
       <<", \"watertight\": "<<ms.watertight<<", \"convex\": "<<ms.convex<<"},\n";
    out<<"  \"cut_parameters\": {\"diameter_mm\": "<<p.diameter_mm<<", \"length_ratio\": "<<p.length_ratio<<", \"table_ratio\": "<<p.table_ratio
       <<", \"crown_angle_deg\": "<<p.crown_angle_deg<<", \"pavilion_angle_deg\": "<<p.pavilion_angle_deg<<", \"girdle_ratio\": "<<p.girdle_ratio
       <<", \"culet_ratio\": "<<p.culet_ratio<<", \"corner_ratio\": "<<p.corner_ratio<<"},\n";
    out<<"  \"render\": {\"width\": "<<c.width<<", \"height\": "<<c.height<<", \"spp\": "<<c.spp<<", \"threads\": "<<s.threads<<", \"seed\": "<<c.seed
       <<", \"max_depth\": "<<c.max_depth<<", \"yaw\": "<<c.yaw_deg<<", \"elevation\": "<<c.elevation_deg<<", \"fov\": "<<c.fov_deg<<", \"exposure\": "<<c.exposure
       <<", \"mode\": "<<quote(c.mode)<<", \"light\": "<<quote(c.light)<<", \"background\": "<<quote(c.background)
       <<", \"light_rotation_deg\": "<<c.light_rotation_deg<<", \"light_size\": "<<c.light_size
       <<", \"light_fill\": "<<c.light_fill<<", \"light_softness\": ";
    if(c.light_softness<0)out<<quote("auto");else out<<c.light_softness;
    out<<", \"absorption_scale\": "<<c.absorption_scale<<", \"dispersion_scale\": "<<c.dispersion_scale
       <<", \"polarization\": "<<quote(c.polarization?"on":"off")<<", \"analyzer\": ";
    if(c.analyzer_enabled)out<<c.analyzer_angle_deg;else out<<"null";
    out<<", \"source_polarizer\": ";
    if(c.source_polarizer_enabled)out<<c.source_polarizer_angle_deg;else out<<"null";
    out<<", \"birefringence\": "<<quote(c.birefringence)
       <<", \"optic_axis_yaw_deg\": "<<c.optic_axis_yaw_deg
       <<", \"optic_axis_elevation_deg\": "<<c.optic_axis_elevation_deg;
    out<<", \"illuminant\": "<<quote(r.illuminant_name)<<", \"temperature\": "<<c.temperature_kelvin
       <<", \"backend\": "<<quote(r.backend)<<", \"backend_requested\": "<<quote(c.backend)
       <<", \"precision\": "<<quote(r.precision)<<", \"precision_requested\": "<<quote(c.precision)
       <<", \"device\": "<<r.device_id<<", \"gpu_batch_spp\": "<<c.gpu_batch_spp<<"},\n";
    out<<"  \"compute\": {\"backend\": "<<quote(r.backend)<<", \"precision\": "<<quote(r.precision)
       <<", \"device_id\": "<<r.device_id<<", \"device_name\": "<<quote(r.device_name)
       <<", \"device_architecture\": "<<quote(r.device_architecture)<<", \"message\": "<<quote(r.backend_message)<<"},\n";
    out<<"  \"illumination\": {\"requested\": "<<quote(c.illuminant)<<", \"description\": "<<quote(r.illuminant_description)
       <<", \"source_csv\": "<<quote(c.illuminant_csv)<<", \"source_white_xyz\": ["<<r.illuminant_white_xyz.x<<", "<<r.illuminant_white_xyz.y<<", "<<r.illuminant_white_xyz.z
       <<"], \"normalization\": \"equal photopic Y over 380-780 nm\"},\n";
    out<<"  \"observer\": {\"name\": \"CIE 1931 2 degree\", \"data\": \"official CIE 1 nm table\", \"wavelength_range_nm\": [380,780]},\n";
    out<<"  \"crystal\": {\"uniaxial_supported\": "<<m.is_uniaxial()
       <<", \"transport\": "<<quote(c.birefringence=="uniaxial"?"incoherent uniaxial geometric optics":"isotropic")
       <<", \"n_legacy_550_nm\": "<<m.ior(550)<<", \"n_o_crystal_550_nm\": "<<m.ior_ordinary(550)
       <<", \"n_e_crystal_550_nm\": "<<m.ior_extraordinary(550)<<"},\n";
    out<<"  \"statistics\": {\"seconds\": "<<s.seconds<<", \"paths\": "<<s.paths<<", \"primary_hits\": "<<s.primary_hits<<", \"surface_hits\": "<<s.surface_hits
       <<", \"tir_events\": "<<s.tir_events<<", \"escaped\": "<<s.escaped<<", \"roulette_terminated\": "<<s.roulette_terminated
       <<", \"depth_terminated\": "<<s.depth_terminated<<", \"absorbed_underflow\": "<<s.absorbed<<", \"medium_errors\": "<<s.medium_errors
       <<", \"crystal_ordinary_segments\": "<<s.crystal_ordinary_segments
       <<", \"crystal_extraordinary_segments\": "<<s.crystal_extraordinary_segments
       <<", \"crystal_mode_conversions\": "<<s.crystal_mode_conversions<<"},\n";
    out<<"  \"display\": {\"encoding\": \"sRGB\", \"tone_mapping\": "<<quote(c.mode=="beauty"?"luminance Reinhard":"none")
       <<", \"white_balance\": \"fixed D65 conversion, no chromatic adaptation\", \"linear_pfm\": "<<a.linear<<"},\n";
    out<<"  \"model_notes\": [\"Idealized cut geometry, not a grading or manufacturing model\", \"Colored presets use illustrative absorption spectra\", \"One convex homogeneous polished solid in air\", "
       <<quote(c.birefringence=="uniaxial"?"Incoherent uniaxial o/e transport; no bulk interference, optical activity or pleochroism":"Isotropic transport; anisotropic presets use ordinary-index approximations")
       <<", \"Finite depth cap can truncate paths; see statistics\"]\n}\n";
    if(!out)throw std::runtime_error("Could not write JSON report");
}
} // namespace
int main(int argc,char** argv) {
    try {
        if(argc<2||std::string(argv[1])=="--help"||std::string(argv[1])=="help") {help();return 0;}
        const std::string command=argv[1];
        if(command=="--version") {std::cout<<"GemTrace 0.5.1\n";return 0;}
        if(command!="render"&&command!="inspect"&&command!="export"&&command!="spectrum"&&command!="materials"&&command!="illuminant"&&command!="illuminants"&&command!="devices")throw std::invalid_argument("Unknown command: "+command);
        if(argc==3&&std::string(argv[2])=="--help"){help();return 0;}
        const Args a(argc,argv,2);
        if(command=="devices") {
            const bool compiled=gt::hip_backend_compiled();
            std::vector<gt::HipDeviceInfo> devices;
            std::string error;
            if(compiled) try {devices=gt::hip_devices();} catch(const std::exception& e) {error=e.what();}
            std::cout<<"CPU reference: available (double precision)\nHIP backend: "<<(compiled?"compiled":"not compiled")<<'\n';
            if(!error.empty()) std::cout<<"HIP runtime: "<<error<<'\n';
            if(compiled&&devices.empty()&&error.empty())std::cout<<"No HIP devices detected\n";
            for(const auto& d:devices)std::cout<<"  ["<<d.id<<"] "<<d.name<<" | "<<d.architecture<<" | "
                <<std::fixed<<std::setprecision(2)<<d.total_memory_bytes/(1024.0*1024*1024)<<" GiB | PCI "<<d.pci_bus_id
                <<(d.integrated?" | integrated":" | discrete")<<'\n';
            if(a.has("output")) {
                const std::filesystem::path path=a.text("output","");parent(path);
                std::ofstream out(path);
                out<<"{\n  \"version\": \"0.5.1\",\n  \"cpu_available\": true,\n  \"hip_compiled\": "<<(compiled?"true":"false")
                   <<",\n  \"hip_runtime_error\": "<<quote(error)<<",\n  \"devices\": [";
                for(std::size_t i=0;i<devices.size();++i) {
                    const auto& d=devices[i];
                    if(i)out<<',';
                    out<<"\n    {\"id\": "<<d.id<<", \"name\": "<<quote(d.name)<<", \"architecture\": "<<quote(d.architecture)
                       <<", \"pci_bus_id\": "<<quote(d.pci_bus_id)<<", \"memory_bytes\": "<<d.total_memory_bytes
                       <<", \"integrated\": "<<(d.integrated?"true":"false")<<'}';
                }
                out<<"\n  ]\n}\n";
                if(!out)throw std::runtime_error("Could not write device report");
            }
            return 0;
        }
        if(command=="illuminants") {
            std::cout<<"Source       Reference white XYZ (Y=1; visible band 380-780 nm)\n";
            for(const auto& name:gt::illuminant_names()) {
                const auto source=gt::make_illuminant(name);
                const auto xyz=gt::source_white_xyz(source);
                std::cout<<std::left<<std::setw(13)<<name<<std::setprecision(9)<<xyz.x<<", "<<xyz.y<<", "<<xyz.z<<'\n';
            }
            return 0;
        }
        if(command=="illuminant") {
            const auto source=gt::illuminant_for_config(render_config(a));
            const auto path=a.text("output","illuminant.csv");parent(path);std::ofstream out(path);
            out<<"wavelength_nm,relative_power\n"<<std::setprecision(std::numeric_limits<double>::max_digits10);
            if(a.has("illuminant-csv")) {
                // Preserve original knots, including lines between integer nm.
                for(const auto& sample:source.samples)
                    out<<sample.wavelength_nm<<','<<sample.relative_power<<'\n';
            } else {
                for(int w=380;w<=780;++w)out<<w<<','<<source.relative_power(w)<<'\n';
            }
            if(!out)throw std::runtime_error("Could not write source spectrum CSV");
            std::cout<<"Saved "<<path<<" ("<<source.name<<")\n";return 0;
        }
        if(command=="materials") {
            std::cout<<"Material              n legacy     n_o crystal   n_e crystal   uniaxial  absorption(550 nm), mm^-1\n";
            for(const auto& name:gt::material_names()) {
                const auto m=gt::make_material(name);
                std::cout<<std::left<<std::setw(22)<<name<<std::setw(13)<<std::setprecision(7)<<m.ior(550)
                    <<std::setw(14)<<m.ior_ordinary(550)<<std::setw(14)<<m.ior_extraordinary(550)
                    <<std::setw(10)<<(m.is_uniaxial()?"yes":"no")<<m.absorption(550)<<'\n';
            }
            return 0;
        }
        if(a.has("mesh")&&(a.has("cut")||a.has("diameter")||a.has("ratio")||a.has("table")||a.has("crown")||a.has("pavilion")||a.has("girdle")||a.has("culet")||a.has("corner"))) throw std::invalid_argument("Mesh import uses OBJ coordinates directly; do not combine with procedural cut parameters");
        if(a.has("material")&&a.has("material-csv"))throw std::invalid_argument("Choose --material or --material-csv");
        const auto material=a.has("material-csv")?gt::load_material_csv(a.text("material-csv","")):gt::make_material(a.text("material","diamond"));
        if(command=="spectrum") {
            const auto mode=a.text("birefringence","off");
            if(mode!="off"&&mode!="uniaxial") throw std::invalid_argument("--birefringence must be off or uniaxial");
            if(mode=="uniaxial"&&!material.is_uniaxial()) throw std::invalid_argument("Material has no uniaxial principal-index pair");
            const auto path=a.text("output","material.csv");parent(path);std::ofstream out(path);
            out<<(mode=="uniaxial"?"wavelength_nm,n_o,n_e,absorption_per_mm\n":"wavelength_nm,n,absorption_per_mm\n")<<std::setprecision(12);
            for(int w=380;w<=780;++w) {
                out<<w<<',';
                if(mode=="uniaxial")out<<material.ior_ordinary(w)<<','<<material.ior_extraordinary(w);
                else out<<material.ior(w);
                out<<','<<material.absorption(w)<<'\n';
            }
            if(!out)throw std::runtime_error("Could not write material CSV");
            std::cout<<"Saved "<<path<<'\n';return 0;
        }
        const auto parameters=cut_params(a);
        const auto mesh=a.has("mesh")?gt::load_obj(a.text("mesh","")):gt::make_cut(a.text("cut","round"),parameters);
        gt::validate_mesh(mesh);
        const auto ms=gt::inspect_mesh(mesh);
        if(command=="export") {
            const auto path=a.text("output","stone.obj");parent(path);gt::save_obj(mesh,path);std::cout<<"Saved "<<path<<'\n';return 0;
        }
        if(command=="inspect") {
            const auto bb=gt::bounds(mesh);
            std::cout<<mesh.name<<": "<<ms.vertices<<" vertices, "<<ms.triangles<<" triangles, "<<ms.facets<<" facets\n";
            std::cout<<"Dimensions (width, height, length): "<<bb.hi.x-bb.lo.x<<", "<<bb.hi.y-bb.lo.y<<", "<<bb.hi.z-bb.lo.z<<" mm\n";
            std::cout<<"Volume: "<<ms.volume_mm3<<" mm^3; nominal mass estimate: ";
            if(material.density_g_cm3>0)std::cout<<ms.volume_mm3*material.density_g_cm3/200<<" ct\n";else std::cout<<"unknown density\n";
            std::cout<<"Closed, consistently oriented, convex: yes\nMaterial: "<<material.description<<"\n";
            for(double w:{400.,486.1,550.,589.3,656.3,700.})std::cout<<w<<" nm: n="<<material.ior(w)<<", absorption="<<material.absorption(w)<<" mm^-1\n";
            return 0;
        }
        const auto config=render_config(a);
        const std::filesystem::path output=a.text("output","renders/stone.png");
        if(output.extension()!=".png")throw std::invalid_argument("--output must end in .png for rendering");
        // Validate/create destination before doing an expensive render.
        parent(output);
        std::cout<<"GemTrace: "<<mesh.name<<", "<<material.name<<", "<<config.width<<'x'<<config.height<<", "<<config.spp<<" spectral paths/pixel; backend="<<config.backend<<'\n'<<std::flush;
        auto result=gt::render(mesh,material,config,[](int p){std::cout<<"progress="<<p<<'\n'<<std::flush;});
        if(result.stats.medium_errors)throw std::runtime_error("Geometry/medium consistency failure: "+std::to_string(result.stats.medium_errors)+" paths; no image saved");
        gt::write_png(output.string(),result,config.exposure,config.mode=="beauty");
        auto json=output;json.replace_extension(".json");report_json(json,a,mesh,material,parameters,config,result);
        if(a.linear) {auto pfm=output;pfm.replace_extension(".pfm");gt::write_pfm(pfm.string(),result);}
        std::cout<<std::fixed<<std::setprecision(3)<<"Saved "<<output.string()<<" in "<<result.stats.seconds<<" s using "<<result.backend<<" ("<<result.precision<<")";
        if(result.backend=="cpu") std::cout<<", "<<result.stats.threads<<" CPU threads";
        else std::cout<<", device "<<result.device_id<<": "<<result.device_name;
        std::cout<<'\n';
        if(!result.backend_message.empty())std::cout<<result.backend_message<<'\n';
        std::cout<<"Paths: "<<result.stats.paths<<"; TIR events: "<<result.stats.tir_events<<"; depth cap: "<<result.stats.depth_terminated<<"; medium errors: "<<result.stats.medium_errors<<'\n';
        return 0;
    } catch(const std::exception& e) {std::cerr<<"GemTrace error: "<<e.what()<<'\n';return 1;}
}
