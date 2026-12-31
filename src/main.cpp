#include "gemtrace/literature.hpp"
#include "gemtrace/optimizer.hpp"
#include "gemtrace/renderer.hpp"
#include "gemtrace/lighting.hpp"
#include "gemtrace/spectrum.hpp"
#include "gemtrace/hip_backend.hpp"
#include "camera.hpp"
#include "probe.hpp"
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
        std::set<std::string> allowed={"cut","material","mesh","material-csv","output","width","height","spp","threads","max-depth","seed","yaw","elevation","fov","light","light-rotation","light-size","light-fill","light-softness","background","mode","exposure","absorption-scale","dispersion-scale","diameter","ratio","table","crown","pavilion","girdle","culet","lower-half","corner","polarization","analyzer","source-polarizer","birefringence","optic-axis-yaw","optic-axis-elevation","illuminant","illuminant-csv","temperature","backend","precision","device","gpu-batch-spp"};
        const std::string command=argv[1];
        if(command=="literature") {
            allowed={"cut","material","output","width","threads","seed","yaw","diameter","table","crown",
                     "pavilion","girdle","culet","lower-half","star","samples","tilt","frames","axes",
                     "profile","method","images","spread-model","spots","pupil-samples","lens-mm","lower-reference","camera-grid","camera-nm","hood"};
        }
        if(command=="spectrum") allowed.insert("wavelengths");
        if(command=="render"||command=="analyze")
            allowed.insert({"packet-size","pixel-sampler","wave-sampler","box-width","box-height","box-power","box-balance","roulette"});
        if(command=="render") allowed.insert({"zoning","silk","camera-distance","shutter-elevations"});
#ifdef GEMTRACE_HIPRT_BENCH
        if(command=="render") allowed.insert({"hip-film","traversal","warmup"});
