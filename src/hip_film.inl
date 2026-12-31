// Included from renderer_hip.hip.cpp only in the performance build.
namespace {
using Clock=std::chrono::steady_clock;
double milliseconds(Clock::time_point start) {
    return std::chrono::duration<double,std::milli>(Clock::now()-start).count();
}

void rt_check(hiprtError error,const char* label) {
    if(error!=hiprtSuccess)
        throw std::runtime_error(std::string(label)+" failed (HIP RT "+std::to_string(int(error))+")");
}

struct RtGeometry {
    hiprtContext context=nullptr;
    hiprtGeometry geometry=nullptr;

    RtGeometry()=default;
    RtGeometry(const RtGeometry&)=delete;
    RtGeometry& operator=(const RtGeometry&)=delete;
    ~RtGeometry() {
        if(geometry) (void)hiprtDestroyGeometry(context,geometry);
        if(context) (void)hiprtDestroyContext(context);
    }

    // Keep this separate from construction so partial builds unwind correctly.
    gpu::RtTraversal build(const gpu::HostScene<float>& host,int device,const std::filesystem::path& cache) {
        hipCtx_t ctx=nullptr;
        hip_check(hipCtxGetCurrent(&ctx),"hipCtxGetCurrent");
        if(!ctx) throw std::runtime_error("HIP has no current context");
        hiprtContextCreationInput creation{};
        creation.ctxt=ctx;
        creation.device=device;
        creation.deviceType=hiprtDeviceAMD;
        rt_check(hiprtCreateContext(HIPRT_API_VERSION,creation,context),"hiprtCreateContext");
        rt_check(hiprtSetCacheDirPath(context,cache.c_str()),"hiprtSetCacheDirPath");

        // Use explicit rounded endpoints in software BVH order. A primitive ID
        // therefore indexes the same triangle table on either path.
        if(host.triangles.size()>UINT32_MAX/3) throw std::invalid_argument("HIP RT triangle limit");
        std::vector<float3> vertices;
        vertices.reserve(3*host.triangles.size());
        for(const auto& tri:host.triangles)
            for(const auto v:{tri.a,tri.b,tri.c}) vertices.push_back(make_float3(v.x,v.y,v.z));
        DeviceBuffer<float3> positions(vertices.size());
        positions.upload(vertices.data());
        hiprtGeometryBuildInput input{};
        input.type=hiprtPrimitiveTypeTriangleMesh;
        auto& triangles=input.primitive.triangleMesh;
        triangles.vertices=positions.get();
        triangles.vertexCount=static_cast<uint32_t>(vertices.size());
        triangles.vertexStride=sizeof(float3);
        triangles.triangleCount=static_cast<uint32_t>(host.triangles.size());
        hiprtBuildOptions options{};
        options.buildFlags=hiprtBuildFlagBitPreferBalancedBuild;
        size_t bytes=0;
        rt_check(hiprtGetGeometryBuildTemporaryBufferSize(context,input,options,bytes),"HIP RT scratch size");
        DeviceBuffer<unsigned char> scratch(bytes);
        rt_check(hiprtCreateGeometry(context,input,options,geometry),"hiprtCreateGeometry");
        rt_check(hiprtBuildGeometry(context,hiprtBuildOperationBuild,input,options,scratch.get(),nullptr,geometry),
                 "hiprtBuildGeometry");
        hip_check(hipDeviceSynchronize(),"HIP RT geometry build");
        // The pinned library can downgrade its builder if the runtime compiler
        // is older than hipcc. Never traverse such a BVH with a BVH8 kernel.
        hiprt::GeomHeader header{};
        hip_check(hipMemcpy(&header,geometry,sizeof(header),hipMemcpyDeviceToHost),"read HIP RT header");
        if(header.m_rtip!=31)
            throw std::runtime_error("HIP RT did not build RT IP 3.1 geometry. Check HIPRTC and driver versions.");
        return {geometry,triangles.triangleCount};
    }
};

struct Event {
    hipEvent_t handle{};
    Event() { hip_check(hipEventCreate(&handle),"hipEventCreate"); }
    Event(const Event&)=delete;
    Event& operator=(const Event&)=delete;
    ~Event() { (void)hipEventDestroy(handle); }
    void record() { hip_check(hipEventRecord(handle,nullptr),"hipEventRecord"); }
};

using Schedule=std::vector<std::vector<double>>;
Schedule read_schedule(const std::string& path,const RenderConfig& config) {
    std::ifstream input(path);
    if(!input) throw std::invalid_argument("Cannot open elevation schedule");
    Schedule schedule;
    std::string line;
    while(std::getline(input,line)) {
        std::istringstream row(line);
        std::vector<double> angles;
        double a;
        while(row>>std::ws && !row.eof()) {
            if(!(row>>a)||!std::isfinite(a)||std::abs(a)>89.9||angles.size()==64)
                throw std::invalid_argument("Invalid shutter elevation in schedule");
            angles.push_back(a);
        }
        if(angles.empty()||config.spp%(8*angles.size())||
           (!schedule.empty() && angles.size()!=schedule.front().size())||schedule.size()>=3601)
            throw std::invalid_argument("Use 1..3601 equal-width exposures, whole spectral packets per stratum");
        schedule.push_back(std::move(angles));
    }
    if(input.bad()||schedule.empty()) throw std::invalid_argument("Empty or unreadable elevation schedule");
    return schedule;
}

struct FilmWork {
    const Mesh& mesh;
    const Material& material;
    const HipDeviceInfo& device;
    RenderConfig config;
    gpu::HostScene<float> host;
    std::vector<gpu::PixelAccum> accum;
    DeviceScene<float> storage;
    Event start,stop;

