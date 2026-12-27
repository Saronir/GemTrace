#include "gemtrace/performance.hpp"
#include "camera.hpp"
#include "probe.hpp"
#include <atomic>
#include <chrono>
#include <exception>
#include <mutex>
#include <thread>

namespace gemtrace {
namespace {
// Artistic RGB lighting, independent of the measured return map.
// Work in linear light until the PNG writer applies the sRGB transfer curve.
double smooth(double x) {
    x=std::clamp(x,0.,1.);
    return x*x*(3-2*x);
}
double sq(double x) { return x*x; }
Vec3 backdrop(double x,double y,double bottom) {
    const double d=x-.5;
    const double z=y-(1+bottom)*.5;
    return Vec3{.00055,.00074,.0021}+
           Vec3{.008,.015,.048}*std::exp(-9*(sq(d)+sq(y-.47)))+
           Vec3{.018,.02,.063}*std::exp(-24*sq(d)-900*sq(z))+
           Vec3{.009,.04,.08}*std::exp(-62*sq(d)-8100*sq(z))+
           Vec3{.03,.007,.019}*std::exp(-100*sq(d-.06)-3400*sq(z));
}
Vec3 palette(double t) {
    // sRGB #5BCEFA, #F5A9B8, white, pink, blue.
    const Vec3 blue{.10462,.61721,.95597},pink{.91310,.39676,.47932},ice{1,1,1};
    double a=std::abs(t-.49);
    double w=smooth((a-.050)/.065),b=smooth((a-.24)/.070);
    return ice*(1-w)+pink*(w-b)+blue*b;
}
Vec3 light(Vec3 d,double t) {
    // Reflected strip lights and a broad softbox in the camera frame.
    const double u=d.x+.29*d.y-.12*d.z, v=d.y-.18*d.x+.21*d.z;
    auto strip=[](double d,double width){return smooth(1.7-std::abs(d)/width);};
    double power=.018+.095*sq(.65+.55*d.y-.35*d.x)
            +1.08*strip(u-.64,.14)+1.12*strip(u+.47,.125)
            +.60*strip(v-.85,.152)+.61*strip(v+.67,.125)
            +.33*strip(d.z-.22,.20)+.28*strip(v+.24,.06);
    double glint=1.28*strip(u+.4,.013)+1.25*strip(u-.73,.016)+1.8*strip(v-.80,.014)
            +1.65*strip(v+.52,.014);
    // Angle-dependent shift makes the colour breaks follow individual facets.
    Vec3 base=palette(t+.046*d.y-.024*d.x+.021*d.z);
    Vec3 saturated=base*base;
    return (saturated+(base-saturated)*std::min(.53*power,.67))*power+Vec3{glint};
}
// Slightly cool the shadows and roll off intense highlights.
Vec3 grade(Vec3 rgb) {
    rgb=rgb*Vec3{.99,1,1.10};
    double l=std::max({rgb.x,rgb.y,rgb.z});
    Vec3 dark{.006,.012,.049};
    rgb=rgb*(Vec3{.50,.47,.92}+Vec3{.5,.53,.08}*smooth(l/.64));
    if(l>.76) rgb*=(.76+.34*(1-std::exp(-3*(l-.76))))/l;
    return rgb+dark;
}
} // namespace

Vec3 aset_band(double cosine) {
    if(cosine<0)return {};
    if(cosine<std::sin(radians(45)))return {0,1,0};
    if(cosine<std::sin(radians(75)))return {1,0,0};
    return {0,0,1};
}
MapSet render_maps(const Mesh& mesh,const Material& material,const RenderConfig& c,
                   const ProbeSettings& settings,const std::function<void(int)>& progress) {
    using Clock=std::chrono::steady_clock;
    const auto start=Clock::now();
    validate_render_config(c);
    if(c.width<12||c.height<12||c.width>4096||c.height>4096)
        throw std::invalid_argument("Maps need 12..4096 pixels per side");
    const int grid=settings.grid;
    if((grid!=1&&grid!=2&&grid!=4&&grid!=8&&grid!=16)||
       !(settings.wavelength_nm>=380&&settings.wavelength_nm<=780))
        throw std::invalid_argument("Choose a 1, 2, 4, 8 or 16 grid and a 380..780 nm probe");
    if(c.backend=="hip"||c.precision=="float"||c.device!=-1)
        throw std::invalid_argument("Maps use CPU double precision");
    const auto [eps,n,sigma]=detail::probe_optics(mesh,material,c,settings);
    const detail::Camera camera(mesh,c);
    const Bvh bvh(mesh);
    double top=1,bottom=0;
    for(const auto p:mesh.vertices) {
        const Vec3 d=p-camera.eye;
        const double v=.5-.5*dot(d,camera.up)/(dot(d,camera.forward)*camera.tan_half);
        top=std::min(top,v);
        bottom=std::max(bottom,v);
    }
    if(!(bottom>top)) throw std::runtime_error("No projected stone height");
    MapSet out;
    out.threads=std::min(c.height,c.threads?c.threads:int(std::max(1u,std::thread::hardware_concurrency())));
    out.primary_rays=std::uint64_t(c.width)*c.height*grid*grid;
    for(auto* image:{&out.paths,&out.window,&out.pride,&out.aset}) {
        image->width=c.width;
        image->height=c.height;
        image->linear_rgb.resize(std::size_t(c.width)*c.height);
    }
    const double weight=1./(grid*grid);
    // Keep the subpixel order identical to Measure regardless of thread count.
    struct Sum {Vec3 bands; double below=0,lost=0;};
    std::vector<Sum> sums(c.height);
    auto row=[&](int y) {
        auto& sum=sums[y-1];
        std::uint64_t hits=0;
        for(int x=1;x<=c.width;++x) {
            const auto i=std::size_t(y-1)*c.width+(x-1);
            for(int u=0;u<grid;++u) for(int v=0;v<grid;++v) {
                const double dx=x-(u+.5)/grid,dy=y-(v+.5)/grid;
                const auto ray=camera.ray(dx,dy,c.width,c.height);
                const double t=(dy/c.height-top)/(bottom-top);
                Vec3 rgb{};
                auto studio=[&](Vec3 d,double power) {
                    const Vec3 local{dot(d,camera.right),dot(d,camera.up),-dot(d,camera.forward)};
                    rgb+=light(local,t)*power;
                    // The escape callback includes surface reflection as well as
                    // every split transmitted exit. Use the camera as the cone axis.
                    const auto band=aset_band(local.z)*power;
                    out.aset.linear_rgb[i]+=band*weight;
                    sum.bands+=band;
                    if(local.z<0)sum.below+=power;
                };
                const auto s=detail::trace_probe(bvh,ray,n,sigma,eps,c.max_depth,false,studio);
                if(!s.hit) {
                    out.pride.linear_rgb[i]+=backdrop(dx/c.width,dy/c.height,bottom)*weight;
                    continue;
                }
                ++hits;
                sum.lost+=s.absorbed+s.residual;
                out.paths.linear_rgb[i]+=Vec3{s.lower,s.upper,s.glare}*weight;
                out.window.linear_rgb[i]+=detail::window_colour(s)*weight;
                out.pride.linear_rgb[i]+=grade(rgb)*weight;
            }
        }
        return hits;
    };
    std::atomic<int> next{1};
    std::mutex lock;
    int done=0,last=0;
    std::exception_ptr error;
    auto worker=[&] {
        try {
            for(int y=next++;y<=c.height;y=next++) {
                const auto hits=row(y);
                std::lock_guard guard(lock);
                out.hits+=hits;
                const int percent=100*(++done)/c.height;
                if(progress&&percent>last) progress(percent);
                last=percent;
            }
        } catch(...) {
            next=c.height+1;
            std::lock_guard guard(lock);
            if(!error) error=std::current_exception();
        }
    };
    {
        std::vector<std::jthread> workers;
        for(int i=1;i<out.threads;++i) workers.emplace_back(worker);
        worker();
    }
    if(error) std::rethrow_exception(error);
    if(!out.hits) throw std::runtime_error("No projected stone samples");
    if(!out.hits)throw std::runtime_error("No ASET samples");
    for(const auto& sum:sums) {
        out.bands+=sum.bands;
        out.below+=sum.below;
        out.unresolved+=sum.lost;
    }
    out.bands=out.bands/double(out.hits);
    out.below/=out.hits;
    out.unresolved/=out.hits;
    out.seconds=std::chrono::duration<double>(Clock::now()-start).count();
    return out;
}
} // namespace gemtrace
