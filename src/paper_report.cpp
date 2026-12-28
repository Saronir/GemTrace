#include "gemtrace/literature.hpp"
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <sstream>
#include <stdexcept>

namespace gemtrace {
namespace {
template<std::size_t N>
void array(std::ostream& o,const std::array<double,N>& a) {
    o<<"[";
    for(std::size_t i=0;i<N;++i) o<<(i?", ":"")<<a[i];
    o<<"]";
}
} // namespace

void paper_study(const std::string& output,const std::string& profile,const std::string& method,
                 const std::string& cut,const CutParams& input,double star,const PaperOptions& c,
                 const std::function<void(int)>& progress) {
    if(profile!="native" && profile!="gia" && profile!="sasian")
        throw std::invalid_argument("Choose native, gia or sasian");
    if(cut!="round" && cut!="old-european") throw std::invalid_argument("Literature requires round or old-european");
    bool wlr=method=="all" || method=="wlr", dclr=method=="all" || method=="dclr";
    bool maps=method=="all" || method=="sasian";
    if(c.pupil_samples && (!maps || !c.images || c.pupil_samples<4 || c.pupil_samples>256 ||
                           !(c.lens_mm>=20 && c.lens_mm<=120)))
        throw std::invalid_argument("Pupil series requires images, sasian or all, 4..256 samples and 20..120 mm");
    if(c.spots && !dclr) throw std::invalid_argument("Flare export requires dclr or all");
    const bool camera=method=="camera";
    if(camera && (c.frames!=1 || c.yaw!=0))
        throw std::invalid_argument("Camera study is face-up only, one frame and zero yaw");
    if(!wlr && !dclr && !maps && !camera) throw std::invalid_argument("Choose all, wlr, dclr, sasian or camera");
    if(c.frames<1 || c.frames>21 || !(c.frames%2) || c.axes<1 || c.axes>2 ||
       !(c.tilt>=.1 && c.tilt<=30 && std::abs(c.yaw)<=3600) || (c.frames==1 && c.axes!=1))
        throw std::invalid_argument("Choose 1 view or 3..21 odd frames, 1 or 2 axes and 0.1..30 degrees");
    auto p=input;
    if(c.lower_reference=="vertex") {
        if(profile=="native" || !p.lower_half_ratio || !(*p.lower_half_ratio>=.25 && *p.lower_half_ratio<=.95))
            throw std::invalid_argument("Vertex convention requires a paper profile and lower halves from 0.25 to 0.95");
        // The tip lies on the radial line through a culet vertex. The
        // specified culet width is flat-to-flat. Keep the mesh API and
        // all output geometry in the centre-referenced convention.
        *p.lower_half_ratio*=1.-p.culet_ratio/std::cos(pi/8);
    } else if(c.lower_reference!="center") {
        throw std::invalid_argument("Choose center or vertex for --lower-reference");
    }
    if(c.width<12 || c.width>1024 || !(p.diameter_mm<=25) || !p.lower_half_ratio)
        throw std::invalid_argument("Use a round up to 25 mm and a width from 12 to 1024");
    auto path=std::filesystem::path(output);
    if(path.extension()!=".json") throw std::invalid_argument("Literature output requires a .json extension");
    if(path.has_parent_path()) std::filesystem::create_directories(path.parent_path());
    std::string stem=std::filesystem::path(path).replace_extension().string();
    const auto mesh=profile=="native"? make_cut(cut,p) : make_paper_round(p,star);
    const double t=p.table_ratio, mid=std::cos(pi/8);
    const double actual_star=profile=="native"?
        (std::max(t+.48*(1-t),t/mid+.035*(1-t))-t*mid)/(1-t*mid):star;
    std::ostringstream out;
    out<<std::setprecision(15)<<"{\n  \"version\": \"0.16.0\", \"cut\": \""<<cut
       <<"\", \"material\": \"diamond\", \"profile\": \""<<profile<<"\", \"method\": \""<<method
       <<"\",\n  \"geometry\": {\"diameter\": "<<p.diameter_mm<<", \"table\": "<<t<<", \"crown\": "<<p.crown_angle_deg
       <<", \"pavilion\": "<<p.pavilion_angle_deg<<", \"star\": "<<actual_star<<", \"lower_half\": "<<*p.lower_half_ratio
       <<", \"culet\": "<<p.culet_ratio<<", \"girdle\": "<<p.girdle_ratio<<", \"girdle_facets\": "<<(profile=="native"?16:64)
       <<", \"facets\": "<<inspect_mesh(mesh).facets<<"},\n  \"literature\": {\n"
       <<"    \"width\": "<<c.width<<", \"images\": "<<(c.images?"true":"false")
       <<", \"frames\": "<<c.frames<<", \"axes\": "<<c.axes<<", \"tilt\": "<<c.tilt<<", \"yaw\": "<<c.yaw
       <<", \"protocol\": \"clear diamond, CPU double, no fluorescence, 250 mm eye\"";
    if(c.lower_reference=="vertex")
        out<<", \"lower_reference\": \"vertex\", \"lower_input\": "<<*input.lower_half_ratio;
    if(progress) progress(0);
    if(camera) {
        const auto m=camera_basis(mesh,c);
        std::ofstream csv(stem+"-basis.csv");
        csv<<std::setprecision(12)<<"coverage,hood,sky,horizon,ground,residual\n";
        RenderResult image;
        image.width=image.height=c.width;
        for(const auto& px:m.pixels) {
            csv<<px.coverage;
            for(double flux:px.light) csv<<','<<flux;
            csv<<','<<px.residual<<'\n';
            // Preview only, white upper hemisphere, dark lens, black floor.
            const double y=px.light[1]+px.light[2];
            image.linear_rgb.push_back({y,y,y});
        }
        csv.close();
        if(!csv) throw std::runtime_error("Cannot save camera basis");
        if(c.images) write_png(stem+"-camera.png",image,0,false);
        auto fractions=m.sum.light;
        for(auto& v:fractions) v/=m.sum.coverage;
        out<<",\n    \"camera\": {\"grid\": "<<c.camera_grid<<", \"hood_deg\": "<<c.hood
           <<", \"nm\": "<<c.camera_nm<<", \"coverage\": "<<m.sum.coverage
           <<", \"residual\": "<<m.sum.residual/m.sum.coverage<<", \"fractions\": ";
        array(out,fractions);
        out<<'}';
    }
    if(wlr) {
        auto m=weighted_return(mesh,c);
        out<<",\n    \"gia1998\": {\"wlr\": "<<m.wlr<<", \"standard_error\": "<<m.standard_error
           <<", \"crown\": "<<m.crown<<", \"glare\": "<<m.glare<<", \"other\": "<<m.other
           <<", \"residual\": "<<m.residual<<", \"samples\": "<<c.samples<<", \"seed\": "<<c.seed<<'}';
        if(progress) progress(25);
    }
    if(dclr) {
        const auto m=streak_fire(mesh,c);
        if(c.images) write_png(stem+"-vfi.png",m.infinity_map,0,false);
        if(c.spots) {
            std::ofstream csv(stem+"-spots.csv");
            csv<<std::setprecision(15)<<"peak_nm,relative_flux,dx,dy,dz,x_mm,y_mm,z_mm\n";
            for(auto& f:m.flares)
                csv<<f.wavelength<<','<<f.flux/m.lamp_peak<<','<<f.direction.x<<','<<f.direction.y<<','
                   <<f.direction.z<<','<<f.dome.x<<','<<f.dome.y<<','<<f.dome.z<<'\n';
            csv.close();
            if(!csv) throw std::runtime_error("Could not save the flare positions");
        }
        out<<",\n    \"gia2001\": {\"dclr_proxy\": "<<m.index<<", \"legacy_proxy\": "<<m.legacy
           <<", \"arc_integral\": "<<m.integral<<", \"units\": \"relative width times radians\", "
           <<"\"streaks\": "<<m.streaks<<", \"peak\": "<<m.peak<<", \"reference_peak\": "<<reference_peak
           <<", \"max_residual\": "<<m.residual
           <<", \"model\": \"equivalent spot diameter, Hill 2, reference peak / 3000, D65 380-780 nm by 10\"";
        if(c.spots)
            out<<", \"photograph\": {\"radius_mm\": "<<dome_radius<<", \"lamp_K\": 2920, \"spots\": "
               <<m.flares.size()<<", \"peak\": "<<m.lamp_peak<<"}";
        out<<'}';
        if(progress) progress(65);
    }
    if(maps) {
        out<<",\n    \"spread_model\": "<<'"'<<c.spread_model<<'"';
        if(c.spread_model!="legacy")
            out<<", \"wavelengths_nm\": [519,521], \"scale\": "
               <<(c.spread_model=="index"?index_scale():figure_scale)<<", \"index_scale\": "<<index_scale();
        else out<<", \"wavelengths_nm\": [420,620], \"scale\": 1";
        out<<",\n    \"sasian2007\": [";
        for(int i=0;i<c.axes*c.frames;++i) {
            double angle=c.frames==1 ? 0 : c.tilt*(2.*(i%c.frames)/(c.frames-1)-1.);
            auto m=primary_view(mesh,c,angle,std::remainder(c.yaw+90*(i/c.frames),360.));
            if(c.images) {
                auto prefix=stem+"-paper-"+std::to_string(i)+"-";
                write_png(prefix+"aset.png",m.aset,0,false);
                write_png(prefix+"forward.png",m.fire,0,false);
                write_png(prefix+"reverse.png",m.source,0,false);
                write_png(prefix+"rings.png",m.rings,0,false);
                write_png(prefix+"sectors.png",m.sectors,0,false);
            }
            out<<(i?",":"")<<"\n      {\"tilt\": "<<m.tilt<<", \"yaw\": "<<m.yaw<<", \"hits\": "<<m.hits
               <<", \"low\": "<<m.low<<", \"middle\": "<<m.middle<<", \"high\": "<<m.high
               <<", \"leakage\": "<<m.leakage<<", \"unresolved\": "<<m.unresolved<<", \"invalid_forward\": "<<m.invalid_forward
               <<", \"invalid_reverse\": "<<m.invalid_reverse<<", \"forward\": ";
            array(out,m.forward);
            if(c.spread_model!="legacy")
                out<<", \"index_forward\": "<<m.index_forward<<", \"index_reverse\": "<<m.index_reverse;
            out<<", \"reverse\": "; array(out,m.reverse);
            out<<", \"radial\": "; array(out,m.radial);
            out<<", \"azimuth\": "; array(out,m.azimuth);
            out<<"}";
            if(progress) progress(65+(c.pupil_samples?15:34)*(i+1)/(c.axes*c.frames));
        }
        out<<"\n    ]";
    }
    if(c.pupil_samples) {
        const auto side=std::min(c.width,144);
        auto sweep=aperture_study(mesh,side,c.pupil_samples,c.threads,c.lens_mm);
        for(int i=0;i<4;++i)
            write_png(stem+"-f"+std::to_string(aperture_stops[i])+".png",sweep.images[i],0,false);
        out<<",\n    \"aperture\": {\"samples\": "<<c.pupil_samples<<", \"width\": "<<side
           <<", \"lens_mm\": "<<c.lens_mm<<", \"stops\": [10,20,30,40], \"pitch_deg\": 2, "
           <<"\"hole_deg\": 0.8, \"floor\": 0.02, \"spectrum_nm\": [400,720,20], \"yaw\": 0, \"tilt\": 0}";
    }
    out<<"\n  }\n}\n";
    std::ofstream dest(path);
    dest<<out.str();
    dest.close();
    if(!dest) throw std::runtime_error("Could not write literature report");
    if(progress) progress(100);
}
} // namespace gemtrace