    FilmWork(const Mesh& m,const Material& mat,const HipDeviceInfo& d,const RenderConfig& c,bool software)
      : mesh(m),material(mat),device(d),config(c),host(mesh,material,c),
        accum(size_t(c.width)*c.height),storage(host,accum.size(),software) {}

    struct Timing {
        double gpu_ms=0,replay_ms=0;
        uint64_t paths=0,surfaces=0,replays=0,float_errors=0;
    };

    template<class Traversal>
    RenderResult exposure(const std::vector<double>& angles,Traversal closest,Timing& time) {
        RenderResult sum;
        const auto seed=config.seed;
        for(size_t k=0;k<angles.size();++k) {
            config.elevation_deg=angles[k];
            config.seed=seed+UINT64_C(0x9e3779b97f4a7c15)*k;
            host.settings.seed=config.seed;
            host.set_camera(mesh,config);
            const auto view=storage.view(host);
            storage.film.clear();
            // Only the primary transport launches are inside the device events.
            // Time download, numerical recovery and accumulation on the host clock.
            start.record();
            const int packets=config.spp/8,batch=config.gpu_batch_spp/8;
            for(int i=0;i<packets;i+=batch)
                storage.launch(view,accum.size(),i,std::min(batch,packets-i),nullptr,closest);
            stop.record();
            hip_check(hipEventSynchronize(stop.handle),"HIP film transport");
            float elapsed=0;
            hip_check(hipEventElapsedTime(&elapsed,start.handle,stop.handle),"hipEventElapsedTime");
            time.gpu_ms+=elapsed;
            storage.film.download(accum.data());
            const auto retry=gpu::check_medium(host.settings,accum,true,[&](const auto& indices) {
                const auto before=Clock::now();
                const gpu::HostScene<double> precise(mesh,material,config);
                auto pixels=trace_pixels(precise,config,device,{},indices);
                time.replay_ms+=milliseconds(before);
                return pixels;
            });
            time.replays+=retry.pixels;
            time.float_errors+=retry.failed_paths;
            auto part=gpu::finish_host_result(host,accum);
            if(part.stats.medium_errors||part.stats.depth_terminated||part.stats.paths!=accum.size()*config.spp)
                throw std::runtime_error("Incomplete transport in timed film");
            time.paths+=part.stats.paths;
            time.surfaces+=part.stats.surface_hits;
            if(!k) sum=std::move(part);
            else for(size_t i=0;i<accum.size();++i) sum.linear_rgb[i]+=part.linear_rgb[i];
        }
        config.seed=seed;
        for(auto& rgb:sum.linear_rgb) rgb=rgb/double(angles.size());
        return sum;
    }