#endif
        if(command=="render"||command=="analyze"||command=="optimize")
            allowed.insert("pleochroism");
        if(command=="direction") allowed={"cut","material","diameter","table","crown","pavilion",
            "girdle","culet","lower-half","yaw","elevation","fov","density","phase-x","phase-y","probe-nm","transport"};
        if(command=="analyze"||command=="optimize")allowed.insert("detector-fwhm");
        if(command=="analyze")allowed.insert({"detector-pitch","influence"});
        if(command=="maps") {
            allowed={"cut","material","mesh","material-csv","output","width","height","threads",
                     "max-depth","yaw","elevation","fov","absorption-scale","dispersion-scale",
                     "diameter","ratio","table","crown","pavilion","girdle","culet","lower-half","corner",
                     "probe-grid","probe-nm","fluorescence","visible-extinction","backend","precision"};
        }
        if(command=="render"||command=="analyze"||command=="optimize")
            allowed.insert({"observer","observer-opacity","fluorescence","uv-power","visible-scale","n3-absorption","uv-loss",
                            "visible-extinction","quantum-yield","quenching"});
        if(std::string(argv[1])=="optimize")
            allowed.insert({"min-wlr","min-dispersion","risk","limit-scope","previews","table-span","crown-span","pavilion-span","culet-span","lower-half-span","max-extinction","max-window","steps","confirm","objective","weights","min-carat","max-depth-mm","min-return","max-contrast-loss"});
        if(std::string(argv[1])=="analyze"||std::string(argv[1])=="optimize") allowed.insert({"wlr-samples","dispersion-width","probe-nm","probe-grid","tilt","turn","frames","axes","lights"});
        if(command=="analyze")allowed.insert({"signals","wavelength-seed","optics","tolerance-angle","tolerance-ratio"});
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
    std::uint64_t seed(const std::string& key="seed") const {
        if(!has(key))return 42;
        const auto& s=values.at(key);
        if(s.empty()||s.find_first_not_of("0123456789")!=std::string::npos) throw std::invalid_argument("Seed must be a nonnegative 64-bit integer");
        std::size_t n;const auto v=std::stoull(s,&n);
        if(n!=s.size()) throw std::invalid_argument("Invalid seed");
        return v;
    }
};
gt::CutParams cut_params(const Args& a,const std::string& profile="native") {
    const auto cut=a.text("cut","round");
    gt::CutParams p=gt::default_cut_parameters(cut);
    if(profile=="gia" || profile=="sasian") {
        bool gia=profile=="gia";
        p.table_ratio=gia?.56:.53; p.crown_angle_deg=gia?34.:34.5;
        p.pavilion_angle_deg=gia?40.5:40.7;
        p.lower_half_ratio=gia?.75:.80; p.culet_ratio=gia?.005:0.;
    }
    p.diameter_mm=a.number("diameter",p.diameter_mm);p.length_ratio=a.number("ratio",p.length_ratio);
    p.table_ratio=a.number("table",p.table_ratio);p.crown_angle_deg=a.number("crown",p.crown_angle_deg);
    p.pavilion_angle_deg=a.number("pavilion",p.pavilion_angle_deg);p.girdle_ratio=a.number("girdle",p.girdle_ratio);
    p.culet_ratio=a.number("culet",p.culet_ratio);p.corner_ratio=a.number("corner",p.corner_ratio);
    if(a.has("lower-half"))p.lower_half_ratio=a.number("lower-half",0);
    return p;
}
gt::RenderConfig render_config(const Args& a,bool polarized_material=false) {
    gt::RenderConfig c;
    c.width=a.integer("width",c.width);c.height=a.integer("height",c.height);c.spp=a.integer("spp",c.spp);
    c.threads=a.integer("threads",c.threads);c.max_depth=a.integer("max-depth",c.max_depth);c.seed=a.seed();
    c.packet_size=a.integer("packet-size",8);
    c.pixel_sampler=a.text("pixel-sampler","iid");
    c.wave_sampler=a.text("wave-sampler","packet");
    const auto roulette=a.text("roulette","standard");
    if(roulette!="standard" && roulette!="keep-tir")
        throw std::invalid_argument("--roulette must be standard or keep-tir");
    c.keep_tir=roulette=="keep-tir";
    const auto influence=a.text("influence","off");
    if(influence!="on" && influence!="off")
        throw std::invalid_argument("--influence must be on or off");
    c.influence=influence=="on";
    c.box_width=a.number("box-width",1);
    c.box_height=a.number("box-height",1);
    c.box_balance=a.number("box-balance",1);
    c.box_power=a.text("box-power","native");
    if(a.has("wavelength-seed"))c.wavelength_seed=a.seed("wavelength-seed");
    c.yaw_deg=a.number("yaw",c.yaw_deg);c.elevation_deg=a.number("elevation",c.elevation_deg);
    c.camera_distance_mm=a.number("camera-distance",0);
    c.fov_deg=a.number("fov",c.fov_deg);c.exposure=a.number("exposure",c.exposure);
    if(std::abs(c.exposure)>32)throw std::invalid_argument("Exposure must be within +/-32 stops");
    c.absorption_scale=a.number("absorption-scale",c.absorption_scale);c.dispersion_scale=a.number("dispersion-scale",c.dispersion_scale);
    auto& fl=c.fluorescence;
    fl.model=a.text("fluorescence",fl.model);
    fl.uv_power=a.number("uv-power",fl.uv_power);
    fl.visible_scale=a.number("visible-scale",fl.visible_scale);
    fl.n3_absorption=a.number("n3-absorption",fl.n3_absorption);
    fl.uv_loss=a.number("uv-loss",fl.uv_loss);
    fl.visible_extinction=a.number("visible-extinction",fl.visible_extinction);
    fl.quantum_yield=a.number("quantum-yield",fl.quantum_yield);
    fl.quenching=a.number("quenching",fl.quenching);
    c.light=a.text("light",c.light);c.background=a.text("background",c.background);c.mode=a.text("mode",c.mode);
    c.observer_deg=a.number("observer",0);c.observer_opacity=a.number("observer-opacity",1);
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
    c.birefringence=a.text("birefringence",polarized_material?"uniaxial":"off");
    const auto zoning=a.text("zoning","off");
    if(zoning!="off" && zoning!="trans") throw std::invalid_argument("--zoning must be off or trans");
    c.trans_zoning=zoning=="trans";
    c.silk=a.number("silk",0);
    c.pleochroism=a.text("pleochroism","auto");
    if(c.pleochroism=="on" && !polarized_material)
        throw std::invalid_argument("Choose --material pink-sapphire or tourmaline for pleochroism");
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
std::vector<double> shutter_elevations(const Args& a) {
    std::vector<double> angles;
    if(!a.has("shutter-elevations")) return angles;
    const auto s=a.text("shutter-elevations","");
    if(s.empty()||s.back()==',') throw std::invalid_argument("Empty shutter elevation");
    std::istringstream stream(s);
    for(std::string token;std::getline(stream,token,',');) {
        std::size_t used=0;
        double value;
        try { value=std::stod(token,&used); }
        catch(...) {throw std::invalid_argument("Invalid shutter elevation");}
        if(used!=token.size()||!std::isfinite(value)||angles.size()==64)
            throw std::invalid_argument("Use 1..64 finite shutter elevations");
        angles.push_back(value);
    }
    return angles;
}
void help() {
#ifdef GEMTRACE_HIPRT_BENCH
    std::cout<<"Experimental HIP RT build: render --hip-film ANGLES --traversal software|hiprt --warmup N --output NEW_DIR\n";
#endif
    std::cout<<R"(GemTrace 0.30.0 — polarized spectral gemstone path tracer (C++20 + optional HIP)

Usage:
  gemtrace render [options]        Render PNG plus a reproducibility JSON sidecar
    --camera-distance MM           Lock orbit radius (0 auto-fits each view)
    --shutter-elevations A,B,...   Integrate passive beauty in linear light, splitting total spp
    For synchronized MP4 loops run python3 tools/film.py --help
  gemtrace analyze [options]       Measure spectral performance and angular return
    --wavelength-seed N            Isolate wavelength jitter on CPU double
    --signals on                   Save per-pane interior XYZ pairs to -signals.csv
    --detector-fwhm 0              Gaussian PSF in arcmin, also supported by optimize
    --detector-pitch ARCMIN        Central pixel angle, replaces --fov in analyze
  gemtrace direction --cut round --density 384 --phase-x 0.5 --phase-y 0.5
    CPU grid with --transport window (default) or full (energy and return).
    Phases in [0,1), density 4..8192, JSON on stdout.
  gemtrace maps [options]          Trace single-view return, window, ASET and trans pride maps
  gemtrace literature [options]    Reconstruct GIA WLR, DCLR proxy and Sasian primary maps
    --profile gia|sasian|native    Paper references (64 girdle facets) or current round/OEC
    --method all|wlr|dclr|sasian|camera   Default all (original three protocols)
    --camera-grid 2 --camera-nm 550 --hood 15   Face-up only, grid per axis, lens half-angle in degrees
    --star 0.50 --samples 131072   Paper star fraction, WLR paths (multiple of 8)
    --frames 7 --axes 1 --tilt 15  Signed tilt series (default 1 face-up view)
    --lower-reference center|vertex     GIA or Sasian lower-half denominator (default center)
    --spread-model figure|index|legacy   Fig. 19 fit, index ratio, or direct endpoints
    --pupil-samples 4..256 --lens-mm 50   Optional face-up pinhole series, f/10..40, up to 144 px
    --spots on|off          Save 2920 K peak flare positions on a 203 mm hemisphere (DCLR)
    --width 144 --images on|off --output study.json
  gemtrace optimize [options]      Search a bounded cut grid and confirm finalists
  gemtrace inspect [options]       Inspect geometry and optical properties
  gemtrace export --output cut.svg   Facet diagram, plane CSV and OBJ in millimetres
  gemtrace export [options]        Write a watertight faceted OBJ
  gemtrace spectrum [options]      Write material n(lambda), absorption CSV
    --wavelengths 435.8,589,650.9   Optional exact lines in nm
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
  --lower-half F    Projected lower half length (0.25..0.90), OEC 0.54, other brilliants 0.70
  --corner 0.22     Clipped-corner proportion for step/radiant outlines
  --mesh stone.obj  Import a closed, convex OBJ in mm instead of generating a cut

Material:
  --material diamond    See 'gemtrace materials'
  --material-csv x.csv  wavelength_nm,n,absorption_per_mm; must cover 380–780 nm
  --absorption-scale 1  Multiply volumetric absorption coefficients
  --dispersion-scale 1  Scale n(lambda)-n(550); 0 disables dispersion only
  --birefringence off|uniaxial  CPU geometric o/e transport (automatic for the pair below)
  --material pink-sapphire|tourmaline  Digitized polarized absorption spectra
  --zoning off|trans          Blue, pink and clear growth zones in pink-sapphire (render only)
  --silk 0..3                 Illustrative rutile scattering in pink-sapphire (render only)
  --pleochroism auto|on|off   Auto uses paired spectra in uniaxial mode, off uses E-perp loss for both rays
  --optic-axis-yaw 0 --optic-axis-elevation 90  Fixed crystal axis, world degrees

Diamond fluorescence (illustrative, beauty only, render/analyze/optimize):
  --fluorescence off|n3       Enable blue emission from a diffuse 365 nm pump
  --uv-power .1               0..10 times unit equal-energy visible radiance
  --visible-scale 1           0..1, set to 0 to isolate the emission
  --n3-absorption .4          Fluorescent UV absorption in mm^-1
  --uv-loss 0                 Competing non-emitting UV absorption in mm^-1
  --visible-extinction 0      Additional neutral visible loss in mm^-1
  --quantum-yield .5          Emitted photons per N3 absorption, 0..1
  --quenching 0               Non-radiative suppression, 0..1 (1 extinguishes)
  All coefficients 0..100 per mm. These controls apply only with n3 enabled.
  Analysis also saves matched -uv-off.png and -emission.png images.

Maps (CPU double, no spectral passes or tilt sweep):
  --width 512 --height 512 --probe-grid 4 --probe-nm 550 --output maps.json
  Grid 1/2/4/8/16 per axis, dimensions 12..4096. Height defaults to width.
  Writes return, direct window, pride and ASET PNGs. Use --fov 5 for a distant camera.
  --fluorescence n3 enables only passive --visible-extinction on these maps.

Analysis:
  --probe-nm 550 --tilt 8 --turn 10   Probe nm, sweep tilt and light turn in degrees
  --probe-grid 2                      2/4/8 rays per pixel axis, 2/4 with rechecks
  --optics on|off          Add WLR and forward spread to analyze (CPU, clear rounds only)
  --output analysis.json              JSON, centre PNGs, facet CSV, SVG and procedural OBJ
  Defaults: 96 square, 64 spp, elevation 89.9, beauty only. See docs/performance.md.

Cut optimization (analysis flags also apply, 40 square, 32 spp by default):
  --table-span .03 --crown-span 2 --pavilion-span 1.5   Half-widths, 0 locks an axis
  --culet-span 0 --lower-half-span 0   Fractional half-widths, both locked by default
  --steps 3 --confirm 3    3/5/7 per active axis, 0..10 challengers at 4x spp and 4x probe rays
  --max-depth-mm 0 --min-carat 0    Constraints (0 disables a limit)
  --min-return 0          Minimum internal light return fraction, 0..1 (0 disables)
  --max-extinction 1      Maximum fraction of dark interior pixels (0..1, 1 disables)
  --max-window 1          Maximum direct window in current view and tilt sweep (0..1)
  --max-contrast-loss 1   Limit UV-off minus combined contrast (0..1, 1 disables)
  --objective balanced|return|fire|window|sparkle|colour|glow|lift|motion|robust|multi|wlr|dispersion
  --objective multi        WLR + forward spread above 6.4 mm + scene fire + motion
  --min-wlr F --min-dispersion F   Independent optical floors in [0,1]
  --wlr-samples N --dispersion-width W   Grid defaults 16384 and 64, confirmed at 4N and 2W
  --risk 0..1             Lean toward the worst pane (0 is the mean)
  --limit-scope mean|worst    Return, extinction and UV contrast limits across panes

                           glow maximizes added mean Y, lift maximizes added P10
                           Both and the contrast limit require active N3 emission
                           Use --objective fire --min-return 0.65 for a 65% floor
  --weights A,B,C,D,E,F,G,H,I,J   Custom weights in this order:
      return, brightness, contrast, fire, scintillation, colour, low extinction,
      low worst window, volume, shallow depth. Append glow and lift, then optional motion.
      For 15 weights, append WLR and forward dispersion after motion.
  --previews on|off        Save matched PNGs of each evaluated design (default off)
  --output search.json     All candidates, feasibility, Pareto flags and rechecks

Rocking studies (analyze, optimize):
  --frames 5 --axes 2 --tilt 8   Odd 3..33 views on 1 or 2 face-up arcs, default 1 view
  --lights studio,soft-window,stripboxes   Equal weight per light, no duplicates
  --observer 15 --observer-opacity 1     Angular radius 0..60 deg, opacity 0..1 (also render)
  --tolerance-angle .2 --tolerance-ratio .005   One-at-a-time sensitivity (analyze)

Rendering:
  --width 640 --height 640 --spp 256 --threads 0 --seed 42
  render / analyze CPU double beauty studies (complete packets):
  --packet-size 1|2|4|8|16|32 --pixel-sampler iid|stratified|sobol
  --wave-sampler packet|jittered|iid   Sobol and stratified need dyadic camera counts
  --roulette standard|keep-tir        Experimental TIR continuation on passive CPU beauty
  --influence on|off                  Analyze a dispersive arc (--frames 3 --turn 0)
  --box-width 1 --box-height 1 --box-balance 1  Factors 0.25..4 for panel rigs
  --box-power native|fixed   Preserve the original summed panel integral when fixed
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
  --background dark|light|backlit     Backlit uses light with a dark camera matte (uniaxial)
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
Other coloured presets use illustrative absorption. Crystal mode requires a supported
uniaxial material, beauty mode, polarization on, and CPU double. It includes
geometric ordinary/extraordinary rays with no bulk interference.
With birefringence off, anisotropic presets use the ordinary index and perpendicular absorption.
HIP is an experimental backend. Validate and benchmark on your GPU; speedup is
not inferred from CPU-only tests. Use 'gemtrace devices' to inspect availability.
)";
}
void parent(const std::filesystem::path& p) {if(!p.parent_path().empty())std::filesystem::create_directories(p.parent_path());}
void window_json(std::ostream& out,const gt::WindowView& v, const gt::DirectionalSample* totals=nullptr) {
    out<<"{\"yaw_deg\":"<<v.yaw<<",\"elevation_deg\":"<<v.elevation
       <<",\"hits\":"<<v.hits<<",\"direct\":"<<v.direct<<",\"table_hits\":"<<v.table_hits
       <<",\"table_direct\":"<<v.table_direct<<",\"window\":"<<v.window()<<",\"table_window\":";
    if(v.table_hits) out<<*v.table_window(); else out<<"null";
    if(totals) {
        const auto& t=*totals;
        out<<",\"return\":"<<t.upper/v.hits<<",\"leakage\":"<<t.lower/v.hits
           <<",\"glare\":"<<t.glare/v.hits<<",\"absorbed\":"<<t.absorbed/v.hits
           <<",\"residual\":"<<t.residual/v.hits;
    }
    out<<'}';
}
void performance_json(std::ostream& out,const gt::Performance& m) {
    out<<"{\"interior_pixels\":"<<m.interior_pixels<<",\"probe_grid\":"<<m.probe_grid<<",\"brightness\":"<<m.brightness
       <<",\"contrast\":"<<m.contrast<<",\"extinction\":"<<m.extinction
       <<",\"chroma\":"<<m.chroma<<",\"fire\":"<<m.fire<<",\"scintillation\":"<<m.scintillation
       <<",\"mean_xyz\":["<<m.mean_xyz.x<<','<<m.mean_xyz.y<<','<<m.mean_xyz.z<<']'
       <<",\"return\":"<<m.upper<<",\"leakage\":"<<m.lower<<",\"glare\":"<<m.glare
       <<",\"absorbed\":"<<m.absorbed<<",\"residual\":"<<m.residual
       <<",\"window\":"<<m.view.window()<<",\"worst_window\":"<<m.worst_window<<",\"view\":";
    window_json(out,m.view);
    out<<",\"tilt_sweep\":[";
    for(std::size_t i=0;i<m.sweep.size();++i) {
        if(i)out<<',';
        window_json(out,m.sweep[i]);
    }
    out<<']';
    if(m.fluorescence) {
        const auto& f=*m.fluorescence;
        out<<",\"fluorescence\":{\"uv_off_brightness\":"<<f.uv_off_brightness
           <<",\"uv_off_contrast\":"<<f.uv_off_contrast<<",\"uv_off_extinction\":"<<f.uv_off_extinction
           <<",\"delta_y\":"<<f.delta_y<<",\"delta_contrast\":"<<f.delta_contrast
           <<",\"delta_extinction\":"<<f.delta_extinction<<",\"delta_p10\":"<<f.dark_lift
           <<",\"delta_uv_prime\":";
        if(f.uv_off_brightness>0&&m.brightness>0) out<<f.color_shift; else out<<"null";
        out<<'}';
    }
    if(m.optics) {
        const auto& q=*m.optics;
        out<<",\"optics\":{\"wlr\":"<<q.wlr<<",\"wlr_se\":"<<q.wlr_se
           <<",\"forward\":"<<q.forward<<",\"min_forward\":"<<q.min_forward
           <<",\"samples\":"<<q.samples<<",\"width\":"<<q.width<<",\"seed\":"<<q.seed
           <<",\"spread_model\":\"figure\",\"scale\":"<<gt::figure_scale<<",\"index_forward\":"<<q.index_forward
           <<",\"threshold_mm\":6.4,\"views\":[";
        for(std::size_t i=0;i<q.views.size();++i) {
            const auto& v=q.views[i];
            out<<(i?",":"")<<"{\"tilt\":"<<v.tilt<<",\"yaw\":"<<v.yaw<<",\"hits\":"<<v.hits
               <<",\"forward\":"<<v.spread<<",\"index_forward\":"<<v.index_spread<<",\"leakage\":"<<v.leakage<<",\"unpaired\":"<<v.unpaired<<'}';
        }
        out<<"]}";
    }
    if(m.rocking) {
        const auto& r=*m.rocking;
        out<<",\"rocking\":{\"frames\":"<<r.frames<<",\"axes\":"<<r.axes
           <<",\"transitions\":"<<r.transitions<<",\"motion\":"<<r.motion
           <<",\"colour_change\":"<<r.colour<<",\"flash_area\":"<<r.flash_area
           <<",\"min_motion\":"<<r.min_motion<<",\"min_return\":"<<r.min_return
           <<",\"min_fire\":"<<r.min_fire<<",\"min_brightness\":"<<r.min_brightness
           <<",\"max_extinction\":"<<r.max_extinction;
        if(m.fluorescence)out<<",\"max_contrast_loss\":"<<r.max_contrast_loss;
        out<<",\"panes\":[";
        bool first=true;
        for(const auto& p:r.panes) {
            out<<(first?"":",")<<"{\"light\":"<<quote(p.rig)<<",\"axis\":"<<p.axis
               <<",\"frame\":"<<p.frame<<",\"tilt\":"<<p.tilt<<",\"yaw\":"<<p.yaw
               <<",\"elevation\":"<<p.elevation<<",\"return\":"<<p.upper<<",\"window\":"<<p.window
               <<",\"extinction\":"<<p.extinction<<",\"brightness\":"<<p.brightness
               <<",\"fire\":"<<p.fire<<",\"scintillation\":"<<p.scintillation;
            if(p.change)out<<",\"motion\":"<<p.change->motion<<",\"colour_change\":"<<p.change->colour
                           <<",\"flash_area\":"<<p.change->flash_area<<",\"matched_facets\":"<<p.change->matched;
            if(p.influence) {
                const auto& d=*p.influence;
                out<<",\"influence\":{\"x\":"<<d.x<<",\"y\":"<<d.y<<",\"sample\":"<<d.sample
                   <<",\"hits\":"<<d.hits<<",\"tir\":"<<d.tir
                   <<",\"wavelength_nm\":"<<d.wavelength_nm<<",\"path_mm\":"<<d.path_mm
                   <<",\"inverse_survival\":"<<d.inverse_survival<<",\"share\":"<<d.share
                   <<",\"squared_share_sum\":"<<d.squared_share_sum<<",\"effective_paths\":"<<d.effective_paths
                   <<",\"omitted_brightness\":"<<d.omitted_brightness<<",\"omitted_extinction\":"<<d.omitted_extinction
                   <<",\"omitted_fire\":"<<d.omitted_fire<<",\"omitted_motion\":"<<d.omitted_motion
                   <<",\"interior_pixels\":"<<d.interior_pixels<<",\"changed_pixels\":"<<d.changed_pixels
                   <<",\"dark_flips\":"<<d.dark_flips<<'}';
            }
            out<<'}';first=false;
        }
        out<<"]}";
    }
    if(m.replayed_pixels)
        out<<",\"replayed_pixels\":"<<m.replayed_pixels<<",\"float_medium_errors\":"<<m.float_medium_errors;
    out<<",\"paths\":"<<m.paths<<",\"depth_terminated\":"<<m.depth_terminated
       <<",\"surface_hits\":"<<m.surface_hits<<",\"tir_events\":"<<m.tir_events
       <<",\"roulette_terminated\":"<<m.roulette_terminated<<",\"render_seconds\":"<<m.render_seconds
       <<",\"seconds\":"<<m.seconds<<'}';
}
struct Perturbation {
    std::string name;
    double delta;
    gt::CutParams cut;
};
std::vector<Perturbation> tolerance_cases(const Args& a,const gt::CutParams& base) {
    const auto angle=a.number("tolerance-angle",0),ratio=a.number("tolerance-ratio",0);
    if(!(angle>=0&&angle<=5&&ratio>=0&&ratio<=.1))
        throw std::invalid_argument("Use angular deviations of 0..5 degrees and ratio deviations of 0..0.1");
    if((angle||ratio)&&a.has("mesh"))throw std::invalid_argument("Need a procedural stone for tolerance testing");
    std::vector<Perturbation> cases;
    auto add=[&](const char* name,double step,auto update) {
        if(step==0)return;
        for(double d:{-step,step}) {
            auto p=base;
            update(p,d);
            cases.push_back({name,d,p});
        }
    };
    add("crown",angle,[](auto& p,double d){p.crown_angle_deg+=d;});
    add("pavilion",angle,[](auto& p,double d){p.pavilion_angle_deg+=d;});
    add("table",ratio,[](auto& p,double d){p.table_ratio+=d;});
    add("girdle",ratio,[](auto& p,double d){p.girdle_ratio+=d;});
    add("culet",ratio,[](auto& p,double d){p.culet_ratio+=d;});
    if(base.lower_half_ratio)add("lower_half",ratio,[](auto& p,double d){*p.lower_half_ratio+=d;});
    return cases;
}
void sensitivity(std::ostream& out,const std::vector<Perturbation>& cases,const std::string& cut,
                 const gt::Material& material,const gt::RenderConfig& c,const gt::ProbeSettings& s,
                 const gt::Measurement& nominal,const std::function<void(int)>& progress) {
    if(cases.empty())return;
    out<<"  \"tolerance\":{\"cases\":[";
    std::uint64_t paths=0,stops=0;
    for(std::size_t i=0;i<cases.size();++i) {
        const auto& test=cases[i];
        out<<(i?",":"")<<"{\"parameter\":"<<quote(test.name)<<",\"delta\":"<<test.delta;
        gt::Mesh mesh;
        try {
            mesh=gt::make_cut(cut,test.cut);
            gt::validate_mesh(mesh);
        } catch(const std::logic_error& e) {
            out<<",\"invalid\":"<<quote(e.what())<<'}';
            continue;
        } catch(const std::runtime_error& e) {
            out<<",\"invalid\":"<<quote(e.what())<<'}';
            continue;
        }
        const auto result=gt::measure(mesh,material,c,s,[&](int p){
            progress(int(((i+1)*100+p)/(1+cases.size())));
        });
        if(result.beauty.backend!=nominal.beauty.backend||result.beauty.precision!=nominal.beauty.precision||
           result.beauty.device_id!=nominal.beauty.device_id)throw std::runtime_error("Compute device changed in tolerance test");
        const auto& m=result.metrics;
        paths+=m.paths;stops+=m.depth_terminated;
        out<<",\"return\":"<<m.upper<<",\"fire\":"<<m.fire<<",\"brightness\":"<<m.brightness
           <<",\"extinction\":"<<m.extinction<<",\"worst_window\":"<<m.worst_window
           <<",\"paths\":"<<m.paths<<",\"depth_terminated\":"<<m.depth_terminated;
        if(m.rocking)out<<",\"motion\":"<<m.rocking->motion<<",\"min_return\":"<<m.rocking->min_return
                        <<",\"min_fire\":"<<m.rocking->min_fire<<",\"max_extinction\":"<<m.rocking->max_extinction;
        out<<'}';
    }
    out<<"],\"extra_paths\":"<<paths<<",\"depth_terminated\":"<<stops<<"},\n";
}
void write_maps(const std::string& prefix,const gt::Measurement& result,double exposure,bool paired=false) {
    if(paired&&result.metrics.fluorescence) {
        gt::write_png(prefix+"-uv-off.png",result.uv_off,exposure);
        gt::write_png(prefix+"-emission.png",result.emission,exposure);
    }
    gt::write_png(prefix+".png",result.beauty,exposure);
    gt::write_png(prefix+"-window.png",result.window,0,false);
    gt::write_png(prefix+"-return.png",result.paths,0,false);
}
void analysis_fields(std::ostream& out,const gt::RenderConfig& config,const gt::ProbeSettings& probe,const gt::Performance& metrics) {
    out<<"  \"detector\": {\"model\":\"box+gaussian\", \"fwhm_arcmin\":"<<probe.detector_fwhm
       <<",\"pitch_arcmin\":"<<gt::detector_pitch(config.fov_deg,config.height)<<"},\n";
    out<<"  \"probe\": {\"wavelength_nm\":"<<probe.wavelength_nm<<",\"tilt_deg\":"<<probe.tilt_deg
       <<",\"rotation_deg\":"<<probe.rotation_deg<<",\"grid\":"<<probe.grid
       <<",\"model\":\"CPU double, scalar Fresnel, ordinary-index approximation, no filters, grid x grid rays per pixel\"},\n"
       <<"  \"performance\": ";
    performance_json(out,metrics);
    out<<",\n";
}
gt::SearchSettings search_settings(const Args& a) {
    gt::SearchSettings s;
    s.table_span=a.number("table-span",s.table_span);
    s.crown_span=a.number("crown-span",s.crown_span);
    s.pavilion_span=a.number("pavilion-span",s.pavilion_span);
    s.culet_span=a.number("culet-span",0);
    s.lower_half_span=a.number("lower-half-span",0);
    s.max_extinction=a.number("max-extinction",1);
    s.max_window=a.number("max-window",1);
    s.risk=a.number("risk",0);
    auto scope=a.text("limit-scope","mean");
    if(scope!="worst"&&scope!="mean")throw std::invalid_argument("Choose --limit-scope mean or worst");
    s.worst_limits=scope=="worst";
    s.steps=a.integer("steps",s.steps);
    s.confirm=a.integer("confirm",s.confirm);
    s.min_carat=a.number("min-carat",0);
    s.min_return=a.number("min-return",0);
    s.min_wlr=a.number("min-wlr",0);
    s.min_dispersion=a.number("min-dispersion",0);
    s.wlr_samples=a.integer("wlr-samples",s.wlr_samples);
    s.dispersion_width=a.integer("dispersion-width",s.dispersion_width);
    s.max_contrast_loss=a.number("max-contrast-loss",1);
    s.max_depth_mm=a.number("max-depth-mm",0);
    if(a.has("weights")) {
        if(a.has("objective"))throw std::invalid_argument("Choose --weights or --objective");
        const auto values=a.text("weights","");
        std::istringstream input(values);
        s.weights.fill(0);
        std::string token;
        std::size_t count=0;
        while(std::getline(input,token,',')) {
            if(count>=s.weights.size())throw std::invalid_argument("Expected ten, twelve, thirteen or fifteen weights");
            auto& weight=s.weights[count++];
            std::size_t n=0;
            try {weight=std::stod(token,&n);}catch(...){throw std::invalid_argument("Invalid weight");}
            if(n!=token.size())throw std::invalid_argument("Invalid weight");
        }
        if((count!=10&&count!=12&&count!=13&&count!=15)||values.back()==',')
            throw std::invalid_argument("Expected ten, twelve, thirteen or fifteen comma-separated weights");
    } else s.weights=gt::preset_weights(a.text("objective","balanced"));
    if(!s.optical() && (a.has("wlr-samples") || a.has("dispersion-width")))
        throw std::invalid_argument("Optical budgets require an active optical weight or floor");
    return s;
}
void search_fields(std::ostream& out,const gt::SearchSettings& s,const gt::SearchResult& result,
                   const gt::RenderConfig& config,const Args& args) {
    out<<std::boolalpha<<"  \"optimization\": {\"steps\":"<<s.steps<<",\"table_span\":"<<s.table_span
       <<",\"crown_span\":"<<s.crown_span<<",\"pavilion_span\":"<<s.pavilion_span
       <<",\"culet_span\":"<<s.culet_span<<",\"lower_half_span\":"<<s.lower_half_span
       <<",\"risk\":"<<s.risk<<",\"limit_scope\":"<<quote(s.worst_limits?"worst":"mean")
       <<",\"max_extinction\":"<<s.max_extinction<<",\"max_window\":"<<s.max_window
       <<",\"max_contrast_loss\":"<<s.max_contrast_loss<<",\"min_return\":"<<s.min_return<<",\"min_carat\":"<<s.min_carat<<",\"max_depth_mm\":"<<s.max_depth_mm
       <<",\"objective\":"<<quote(args.has("weights")?"custom":args.text("objective","balanced"))
       <<",\"weights\":{";
    for(std::size_t i=0;i<s.weights.size();++i)out<<(i?",":"")<<quote(gt::objective_names[i])<<':'<<s.weights[i];
    out<<'}';
    if(s.optical()) {
        out<<",\"min_wlr\":"<<s.min_wlr<<",\"min_dispersion\":"<<s.min_dispersion
           <<",\"wlr_samples\":"<<s.wlr_samples<<",\"dispersion_width\":"<<s.dispersion_width
           <<",\"wlr_paths\":"<<result.wlr_paths<<",\"optical_pixels\":"<<result.optical_pixels;
        if(s.weights[13]>0 || s.weights[14]>0)
            out<<",\"half_scales\":{\"wlr\":0.25,\"dispersion\":0.15,\"fire\":0.01,\"motion\":0.1}";
    }
    out<<",\"confirm\":"<<s.confirm<<",\"confirmation_spp\":"<<(s.confirm?config.spp*4:0)
       <<",\"confirmation_seed\":"<<config.seed+1<<",\"paths\":"<<result.paths
       <<",\"depth_terminated\":"<<result.depth_terminated<<",\"seconds\":"<<result.seconds
       <<",\"grid_feasible\":"<<result.grid_feasible<<",\"feasible\":"<<result.feasible<<",\"winner_id\":";
    if(result.winner<0)out<<"null";else out<<result.winner;
    out<<",\"baseline_id\":0,\"candidates\":[\n";
    for(const auto& r:result.rows) {
        out<<(r.id?",\n":"")<<"    {\"id\":"<<r.id<<",\"table\":"<<r.cut.table_ratio
           <<",\"crown\":"<<r.cut.crown_angle_deg<<",\"pavilion\":"<<r.cut.pavilion_angle_deg
           <<",\"culet\":"<<r.cut.culet_ratio;
        if(r.cut.lower_half_ratio)out<<",\"lower_half\":"<<*r.cut.lower_half_ratio;
        out<<",\"eligible\":"<<r.rejection.empty()<<",\"rejection\":"<<quote(r.rejection);
        if(r.volume>0) {
            out<<",\"depth_mm\":"<<r.depth<<",\"volume_mm3\":"<<r.volume<<",\"carats\":";
            if(r.carats>0)out<<r.carats;else out<<"null";
        }
        if(r.metrics) {
            out<<",\"grid_rank\":"<<r.grid_rank<<",\"rank\":"<<r.rank<<",\"pareto\":"<<r.pareto<<",\"score\":"<<r.score<<",\"metrics\":";
            performance_json(out,*r.metrics);
        }
        if(r.confirmation) {
            out<<",\"confirmed_pareto\":"<<r.confirmed_pareto;
            out<<",\"confirmed_score\":"<<r.confirmed_score<<",\"confirmation\":";
            performance_json(out,*r.confirmation);
        }
        out<<'}';
    }
    out<<"\n  ]},\n";
}
void stone_fields(std::ostream& out,const Args& a,const gt::Mesh& mesh,
                  const gt::Material& m,const gt::CutParams& p) {
    const auto ms=gt::inspect_mesh(mesh);
    const auto b=gt::bounds(mesh);
    out<<"  \"cut\": "<<quote(a.has("mesh")?"imported":a.text("cut","round"))<<",\n  \"mesh_input\": "<<quote(a.text("mesh",""))<<",\n";
    out<<"  \"material\": "<<quote(m.name)<<",\n  \"material_description\": "<<quote(m.description)<<",\n  \"material_csv\": "<<quote(a.text("material-csv",""))<<",\n";
    out<<"  \"geometry\": {\"vertices\": "<<ms.vertices<<", \"triangles\": "<<ms.triangles<<", \"facets\": "<<ms.facets
       <<", \"volume_mm3\": "<<ms.volume_mm3<<", \"nominal_carat_estimate\": ";
    if(m.density_g_cm3>0)out<<ms.volume_mm3*m.density_g_cm3/200;else out<<"null";
    out<<", \"width_mm\": "<<b.hi.x-b.lo.x<<", \"height_mm\": "<<b.hi.y-b.lo.y<<", \"length_mm\": "<<b.hi.z-b.lo.z
       <<", \"watertight\": "<<ms.watertight<<", \"convex\": "<<ms.convex<<"},\n";
    out<<"  \"cut_parameters\": {\"diameter_mm\": "<<p.diameter_mm<<", \"length_ratio\": "<<p.length_ratio<<", \"table_ratio\": "<<p.table_ratio
       <<", \"crown_angle_deg\": "<<p.crown_angle_deg<<", \"pavilion_angle_deg\": "<<p.pavilion_angle_deg<<", \"girdle_ratio\": "<<p.girdle_ratio
       <<", \"culet_ratio\": "<<p.culet_ratio<<", \"corner_ratio\": "<<p.corner_ratio;
    if(!a.has("mesh")&&p.lower_half_ratio)out<<", \"lower_half_ratio\": "<<*p.lower_half_ratio;
    out<<"},\n";
}

