#include "gemtrace/literature.hpp"
#include "gemtrace/illuminant.hpp"
#include "gemtrace/polarization.hpp"
#include "gemtrace/spectrum.hpp"
#include <algorithm>
#include <atomic>
#include <cmath>
#include <exception>
#include <map>
#include <mutex>
#include <stdexcept>
#include <thread>
#include <utility>
#include <vector>

namespace gemtrace {
namespace {
constexpr double epsilon=1e-10;
constexpr int max_bounces=256;
constexpr int replicates=8;
struct Face {
    Vec3 normal;
    double height;
    double slack(Vec3 p) const { return height-dot(normal,p); }
};
struct Solid {
    std::vector<Face> faces;
    explicit Solid(const Mesh& mesh) {
        if(mesh.facet_ids.size()!=mesh.triangles.size()) throw std::invalid_argument("Missing facet ids");
        for(std::size_t i=0;i<mesh.triangles.size();++i) {
            auto [a,b,c]=mesh.triangles[i];
            const auto p=mesh.vertices[a];
            const auto n=normalize(cross(mesh.vertices[b]-p,mesh.vertices[c]-p));
            const auto id=mesh.facet_ids[i];
            if(id>=mesh.triangles.size()) throw std::invalid_argument("Unexpected facet id");
            if(id>=faces.size()) faces.resize(id+1);
            faces[id]={n,dot(n,p)};
        }
    }
    // A convex polyhedron's next hit minimizes the positive plane distance.
    // Skipping the departing face avoids any offset of short girdle paths.
    int next(Vec3& p,Vec3 d,int from) const {
        double best=infinity;
        int face=-1;
        for(int i=0;i<int(faces.size());++i) {
            const auto& f=faces[i];
            const double cosine=dot(f.normal,d);
            if(i==from || cosine<=1e-13) continue;
            const double h=f.slack(p);
            if(h<best*cosine && h>=-epsilon) {
                best=std::max(0.,h)/cosine;
                face=i;
            }
        }
        if(face<0) throw std::runtime_error("Open optical path in convex solid");
        p+=d*best;
        return face;
    }
};

template<class Task>
void parallel(int count,int threads,Task task) {
    if(threads<0 || threads>256) throw std::invalid_argument("Threads must be in [0,256]");
    const int n=std::min(count,threads?threads:int(std::max(1u,std::thread::hardware_concurrency())));
    std::atomic<int> job{0};
    std::exception_ptr failure;
    std::mutex lock;
    auto worker=[&]{
        try {
            for(int i=job++;i<count;i=job++) task(i);
        } catch(...) {
            job=count;
            std::lock_guard guard(lock);
            if(!failure) failure=std::current_exception();
        }
    };
    {
        std::vector<std::jthread> pool;
        for(int i=1;i<n;++i) pool.emplace_back(worker);
        worker();
    }
    if(failure) std::rethrow_exception(failure);
}

struct PolarRay {
    Vec3 direction, axis;
    Stokes state;
    // Energy per unit incident flux in the local s,p frame. The s axis
    // is unchanged by a specular reflection or refraction at this plane.
    PolarRay(Vec3 d,Vec3 n,double index) {
        axis=normalize(cross(d,n));
        if(length(axis)<.5) axis=stokes_basis(d);
        state=unpolarized_column(transmission_mueller(-dot(n,d),1,index));
        if(!refract(d,n,1,index,direction)) throw std::runtime_error("Invalid crown refraction");
    }
    double split(Vec3 n,double index,Vec3& out) {
        auto s=cross(direction,n);
        if(length(s)<1e-12) s=axis;
        else s=normalize(s);
        const double c=dot(axis,s), t=dot(direction,cross(axis,s));
        const double q=state.q*(c*c-t*t)+state.u*2*c*t;
        const double u=state.u*(c*c-t*t)-state.q*2*c*t;
        state.q=q;state.u=u;
        axis=s;
        const double before=state.i;
        state=reflection_mueller(dot(direction,n),index,1)*state;
        const bool escapes=refract(direction,-n,index,1,out);
        direction=normalize(reflect(direction,n));
        return escapes ? std::max(0.,before-state.i) : 0.;
    }
};

template<int Base> double halton(int i,double shift) {
    double f=1.;
    for(;i;i/=Base) { f/=Base; shift+=f*(i%Base); }
    return shift-std::floor(shift);
}
RenderResult canvas(int w) {
    if(w<12 || w>1024) throw std::invalid_argument("Paper width must be in [12,1024]");
    RenderResult r;
    r.width=r.height=w;
    r.linear_rgb.resize(std::size_t(w)*w);
    return r;
}
} // namespace

// Reciprocity in air lets us illuminate in reverse from a small face-up
// camera. Split by the outgoing direction, not the name of the exit facet.
// A linear combination of these images corresponds to one axisymmetric dome.
CameraBasis camera_basis(const Mesh& mesh,const PaperOptions& opt) {
    if(opt.width<12 || opt.width>512 || opt.camera_grid<1 || opt.camera_grid>8 ||
       !(opt.hood>=0 && opt.hood<=45) || !(opt.camera_nm>=380 && opt.camera_nm<=780))
        throw std::invalid_argument("Camera requires 12..512 px, grid 1..8, hood 0..45 degrees and 380..780 nm");
    const Solid solid(mesh);
    const Bvh bvh(mesh);
    const auto box=bounds(mesh);
    const Vec3 eye{0,250+box.hi.y,0};
    const auto n=Material{}.ior(opt.camera_nm);
    const int w=opt.width,g=opt.camera_grid;
    const double threshold=std::cos(radians(opt.hood));
    const double pitch=(box.hi.x-box.lo.x)*1.04/w, weight=1./(g*g);
    CameraBasis result;
    result.pixels.resize(w*w);
    parallel(w,opt.threads,[&](int j) {
        for(int i=0;i<w;++i) {
            auto& pixel=result.pixels[j*w+i];
            auto add=[&](Vec3 d,double flux) {
                const int band=d.y<=0?3:(d.y<.5?2:(d.y>threshold?0:1));
                pixel.light[band]+=weight*flux;
            };
            for(int y=0;y<g;++y) for(int x=0;x<g;++x) {
                const Vec3 target=Vec3{i+(x+.5)/g-.5*w,0,j+(y+.5)/g-.5*w}*pitch;
                const Vec3 d=normalize(target-eye);
                Hit hit;
                if(!bvh.intersect({eye,d},0,infinity,hit)) continue;
                int face=int(mesh.facet_ids[hit.triangle_index]);
                auto p=hit.position;
                const auto normal=solid.faces[face].normal;
                PolarRay ray(d,normal,n);
                pixel.coverage+=weight;
                add(reflect(d,normal),1-ray.state.i);
                for(int k=0;k<max_bounces && ray.state.i>1e-6;++k) {
                    face=solid.next(p,ray.direction,face);
                    Vec3 exit;
                    const double flux=ray.split(solid.faces[face].normal,n,exit);
                    if(flux>0) add(exit,flux);
                }
                pixel.residual+=weight*ray.state.i;
            }
        }
    });
    for(const auto& pixel:result.pixels) {
        double balance=pixel.residual-pixel.coverage;
        for(int k=0;k<4;++k) {
            result.sum.light[k]+=pixel.light[k];
            balance+=pixel.light[k];
        }
        if(!(std::abs(balance)<1.e-9)) throw std::runtime_error("Camera energy imbalance");
        result.sum.coverage+=pixel.coverage;
        result.sum.residual+=pixel.residual;
    }
    if(result.sum.coverage<=0) throw std::runtime_error("Camera missed stone");
    return result;
}

WeightedReturn weighted_return(const Mesh& mesh,const PaperOptions& opt) {
    if(opt.samples<256 || opt.samples>16777216 || opt.samples%replicates)
        throw std::invalid_argument("WLR needs 256..16777216 samples, a multiple of 8");
    const Solid solid(mesh);
    const auto d65=make_illuminant("d65");
    const Material diamond;
    std::array<double,401> spectrum{},index{};
    double power=0;
    for(int j=0;j<=400;++j) {
        int nm=380+j;
        power+=d65.relative_power(nm)*cie_xyz(nm).y;
        spectrum[j]=power;
        index[j]=diamond.ior(nm);
    }
    struct Patch { Vec3 a,b,c,x,y; int face; double area; };
    std::vector<Patch> patches;
    double area=0;
    for(std::size_t i=0;i<mesh.triangles.size();++i) {
        int face=int(mesh.facet_ids[i]);
        auto n=solid.faces[face].normal;
        if(n.y<epsilon) continue;
        auto [a,b,c]=mesh.triangles[i];
        Vec3 p=mesh.vertices[a], e=mesh.vertices[b]-p, f=mesh.vertices[c]-p;
        area+=.5*length(cross(e,f));
        auto u=normalize(e);
        patches.push_back({p,e,f,u,cross(n,u),face,area});
    }
    if(!(area>0)) throw std::runtime_error("Empty crown");
    std::array<WeightedReturn,replicates> blocks{};
    parallel(replicates,opt.threads,[&](int block){
        Rng rng(opt.seed+block*UINT64_C(0x9e3779b97f4a7c15)*7);
        double shift[6];
        for(double& x:shift) x=rng.uniform();
        auto& m=blocks[block];
        const int samples=opt.samples/replicates;
        // Hemisphere of constant radiance. Sample the cosine at the
        // local facet, rejecting incident directions below the horizon.
        for(int j=1,accepted=0;accepted<samples;++j) {
            const auto& patch=*std::lower_bound(patches.begin(),patches.end(),area*halton<2>(j,shift[0]),
                [](const Patch& p,double x){return p.area<x;});
            int face=patch.face;
            auto n=solid.faces[face].normal;
            double r=halton<3>(j,shift[1]),phi=2*pi*halton<5>(j,shift[2]);
            Vec3 d=n*std::sqrt(1-r)+(patch.x*std::cos(phi)+patch.y*std::sin(phi))*std::sqrt(r);
            if(d.y<=0) continue;
            ++accepted;
            double a=std::sqrt(halton<7>(j,shift[3])),b=halton<11>(j,shift[4]);
            Vec3 p=patch.a+(patch.b*(1-b)+patch.c*b)*a;
            auto k=std::lower_bound(spectrum.begin(),spectrum.end(),power*halton<13>(j,shift[5]));
            double eta=index[k-spectrum.begin()];
            PolarRay ray(-d,n,eta);
            m.glare+=1-ray.state.i;
            for(int depth=0;depth<max_bounces && ray.state.i>.0005;++depth) {
                face=solid.next(p,ray.direction,face);
                n=solid.faces[face].normal;
                Vec3 out;
                double e=ray.split(n,eta,out);
                if(n.y>epsilon && out.y>0) {
                    m.wlr+=e*out.y*out.y;
                    m.crown+=e;
                } else m.other+=e;
            }
            m.residual+=ray.state.i;
        }
        for(double* x:{&m.wlr,&m.crown,&m.other,&m.glare,&m.residual}) *x/=samples;
    });
    WeightedReturn total;
    for(auto& b:blocks) {
        total.wlr+=b.wlr/replicates;
        total.crown+=b.crown/replicates;
        total.glare+=b.glare/replicates;
        total.other+=b.other/replicates;
        total.residual+=b.residual/replicates;
    }
    for(auto& b:blocks) total.standard_error+=(b.wlr-total.wlr)*(b.wlr-total.wlr);
    total.standard_error=std::sqrt(total.standard_error/(replicates*(replicates-1)));
    return total;
}

double index_scale() {
    const Material diamond;
    return (diamond.ior(420)-diamond.ior(620))/(diamond.ior(519)-diamond.ior(521));
}

int dispersion_bin(double mm) {
    return mm<=2 ? 0 : mm<=4.2 ? 1 : mm<=6.4 ? 2 : 3;
}

namespace {
// A virtual facet is one ordered list of planes. Replay this list in
// either direction so colour separation cannot jump across an edge to
// an unrelated virtual facet. A missing branch (TIR) has no colour pair.
bool replay(const Solid& s,const std::vector<int>& path,bool forward,Vec3 d,double n,Vec3& out) {
    auto normal=[&](std::size_t i) {
        return s.faces[path[forward ? path.size()-1-i : i]].normal;
    };
    Vec3 inside;
    if(dot(d,normal(0))>=0 || !refract(d,normal(0),1,n,inside)) return false;
    for(std::size_t j=1;j+1<path.size();++j) {
        auto face=normal(j);
        if(dot(inside,face)<=0) return false;
        inside=reflect(inside,face);
    }
    auto end=normal(path.size()-1);
    return dot(inside,end)>0 && refract(inside,-end,n,1,out);
}
// Follow the second colour in the real solid. If the path differs, the
// displacement includes a jump between virtual facets, not local dispersion.
bool partner(const Solid& solid,const std::vector<int>& path,bool forward,
             double index,Vec3& p,Vec3& d) {
    auto id=[&](std::size_t j){ return path[forward?path.size()-1-j:j]; };
    int from=id(0);
    if(!refract(d,solid.faces[from].normal,1,index,d)) return false;
    for(std::size_t j=1;j<path.size();++j) {
        int face=solid.next(p,d,from);
        if(face!=id(j)) return false;
        const auto n=solid.faces[face].normal;
        Vec3 outside;
        if(refract(d,-n,index,1,outside)) {
            d=outside;
            return j+1==path.size();
        }
        d=reflect(d,n);
        from=face;
    }
    return false;
}
Vec3 sphere_point(Vec3 p,Vec3 d,double radius) {
    const double b=dot(p,d);
    return p+d*(std::sqrt(b*b+radius*radius-dot(p,p))-b);
}
struct Pixel {
    double forward_mm=-1,reverse_mm=-1;
    int band=-1,forward=-1,reverse=-1,ring=-1,sector=-1;
};
} // namespace

PaperView primary_view(const Mesh& mesh,const PaperOptions& opt,double tilt,double yaw) {
    if(!(std::abs(tilt)<=30 && std::abs(yaw)<=1000)) throw std::invalid_argument("Invalid view angles");
    const Solid s(mesh);
    const Bvh bvh(mesh);
    const auto box=bounds(mesh);
    const double diameter=box.hi.x-box.lo.x, distance=250.;
    if(diameter>25) throw std::invalid_argument("Use a 0.01..25 mm round in the 250 mm setup");
    const int w=opt.width;
    PaperView view;
    view.tilt=tilt;
    view.yaw=yaw;
    for(auto* im:{&view.aset,&view.fire,&view.source,&view.rings,&view.sectors}) *im=canvas(w);
    const double a=radians(yaw),b=radians(tilt);
    // Match the renderer: yaw is measured from +Z toward +X. Keep the
    // camera basis continuous through zero rather than rolling at the pole.
    const Vec3 up0{0,1,0},across{std::sin(a),0,std::cos(a)};
    const auto eye_axis=up0*std::cos(b)+across*std::sin(b);
    const Vec3 right{std::cos(a),0,-std::sin(a)},up=cross(eye_axis,right);
    const Vec3 eye=eye_axis*(distance+box.hi.y);
    const Material material;
    const bool legacy=opt.spread_model=="legacy";
    if(!legacy && opt.spread_model!="figure" && opt.spread_model!="index")
        throw std::invalid_argument("Choose figure, index or legacy spread");
    const double spectral_scale=index_scale();
    const double scale=opt.spread_model=="index"?spectral_scale:figure_scale;
    const auto n=material.ior(legacy?550:519),second=material.ior(521);
    const auto blue=material.ior(420),red=material.ior(620);
    std::vector<Pixel> pixels(w*w);
    parallel(w,opt.threads,[&](int row){
        std::vector<int> path;
        for(int x=0;x<w;++x) {
            auto& pixel=pixels[row*w+x];
            auto p=(right*(x+.5-w*.5)+up*(w*.5-row-.5))*(diameter*1.04/w);
            auto d=normalize(p-eye);
            Hit hit;
            if(!bvh.intersect({eye,d},0,infinity,hit)) continue;
            p=hit.position;
            int face=int(mesh.facet_ids[hit.triangle_index]);
            path.assign(1,face);
            Vec3 inside,exit;
            if(!refract(d,s.faces[face].normal,1,n,inside)) throw std::runtime_error("Invalid primary entrance");
            pixel.band=3;
            bool found=false;
            for(int bounce=0;bounce<8192;++bounce) {
                face=s.next(p,inside,face);
                path.push_back(face);
                auto normal=s.faces[face].normal;
                if(refract(inside,-normal,n,1,exit)) {found=true;break;}
                inside=reflect(inside,normal);
            }
            if(!found) {pixel.band=4;continue;}
            const double h=dot(exit,eye_axis);
            if(h<0) continue;
            pixel.band=h<std::sin(pi/4)?0:h<std::sin(radians(75))?1:2;
            if(pixel.band==1) {
                const double azi=std::atan2(dot(exit,right),dot(exit,up))*180/pi;
                if(azi>=-30 && azi<30) {
                    pixel.sector=std::clamp(int((azi+30)/10),0,5);
                    pixel.ring=std::clamp(int((std::asin(h)*180/pi-45)/5),0,5);
                }
            }
            if(legacy) {
                for(bool forward:{true,false}) {
                    Vec3 e1,e2;
                    Vec3 start=forward ? -exit : d;
                    if(replay(s,path,forward,start,blue,e1) && replay(s,path,forward,start,red,e2))
                        (forward ? pixel.forward : pixel.reverse)=dispersion_bin(distance*length(e1-e2));
                }
                continue;
            }
            // The primary 519 nm ray goes from the eye to the source.
            // By reciprocity, sending it back from that point hits the eye.
            // Launch 521 nm on each identical incident line. Intersections
            // include the lateral displacement at the actual exit facet.
            Vec3 pos=p,dir=-exit;
            if(partner(s,path,true,second,pos,dir) && dot(dir,eye_axis)>0) {
                const double t=dot(eye-pos,eye_axis)/dot(dir,eye_axis);
                if(t>0) pixel.forward_mm=length((pos-eye)+dir*t);
            }
            pos=hit.position; dir=d;
            if(partner(s,path,false,second,pos,dir))
                pixel.reverse_mm=length(sphere_point(p,exit,distance)-sphere_point(pos,dir,distance));
            if(pixel.forward_mm>=0) pixel.forward=dispersion_bin(scale*pixel.forward_mm);
            if(pixel.reverse_mm>=0) pixel.reverse=dispersion_bin(scale*pixel.reverse_mm);
        }
    });
    const Vec3 bands[]={{0,1,0},{1,0,0},{0,0,1},{.12,.12,.12},{1,0,1}};
    const Vec3 heat[]={{.28,.043,.005},{.84,.15,.008},{1,.46,.09},{1,.95,.08}};
    const Vec3 scan[]={{1,0,0},{0,1,0},{0,0,1},{0,1,1},{1,0,1},{1,1,0}};
    double* areas[]={&view.low,&view.middle,&view.high,&view.leakage,&view.unresolved};
    for(int i=0;i<w*w;++i) {
        auto p=pixels[i];
        if(p.band<0) continue;
        ++view.hits;
        ++*areas[p.band];
        view.aset.linear_rgb[i]=bands[p.band];
        if(p.band>=3) continue;
        if(p.forward>=0) {view.fire.linear_rgb[i]=heat[p.forward]; ++view.forward[p.forward];}
        else ++view.invalid_forward;
        if(p.reverse>=0) {view.source.linear_rgb[i]=heat[p.reverse]; ++view.reverse[p.reverse];}
        else ++view.invalid_reverse;
        if(p.forward_mm*spectral_scale>6.4) ++view.index_forward;
        if(p.reverse_mm*spectral_scale>6.4) ++view.index_reverse;
        if(p.ring>=0) {
            view.rings.linear_rgb[i]=scan[p.ring];++view.radial[p.ring];
            view.sectors.linear_rgb[i]=scan[p.sector];++view.azimuth[p.sector];
        }
    }
    if(!view.hits) throw std::runtime_error("Empty projection");
    for(auto area:areas) *area/=view.hits;
    for(auto arr:{&view.forward,&view.reverse}) for(auto& v:*arr) v/=view.hits;
    for(auto arr:{&view.radial,&view.azimuth}) for(auto& v:*arr) v/=view.hits;
    view.invalid_forward/=view.hits;
    view.invalid_reverse/=view.hits;
    view.index_forward/=view.hits;
    view.index_reverse/=view.hits;
    return view;
}

// Approximate the perforated dome in Sasián Fig. 49 with circular
// apertures on concentric rings. Spacing, size and stray light are
// explicit assumptions. There is no fit to the photographs.
static bool pinhole(Vec3 dir) {
    constexpr double pitch=radians(2.), radius=radians(.4);
    if(dir.y<std::sin(radians(45)) || dir.y>std::sin(radians(75))) return false;
    const double theta=std::acos(dir.y);
    const double ring=std::round(theta/pitch)*pitch;
    if(std::abs(theta-ring)>radius) return false;
    const double step=2*pi/std::round(2*pi*std::sin(ring)/pitch);
    const double delta=std::remainder(std::atan2(dir.z,dir.x),step);
    return std::cos(ring)*dir.y+std::sin(ring)*std::sin(theta)*std::cos(delta)>=std::cos(radius);
}

// Image conjugate at the crown. The same pupil quadrature nodes are
// shared by every wavelength, so sampling noise cannot tint a white ray.
ApertureSeries aperture_study(const Mesh& mesh,int side,int samples,int threads,double focal) {
    if(!(focal>=20 && focal<=120) || side<12 || side>144 || samples<4 || samples>256)
        throw std::invalid_argument("Aperture study requires a 20..120 mm lens, 12..144 pixels and 4..256 pupil samples");
    const Solid s(mesh);
    const Bvh bvh(mesh);
    const auto box=bounds(mesh);
    const double diameter=box.hi.x-box.lo.x;
    const Vec3 eye{0,250+box.hi.y,0};
    const Material diamond;
    const auto d65=make_illuminant("d65");
    std::array<double,17> index{};
    std::array<Vec3,17> weights{};
    Vec3 white;
    for(int k=0;k<17;++k) {
        double nm=400+20*k;
        index[k]=diamond.ior(nm);
        weights[k]=cie_xyz(nm)*d65.relative_power(nm);
        white+=weights[k];
    }
    std::vector<Vec3> nodes;
    for(int i=0;i<samples;++i) {
        const double radius=std::sqrt((i+.5)/samples),angle=i*pi*(3-std::sqrt(5.));
        nodes.push_back(Vec3{std::cos(angle),0,std::sin(angle)}*radius);
    }
    ApertureSeries out;
    for(auto& frame:out.images) frame=canvas(side);
    parallel(side,threads,[&](int j) {
        for(int i=0;i<side;++i) {
            const auto target=Vec3{i+.5-side*.5,0,j+.5-side*.5}*(diameter*1.04/side);
            Hit hit;
            if(!bvh.intersect({eye,normalize(target-eye)},0,infinity,hit)) continue;
            const int entry=mesh.facet_ids[hit.triangle_index];
            const Vec3 normal=s.faces[entry].normal;
            for(int frame=0;frame<4;++frame) {
                Vec3 xyz;
                const double radius=focal/(2*aperture_stops[frame]);
                for(auto point:nodes) {
                    auto incident=normalize(hit.position-eye-point*radius);
                    for(int k=0;k<17;++k) {
                        const double n=index[k];
                        Vec3 pos=hit.position,d;
                        if(!refract(incident,normal,1,n,d)) continue;
                        int face=entry;
                        for(int bounce=0;;++bounce) {
                            if(bounce>=8192) throw std::runtime_error("Unresolved aperture ray");
                            face=s.next(pos,d,face);
                            auto next=s.faces[face].normal;
                            Vec3 exit;
                            if(refract(d,-next,n,1,exit)) {
                                if(pinhole(sphere_point(pos,exit,250.)/250.)) {
                                    const double tin=1-fresnel_dielectric(-dot(incident,normal),1,n);
                                    const double tout=1-fresnel_dielectric(dot(d,next),n,1);
                                    xyz+=weights[k]*(tin*tout);
                                }
                                break;
                            }
                            d=reflect(d,next);
                        }
                    }
                }
                // Exposure is normalized by aperture area. Hold a weak
                // achromatic floor constant to represent stray light.
                out.images[frame].linear_rgb[j*side+i]=xyz_to_linear_srgb(xyz/(samples*white.y))+Vec3{.02};
            }
        }
    });
    return out;
}

namespace {
// Collimated normal incidence gives a parallel beam for every facet
// sequence. Subdivide its convex footprint exactly at facet boundaries.
// This avoids binning point rays in image pixels or joining unrelated
// streaks just because they land near one another on the hemisphere.
using Polygon=std::vector<Vec3>;
using Edges=std::vector<std::vector<int>>;
Edges neighbours(const Mesh& m,const Solid& s) {
    Edges adjacent(s.faces.size());
    std::map<std::pair<unsigned,unsigned>,int> seen;
    for(std::size_t i=0;i<m.triangles.size();++i) {
        auto t=m.triangles[i];
        int face=m.facet_ids[i];
        for(int j=0;j<3;++j) {
            auto [entry,first]=seen.emplace(std::minmax(t[j],t[(j+1)%3]),face);
            if(!first && entry->second!=face) {
                adjacent[face].push_back(entry->second);
                adjacent[entry->second].push_back(face);
            }
        }
    }
    return adjacent;
}
double area_of(const Polygon& p) {
    Vec3 sum;
    for(std::size_t j=2;j<p.size();++j) sum+=cross(p[j-1]-p[0],p[j]-p[0]);
    return .5*length(sum);
}
Polygon split_polygon(Polygon& p,const Face& plane) {
    Polygon keep,other;
    auto last=p.back();
    double a=plane.slack(last);
    for(auto v:p) {
        double b=plane.slack(v);
        if((a<0)!=(b<0)) {
            auto cut=last+(v-last)*(a/(a-b));
            keep.push_back(cut); other.push_back(cut);
        }
        (b>=0 ? keep : other).push_back(v);
        last=v; a=b;
    }
    p.swap(keep);
    return other;
}
// First spatial moment of a uniform beam on a planar polygon. Use
// triangle areas, since clipping produces unequal edges and thin slivers.
Vec3 centroid(const Polygon& p) {
    Vec3 m;
    double total=0;
    for(std::size_t i=2;i<p.size();++i) {
        const double a=length(cross(p[i-1]-p[0],p[i]-p[0]));
        m+=(p[0]+p[i-1]+p[i])*a;
        total+=a;
    }
    return total>0?m/(3*total):p.front();
}
struct Spot { Vec3 direction; double flux=0; };
struct Beam : Spot { Vec3 moment; };
struct Channel {
    std::map<std::string,Beam> paths;
    double residual=0,emerged=0;
};
// The two supported profiles are invariant under the 16 operations
// of D8. Trace only a half-sector, then reconstruct the ordered paths
// before calculating the peak. A mirror can map a path onto itself.
struct Symmetry {
    double c,s,z;
    std::vector<unsigned char> ids;
    Vec3 apply(Vec3 v) const {
        return {v.x*c-v.z*s*z,v.y,v.x*s+v.z*c*z};
    }
    Symmetry(const Solid& solid,int i)
        : c(std::cos(i*pi/4)),s(std::sin(i*pi/4)),z(i<8?1.:-1.) {
        for(auto& f:solid.faces) {
            Vec3 n=apply(f.normal);
            auto same=std::find_if(solid.faces.begin(),solid.faces.end(),
                                   [&](Face x){return length(n-x.normal)<1e-8;});
            if(same==solid.faces.end()) throw std::invalid_argument("Fire study needs eightfold symmetry");
            ids.push_back(static_cast<unsigned char>(same-solid.faces.begin()));
        }
    }
};
struct BeamTrace {
    const Solid& solid;
    const Edges& edges;
    double n;
    Channel& channel;
    std::string path;
    bool positions;