    template<class Traversal>
    void run(const Schedule& schedule,const std::filesystem::path& output,int warmup,Traversal closest,
             double setup_ms,int driver,int rtc_major,int rtc_minor) {
        constexpr bool rt=std::is_same_v<Traversal,gpu::RtTraversal>;
        std::ofstream log(output/"timings.csv");
        log.exceptions(std::ios::badbit|std::ios::failbit);
        log<<"phase,frame,traversal,device,pci,arch,driver,hiprtc,rtip,setup_ms,device_ms,trace_ms,replay_ms,png_ms,"
              "paths,surface_hits,replayed_pixels,float_errors\n"<<std::setprecision(12);
        for(int i=-warmup;i<int(schedule.size());++i) {
            const bool timed=i>=0;
            const size_t frame=timed?size_t(i):schedule.size()/2;
            Timing timing;
            const auto start_frame=Clock::now();
            const auto result=exposure(schedule[frame],closest,timing);
            const double trace_ms=milliseconds(start_frame);
            double png_ms=0;
            if(timed) {
                std::ostringstream name;
                name<<std::setw(5)<<std::setfill('0')<<frame<<".png";
                const auto encode=Clock::now();
                write_png((output/name.str()).string(),result,config.exposure);
                png_ms=milliseconds(encode);
            }
            log<<(timed?"timed":"warmup")<<','<<frame<<','<<(rt?"hiprt":"software")<<','<<device.id<<','
               <<device.pci_bus_id<<','<<device.architecture<<','<<driver<<','<<rtc_major<<'.'<<rtc_minor<<','
               <<(rt?31:0)<<','<<setup_ms<<','<<timing.gpu_ms<<','<<trace_ms<<','<<timing.replay_ms<<','
               <<png_ms<<','<<timing.paths<<','<<timing.surfaces<<','<<timing.replays<<','<<timing.float_errors
               <<std::endl;
        }
    }
};
} // namespace

void benchmark_hip_film(const Mesh& mesh,const Material& material,const RenderConfig& config,
                        const std::string& path,const std::string& output,const std::string& traversal,int warmup) {
    validate_render_config(config);
    if(config.backend!="hip"||config.precision!="auto"||config.mode!="beauty"||
       config.birefringence!="off"||config.fluorescence.enabled()||config.camera_distance_mm<=0||
       (traversal!="software"&&traversal!="hiprt")||warmup<0||warmup>100)
        throw std::invalid_argument("Use HIP auto precision, passive beauty, fixed radius, "
                                    "software or hiprt traversal and 0..100 warmup frames");
    const auto schedule=read_schedule(path,config);
    auto part=config;
    part.spp/=int(schedule.front().size());
    const auto base=std::filesystem::absolute(output);
    if(std::filesystem::exists(base)) throw std::invalid_argument("Choose a new HIP film output directory");
    const auto begin=Clock::now();
    const auto device=choose_device(hip_devices(),part.device);
    if(device.architecture.substr(0,device.architecture.find(':'))!="gfx1201")
        throw std::invalid_argument("Select a gfx1201 GPU with --device for this benchmark");
    DeviceScope scope(device.id);
    int driver=0,major=0,minor=0;
    hip_check(hipDriverGetVersion(&driver),"hipDriverGetVersion");
    // HIPRTC reports its own API version, which need not be the ROCm version.
    if(driver<70000000 || hiprtcVersion(&major,&minor)!=HIPRTC_SUCCESS)
        throw std::runtime_error("Use matching ROCm 7+ HIP driver and HIPRTC libraries for RT IP 3.1");
    if(!std::filesystem::create_directories(base)) throw std::runtime_error("Film output directory in use");
    FilmWork work(mesh,material,device,part,traversal=="software");
    if(traversal=="hiprt") {
        RtGeometry geometry;
        const auto closest=geometry.build(work.host,device.id,base.parent_path()/"hiprt-cache");
        work.run(schedule,base,warmup,closest,milliseconds(begin),driver,major,minor);
    } else {
        work.run(schedule,base,warmup,gpu::SoftwareTraversal{},milliseconds(begin),driver,major,minor);
    }
}