void save_maps(const Args& a,const gt::Mesh& mesh,const gt::Material& material,const gt::CutParams& p) {
    const std::filesystem::path output=a.text("output","maps.json");
    if(a.linear||output.extension()!=".json")
        throw std::invalid_argument("Maps require a .json output without --linear");
    auto c=render_config(a);
    c.width=a.integer("width",512);
    c.height=a.integer("height",c.width);
    c.max_depth=a.integer("max-depth",192);
    if(!c.fluorescence.enabled()&&c.fluorescence.visible_extinction!=0)
        throw std::invalid_argument("Visible extinction requires --fluorescence n3");
    if(c.fluorescence.enabled()&&material.name!="diamond"&&material.name!="yellow-diamond"&&material.name!="blue-diamond")
        throw std::invalid_argument("N3 requires a diamond preset");
    gt::ProbeSettings probe;
    probe.grid=a.integer("probe-grid",4);
    probe.wavelength_nm=a.number("probe-nm",550);
    parent(output);
    auto maps=gt::render_maps(mesh,material,c,probe,[](int percent){
        std::cout<<"progress="<<percent<<'\n'<<std::flush;
    });
    const auto prefix=(output.parent_path()/output.stem()).string();
    gt::write_png(prefix+"-return.png",maps.paths,0,false);
    gt::write_png(prefix+"-window.png",maps.window,0,false);
    gt::write_png(prefix+"-aset.png",maps.aset,0,false);
    gt::write_png(prefix+"-pride.png",maps.pride,0,false);

    std::ofstream out(output);
    out<<std::setprecision(std::numeric_limits<double>::max_digits10)<<std::boolalpha;
    out<<"{\n  \"version\": \"0.30.0\",\n";
    stone_fields(out,a,mesh,material,p);
    out<<"  \"maps\": {\"width\":"<<c.width<<",\"height\":"<<c.height
       <<",\"yaw\":"<<c.yaw_deg<<",\"elevation\":"<<c.elevation_deg<<",\"fov\":"<<c.fov_deg
       <<",\"max_depth\":"<<c.max_depth<<",\"wavelength_nm\":"<<probe.wavelength_nm
       <<",\"grid\":"<<probe.grid<<",\"rays_per_pixel\":"<<probe.grid*probe.grid
       <<",\"primary_rays\":"<<maps.primary_rays<<",\"hits\":"<<maps.hits
       <<",\"absorption_scale\":"<<c.absorption_scale<<",\"dispersion_scale\":"<<c.dispersion_scale
       <<",\"visible_extinction_per_mm\":"<<c.fluorescence.extinction()
       <<",\"fluorescence\":"<<quote(c.fluorescence.model)<<",\"threads\":"<<maps.threads
       <<",\"backend\":\"cpu\",\"precision\":\"double\",\"seconds\":"<<maps.seconds
       <<",\"model\":\"Scalar Fresnel, ordinary index, no filters or emission\""
       <<",\"aset\":{\"red\":"<<maps.bands.x<<",\"green\":"<<maps.bands.y<<",\"blue\":"<<maps.bands.z
       <<",\"below\":"<<maps.below<<",\"absorbed_residual\":"<<maps.unresolved<<'}'
       <<",\"pride\":\"Artistic RGB lighting based on projected height and exit direction\"}\n}\n";
    if(!out)throw std::runtime_error("Could not write map report");
    std::cout<<"Saved "<<output<<" and four maps with "<<maps.primary_rays<<" primary rays\n";
}
void report_json(const std::filesystem::path& path,const Args& a,const gt::Mesh& mesh,
                 const gt::Material& m,const gt::CutParams& p,const gt::RenderConfig& c,
                 const gt::RenderResult& r,const std::string& fields={}) {
    const auto& s=r.stats;
    parent(path);std::ofstream out(path);out<<std::setprecision(12)<<std::boolalpha;
    out<<"{\n  \"version\": \"0.30.0\",\n  \"units\": \"mm, nm, mm^-1\",\n";
    out<<fields;
    if(!fields.empty())out<<std::setprecision(std::numeric_limits<double>::max_digits10);
    stone_fields(out,a,mesh,m,p);
    const auto& fl=c.fluorescence;
    out<<"  \"fluorescence\": {\"model\":"<<quote(fl.model);
    if(fl.enabled()) {
        const auto& b=r.pump;
        out<<",\"pump_nm\":"<<gt::pump_nm<<",\"uv_power\":"<<fl.uv_power
           <<",\"visible_scale\":"<<fl.visible_scale<<",\"n3_absorption_per_mm\":"<<fl.n3_absorption
           <<",\"uv_loss_per_mm\":"<<fl.uv_loss<<",\"visible_extinction_per_mm\":"<<fl.visible_extinction
           <<",\"quantum_yield\":"<<fl.quantum_yield<<",\"quenching\":"<<fl.quenching
           <<",\"effective_yield\":"<<fl.yield()
           <<",\"approximation\":\"Diffuse UV, 380 nm index proxy, uniform excitation, illustrative N3 spectrum\""
           <<",\"pump_budget\":{\"rays\":"<<b.rays<<",\"incident\":"<<b.incident
           <<",\"reflected\":"<<b.reflected<<",\"escaped\":"<<b.escaped
           <<",\"absorbed_n3\":"<<b.absorbed_n3<<",\"absorbed_other\":"<<b.absorbed_other
           <<",\"residual\":"<<b.residual<<",\"emitted\":"<<b.emitted<<'}';
    }
    out<<"},\n";
    out<<"  \"render\": {\"width\": "<<c.width<<", \"height\": "<<c.height<<", \"spp\": "<<c.spp<<", \"threads\": "<<s.threads<<", \"seed\": "<<c.seed
       <<", \"roulette\": "<<quote(c.keep_tir?"keep-tir":"standard")<<", \"influence\": "<<(c.influence?"true":"false")
       <<(c.wavelength_seed?", \"wavelength_seed\": "+std::to_string(*c.wavelength_seed):"")
       <<", \"max_depth\": "<<c.max_depth<<", \"yaw\": "<<c.yaw_deg<<", \"elevation\": "<<c.elevation_deg<<", \"fov\": "<<c.fov_deg<<", \"exposure\": "<<c.exposure
       <<", \"mode\": "<<quote(c.mode)<<", \"light\": "<<quote(c.light)<<", \"background\": "<<quote(c.background)
       <<", \"observer_deg\": "<<c.observer_deg<<", \"observer_opacity\": "<<c.observer_opacity
       <<", \"light_rotation_deg\": "<<c.light_rotation_deg<<", \"light_size\": "<<c.light_size
       <<", \"light_fill\": "<<c.light_fill<<", \"light_softness\": ";
    if(c.light_softness<0)out<<quote("auto");else out<<c.light_softness;
    out<<", \"packet_size\": "<<c.packet_size<<", \"pixel_sampler\": "<<quote(c.pixel_sampler)
       <<", \"wave_sampler\": "<<quote(c.wave_sampler)<<", \"box_power\": "<<quote(c.box_power)
       <<", \"box_width\": "<<c.box_width<<", \"box_height\": "<<c.box_height<<", \"box_balance\": "<<c.box_balance;
    if(c.camera_distance_mm>0)out<<", \"camera_distance_mm\": "<<c.camera_distance_mm;
    if(c.light=="studio"||c.light=="stripboxes"||c.light=="soft-window") {
        const auto env=gt::make_lighting(c);
        double integral=0;
        out<<", \"panels\": [";
        for(int i=0;i<env.box_count;i++) {
            const auto& b=env.boxes[i];
            if(i) out<<",";
            integral+=b.intensity*gt::box_solid_angle(b.half_w,b.half_h,env.softness);
            out<<"{\"width_rad\":"<<2*std::atan(b.half_w)<<",\"height_rad\":"<<2*std::atan(b.half_h)
               <<",\"radiance\":"<<b.intensity<<"}";
        }
        out<<"], \"panel_integral\": "<<integral;
    }
    out<<", \"absorption_scale\": "<<c.absorption_scale<<", \"dispersion_scale\": "<<c.dispersion_scale
       <<", \"polarization\": "<<quote(c.polarization?"on":"off")<<", \"analyzer\": ";
    if(c.analyzer_enabled)out<<c.analyzer_angle_deg;else out<<"null";
    out<<", \"source_polarizer\": ";
    if(c.source_polarizer_enabled)out<<c.source_polarizer_angle_deg;else out<<"null";
    out<<", \"birefringence\": "<<quote(c.birefringence)
       <<", \"pleochroism\": "<<quote(c.pleochroism)
       <<", \"zoning\": "<<quote(c.trans_zoning?"trans":"off")<<", \"silk\": "<<c.silk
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
    const bool dichroic=m.is_pleochroic()&&c.birefringence=="uniaxial"&&c.pleochroism!="off";
    out<<"  \"crystal\": {\"uniaxial_supported\": "<<m.is_uniaxial()
       <<", \"transport\": "<<quote(c.birefringence=="uniaxial"?"incoherent uniaxial geometric optics":"isotropic")
       <<", \"n_legacy_550_nm\": "<<m.ior(550)<<", \"n_o_crystal_550_nm\": "<<m.ior_ordinary(550)
       <<", \"n_e_crystal_550_nm\": "<<m.ior_extraordinary(550)
       <<", \"pleochroism_active\": "<<dichroic;
    if(m.is_pleochroic()) {
        const auto pair=m.principal_absorption(550);
        out<<", \"absorption_source\": "<<quote(m.absorption_source())
           <<", \"absorption_model\": "<<quote(dichroic?"segment electric-field projection":"E perpendicular to c only")
           <<", \"unscaled_perp_550_per_mm\": "<<pair.perpendicular
           <<", \"unscaled_parallel_550_per_mm\": "<<pair.parallel;
    }
    out<<"},\n";
    out<<"  \"statistics\": {\"seconds\": "<<s.seconds<<", \"paths\": "<<s.paths<<", \"primary_hits\": "<<s.primary_hits<<", \"surface_hits\": "<<s.surface_hits
       <<", \"tir_events\": "<<s.tir_events<<", \"escaped\": "<<s.escaped<<", \"roulette_terminated\": "<<s.roulette_terminated
       <<", \"depth_terminated\": "<<s.depth_terminated<<", \"absorbed_underflow\": "<<s.absorbed<<", \"medium_errors\": "<<s.medium_errors;
    if(s.replayed_pixels)
        out<<", \"replayed_pixels\": "<<s.replayed_pixels<<", \"float_medium_errors\": "<<s.float_medium_errors;
    out<<", \"crystal_ordinary_segments\": "<<s.crystal_ordinary_segments
       <<", \"crystal_extraordinary_segments\": "<<s.crystal_extraordinary_segments
       <<", \"crystal_mode_conversions\": "<<s.crystal_mode_conversions<<"},\n";
    out<<"  \"display\": {\"encoding\": \"sRGB\", \"tone_mapping\": "<<quote(c.mode=="beauty"?"luminance Reinhard":"none")
       <<", \"white_balance\": \"fixed D65 conversion, no chromatic adaptation\", \"linear_pfm\": "<<a.linear<<"},\n";
    if(c.trans_zoning||c.silk>0) {
        out<<"  \"sapphire_art\": {\"zones\": "<<quote(c.trans_zoning?"illustrative blue, Cr pink, clear, Cr pink, blue along stone Z":"uniform Cr pink")
           <<", \"silk\": "<<quote(c.silk>0?"three basal families, unresolved haze and single-scatter approximation":"off")
           <<", \"calibrated\": false},\n";
    }
    out<<"  \"model_notes\": [\"Idealized cut geometry, not a grading or manufacturing model\", "
       <<quote(m.is_pleochroic()?"Digitized polarized absorption, approximate bulk model. Directional probes use E perpendicular to c.":"Colored presets use illustrative absorption spectra")
       <<", "<<quote(c.trans_zoning||c.silk>0?"One polished sapphire in air, illustrative spatial profile":"One convex homogeneous polished solid in air")<<", "
       <<quote(c.birefringence=="uniaxial"?"Incoherent uniaxial o/e transport; no bulk interference or optical activity":"Isotropic transport; anisotropic presets use ordinary-index approximations")
       <<", \"Finite depth cap can truncate paths; see statistics\"]\n}\n";
    if(!out)throw std::runtime_error("Could not write JSON report");
}
} // namespace
int main(int argc,char** argv) {
    try {
        if(argc<2||std::string(argv[1])=="--help"||std::string(argv[1])=="help") {help();return 0;}
        const std::string command=argv[1];
        if(command=="--version") {std::cout<<"GemTrace 0.30.0\n";return 0;}
        if(command!="direction"&&command!="literature"&&command!="maps"&&command!="optimize"&&command!="analyze"&&command!="render"&&command!="inspect"&&command!="export"&&command!="spectrum"&&command!="materials"&&command!="illuminant"&&command!="illuminants"&&command!="devices")throw std::invalid_argument("Unknown command: "+command);
        if(argc==3&&std::string(argv[2])=="--help"){help();return 0;}
        const Args a(argc,argv,2);
        if(command=="literature") {
            gt::PaperOptions c;
            if(a.has("camera-grid") || a.has("camera-nm") || a.has("hood")) {
                if(a.text("method","all")!="camera") throw std::invalid_argument("Camera options require --method camera");
                c.camera_grid=a.integer("camera-grid",2);
                c.camera_nm=a.number("camera-nm",550);
                c.hood=a.number("hood",15);
            }
            const auto spots=a.text("spots","off");
            if(spots!="on" && spots!="off") throw std::invalid_argument("Choose --spots on or off");
            c.spots=spots=="on";
            c.pupil_samples=a.integer("pupil-samples",0);
            c.lens_mm=a.number("lens-mm",50);
            if(a.has("lens-mm") && !c.pupil_samples)
                throw std::invalid_argument("--lens-mm requires a pupil sweep");
            c.lower_reference=a.text("lower-reference","center");
            c.spread_model=a.text("spread-model","figure");
            if(a.has("spread-model") && a.text("method","all")!="all" && a.text("method","all")!="sasian")
                throw std::invalid_argument("--spread-model requires a dispersion map");
            const auto profile=a.text("profile","gia");
            const auto images=a.text("images","on");
            if((images!="on"&&images!="off")||a.linear || a.text("material","diamond")!="diamond")
                throw std::invalid_argument("Literature uses clear diamond and --images on or off");
            if(profile=="native" && a.has("star"))
                throw std::invalid_argument("Native geometry determines its own star length");
            c.samples=a.integer("samples",c.samples); c.seed=a.seed(); c.images=images=="on";
            c.frames=a.integer("frames",1); c.axes=a.integer("axes",1);
            c.tilt=a.number("tilt",c.tilt); c.yaw=a.number("yaw",0);
            c.width=a.integer("width",c.width); c.threads=a.integer("threads",0);
            const auto path=a.text("output","literature.json");
            gt::paper_study(path,profile,a.text("method","all"),a.text("cut","round"),
                            cut_params(a,profile),a.number("star",.50),c,
                            [](int v){std::cout<<"progress="<<v<<'\n'<<std::flush;});
            std::cout<<"Saved "<<path<<"\n";
            return 0;
        }
        if(command=="devices") {
            const bool compiled=gt::hip_backend_compiled();
            std::vector<gt::HipDeviceInfo> devices;
            std::string error;
            if(compiled) try {devices=gt::hip_devices();} catch(const std::exception& e) {error=e.what();}
            std::cout<<"CPU reference: available (double precision)\nHIP backend: "<<(compiled?"compiled":"not compiled")<<'\n';
#ifdef GEMTRACE_HIPRT_BENCH
            std::cout<<"Experimental HIP RT film benchmark: gfx1201 / RT IP 3.1\n";
#endif
            if(!error.empty()) std::cout<<"HIP runtime: "<<error<<'\n';
            if(compiled&&devices.empty()&&error.empty())std::cout<<"No HIP devices detected\n";
            for(const auto& d:devices)std::cout<<"  ["<<d.id<<"] "<<d.name<<" | "<<d.architecture<<" | "
                <<std::fixed<<std::setprecision(2)<<d.total_memory_bytes/(1024.0*1024*1024)<<" GiB | PCI "<<d.pci_bus_id
                <<(d.integrated?" | integrated":" | discrete")<<'\n';
            if(a.has("output")) {
                const std::filesystem::path path=a.text("output","");parent(path);
                std::ofstream out(path);
                out<<"{\n  \"version\": \"0.30.0\",\n  \"cpu_available\": true,\n  \"sapphire_art\": true,\n  \"hip_compiled\": "<<(compiled?"true":"false")
#ifdef GEMTRACE_HIPRT_BENCH
                   <<",\n  \"hiprt_film\": 1"
#endif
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
            std::cout<<"Material              n legacy     n_o crystal   n_e crystal   uniaxial  scalar/E-perp absorption(550 nm), mm^-1\n";
            for(const auto& name:gt::material_names()) {
                const auto m=gt::make_material(name);
                std::cout<<std::left<<std::setw(22)<<name<<std::setw(13)<<std::setprecision(7)<<m.ior(550)
                    <<std::setw(14)<<m.ior_ordinary(550)<<std::setw(14)<<m.ior_extraordinary(550)
                    <<std::setw(10)<<(m.is_uniaxial()?"yes":"no")<<m.absorption(550)<<'\n';
            }
            return 0;
        }
        if(a.has("mesh")&&(a.has("cut")||a.has("diameter")||a.has("ratio")||a.has("table")||a.has("crown")||a.has("pavilion")||a.has("girdle")||a.has("culet")||a.has("lower-half")||a.has("corner"))) throw std::invalid_argument("Mesh import uses OBJ coordinates directly; do not combine with procedural cut parameters");
        if(a.has("material")&&a.has("material-csv"))throw std::invalid_argument("Choose --material or --material-csv");
        const auto material=a.has("material-csv")?gt::load_material_csv(a.text("material-csv","")):gt::make_material(a.text("material","diamond"));
        if(command=="spectrum") {
            const auto mode=a.text("birefringence",material.is_pleochroic()?"uniaxial":"off");
            if(mode!="off"&&mode!="uniaxial") throw std::invalid_argument("--birefringence must be off or uniaxial");
            if(mode=="uniaxial"&&!material.is_uniaxial()) throw std::invalid_argument("Material has no uniaxial principal-index pair");
            std::vector<double> lines;
            if(a.has("wavelengths")) {
                const auto list=a.text("wavelengths","");
                if(list.empty() || list.back()==',') throw std::invalid_argument("Expected wavelengths in nm");
                std::istringstream input(list);
                for(std::string part;std::getline(input,part,',');) {
                    std::size_t used=0;
                    const double nm=std::stod(part,&used);
                    if(used!=part.size() || !(nm>=380 && nm<=780) || lines.size()>=4096)
                        throw std::invalid_argument("Use up to 4096 comma-separated wavelengths, 380..780 nm");
                    lines.push_back(nm);
                }
            } else for(int w=380;w<=780;++w) lines.push_back(w);
            const auto path=a.text("output","material.csv");parent(path);std::ofstream out(path);
            const bool pair=mode=="uniaxial"&&material.is_pleochroic();
            if(pair)out<<"wavelength_nm,n_o,n_e,alpha_perp_per_mm,alpha_parallel_per_mm\n"<<std::setprecision(12);
            else out<<(mode=="uniaxial"?"wavelength_nm,n_o,n_e,absorption_per_mm\n":"wavelength_nm,n,absorption_per_mm\n")<<std::setprecision(12);
            for(double w:lines) {
                out<<w<<',';
                if(mode=="uniaxial")out<<material.ior_ordinary(w)<<','<<material.ior_extraordinary(w);
                else out<<material.ior(w);
                if(pair) {
                    const auto a=material.principal_absorption(w);
                    out<<','<<a.perpendicular<<','<<a.parallel<<'\n';
                } else out<<','<<material.absorption(w)<<'\n';
            }
            if(!out)throw std::runtime_error("Could not write material CSV");
            std::cout<<"Saved "<<path<<'\n';return 0;
        }
        const auto parameters=cut_params(a);
        const auto mesh=a.has("mesh")?gt::load_obj(a.text("mesh","")):gt::make_cut(a.text("cut","round"),parameters);
        gt::validate_mesh(mesh);
        const auto ms=gt::inspect_mesh(mesh);
        if(command=="direction") {
            auto c=render_config(a,material.is_pleochroic());
            const int n=a.integer("density",384);
            const double dx=a.number("phase-x",.5),dy=a.number("phase-y",.5);
            gt::ProbeSettings s;
            s.wavelength_nm=a.number("probe-nm",550);
            if(n<4||n>8192||dx<0||dx>=1||dy<0||dy>=1||s.wavelength_nm<380||s.wavelength_nm>780)
                throw std::invalid_argument("Use density 4..8192, grid phases [0,1) and 380..780 nm");
            gt::validate_render_config(c);
            const auto [eps,index,sigma]=gt::detail::probe_optics(mesh,material,c,s);
            gt::detail::Camera camera(mesh,c);
            gt::Bvh bvh(mesh);
            const auto transport=a.text("transport","window");
            if(transport!="window"&&transport!="full")
                throw std::invalid_argument("Use --transport window or full");
            const bool full=transport=="full";
            gt::DirectionalSample totals{};
            gt::WindowView view;
            view.yaw=c.yaw_deg; view.elevation=c.elevation_deg;
            for(int y=0;y<n;++y)for(int x=0;x<n;++x) {
                auto ray=camera.ray(x+dx,y+dy,n,n);
                const auto p=gt::trace_directional(bvh,ray,index,sigma,eps,1024,!full);
                if(full && p.hit) {
                    totals.upper+=p.upper; totals.lower+=p.lower; totals.glare+=p.glare;
                    totals.absorbed+=p.absorbed; totals.residual+=p.residual;
                }
                view.hits+=p.hit;view.direct+=p.direct;
                view.table_hits+=p.table;view.table_direct+=p.table&&p.direct;
            }
            if (!view.hits) throw std::invalid_argument("No window hits");
            std::cout<<std::setprecision(17);
            window_json(std::cout,view,full ? &totals : nullptr);
            std::cout<<'\n';
            return 0;
        }
        if(command=="export") {
            const auto path=a.text("output","stone.obj");parent(path);
            if(std::filesystem::path(path).extension()==".svg") {
                const auto prefix=path.substr(0,path.size()-4);
                gt::write_diagram(mesh,prefix);
                if(!a.has("mesh"))gt::save_obj(mesh,prefix+".obj");
            } else gt::save_obj(mesh,path);
            std::cout<<"Saved "<<path<<'\n';return 0;
        }
        if(command=="inspect") {
            const auto bb=gt::bounds(mesh);
            std::cout<<mesh.name<<": "<<ms.vertices<<" vertices, "<<ms.triangles<<" triangles, "<<ms.facets<<" facets\n";
            std::cout<<"Dimensions (width, height, length): "<<bb.hi.x-bb.lo.x<<", "<<bb.hi.y-bb.lo.y<<", "<<bb.hi.z-bb.lo.z<<" mm\n";
            std::cout<<"Volume: "<<ms.volume_mm3<<" mm^3; nominal mass estimate: ";
            if(material.density_g_cm3>0)std::cout<<ms.volume_mm3*material.density_g_cm3/200<<" ct\n";else std::cout<<"unknown density\n";
            std::cout<<"Closed, consistently oriented, convex: yes\nMaterial: "<<material.description<<"\n";
            if(material.is_pleochroic()) std::cout<<"Digitized: "<<material.absorption_source()<<'\n';
            for(double w:{400.,486.1,550.,589.3,656.3,700.}) {
                if(material.is_pleochroic()) {
                    const auto a=material.principal_absorption(w);
                    std::cout<<w<<" nm: n_o="<<material.ior_ordinary(w)<<", n_e="<<material.ior_extraordinary(w)
                             <<", E perp="<<a.perpendicular<<", E parallel="<<a.parallel<<" mm^-1\n";
                } else std::cout<<w<<" nm: n="<<material.ior(w)<<", absorption="<<material.absorption(w)<<" mm^-1\n";
            }
            return 0;
        }
        if(command=="maps") {
            save_maps(a,mesh,material,parameters);
            return 0;
        }
        if(command=="analyze"||command=="optimize") {
            const bool searching=command=="optimize";
            if(searching&&(a.has("mesh")||a.linear))throw std::invalid_argument("Optimization requires a procedural cut and JSON output without --linear");
            auto config=render_config(a,material.is_pleochroic());
            if(!a.has("width")) config.width=searching?40:96;
            if(!a.has("height")) config.height=config.width;
            if(!a.has("spp")) config.spp=searching?32:64;
            if(!a.has("max-depth")) config.max_depth=192;
            if(!a.has("elevation")) config.elevation_deg=89.9;
            gt::ProbeSettings probe{a.number("probe-nm",550),a.number("tilt",8),a.number("turn",10),a.integer("probe-grid",2)};
            probe.detector_fwhm=a.number("detector-fwhm",0);
            if(a.has("detector-pitch")) {
                const auto pitch=a.number("detector-pitch",0);
                if(a.has("fov")||pitch<=0||pitch>=10800)
                    throw std::invalid_argument("Specify positive detector pitch instead of --fov");
                config.fov_deg=2*std::atan(config.height*std::tan(gt::radians(pitch/120)))/gt::radians(1.);
            }
            probe.frames=a.integer("frames",a.text("objective","")=="multi"?3:1);probe.axes=a.integer("axes",1);
            if(a.has("lights")) {
                auto names=a.text("lights","");
                if(names.empty()||names.back()==',')throw std::invalid_argument("Expected a comma-separated light list");
                std::istringstream in(names);
                for(std::string rig;std::getline(in,rig,',');)probe.lights.push_back(rig);
                config.light=probe.lights.front();
            }
            const std::filesystem::path output=a.text("output",searching?"search.json":"analysis.json");
            if(output.extension()!=".json") throw std::invalid_argument("--output must end in .json for analysis");
            parent(output);
            int last=-1;
            const auto progress=[&](int p){if(p>last){std::cout<<"progress="<<p<<'\n'<<std::flush;last=p;}};
            if(searching) {
                const auto search=search_settings(a);
                gt::PreviewWriter writer;
                const auto previews=a.text("previews","off");
                if(previews=="on") {
                    writer=[&](int id,bool checked,const gt::Measurement& m){
                        auto name=output.stem().string()+(checked?"-check-":"-grid-")+std::to_string(id);
                        write_maps((output.parent_path()/name).string(),m,config.exposure,true);
                    };
                } else if(previews!="off")throw std::invalid_argument("--previews must be on or off");
                const auto result=gt::optimize(a.text("cut","round"),parameters,material,config,probe,search,progress,writer);
                std::ostringstream fields;
                fields<<std::setprecision(std::numeric_limits<double>::max_digits10);
                analysis_fields(fields,config,probe,*result.rows.front().metrics);
                search_fields(fields,search,result,config,a);
                report_json(output,a,mesh,material,parameters,config,result.base,fields.str());
                std::cout<<"Saved "<<output<<" · "<<result.feasible<<"/"<<result.rows.size()<<" feasible cuts";
                if(result.winner<0)std::cout<<" · no eligible design";
                else {
                    const auto& best=result.rows[result.winner];
                    const auto& measured=best.confirmation?*best.confirmation:*best.metrics;
                    std::cout<<std::setprecision(6)<<" · fire "<<measured.fire
                             <<" · internal return "<<100*measured.upper<<"%"
                             <<" · extinction "<<100*measured.extinction<<"%"
                             <<" · max window "<<100*std::max(measured.view.window(),measured.worst_window)<<"%";
                    if(measured.optics) {
                        std::cout<<" · WLR "<<measured.optics->wlr<<" · forward >6.4 mm "<<100*measured.optics->forward<<"%";
                        if(measured.rocking)std::cout<<" · motion "<<100*measured.rocking->motion<<"%";
                    }
                    if(measured.fluorescence) {
                        const auto& f=*measured.fluorescence;
                        std::cout<<" · added Y "<<f.delta_y<<" · P10 lift "<<f.dark_lift
                                 <<" · contrast change "<<100*f.delta_contrast<<" pp";
                    }
                    std::cout<<std::setprecision(15)<<" · selected #"<<best.id<<": --table "<<best.cut.table_ratio
                             <<" --crown "<<best.cut.crown_angle_deg<<" --pavilion "<<best.cut.pavilion_angle_deg<<" --culet "<<best.cut.culet_ratio;
                    if(best.cut.lower_half_ratio)std::cout<<" --lower-half "<<*best.cut.lower_half_ratio;
                }
                std::cout<<'\n';
                return 0;
            }
            const auto prefix=(output.parent_path()/output.stem()).string();
            gt::FrameWriter frames=[&](int index,const gt::RenderResult& frame,const gt::RenderResult& heat){
                const auto name=prefix+"-pane-"+std::to_string(index);
                gt::write_png(name+".png",frame,config.exposure);
                gt::write_png(name+"-change.png",heat,0,false);
            };
            const auto cases=tolerance_cases(a,parameters);
            std::ofstream signals;
            if(a.text("signals","off")=="on") {
                if(probe.frames<3 || !cases.empty())
                    throw std::invalid_argument("Use --signals on with 3 or more frames and no tolerance sweep");
                signals.exceptions(std::ios::badbit|std::ios::failbit);
                signals.open(prefix+"-signals.csv");
                signals<<"pane,pixel,facet,X,Y,Z,X0,Y0,Z0\n"
                       <<std::setprecision(std::numeric_limits<double>::max_digits10);
                probe.signal_writer=[&](int pane,std::size_t pixel,int id,gt::Vec3 v,gt::Vec3 fixed) {
                    signals<<pane<<','<<pixel<<','<<id<<','<<v.x<<','<<v.y<<','<<v.z
                           <<','<<fixed.x<<','<<fixed.y<<','<<fixed.z<<'\n';
                };
            } else if(a.text("signals","off")!="off")throw std::invalid_argument("Expected --signals on or off");
            const auto optical=a.text("optics","off");
            const int samples=a.integer("wlr-samples",131072),width=a.integer("dispersion-width",144);
            if(optical=="on") {
                if(a.has("mesh") || parameters.diameter_mm>25)
                    throw std::invalid_argument("Use a procedural round or Old European diamond up to 25 mm");
                gt::validate_optics(a.text("cut","round"),material,config,probe,samples,width,false);
            } else if(optical!="off" || a.has("wlr-samples") || a.has("dispersion-width"))
                throw std::invalid_argument("Choose --optics on to configure optical measurements");
            auto result=gt::measure(mesh,material,config,probe,[&](int p){progress(p/int(1+cases.size()+(optical=="on")));},frames);
            if(signals.is_open())signals.close();
            if(optical=="on") result.metrics.optics=gt::optical_metrics(mesh,config,probe,samples,width);
            write_maps(prefix,result,config.exposure,true);
            if(a.linear)gt::write_pfm(prefix+".pfm",result.beauty);
            std::ostringstream fields;
            fields<<std::setprecision(std::numeric_limits<double>::max_digits10);
            sensitivity(fields,cases,a.text("cut","round"),material,config,probe,result,progress);
            gt::write_diagram(mesh,prefix);
            if(!a.has("mesh"))gt::save_obj(mesh,prefix+".obj");
            analysis_fields(fields,config,probe,result.metrics);
            report_json(output,a,mesh,material,parameters,config,result.beauty,fields.str());
            progress(100);
            std::cout<<"Saved "<<output<<" with "<<result.metrics.paths<<" paths\n";
            return 0;
        }
        const auto config=render_config(a,material.is_pleochroic());
#ifdef GEMTRACE_HIPRT_BENCH
        if(a.has("hip-film")||a.has("traversal")||a.has("warmup")) {
            if(!a.has("hip-film")||!a.has("traversal")||!a.has("output")||a.has("shutter-elevations")||a.linear)
                throw std::invalid_argument("Use --hip-film FILE --traversal software|hiprt --output NEW_DIR");
            gt::benchmark_hip_film(mesh,material,config,a.text("hip-film",""),a.text("output",""),
                                   a.text("traversal",""),a.integer("warmup",2));
            return 0;
        }
#endif
        const std::filesystem::path output=a.text("output","renders/stone.png");
        if(output.extension()!=".png")throw std::invalid_argument("--output must end in .png for rendering");
        // Validate/create destination before doing an expensive render.
        parent(output);
        std::cout<<"GemTrace: "<<mesh.name<<", "<<material.name<<", "<<config.width<<'x'<<config.height<<", "<<config.spp<<" spectral paths/pixel; backend="<<config.backend<<'\n'<<std::flush;
        const auto angles=shutter_elevations(a);
        const auto progress=[](int p){std::cout<<"progress="<<p<<'\n'<<std::flush;};
        auto result=angles.empty() ? gt::render(mesh,material,config,progress)
                                   : gt::render_exposure(mesh,material,config,angles,progress);
        std::ostringstream exposure;
        if(!angles.empty()) {
            exposure<<std::setprecision(17)<<"  \"shutter\": {\"reduction\":\"linear-mean\",\"spp_each\":"
                    <<config.spp/angles.size()<<",\"elevations_deg\":[";
            for(std::size_t i=0;i<angles.size();++i) exposure<<(i?",":"")<<angles[i];
            exposure<<"],\"seed_step\":11400714819323198485},\n";
        }
        if(result.stats.medium_errors)throw std::runtime_error("Geometry/medium consistency failure: "+std::to_string(result.stats.medium_errors)+" paths; no image saved");
        gt::write_png(output.string(),result,config.exposure,config.mode=="beauty");
        auto json=output;json.replace_extension(".json");report_json(json,a,mesh,material,parameters,config,result,exposure.str());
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
