#include "gemtrace/renderer.hpp"
#include "gemtrace/spectrum.hpp"
#include <bit>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <vector>

namespace gemtrace {
namespace {
using Bytes=std::vector<unsigned char>;
void u32(Bytes& out,std::uint32_t v) {
    for(int shift=24;shift>=0;shift-=8) out.push_back(static_cast<unsigned char>((v>>shift)&255));
}
std::uint32_t crc32(const unsigned char* begin,std::size_t size) {
    std::uint32_t crc=0xffffffffu;
    for(std::size_t i=0;i<size;++i) {
        crc^=begin[i];
        for(int b=0;b<8;++b) crc=(crc>>1)^(0xedb88320u & (0u-(crc&1u)));
    }
    return ~crc;
}
void chunk(Bytes& out,const char* type,const Bytes& data) {
    u32(out,static_cast<std::uint32_t>(data.size()));
    const auto start=out.size();
    out.insert(out.end(),type,type+4);out.insert(out.end(),data.begin(),data.end());
    u32(out,crc32(out.data()+start,4+data.size()));
}
void validate_image(const RenderResult& image) {
    if(image.width<1||image.height<1||image.linear_rgb.size()!=static_cast<std::size_t>(image.width)*image.height)
        throw std::invalid_argument("Invalid image dimensions");
}
void ensure_parent(const std::string& path) {
    auto parent=std::filesystem::path(path).parent_path();
    if(!parent.empty()) std::filesystem::create_directories(parent);
}
} // namespace
void write_png(const std::string& path,const RenderResult& image,double exposure,bool tone_map) {
    validate_image(image);
    if(!std::isfinite(exposure)||std::abs(exposure)>32) throw std::invalid_argument("Exposure must be finite and within +/-32 stops");
    ensure_parent(path);
    Bytes raw;raw.reserve((static_cast<std::size_t>(image.width)*3+1)*image.height);
    const double scale=std::exp2(exposure);
    for(int y=0;y<image.height;++y) {
        raw.push_back(0);
        for(int x=0;x<image.width;++x) {
            Vec3 rgb=image.linear_rgb[static_cast<std::size_t>(y)*image.width+x]*scale;
            rgb=max_components(rgb,Vec3{});
            if(tone_map) rgb=rgb/(1+dot(rgb,Vec3{.2126,.7152,.0722}));
            for(int c=0;c<3;++c) raw.push_back(static_cast<unsigned char>(std::lround(255*std::clamp(linear_to_srgb(rgb[c]),0.0,1.0))));
        }
    }
    // PNG with standards-compliant stored DEFLATE blocks: no zlib dependency.
    Bytes zlib{0x78,0x01};
    for(std::size_t i=0;i<raw.size();) {
        const auto n=static_cast<std::uint16_t>(std::min<std::size_t>(65535,raw.size()-i));
        const auto complement=static_cast<std::uint16_t>(~n);
        zlib.push_back(i+n==raw.size()?1:0);
        zlib.push_back(n&255);zlib.push_back(n>>8);
        zlib.push_back(complement&255);zlib.push_back(complement>>8);
        zlib.insert(zlib.end(),raw.begin()+static_cast<std::ptrdiff_t>(i),raw.begin()+static_cast<std::ptrdiff_t>(i+n));i+=n;
    }
    std::uint32_t a=1,b=0;
    for(unsigned char value:raw) {a=(a+value)%65521;b=(b+a)%65521;}
    u32(zlib,(b<<16)|a);
    Bytes png{137,80,78,71,13,10,26,10},ihdr;
    u32(ihdr,static_cast<std::uint32_t>(image.width));u32(ihdr,static_cast<std::uint32_t>(image.height));
    ihdr.insert(ihdr.end(),{8,2,0,0,0});
    chunk(png,"IHDR",ihdr);chunk(png,"sRGB",Bytes{0});chunk(png,"IDAT",zlib);chunk(png,"IEND",{});
    std::ofstream out(path,std::ios::binary);
    out.write(reinterpret_cast<const char*>(png.data()),static_cast<std::streamsize>(png.size()));
    if(!out) throw std::runtime_error("Could not write PNG: "+path);
}
void write_pfm(const std::string& path,const RenderResult& image) {
    validate_image(image);ensure_parent(path);
    std::ofstream out(path,std::ios::binary);
    out<<"PF\n"<<image.width<<" "<<image.height<<"\n-1.0\n";
    for(int y=image.height-1;y>=0;--y) for(int x=0;x<image.width;++x) {
        const auto& pixel=image.linear_rgb[static_cast<std::size_t>(y)*image.width+x];
        for(int c=0;c<3;++c) {
            const auto bits=std::bit_cast<std::uint32_t>(static_cast<float>(pixel[c]));
            const unsigned char bytes[]{static_cast<unsigned char>(bits&255),static_cast<unsigned char>((bits>>8)&255),static_cast<unsigned char>((bits>>16)&255),static_cast<unsigned char>((bits>>24)&255)};
            out.write(reinterpret_cast<const char*>(bytes),4);
        }
    }
    if(!out) throw std::runtime_error("Could not write PFM: "+path);
}
} // namespace gemtrace
