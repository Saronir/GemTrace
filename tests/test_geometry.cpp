#include "gemtrace/geometry.hpp"
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <unordered_map>

using namespace gemtrace;
namespace {
int checks=0;
void check(bool condition,const std::string& message) {
    ++checks; if (!condition) throw std::runtime_error(message);
}
template<class F> void must_throw(F function,const std::string& message) {
    bool caught=false; try { function(); } catch (const std::exception&) { caught=true; }
    check(caught,message);
}
bool brute(const Mesh& mesh,const Ray& ray,double& closest) {
    bool found=false;
    for (const auto& tri:mesh.triangles) {
        Vec3 a=mesh.vertices[tri[0]],b=mesh.vertices[tri[1]],c=mesh.vertices[tri[2]];
        Vec3 normal=normalize(cross(b-a,c-a));
        const double denom=dot(normal,ray.direction);
        if (std::abs(denom)<1e-10) continue;
        const double t=dot(normal,a-ray.origin)/denom;
        if (t<1e-8 || t>closest) continue;
        const Vec3 point=ray.origin+t*ray.direction;
        if (dot(cross(b-a,point-a),normal)<-1e-9 ||
            dot(cross(c-b,point-b),normal)<-1e-9 ||
            dot(cross(a-c,point-c),normal)<-1e-9) continue;
        closest=t; found=true;
    }
    return found;
}
void write(const std::filesystem::path& path,const std::string& data) {
    std::ofstream out(path); out<<data;
}
void planar_facets(const Mesh& mesh,const std::string& style) {
    struct Face { Vec3 point,normal; };
    std::unordered_map<std::uint32_t,Face> faces;
    const auto box=bounds(mesh);const double scale=length(box.hi-box.lo);
    for (std::size_t i=0;i<mesh.triangles.size();++i) {
        const auto t=mesh.triangles[i];
        const Vec3 a=mesh.vertices[t[0]],b=mesh.vertices[t[1]],c=mesh.vertices[t[2]];
        const Vec3 normal=normalize(cross(b-a,c-a));
        const auto [entry,inserted]=faces.emplace(mesh.facet_ids[i],Face{a,normal});
        if (!inserted) {
            check(dot(entry->second.normal,normal)>1-1e-10,style+" consistent optical normal within facet");
            for (Vec3 v:{a,b,c})
                check(std::abs(dot(entry->second.normal,v-entry->second.point))<scale*1e-9,style+" planar optical facet");
        }
    }
}
double right_extent_at_z(const Mesh& mesh,double z) {
    Hit hit;const auto box=bounds(mesh);
    check(Bvh(mesh).intersect({{box.hi.x+10,0,z},{-1,0,0}},1e-8,infinity,hit),mesh.name+" outline section hit");
    return hit.position.x;
}
void new_cut_checks(Rng& rng) {
    const std::vector<std::string> added={"oval","pear","marquise","asscher","baguette","trillion"};
    for (const auto& style:added) {
        // The generic public API remains usable as well as style defaults.
        check(inspect_mesh(make_cut(style)).watertight,style+" generic default parameters");
        for (int variant=0;variant<5;++variant) {
            CutParams p=default_cut_parameters(style);
            if (variant==0) p.culet_ratio=0;
            if (variant==1) {
                p.length_ratio=.6;p.table_ratio=.40;p.crown_angle_deg=15;p.pavilion_angle_deg=25;
                p.girdle_ratio=.005;p.culet_ratio=.08;p.corner_ratio=.02;
            }
            if (variant==2) {
                p.length_ratio=3;p.table_ratio=.65;p.crown_angle_deg=55;p.pavilion_angle_deg=60;
                p.girdle_ratio=.10;p.culet_ratio=.15;p.corner_ratio=.40;
            }
            if (variant==3) { p.diameter_mm=.5;p.table_ratio=.35; }
            if (variant==4) { p.diameter_mm=50;p.table_ratio=style=="trillion"?.58:.70; }
            const std::string label=style+" variant "+std::to_string(variant);
            const Mesh mesh=[&] {
                try { return make_cut(style,p); }
                catch (const std::exception& error) { throw std::runtime_error(label+": "+error.what()); }
            }();
            const auto stats=inspect_mesh(mesh);const auto box=bounds(mesh);
            check(stats.watertight && stats.consistently_oriented && stats.connected && stats.convex,label+" topology");
            check(stats.volume_mm3>0 && std::isfinite(stats.volume_mm3),label+" finite positive volume");
            check(std::abs((box.hi.x-box.lo.x)/p.diameter_mm-1)<1e-8,label+" requested width");
            check(std::abs((box.hi.z-box.lo.z)/p.diameter_mm-(style=="asscher"?1:p.length_ratio))<1e-8,label+" requested outline ratio");
            planar_facets(mesh,label);
            if (p.culet_ratio==0) {
                std::size_t bottom=0;
                for (Vec3 v:mesh.vertices) if (std::abs(v.y-box.lo.y)<p.diameter_mm*1e-9) ++bottom;
                check(bottom==1,label+" point culet has one apex, no degenerate bottom facet");
            }
            Bvh bvh(mesh);
            for (int i=0;i<64;++i) {
                const double extent=length(box.hi-box.lo);
                const Vec3 origin=(box.lo+box.hi)*.5+Vec3{rng.uniform()-.5,rng.uniform()-.5,rng.uniform()-.5}*extent*2;
                const Ray ray{origin,normalize(Vec3{rng.uniform()-.5,rng.uniform()-.5,rng.uniform()-.5})};
                double expected=infinity;Hit hit;
                const bool br=brute(mesh,ray,expected),bv=bvh.intersect(ray,1e-8,infinity,hit);
                check(br==bv,label+" BVH versus independent triangle intersections");
                if (br) check(std::abs(expected-hit.t)<std::max(1e-8,extent*1e-9),label+" closest distance");
            }
        }
    }
    const auto pear_p=default_cut_parameters("pear"),marquise_p=default_cut_parameters("marquise");
    const auto pear=make_cut("pear",pear_p),marquise=make_cut("marquise",marquise_p);
    const double pear_half_length=pear_p.diameter_mm*pear_p.length_ratio*.5;
    check(right_extent_at_z(pear,pear_half_length*.5)<right_extent_at_z(pear,-pear_half_length*.5)*.75,
          "Pear has a narrower +Z shoulder and a rounded -Z belly");
    const double marquise_half_length=marquise_p.diameter_mm*marquise_p.length_ratio*.5;
    check(std::abs(right_extent_at_z(marquise,marquise_half_length*.55)-right_extent_at_z(marquise,-marquise_half_length*.55))<1e-8,
          "Marquise has symmetric pointed ends");
    CutParams ellipse=marquise_p;
    const auto oval=make_cut("oval",ellipse);
    check(right_extent_at_z(marquise,marquise_half_length*.95)<right_extent_at_z(oval,marquise_half_length*.95)*.7,
          "Marquise ends are more pointed than an oval of the same dimensions");

    auto p=default_cut_parameters("asscher");const auto square=make_cut("asscher",p);
    p.length_ratio=2.4;const auto still_square=make_cut("asscher",p);
    check(square.vertices.size()==still_square.vertices.size() && square.triangles==still_square.triangles,
          "Asscher topology is independent of ignored length ratio");
    for (std::size_t i=0;i<square.vertices.size();++i)
        check(length(square.vertices[i]-still_square.vertices[i])==0,"Asscher remains square at any accepted ratio");
    p=default_cut_parameters("baguette");const auto rectangle=make_cut("baguette",p);
    p.corner_ratio=.45;const auto same_rectangle=make_cut("baguette",p);
    check(rectangle.vertices.size()==same_rectangle.vertices.size() && rectangle.triangles==same_rectangle.triangles,
          "Baguette has square corners independently of the ignored clipping control");
    for (std::size_t i=0;i<rectangle.vertices.size();++i)
        check(length(rectangle.vertices[i]-same_rectangle.vertices[i])==0,"Baguette corner control leaves vertices unchanged");
    for (const auto t:rectangle.triangles) {
        const auto n=normalize(cross(rectangle.vertices[t[1]]-rectangle.vertices[t[0]],rectangle.vertices[t[2]]-rectangle.vertices[t[0]]));
        check(std::abs(n.x)<1e-10 || std::abs(n.z)<1e-10,"Baguette facets align with rectangular sides");
    }
    check(cut_names().size()==11,"Canonical inventory includes five original and six new cuts");
    must_throw([] { (void)default_cut_parameters("unknown"); },"Unknown cut defaults rejected");
    auto oversized_table=default_cut_parameters("trillion");oversized_table.table_ratio=.88;
    must_throw([&] { (void)make_cut("trillion",oversized_table); },"Triangular star arrangement rejects an oversized table explicitly");
    std::cout<<"PASS six new cut shapes, planar facets, point culets, valid parameter extremes and distinct outlines\n";
}
}
int main() {
    try {
        Rng rng(20261224);
        const auto temp=std::filesystem::temp_directory_path()/
            ("gemtrace_geometry_"+std::to_string(rng.next()));
        std::filesystem::create_directories(temp);
        for (const std::string& style:cut_names()) {
            CutParams p;
            if (style=="old-european") { p.table_ratio=.43; p.crown_angle_deg=40; p.pavilion_angle_deg=41; p.culet_ratio=.07; }
            if (style=="oval" || style=="pear" || style=="marquise" || style=="asscher" || style=="baguette" || style=="trillion")
                p=default_cut_parameters(style);
            const Mesh mesh=make_cut(style,p);
            const auto stats=inspect_mesh(mesh);
            std::cout<<style<<": "<<stats.vertices<<" vertices, "<<stats.triangles<<" triangles, "<<stats.facets
                     <<" facets, "<<stats.volume_mm3<<" mm^3\n";
            check(stats.watertight && stats.consistently_oriented && stats.connected && stats.convex,style+" topology");
            check(stats.volume_mm3>0 && stats.surface_area_mm2>0,style+" volume and area");
            planar_facets(mesh,style);
            const auto box=bounds(mesh);
            check(std::abs(box.hi.x-box.lo.x-p.diameter_mm)<1e-7,style+" width in mm");
            const double ratio=style=="round" || style=="old-european" || style=="asscher"?1:p.length_ratio;
            check(std::abs((box.hi.z-box.lo.z)/p.diameter_mm-ratio)<1e-7,style+" length/width ratio");
            Bvh bvh(mesh); Hit hit;
            check(bvh.intersect({{0,20,0},{0,-1,0}},1e-8,infinity,hit),style+" axial hit");
            check(hit.front_face && hit.outward_normal.y>.99,style+" table normal");
            check(std::abs(hit.position.y-box.hi.y)<1e-8,style+" table height");
            check(bvh.intersect({{0,0,0},{0,1,0}},1e-8,infinity,hit) && !hit.front_face,style+" inside hit");
            check(!bvh.intersect({{20,0,0},{0,1,0}},1e-8,infinity,hit),style+" parallel slab miss");
            check(!bvh.intersect({{0,0,0},{0,0,0}},1e-8,infinity,hit),style+" zero-direction miss");
            for (int i=0;i<1000;++i) {
                Vec3 origin{(rng.uniform()-.5)*20,(rng.uniform()-.5)*20,(rng.uniform()-.5)*20};
                Vec3 direction=normalize(Vec3{rng.uniform()-.5,rng.uniform()-.5,rng.uniform()-.5});
                const Ray ray{origin,direction};
                double expected=infinity;
                const bool br=brute(mesh,ray,expected),bv=bvh.intersect(ray,1e-8,infinity,hit);
                check(br==bv,style+" BVH agrees with brute hit/miss");
                if (br) check(std::abs(expected-hit.t)<1e-7,style+" BVH agrees with brute distance");
            }
            p.diameter_mm*=2;
            const auto larger=inspect_mesh(make_cut(style,p));
            check(std::abs(larger.volume_mm3/stats.volume_mm3-8)<1e-9,style+" cubic volume scaling");
            const auto obj=temp/(style+".obj");
            save_obj(mesh,obj.string());
            const auto restored=load_obj(obj.string());
            const auto restats=inspect_mesh(restored);
            check(restats.triangles==stats.triangles && restats.facets==stats.facets,style+" OBJ topology roundtrip");
            check(std::abs(restats.volume_mm3-stats.volume_mm3)<1e-8,style+" OBJ volume roundtrip");
        }
        // In plan view eight pavilion junctions must move with the length
        // control. A culet truncates the mains without moving those tips.
        for(const std::string style:{"round","old-european"}) {
            auto p=default_cut_parameters(style);
            check(*p.lower_half_ratio==(style=="round"?.70:.54),"Lower-half defaults");
            for(double half:{.4,.5,.6,.78})for(double culet:{0.,.02,.1}) {
                p.lower_half_ratio=half;p.culet_ratio=culet;
                const auto mesh=make_cut(style,p);
                const double radius=p.diameter_mm*.5;
                int tips=0;
                for(const auto& v:mesh.vertices)
                    if(v.y<0&&std::abs(std::hypot(v.x,v.z)/radius-(1-half))<1e-9)++tips;
                check(tips==8,"Incorrect projected lower half length");
                const auto stats=inspect_mesh(mesh);
                check(stats.facets==(culet>0?74u:73u)&&stats.convex&&stats.watertight,"Brilliant topology");
                planar_facets(mesh,style);
            }
            p.lower_half_ratio=.90;p.culet_ratio=.12;
            must_throw([&]{make_cut(style,p);},"Lower halves clipped by culet");
            for(double bad:{.0,.24,.91,std::numeric_limits<double>::quiet_NaN()}) {
                p.lower_half_ratio=bad;
                must_throw([&]{make_cut(style,p);},"Invalid lower-half length");
            }
        }
        for(const auto& style:cut_names()) {
            auto p=default_cut_parameters(style);
            const bool supported=p.lower_half_ratio.has_value();
            const auto reference=inspect_mesh(make_cut(style,p)).volume_mm3;
            p.lower_half_ratio=.5;
            if(supported)check(std::abs(inspect_mesh(make_cut(style,p)).volume_mm3-reference)>1e-6,
                               style+" lower half had no effect");
            else must_throw([&]{make_cut(style,p);},style+" accepted lower halves");
        }
        new_cut_checks(rng);
        // A tetrahedron uses negative indices and slash-form indices; wholly reversed winding is repaired.
        const auto tetra=temp/"tetra.obj";
        write(tetra,"v 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\n"
                    "f -4/1/1 -3/2/1 -2/3/1\nf 1 4 2\nf 1 3 4\nf 2 4 3\n");
        const auto t=load_obj(tetra.string());
        check(std::abs(inspect_mesh(t).volume_mm3-1.0/6)<1e-12,"OBJ inward winding repair and negative indices");
        Mesh open=t; open.triangles.pop_back(); open.facet_ids.pop_back();
        must_throw([&]{validate_mesh(open);},"Open mesh rejected");
        Mesh reversed=t; std::swap(reversed.triangles[0][0],reversed.triangles[0][1]);
        must_throw([&]{validate_mesh(reversed);},"Mixed winding rejected");
        Mesh nonfinite=t; nonfinite.vertices[0].x=infinity;
        must_throw([&]{validate_mesh(nonfinite);},"Nonfinite vertex rejected");
        Mesh bad_index=t; bad_index.triangles[0][0]=UINT32_MAX;
        must_throw([&]{validate_mesh(bad_index);},"Invalid index rejected");
        const auto bad=temp/"bad.obj";
        write(bad,"v 0 0 0\nv 1 0 0\nv 1 1 1\nv 0 1 0\nf 1 2 3 4\n");
        must_throw([&]{load_obj(bad.string());},"Nonplanar OBJ polygon rejected");
        write(bad,"v 0 0 0\nv 2 0 0\nv 1 0.5 0\nv 2 2 0\nv 0 2 0\nf 1 2 3 4 5\n");
        must_throw([&]{load_obj(bad.string());},"Concave OBJ polygon rejected");
        write(bad,"v 0 0 0\nf 0 1 2\n");
        must_throw([&]{load_obj(bad.string());},"Zero OBJ index rejected");
        CutParams p; p.culet_ratio=0;
        check(inspect_mesh(make_cut("round",p)).watertight,"Point culet remains watertight");
        p.diameter_mm=-1;
        must_throw([&]{make_cut("round",p);},"Invalid size rejected");
        must_throw([&]{make_cut("unknown");},"Unknown cut rejected");
        std::filesystem::remove_all(temp);
        std::cout<<"Geometry: "<<checks<<" checks passed\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr<<"Geometry test failed: "<<e.what()<<'\n'; return 1;
    }
}
