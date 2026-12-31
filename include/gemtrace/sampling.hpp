#pragma once
#include "gemtrace/math.hpp"
#include <bit>
#include <utility>

namespace gemtrace::sampling {
// Randomize each pixel independently. Spatial scrambling uses a separate
// stream so the path and spectrum seeds do not change with this switch.
struct PixelSequence {
    unsigned nx, ny, mask;
    std::uint32_t dx,dy;
    explicit PixelSequence(unsigned n, std::uint64_t seed) : nx(1),ny(1),mask(0) {
        Rng r(seed);
        dx=static_cast<std::uint32_t>(r.next()>>32);
        dy=static_cast<std::uint32_t>(r.next()>>32);
        if(n) {
            nx=1u<<(std::bit_width(n)/2);
            ny=n/nx;
            mask=dx&(n-1);
        }
    }
    // Each dyadic cell occurs once, with a random XOR permutation to keep
    // the marginal camera position uniform even conditional on packet index.
    std::pair<double,double> stratified(unsigned i,double x,double y) const {
        i^=mask;
        return {(i%nx+x)/nx,(i/nx+y)/ny};
    }
    // First two Sobol dimensions in Gray-code order. The dimension-two
    // recurrence uses x + 1. An independent digital shift randomizes the net.
    std::pair<double,double> sobol(unsigned i) const {
        auto x=dx,y=dy;
        std::uint32_t a=1u<<31,b=a;
        for(unsigned bits=i^(i>>1);bits;bits>>=1) {
            if(bits&1) { x^=a; y^=b; }
            a>>=1;
            b^=b>>1;
        }
        return {(x+.5)*0x1p-32,(y+.5)*0x1p-32};
    }
};
} // namespace gemtrace::sampling