    void follow(Polygon poly,PolarRay ray,double fraction,int from,int partitions=0) {
        double energy=fraction*ray.state.i;
        if(energy<1.e-8 || ray.state.i<.0005 || path.size()>=max_bounces) {
            channel.residual+=energy;
            return;
        }
        if(partitions>150) throw std::runtime_error("Failed beam partition");
        Vec3 centre;
        for(auto v:poly) centre+=v;
        centre=centre/double(poly.size());
        const Vec3 d=ray.direction;
        const int to=solid.next(centre,d,from);
        const auto& end=solid.faces[to];
        const auto scale=d/dot(end.normal,d);
        const double start_area=area_of(poly);
        if(!(start_area>0)) throw std::runtime_error("Degenerate beam");
        // Pull each edge of the destination facet back to the starting
        // plane. Pieces outside that edge must encounter another face.
        for(int neighbour:edges[to]) {
            const auto& f=solid.faces[neighbour];
            const double factor=dot(f.normal,scale);
            if(factor<=0) continue;
            const Face clip{f.normal-end.normal*factor,f.height-end.height*factor};
            if(std::none_of(poly.begin(),poly.end(),[&](Vec3 p){return clip.slack(p)<-1.e-12;})) continue;
            auto outside=split_polygon(poly,clip);
            double share=area_of(outside)/start_area;
            if(share>0) follow(std::move(outside),ray,fraction*share,from,partitions+1);
            if(poly.size()<3) return;
        }
        fraction*=area_of(poly)/start_area;
        if(fraction<=0) return;
        for(auto& p:poly) p+=scale*end.slack(p);
        Vec3 exit;
        const double flux=ray.split(end.normal,n,exit)*fraction;
        path.push_back(char(to));
        channel.emerged+=flux;
        if(exit.y>0 && end.normal.y>epsilon && flux>0) {
            auto& point=channel.paths[path];
            point.direction=exit;
            point.flux+=flux;
            if(positions) point.moment+=centroid(poly)*flux;
        }
        follow(std::move(poly),ray,fraction,to);
        path.pop_back();
    }
};
} // namespace

StreakFire streak_fire(const Mesh& mesh,const PaperOptions& opt) {
    StreakFire result;
    result.infinity_map=canvas(opt.width);
    const Solid s(mesh);
    if(s.faces.size()>256) throw std::invalid_argument("Too many faces for paper round");
    const auto edges=neighbours(mesh,s);
    constexpr int colours=41;
    std::array<Channel,colours> channels;
    const Material diamond;
    const auto d65=make_illuminant("d65");
    double projected=0;
    for(auto t:mesh.triangles) {
        auto a=mesh.vertices[t[0]];
        projected+=.5*std::max(0.,cross(mesh.vertices[t[1]]-a,mesh.vertices[t[2]]-a).y);
    }
    std::vector<Symmetry> transforms;
    for(int i=0;i<16;++i) transforms.emplace_back(s,i);
    parallel(colours,opt.threads,[&](int j) {
        auto& channel=channels[j];
        Channel wedge;
        BeamTrace trace{s,edges,diamond.ior(380+10*j),wedge,{},opt.spots};
        for(std::size_t i=0;i<mesh.triangles.size();++i) {
            int face=mesh.facet_ids[i];
            auto n=s.faces[face].normal;
            if(n.y<=epsilon) continue;
            auto t=mesh.triangles[i];
            Polygon poly{mesh.vertices[t[0]],mesh.vertices[t[1]],mesh.vertices[t[2]]};
            split_polygon(poly,{{0,0,-1},0});
            if(poly.size()<3) continue;
            split_polygon(poly,{{-std::tan(pi/8),0,1},0});
            double fraction=area_of(poly)*n.y/projected;
            if(fraction<1e-15) continue;
            PolarRay ray({0,-1,0},n,trace.n);
            wedge.emerged+=(1-ray.state.i)*fraction;
            trace.path.assign(1,char(face));
            trace.follow(std::move(poly),ray,fraction,face);
        }
        channel.emerged=wedge.emerged*16;
        channel.residual=wedge.residual*16;
        const double intensity=d65.relative_power(380+10*j)*cie_xyz(380+10*j).y;
        for(auto& [path,spot]:wedge.paths) {
            if(spot.flux*intensity<1.e-8) continue;
            std::string key=path;
            for(auto& op:transforms) {
                for(std::size_t i=0;i<path.size();++i) key[i]=char(op.ids[static_cast<unsigned char>(path[i])]);
                auto& copy=channel.paths[key];
                copy.direction=op.apply(spot.direction);
                copy.flux+=spot.flux;
                if(opt.spots) copy.moment+=op.apply(spot.moment);
            }
        }
        if(std::abs(channel.emerged+channel.residual-1)>1.e-7)
            throw std::runtime_error("Beam energy closure failed");
    });
    std::map<std::string,std::array<Spot,colours>> streaks;
    std::map<std::string,Flare> peaks;
    const auto lamp=make_illuminant("blackbody",2920);
    for(int j=0;j<colours;++j) {
        auto& ch=channels[j];
        result.residual=std::max(result.residual,ch.residual);
        const int nm=380+10*j;
        const double weight=d65.relative_power(nm)*cie_xyz(nm).y;
        const double photo_weight=lamp.relative_power(nm)*cie_xyz(nm).y;
        for(auto& [path,spot]:ch.paths) {
            if(opt.spots && spot.flux>0) {
                const double intensity=spot.flux*photo_weight;
                auto& f=peaks[path];
                if(intensity>f.flux) {
                    const auto pos=spot.moment/spot.flux;
                    f={spot.direction,sphere_point(pos,spot.direction,dome_radius),intensity,nm};
                    result.lamp_peak=std::max(result.lamp_peak,intensity);
                }
            }
            if(spot.flux*weight<1e-10) continue;
            streaks[path][j]={spot.direction,spot.flux*weight};
            result.peak=std::max(result.peak,spot.flux*weight);
        }
    }
    if(!(result.peak>0)) throw std::runtime_error("No coloured flux through the crown");
    for(const auto& [key,f]:peaks)
        if(f.flux>0 && f.flux*3000>=result.lamp_peak) result.flares.push_back(f);
    auto& image=result.infinity_map;
    auto pixel=[&](Vec3 d) {
        const double r=std::acos(std::clamp(d.y,0.,1.))/pi*.98;
        auto unit=normalize(Vec3{d.x,0,d.z});
        return std::pair{int(opt.width*(.5+r*unit.x)),int(opt.width*(.5+r*unit.z))};
    };
    // The paper describes an area but does not give its estimator.
    // Treat a spot as a disk of equal irradiance: diameter varies as
    // sqrt(flux). Integrate this equivalent width along the streak.
    // Preserve the previous unit-width, per-stone estimate for comparison.
    for(const auto& [path,points]:streaks) {
        bool contributes=false;
        double ribbon=0,brightness=0,area=0,visibility=0;
        auto finish=[&]{
            if(ribbon>0) {
                result.legacy+=ribbon*brightness;
                result.index+=area*visibility;
                contributes=true;
            }
            brightness=ribbon=area=visibility=0;
        };
        for(int j=1;j<colours;++j) {
            const auto& a=points[j-1];
            const auto& b=points[j];
            if(!a.flux || !b.flux) {finish();continue;}
            const double arc=2*std::asin(std::min(1.,.5*length(a.direction-b.direction)));
            if(arc<1e-12) continue;
            auto smooth=[](const Spot& p,double peak=reference_peak){
                const double v=3000*p.flux/peak;
                return v*v/(1+v*v);
            };
            auto weighted=[&](const Spot& p,double peak){
                return smooth(p,peak)*p.direction.y*p.direction.y;
            };
            if(ribbon==0) {
                brightness=weighted(a,result.peak);
                visibility=weighted(a,reference_peak);
            }
            ribbon+=arc;
            area+=arc*std::sqrt(.5*(a.flux+b.flux)/reference_peak);
            brightness+=weighted(b,result.peak);
            visibility+=weighted(b,reference_peak);
            result.integral+=arc*.5*(weighted(a,result.peak)+weighted(b,result.peak));
            double nm=375+10*j;
            auto rgb=max_components(xyz_to_linear_srgb(cie_xyz(nm)),Vec3{});
            rgb=rgb*(.5*(smooth(a)+smooth(b))/std::max({1.e-9,rgb.x,rgb.y,rgb.z}));
            auto [x,y]=pixel(a.direction);
            auto [u,v]=pixel(b.direction);
            int steps=std::max({1,std::abs(x-u),std::abs(y-v)});
            for(int k=0;k<=steps;++k) {
                int idx=(y+k*(v-y)/steps)*opt.width+x+k*(u-x)/steps;
                image.linear_rgb[idx]=max_components(image.linear_rgb[idx],rgb);
            }
        }
        finish();
        result.streaks+=contributes;
    }
    return result;
}
} // namespace gemtrace
