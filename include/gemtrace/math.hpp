#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>

namespace gemtrace {
inline constexpr double pi = 3.14159265358979323846;
inline constexpr double infinity = std::numeric_limits<double>::infinity();
inline constexpr double radians(double degrees) { return degrees * pi / 180.0; }

struct Vec3 {
    double x = 0, y = 0, z = 0;
    constexpr Vec3() = default;
    constexpr explicit Vec3(double v) : x(v), y(v), z(v) {}
    constexpr Vec3(double xx, double yy, double zz) : x(xx), y(yy), z(zz) {}
    double& operator[](int i) { return i == 0 ? x : (i == 1 ? y : z); }
    double operator[](int i) const { return i == 0 ? x : (i == 1 ? y : z); }
    Vec3& operator+=(Vec3 b) { x += b.x; y += b.y; z += b.z; return *this; }
    Vec3& operator*=(double s) { x *= s; y *= s; z *= s; return *this; }
};
inline constexpr Vec3 operator+(Vec3 a, Vec3 b) { return {a.x+b.x, a.y+b.y, a.z+b.z}; }
inline constexpr Vec3 operator-(Vec3 a, Vec3 b) { return {a.x-b.x, a.y-b.y, a.z-b.z}; }
inline constexpr Vec3 operator-(Vec3 a) { return {-a.x, -a.y, -a.z}; }
inline constexpr Vec3 operator*(Vec3 a, double b) { return {a.x*b, a.y*b, a.z*b}; }
inline constexpr Vec3 operator*(double a, Vec3 b) { return b*a; }
inline constexpr Vec3 operator/(Vec3 a, double b) { return a*(1.0/b); }
inline constexpr Vec3 operator*(Vec3 a, Vec3 b) { return {a.x*b.x, a.y*b.y, a.z*b.z}; }
inline constexpr double dot(Vec3 a, Vec3 b) { return a.x*b.x+a.y*b.y+a.z*b.z; }
inline constexpr Vec3 cross(Vec3 a, Vec3 b) { return {a.y*b.z-a.z*b.y, a.z*b.x-a.x*b.z, a.x*b.y-a.y*b.x}; }
inline double length(Vec3 a) { return std::sqrt(dot(a,a)); }
inline Vec3 normalize(Vec3 a) { const double l=length(a); return l>0 ? a/l : Vec3{}; }
inline Vec3 min_components(Vec3 a, Vec3 b) { return {std::min(a.x,b.x), std::min(a.y,b.y), std::min(a.z,b.z)}; }
inline Vec3 max_components(Vec3 a, Vec3 b) { return {std::max(a.x,b.x), std::max(a.y,b.y), std::max(a.z,b.z)}; }
inline bool finite(Vec3 a) { return std::isfinite(a.x)&&std::isfinite(a.y)&&std::isfinite(a.z); }
inline Vec3 reflect(Vec3 incident, Vec3 normal) { return incident-2.0*dot(incident,normal)*normal; }

struct Ray { Vec3 origin; Vec3 direction; };

class Rng {
public:
    explicit Rng(std::uint64_t seed) : state_(seed) {}
    std::uint64_t next() {
        state_ += UINT64_C(0x9e3779b97f4a7c15);
        std::uint64_t z = state_;
        z = (z ^ (z >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
        z = (z ^ (z >> 27)) * UINT64_C(0x94d049bb133111eb);
        return z ^ (z >> 31);
    }
    double uniform() { return static_cast<double>(next() >> 11)*0x1.0p-53; }
private:
    std::uint64_t state_;
};
} // namespace gemtrace
