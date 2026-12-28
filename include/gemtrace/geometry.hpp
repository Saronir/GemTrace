#pragma once
#include "gemtrace/math.hpp"
#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <vector>

namespace gemtrace {
struct CutParams {
    double diameter_mm=6.5;
    double length_ratio=1.35;
    double table_ratio=.58;
    double crown_angle_deg=34.5;
    double pavilion_angle_deg=40.75;
    double girdle_ratio=.03;
    double culet_ratio=.015;
    double corner_ratio=.22;
    // Projected fraction of the girdle-to-centre radius. Omitted uses the cut default.
    std::optional<double> lower_half_ratio;
};
struct Mesh {
    std::vector<Vec3> vertices;
    std::vector<std::array<std::uint32_t,3>> triangles;
    std::vector<std::uint32_t> facet_ids;
    std::string name;
};
struct Aabb { Vec3 lo{infinity}, hi{-infinity}; };
struct MeshStats {
    std::size_t vertices=0, triangles=0, facets=0;
    double volume_mm3=0, surface_area_mm2=0;
    bool watertight=false, consistently_oriented=false, connected=false, convex=false;
};
Mesh make_cut(const std::string& style, const CutParams& params={});
// Round with a 64-facet girdle and explicit projected star length for paper comparisons.
Mesh make_paper_round(const CutParams&,double star);
// Canonical names and the presentation defaults used by the CLI/viewer.
// make_cut's omitted-parameter form retains its historical generic values.
std::vector<std::string> cut_names();
CutParams default_cut_parameters(const std::string& style);
Mesh load_obj(const std::string& path);
void write_diagram(const Mesh&,const std::string& prefix);
void save_obj(const Mesh& mesh, const std::string& path);
Aabb bounds(const Mesh& mesh);
MeshStats inspect_mesh(const Mesh& mesh);
// Current renderer supports a single convex, closed, outward-oriented solid.
void validate_mesh(const Mesh& mesh);

struct Hit {
    double t=infinity;
    Vec3 position, outward_normal;
    std::uint32_t triangle_index=0;
    bool front_face=false;
};
class Bvh {
public:
    explicit Bvh(const Mesh& mesh);
    bool intersect(const Ray& ray, double tmin, double tmax, Hit& hit) const;
    std::size_t node_count() const { return nodes_.size(); }
private:
    struct Primitive {
        Vec3 a, e1, e2, normal, centroid;
        Aabb box;
        std::uint32_t original_index;
    };
    struct Node {
        Aabb box;
        std::uint32_t first=0, count=0, left=0, right=0;
    };
    std::vector<Primitive> primitives_;
    std::vector<Node> nodes_;
    std::uint32_t build(std::uint32_t first, std::uint32_t count);
};
} // namespace gemtrace
