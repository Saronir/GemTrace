#include <hip/hip_runtime.h>
#include "gemtrace/hip_backend.hpp"
#include "gemtrace/gpu_transport.hpp"
#include <algorithm>
#include <chrono>
#include <cstddef>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <type_traits>
#include <utility>
#ifdef GEMTRACE_HIPRT_BENCH
#include <hip/hiprtc.h>
#include "hiprt_traversal.hpp"
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#endif

namespace gemtrace {
namespace {

// Keep the compiler's workgroup contract and the actual launch in sync.
constexpr unsigned transport_block_size=64;

void hip_check(hipError_t status,const char* operation) {
    if(status!=hipSuccess)
        throw std::runtime_error(std::string(operation)+" failed: "+hipGetErrorName(status)+" ("+hipGetErrorString(status)+
            "). Check the installed HIP runtime/driver, selected device and available GPU memory.");
}

template<class T> std::size_t byte_count(std::size_t count) {
    if(count>std::numeric_limits<std::size_t>::max()/sizeof(T))
        throw std::overflow_error("HIP allocation size exceeds the host address space");
    return count*sizeof(T);
}

class DeviceScope {
public:
    explicit DeviceScope(int chosen) {
        hip_check(hipGetDevice(&previous_),"hipGetDevice");
        hip_check(hipSetDevice(chosen),"hipSetDevice");
    }
    ~DeviceScope() { (void)hipSetDevice(previous_); }
    DeviceScope(const DeviceScope&)=delete;
    DeviceScope& operator=(const DeviceScope&)=delete;
private:
    int previous_=0;
};

template<class T> class DeviceBuffer {
public:
    explicit DeviceBuffer(std::size_t count) : count_(count) {
        if(count_) hip_check(hipMalloc(reinterpret_cast<void**>(&data_),byte_count<T>(count_)),"hipMalloc");
    }
    ~DeviceBuffer() { if(data_) (void)hipFree(data_); }
    DeviceBuffer(const DeviceBuffer&)=delete;
    DeviceBuffer& operator=(const DeviceBuffer&)=delete;
    T* get() const { return data_; }
    void upload(const T* data) {
        if(count_) hip_check(hipMemcpy(data_,data,byte_count<T>(count_),hipMemcpyHostToDevice),"HIP scene upload");
    }
    void clear() {
        if(count_) hip_check(hipMemset(data_,0,byte_count<T>(count_)),"HIP film initialization");
    }
    void download(T* data) const {
        if(count_) hip_check(hipMemcpy(data,data_,byte_count<T>(count_),hipMemcpyDeviceToHost),"HIP film download");
    }
private:
    T* data_=nullptr;
    std::size_t count_=0;
};

template<class Real,class Traversal>
__global__ __launch_bounds__(transport_block_size)
void transport_kernel(gpu::SceneView<Real> scene,gpu::PixelAccum* accum,
                      std::size_t pixel_count,int first_packet,int packets,
                      const std::uint32_t* pixel_indices,Traversal closest) {
    const auto index=static_cast<std::size_t>(blockIdx.x)*blockDim.x+threadIdx.x;
    if(index<pixel_count) {
        // Each thread owns one film record. Keep its current batch's sums and
        // counters private, then write the persistent GPU record only once.
        auto pixel=accum[index];
        // A compact replay buffer still addresses the original camera and RNG.
        const auto original=pixel_indices ? pixel_indices[index] : index;
        gpu::accumulate_packets(scene,original,first_packet,packets,pixel,closest);
        accum[index]=pixel;
    }
}

HipDeviceInfo choose_device(const std::vector<HipDeviceInfo>& devices,int requested) {
    if(devices.empty()) throw std::runtime_error(
        "No HIP GPU is available. Check the AMD driver and device access, or explicitly select --backend cpu.");
    if(requested>=0) {
        for(const auto& device:devices) if(device.id==requested) return device;
        throw std::invalid_argument("HIP device "+std::to_string(requested)+
            " is not available. Run `gemtrace devices` to list valid device IDs.");
    }
    // Discrete devices take priority over Raphael-class integrated adapters.
    // Among them, prefer the explicitly targeted gfx1201 architecture.
    const auto score=[](const HipDeviceInfo& device) {
        return std::make_pair(!device.integrated,
            std::make_pair(device.architecture.rfind("gfx1201",0)==0,device.total_memory_bytes));
    };
    return *std::max_element(devices.begin(),devices.end(),[&](const auto& a,const auto& b){return score(a)<score(b);});
}

// Scene allocations belong to a single render or to a complete fixed-mesh
// film. The launch shape and packet code are shared by both traversal paths.
template<class Real> struct DeviceScene {
    DeviceBuffer<gpu::Node<Real>> nodes;
    DeviceBuffer<gpu::Triangle<Real>> triangles;
    DeviceBuffer<gpu::SpectralPoint<Real>> spectral;
    DeviceBuffer<gpu::MaterialKnot> material_knots;
    DeviceBuffer<gpu::SourceKnot> source_knots;
    DeviceBuffer<gpu::PixelAccum> film;

    DeviceScene(const gpu::HostScene<Real>& host,std::size_t pixels,bool software=true)
      : nodes(software ? host.nodes.size() : 0),triangles(host.triangles.size()),spectral(host.points.size()),
        material_knots(host.material_knots.size()),source_knots(host.source_knots.size()),film(pixels) {
        nodes.upload(host.nodes.data());
        triangles.upload(host.triangles.data());
        spectral.upload(host.points.data());
        material_knots.upload(host.material_knots.data());
        source_knots.upload(host.source_knots.data());
    }

    gpu::SceneView<Real> view(const gpu::HostScene<Real>& host) const {
        auto scene=host.view();
        scene.nodes=nodes.get();scene.triangles=triangles.get();scene.spectrum.points=spectral.get();
        scene.spectrum.material_knots=material_knots.get();scene.spectrum.source_knots=source_knots.get();
        return scene;
    }

    template<class Traversal>
    void launch(const gpu::SceneView<Real>& scene,std::size_t pixels,int first,int count,
                const std::uint32_t* indices,Traversal closest) {
        const auto blocks=static_cast<unsigned>((pixels+transport_block_size-1)/transport_block_size);
        hipLaunchKernelGGL(HIP_KERNEL_NAME(transport_kernel<Real,Traversal>),dim3(blocks),
                           dim3(transport_block_size),0,0,scene,film.get(),pixels,first,count,indices,closest);
        hip_check(hipGetLastError(),"HIP transport kernel launch");
    }
};

template<class Real>
std::vector<gpu::PixelAccum> trace_pixels(const gpu::HostScene<Real>& host,const RenderConfig& config,
                              const HipDeviceInfo& device,const std::function<void(int)>& progress,
                              const std::vector<std::uint32_t>& indices={}) {
    const std::size_t pixels=indices.empty() ? static_cast<std::size_t>(config.width)*config.height : indices.size();
    std::size_t needed=0;
    const auto include_bytes=[&](std::size_t bytes) {
        if(bytes>std::numeric_limits<std::size_t>::max()-needed) throw std::overflow_error("HIP scene size overflow");
        needed+=bytes;
    };
    include_bytes(byte_count<gpu::Node<Real>>(host.nodes.size()));
    include_bytes(byte_count<gpu::Triangle<Real>>(host.triangles.size()));
    include_bytes(byte_count<gpu::SpectralPoint<Real>>(host.points.size()));
    include_bytes(byte_count<gpu::MaterialKnot>(host.material_knots.size()));
    include_bytes(byte_count<gpu::SourceKnot>(host.source_knots.size()));
    include_bytes(byte_count<std::uint32_t>(indices.size()));
    include_bytes(byte_count<gpu::PixelAccum>(pixels));
    std::size_t free_bytes=0,total_bytes=0;
    hip_check(hipMemGetInfo(&free_bytes,&total_bytes),"hipMemGetInfo");
    if(needed>free_bytes) {
        std::ostringstream message;
        message<<"HIP render requires "<<needed<<" bytes, but device "<<device.id
               <<" has only "<<free_bytes<<" bytes available. Reduce image dimensions or free GPU memory.";
        throw std::runtime_error(message.str());
    }
    DeviceScene<Real> storage(host,pixels);
    DeviceBuffer<std::uint32_t> index_map(indices.size());
    index_map.upload(indices.data());
    storage.film.clear();
    auto scene=storage.view(host);
    const int total_packets=gpu::packet_count(config.spp,scene.settings.mode);
    const int packets_per_batch=scene.settings.mode==gpu::RenderMode::Beauty ? config.gpu_batch_spp/8 : config.gpu_batch_spp;
    int reported=-1;
    for(int first=0;first<total_packets;first+=packets_per_batch) {
        const int count=std::min(packets_per_batch,total_packets-first);
        storage.launch(scene,pixels,first,count,index_map.get(),gpu::SoftwareTraversal{});
        // Surface all asynchronous execution failures at the batch that caused
        // them; never reinterpret an error as successful fallback rendering.
        hip_check(hipDeviceSynchronize(),"HIP transport kernel execution");
        if(progress) {
            const int completed=scene.settings.mode==gpu::RenderMode::Beauty ?
                std::min(config.spp,(first+count)*8) : first+count;
            const int percent=100*completed/config.spp;
            if(percent>=reported+5 || percent==100) { reported=percent;progress(percent); }
        }
    }
    std::vector<gpu::PixelAccum> accum(pixels);
    storage.film.download(accum.data());
    return accum;
}

template<class Real>
RenderResult render_on_device(const Mesh& mesh,const Material& material,const RenderConfig& config,
                              const HipDeviceInfo& device,const std::function<void(int)>& progress) {
    const auto begin=std::chrono::steady_clock::now();
    gpu::HostScene<Real> host(mesh,material,config);
    DeviceScope scope(device.id);
    auto accum=trace_pixels(host,config,device,progress);
    const auto retry=gpu::check_medium(host.settings,accum,config.precision=="auto",
        [&](const std::vector<std::uint32_t>& indices) {
            // The original device buffers have already been released. Rebuild
            // from the source mesh, never from rounded float triangles.
            const gpu::HostScene<double> precise(mesh,material,config);
            return trace_pixels(precise,config,device,{},indices);
        });
    auto result=gpu::finish_host_result(host,accum);
    if(retry.pixels) {
        result.stats.replayed_pixels=retry.pixels;
        result.stats.float_medium_errors=retry.failed_paths;
        result.backend_message="HIP double replay of "+std::to_string(retry.pixels)+
            " pixels after "+std::to_string(retry.failed_paths)+" float path errors";
    }
    result.backend="hip";result.precision=std::is_same_v<Real,float> ? "float" : "double";
    result.device_id=device.id;result.device_name=device.name;result.device_architecture=device.architecture;
    result.stats.threads=0; // CPU worker count is not a GPU occupancy measure.
    result.stats.seconds=std::chrono::duration<double>(std::chrono::steady_clock::now()-begin).count();
    return result;
}
} // namespace

bool hip_backend_compiled() { return true; }

std::vector<HipDeviceInfo> hip_devices() {
    int count=0;
    const auto status=hipGetDeviceCount(&count);
    if(status==hipErrorNoDevice) return {};
    hip_check(status,"HIP device enumeration");
    std::vector<HipDeviceInfo> result;
    result.reserve(static_cast<std::size_t>(count));
    for(int id=0;id<count;++id) {
        hipDeviceProp_t properties{};
        hip_check(hipGetDeviceProperties(&properties,id),"hipGetDeviceProperties");
        char bus_id[64]{};
        hip_check(hipDeviceGetPCIBusId(bus_id,sizeof(bus_id),id),"hipDeviceGetPCIBusId");
        result.push_back({id,properties.name,properties.gcnArchName,bus_id,
            static_cast<std::uint64_t>(properties.totalGlobalMem),properties.integrated!=0});
    }
    return result;
}

RenderResult render_hip(const Mesh& mesh,const Material& material,const RenderConfig& config,
                       const std::function<void(int)>& progress) {
    validate_render_config(config);
    if(config.birefringence!="off")
        throw std::invalid_argument("Uniaxial crystal transport is available only on the CPU");
    validate_mesh(mesh);
    const auto device=choose_device(hip_devices(),config.device);
    if(config.precision=="double") return render_on_device<double>(mesh,material,config,device,progress);
    return render_on_device<float>(mesh,material,config,device,progress);
}

#ifdef GEMTRACE_HIPRT_BENCH
#include "hip_film.inl"
#endif

} // namespace gemtrace
