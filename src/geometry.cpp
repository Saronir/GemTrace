#include "gemtrace/geometry.hpp"
#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <numeric>
#include <queue>
#include <set>
#include <sstream>
#include <stdexcept>
#include <unordered_map>
#include <unordered_set>

namespace gemtrace {
namespace {
struct Plane { Vec3 n; double d; };
void add_plane(std::vector<Plane>& planes, Vec3 n, double d) {
    const double l=length(n);
    if (!(l>1e-14) || !std::isfinite(d)) throw std::runtime_error("Degenerate facet plane");
    n=n/l; d/=l;
    for (const auto& p:planes)
        if (length(p.n-n)<1e-10 && std::abs(p.d-d)<1e-10) return;
    planes.push_back({n,d});
}
void add_face_plane(std::vector<Plane>& planes, Vec3 a, Vec3 b, Vec3 c, bool upper) {
    Vec3 n=cross(b-a,c-a);
    if ((n.y>0)!=upper) n=-n;
    add_plane(planes,n,dot(n,a));
}
void compact_vertices(Mesh& mesh) {
    std::vector<std::uint32_t> map(mesh.vertices.size(),UINT32_MAX);
    std::vector<Vec3> vertices;
    for (auto& tri:mesh.triangles) for (auto& i:tri) {
        if (map.at(i)==UINT32_MAX) {
            map[i]=static_cast<std::uint32_t>(vertices.size());
            vertices.push_back(mesh.vertices[i]);
        }
        i=map[i];
    }
    mesh.vertices=std::move(vertices);
}
Mesh intersect_planes(const std::vector<Plane>& planes) {
    Mesh mesh;
    constexpr double inside_eps=3e-9, weld_eps=2e-8;
    for (std::size_t i=0;i<planes.size();++i)
        for (std::size_t j=i+1;j<planes.size();++j)
            for (std::size_t k=j+1;k<planes.size();++k) {
                const auto& a=planes[i]; const auto& b=planes[j]; const auto& c=planes[k];
                const Vec3 bc=cross(b.n,c.n);
                const double denominator=dot(a.n,bc);
                if (std::abs(denominator)<1e-11) continue;
                const Vec3 v=(a.d*bc+b.d*cross(c.n,a.n)+c.d*cross(a.n,b.n))/denominator;
                bool inside=true;
                for (const auto& p:planes) if (dot(p.n,v)>p.d+inside_eps) { inside=false; break; }
                if (!inside) continue;
                bool duplicate=false;
                for (Vec3 old:mesh.vertices) if (length(old-v)<weld_eps) { duplicate=true; break; }
                if (!duplicate) mesh.vertices.push_back(v);
            }
    if (mesh.vertices.size()<4) throw std::runtime_error("Facet parameters do not enclose a solid");
    const auto original_count=mesh.vertices.size();
    std::uint32_t facet=0;
    for (const auto& plane:planes) {
        std::vector<std::uint32_t> face;
        Vec3 center{};
        for (std::uint32_t i=0;i<original_count;++i)
            if (std::abs(dot(plane.n,mesh.vertices[i])-plane.d)<4e-8) {
                face.push_back(i); center+=mesh.vertices[i];
            }
        if (face.size()<3) continue;
        center=center/static_cast<double>(face.size());
        const Vec3 u=normalize(cross(std::abs(plane.n.y)<.9?Vec3{0,1,0}:Vec3{1,0,0},plane.n));
        const Vec3 v=cross(plane.n,u);
        std::sort(face.begin(),face.end(),[&](std::uint32_t a,std::uint32_t b) {
            Vec3 da=mesh.vertices[a]-center,db=mesh.vertices[b]-center;
            return std::atan2(dot(da,v),dot(da,u))<std::atan2(dot(db,v),dot(db,u));
        });
        double area=0;
        for (std::size_t j=0;j<face.size();++j)
            area+=length(cross(mesh.vertices[face[j]]-center,mesh.vertices[face[(j+1)%face.size()]]-center));
        if (area<1e-13) continue;
        if (face.size()==3) {
            mesh.triangles.push_back({face[0],face[1],face[2]}); mesh.facet_ids.push_back(facet);
        } else {
            const auto ci=static_cast<std::uint32_t>(mesh.vertices.size());
            mesh.vertices.push_back(center);
            for (std::size_t j=0;j<face.size();++j) {
                if (length(cross(mesh.vertices[face[j]]-center,mesh.vertices[face[(j+1)%face.size()]]-center))<1e-13)
                    throw std::runtime_error("Facet intersection produced a degenerate edge; adjust cut parameters");
                mesh.triangles.push_back({ci,face[j],face[(j+1)%face.size()]}); mesh.facet_ids.push_back(facet);
            }
        }
        ++facet;
    }
    compact_vertices(mesh);
    return mesh;
}

Vec3 superellipse(double theta,double exponent,double elongation) {
    const double c=std::cos(theta),s=std::sin(theta);
    return {std::copysign(std::pow(std::abs(c),2.0/exponent),c),0,
            elongation*std::copysign(std::pow(std::abs(s),2.0/exponent),s)};
}
Vec3 superellipse_normal(Vec3 point,double exponent,double elongation) {
    const double x=point.x,z=point.z/elongation;
    Vec3 n{std::copysign(std::pow(std::abs(x),exponent-1),x),0,
           std::copysign(std::pow(std::abs(z),exponent-1),z)/elongation};
    return n/dot(n,point);
}
// The tip of a lower half lies on the intersection of two pavilion mains.
double lower_tip(const CutParams& p, double qmid, bool old_style=false) {
    const double length=p.lower_half_ratio.value_or(old_style ? .54 : .70);
    // Preserve the exact construction coefficients used before v0.8.1.
    const double scale=length==.54 ? .46 : length==.70 ? .30 : 1-length;
    if(scale*qmid<=p.culet_ratio)
        throw std::invalid_argument("Lower halves reach the culet. Shorten them or reduce the culet");
    return scale;
}
void brilliant_planes(std::vector<Plane>& planes,const CutParams& p,double exponent,double elongation,bool old_style,double star_fraction=0) {
    const double crown=std::tan(radians(p.crown_angle_deg));
    const double pavilion=std::tan(radians(p.pavilion_angle_deg));
    const double g=p.girdle_ratio;
    std::array<Vec3,8> major{},normals{},mid{};
    for (int i=0;i<8;++i) {
        major[i]=superellipse(i*pi/4,exponent,elongation);
        normals[i]=superellipse_normal(major[i],exponent,elongation);
    }
    for (int i=0;i<8;++i) {
        const int j=(i+1)%8;
        // Intersection of adjacent main-facet planes has equal normalized support coordinates.
        Vec3 d=cross(normals[i]-normals[j],Vec3{0,1,0});
        if (dot(d,major[i]+major[j])<0) d=-d;
        const double q=std::pow(std::pow(std::abs(d.x),exponent)+
                               std::pow(std::abs(d.z/elongation),exponent),1.0/exponent);
        mid[i]=d/q;
    }
    std::vector<Vec3> girdle;
    for (int i=0;i<8;++i) { girdle.push_back(major[i]); girdle.push_back(mid[i]); }
    // In the paper geometry, clipping the 16 upper and lower edges by
    // a 64-sided belt produces scallops. Keep the original mains at y = ±g.
    if(star_fraction>0) {
        girdle.clear();
        for(int i=0;i<64;++i) girdle.push_back({std::cos(i*pi/32),0,std::sin(i*pi/32)});
    }
    for (std::size_t i=0;i<girdle.size();++i) {
        Vec3 a=girdle[i],b=girdle[(i+1)%girdle.size()];
        Vec3 n{b.z-a.z,0,a.x-b.x};
        if (dot(n,a)<0) n=-n;
        add_plane(planes,n,dot(n,a));
    }
    add_plane(planes,{0,1,0},g+crown*(1-p.table_ratio));
    add_plane(planes,{0,-1,0},g+pavilion*(1-p.culet_ratio));
    for (int i=0;i<8;++i) {
        const int j=(i+1)%8;
        add_plane(planes,{crown*normals[i].x,1,crown*normals[i].z},g+crown);
        add_plane(planes,{pavilion*normals[i].x,-1,pavilion*normals[i].z},g+pavilion);
        const double qmid=dot(normals[i],mid[i]);
        double star_scale=std::max(p.table_ratio+(1-p.table_ratio)*.48,
                                  p.table_ratio/qmid+.035*(1-p.table_ratio));
        // The measured span starts at the midpoint of a table edge.
        if(star_fraction>0) star_scale=std::lerp(p.table_ratio*qmid,1.,star_fraction);
        if (!(star_scale<.999) || star_scale*qmid<=p.table_ratio) throw std::runtime_error("Table is too large for this brilliant facet arrangement");
        Vec3 star=mid[i]*star_scale;
        star.y=g+crown*(1-star_scale*qmid);
        Vec3 ta=major[i]*p.table_ratio,tb=major[j]*p.table_ratio;
        ta.y=tb.y=g+crown*(1-p.table_ratio);
        Vec3 ga=major[i],gb=major[j],gm=mid[i];
        ga.y=gb.y=gm.y=g;
        add_face_plane(planes,ta,tb,star,true);
        add_face_plane(planes,ga,gm,star,true);
        add_face_plane(planes,gm,gb,star,true);
        const double lower_scale=lower_tip(p,qmid,old_style);
        Vec3 lower=mid[i]*lower_scale;
        lower.y=-g-pavilion*(1-lower_scale*qmid);
        ga.y=gb.y=gm.y=-g;
        add_face_plane(planes,ga,gm,lower,false);
        add_face_plane(planes,gm,gb,lower,false);
    }
}
void emerald_planes(std::vector<Plane>& planes,const CutParams& p) {
    const double r=p.length_ratio,corner=2*p.corner_ratio;
    const std::array<Vec3,8> ns={Vec3{1,0,0},{1,0,1},{0,0,1},{-1,0,1},
                               {-1,0,0},{-1,0,-1},{0,0,-1},{1,0,-1}};
    std::array<double,8> support={1,1+r-corner,r,1+r-corner,1,1+r-corner,r,1+r-corner};
    for (std::size_t i=0;i<ns.size();++i) add_plane(planes,ns[i],support[i]);
    const double crown=std::tan(radians(p.crown_angle_deg));
    const double pavilion=std::tan(radians(p.pavilion_angle_deg));
    const double g=p.girdle_ratio;
    const std::array<double,4> qc={p.table_ratio,p.table_ratio+.35*(1-p.table_ratio),
                                  p.table_ratio+.70*(1-p.table_ratio),1};
    const std::array<double,4> qp={p.culet_ratio,p.culet_ratio+.40*(1-p.culet_ratio),
                                  p.culet_ratio+.75*(1-p.culet_ratio),1};
    const std::array<double,3> sc={.55,1.0,1.525},sp={.65,1.0,1.56};
    double yc=g,yp=-g;
    for (int tier=2;tier>=0;--tier) {
        const double mc=crown*sc[tier],mp=pavilion*sp[tier];
        const double dc=yc+mc*qc[tier+1],dp=-yp+mp*qp[tier+1];
        for (std::size_t i=0;i<ns.size();++i) {
            add_plane(planes,{mc*ns[i].x/support[i],1,mc*ns[i].z/support[i]},dc);
            add_plane(planes,{mp*ns[i].x/support[i],-1,mp*ns[i].z/support[i]},dp);
        }
        yc+=mc*(qc[tier+1]-qc[tier]); yp-=mp*(qp[tier+1]-qp[tier]);
    }
    add_plane(planes,{0,1,0},yc);
    add_plane(planes,{0,-1,0},-yp);
}

// New outlines use the same planar crown/main/star and pavilion/lower-girdle
// construction as the original brilliant family. The legacy builder above is
// deliberately unchanged so its floating-point geometry remains reproducible.
template<class RadialBoundary>
void outline_brilliant_planes(std::vector<Plane>& planes,const CutParams& p,
                              const std::vector<Vec3>& major,const std::vector<Vec3>& normals,
                              RadialBoundary radial_boundary) {
    const std::size_t count=major.size();
    const double crown=std::tan(radians(p.crown_angle_deg));
    const double pavilion=std::tan(radians(p.pavilion_angle_deg));
    const double g=p.girdle_ratio;
    std::vector<Vec3> mid(count),girdle;
    girdle.reserve(2*count);
    for (std::size_t i=0;i<count;++i) {
        const std::size_t j=(i+1)%count;
        Vec3 d=cross(normals[i]-normals[j],Vec3{0,1,0});
        if (dot(d,major[i]+major[j])<0) d=-d;
        if (!(length(d)>1e-12)) throw std::runtime_error("Outline has duplicate main-facet directions");
        mid[i]=radial_boundary(d);
        girdle.push_back(major[i]);girdle.push_back(mid[i]);
    }
    for (std::size_t i=0;i<girdle.size();++i) {
        const Vec3 a=girdle[i],b=girdle[(i+1)%girdle.size()];
        Vec3 n{b.z-a.z,0,a.x-b.x};
        if (dot(n,a)<0) n=-n;
        add_plane(planes,n,dot(n,a));
    }
    add_plane(planes,{0,1,0},g+crown*(1-p.table_ratio));
    add_plane(planes,{0,-1,0},g+pavilion*(1-p.culet_ratio));
    for (std::size_t i=0;i<count;++i) {
        const std::size_t j=(i+1)%count;
        add_plane(planes,{crown*normals[i].x,1,crown*normals[i].z},g+crown);
        add_plane(planes,{pavilion*normals[i].x,-1,pavilion*normals[i].z},g+pavilion);
        const double qmid=dot(normals[i],mid[i]);
        const double star_scale=std::max(p.table_ratio+(1-p.table_ratio)*.48,
                                         p.table_ratio/qmid+.035*(1-p.table_ratio));
        if (!(qmid>0) || !(star_scale<.999))
            throw std::runtime_error("Table is too large for this outline's brilliant facet arrangement");
        Vec3 star=mid[i]*star_scale;
        star.y=g+crown*(1-star_scale*qmid);
        Vec3 ta=major[i]*p.table_ratio,tb=major[j]*p.table_ratio;
        ta.y=tb.y=g+crown*(1-p.table_ratio);
        Vec3 ga=major[i],gb=major[j],gm=mid[i];
        ga.y=gb.y=gm.y=g;
        add_face_plane(planes,ta,tb,star,true);
        add_face_plane(planes,ga,gm,star,true);
        add_face_plane(planes,gm,gb,star,true);
        const double lower_scale=lower_tip(p,qmid);
        Vec3 lower=mid[i]*lower_scale;
        lower.y=-g-pavilion*(1-lower_scale*qmid);
        ga.y=gb.y=gm.y=-g;
        add_face_plane(planes,ga,gm,lower,false);
        add_face_plane(planes,gm,gb,lower,false);
    }
}

void marquise_planes(std::vector<Plane>& planes,const CutParams& p) {
    // A convex circular lens has genuinely pointed +/-Z ends. An affine Z
    // stretch sets the requested aspect ratio while retaining rounded sides.
    constexpr double half_length=1.8;
    constexpr double center=(half_length*half_length-1)/2;
    const double stretch=p.length_ratio/half_length;
    const auto boundary=[stretch](Vec3 d) {
        d.z/=stretch;
        const double q=d.x*d.x+d.z*d.z;
        const double a=center*std::abs(d.x);
        const double t=(-a+std::sqrt(a*a+half_length*half_length*q))/q;
        return Vec3{d.x*t,0,d.z*t*stretch};
    };
    std::vector<Vec3> major,normals;
    for (int i=0;i<8;++i) {
        const double angle=i*pi/4;
        Vec3 v=boundary({std::cos(angle),0,stretch*std::sin(angle)});
        Vec3 n;
        if (i==2 || i==6) n={0,0,std::copysign(1.0,v.z)};
        else n={std::copysign(std::abs(v.x)+center,v.x),0,v.z/(stretch*stretch)};
        major.push_back(v);normals.push_back(n/dot(n,v));
    }
    outline_brilliant_planes(planes,p,major,normals,boundary);
}

void pear_planes(std::vector<Plane>& planes,const CutParams& p) {
    // Convex hull of a unit circular belly centred at z=-.5 and a tip at
    // z=1.5. The circular arc joins tangent shoulders at (+/-sqrt(.75),0).
    // The origin is inside this hull; its bounding box is [-1,1]x[-1.5,1.5].
    const double stretch=p.length_ratio/1.5;
    const auto boundary=[stretch](Vec3 d) {
        d.z/=stretch;
        double t;
        if (d.z>=0) t=1.5/(std::sqrt(3.0)*std::abs(d.x)+d.z);
        else {
            const double q=d.x*d.x+d.z*d.z;
            t=(-d.z+std::sqrt(d.z*d.z+3*q))/(2*q);
        }
        return Vec3{d.x*t,0,d.z*t*stretch};
    };
    // Upper main points sit just below the 30-degree tangent contacts. This
    // leaves room for a useful range of table sizes without collapsing the
    // star sector adjoining the pointed end.
    const double shoulder=radians(27);
    const std::array<double,8> angles={0,shoulder,0,pi-shoulder,pi,5*pi/4,3*pi/2,7*pi/4};
    std::vector<Vec3> major,normals;
    for (int i=0;i<8;++i) {
        Vec3 v,n;
        if (i==2) { v={0,0,1.5*stretch};n={0,0,1}; }
        else {
            const double cosine=std::cos(angles[i]),sine=std::sin(angles[i]);
            v={cosine,0,(-.5+sine)*stretch};n={cosine,0,sine/stretch};
        }
        major.push_back(v);normals.push_back(n/dot(n,v));
    }
    outline_brilliant_planes(planes,p,major,normals,boundary);
}

std::vector<Vec3> polygon_support_normals(const std::vector<Vec3>& polygon) {
    std::vector<Vec3> result;
    for (std::size_t i=0;i<polygon.size();++i) {
        const Vec3 a=polygon[i],b=polygon[(i+1)%polygon.size()];
        Vec3 n{b.z-a.z,0,a.x-b.x};
        const double support=dot(n,a);
        if (!(std::abs(support)>1e-12)) throw std::runtime_error("Outline edge crosses its centre");
        result.push_back(n/support);
    }
    return result;
}

void trillion_planes(std::vector<Plane>& planes,const CutParams& p) {
    // Clip all three tips, then normalize the bounding width and length. This
    // is an idealized six-corner triangular brilliant, not a branded diagram.
    const double r=p.length_ratio,t=p.corner_ratio;
    const std::array<Vec3,3> triangle={Vec3{-1,0,-r},{1,0,-r},{0,0,r}};
    std::vector<Vec3> polygon;
    for (std::size_t i=0;i<triangle.size();++i) {
        const Vec3 a=triangle[i],b=triangle[(i+1)%triangle.size()];
        polygon.push_back(a*(1-t)+b*t);
        polygon.push_back(a*t+b*(1-t));
    }
    for (auto& v:polygon) { v.x/=1-t;v.z=(v.z+r*t)/(1-t); }
    const auto edge_normals=polygon_support_normals(polygon);
    std::vector<Vec3> main_normals;
    for (std::size_t i=0;i<polygon.size();++i) {
        const Vec3 n=edge_normals[(i+polygon.size()-1)%polygon.size()]+edge_normals[i];
        main_normals.push_back(n/dot(n,polygon[i]));
    }
    const auto boundary=[&edge_normals](Vec3 d) {
        double scale=infinity;
        for (Vec3 n:edge_normals) {
            const double q=dot(n,d);
            if (q>0) scale=std::min(scale,1/q);
        }
        return d*scale;
    };
    outline_brilliant_planes(planes,p,polygon,main_normals,boundary);
}

void new_step_planes(std::vector<Plane>& planes,const CutParams& p,bool asscher) {
    std::vector<Vec3> normals;
    std::vector<double> support;
    if (asscher) {
        normals={{1,0,0},{1,0,1},{0,0,1},{-1,0,1},{-1,0,0},{-1,0,-1},{0,0,-1},{1,0,-1}};
        const double corner_support=2-2*p.corner_ratio;
        support={1,corner_support,1,corner_support,1,corner_support,1,corner_support};
    } else {
        normals={{1,0,0},{0,0,1},{-1,0,0},{0,0,-1}};
        support={1,p.length_ratio,1,p.length_ratio};
    }
    for (std::size_t i=0;i<normals.size();++i) add_plane(planes,normals[i],support[i]);
    const std::vector<double> crown_fraction=asscher?std::vector<double>{0,.25,.5,.75,1}:std::vector<double>{0,.35,.70,1};
    const std::vector<double> pavilion_fraction=asscher?std::vector<double>{0,.25,.5,.75,1}:std::vector<double>{0,.40,.75,1};
    const std::vector<double> crown_slope=asscher?std::vector<double>{.55,.85,1.2,1.6}:std::vector<double>{.55,1,1.525};
    const std::vector<double> pavilion_slope=asscher?std::vector<double>{.65,.9,1.2,1.6}:std::vector<double>{.65,1,1.56};
    const double crown=std::tan(radians(p.crown_angle_deg)),pavilion=std::tan(radians(p.pavilion_angle_deg));
    double yc=p.girdle_ratio,yp=-p.girdle_ratio;
    for (int tier=static_cast<int>(crown_slope.size())-1;tier>=0;--tier) {
        const double c0=p.table_ratio+(1-p.table_ratio)*crown_fraction[tier];
        const double c1=p.table_ratio+(1-p.table_ratio)*crown_fraction[tier+1];
        const double p0=p.culet_ratio+(1-p.culet_ratio)*pavilion_fraction[tier];
        const double p1=p.culet_ratio+(1-p.culet_ratio)*pavilion_fraction[tier+1];
        const double mc=crown*crown_slope[tier],mp=pavilion*pavilion_slope[tier];
        for (std::size_t i=0;i<normals.size();++i) {
            add_plane(planes,{mc*normals[i].x/support[i],1,mc*normals[i].z/support[i]},yc+mc*c1);
            add_plane(planes,{mp*normals[i].x/support[i],-1,mp*normals[i].z/support[i]},-yp+mp*p1);
        }
        yc+=mc*(c1-c0);yp-=mp*(p1-p0);
    }
    add_plane(planes,{0,1,0},yc);add_plane(planes,{0,-1,0},-yp);
}

struct EdgeInfo { unsigned count=0; int orientation=0; std::vector<std::uint32_t> faces; };
using EdgeMap=std::unordered_map<std::uint64_t,EdgeInfo>;
std::uint64_t edge_key(std::uint32_t a,std::uint32_t b) {
    if (a>b) std::swap(a,b);
    return (static_cast<std::uint64_t>(a)<<32)|b;
}
bool box_intersection(const Aabb& box,const Ray& ray,double tmin,double tmax) {
    for (int axis=0;axis<3;++axis) {
        if (ray.direction[axis]==0) {
            if (ray.origin[axis]<box.lo[axis] || ray.origin[axis]>box.hi[axis]) return false;
            continue;
        }
        double a=(box.lo[axis]-ray.origin[axis])/ray.direction[axis];
        double b=(box.hi[axis]-ray.origin[axis])/ray.direction[axis];
        if (a>b) std::swap(a,b);
        tmin=std::max(tmin,a); tmax=std::min(tmax,b);
        if (tmax<tmin) return false;
    }
    return true;
}
long long parse_index(const std::string& token) {
    const auto end=token.find('/'); const std::string index=token.substr(0,end);
    long long value=0;
    const auto result=std::from_chars(index.data(),index.data()+index.size(),value);
    if (result.ec!=std::errc{} || result.ptr!=index.data()+index.size() || value==0)
        throw std::runtime_error("Invalid OBJ vertex index: "+token);
    return value;
}
} // namespace

Aabb bounds(const Mesh& mesh) {
    Aabb b;
    for (Vec3 v:mesh.vertices) { b.lo=min_components(b.lo,v); b.hi=max_components(b.hi,v); }
    return b;
}
std::vector<std::string> cut_names() {
    return {"round","old-european","emerald","cushion","radiant","oval","pear","marquise","asscher","baguette","trillion"};
}
static bool has_lower_halves(const std::string& style) {
    return style=="round" || style=="old-european" || style=="brilliant" ||
           style=="round-brilliant" || style=="cushion" || style=="radiant" ||
           style=="oval" || style=="pear" || style=="marquise";
}
CutParams default_cut_parameters(const std::string& style) {
    const auto names=cut_names();
    if (std::find(names.begin(),names.end(),style)==names.end() && style!="brilliant" && style!="round-brilliant")
        throw std::invalid_argument("Unknown cut: "+style);
    CutParams p;
    if (has_lower_halves(style)) p.lower_half_ratio=style=="old-european" ? .54 : .70;
    if (style=="round" || style=="old-european" || style=="asscher") p.length_ratio=1;
    if (style=="old-european") { p.table_ratio=.43;p.crown_angle_deg=40;p.pavilion_angle_deg=41;p.culet_ratio=.07; }
    if (style=="emerald" || style=="asscher" || style=="baguette") { p.table_ratio=.64;p.crown_angle_deg=32;p.pavilion_angle_deg=43; }
    if (style=="cushion") p.table_ratio=.55;
    if (style=="radiant") p.table_ratio=.62;
    if (style=="oval") p.length_ratio=1.45;
    if (style=="pear") p.length_ratio=1.5;
    if (style=="marquise") p.length_ratio=1.8;
    if (style=="asscher") p.corner_ratio=.30;
    if (style=="baguette") p.length_ratio=2;
    if (style=="trillion") { p.length_ratio=.90;p.corner_ratio=.10; }
    return p;
}
static Mesh build_cut(const std::string& style,const CutParams& p,double star) {
    for (double value:{p.diameter_mm,p.length_ratio,p.table_ratio,p.crown_angle_deg,
                      p.pavilion_angle_deg,p.girdle_ratio,p.culet_ratio,p.corner_ratio})
        if (!std::isfinite(value)) throw std::invalid_argument("Cut parameters must be finite");
    if (!(p.diameter_mm>=.01 && p.diameter_mm<=10000)) throw std::invalid_argument("Diameter must be between 0.01 and 10000 mm");
    if (!(p.length_ratio>=.5 && p.length_ratio<=3)) throw std::invalid_argument("Length ratio must be between 0.5 and 3");
    if (!(p.table_ratio>=.1 && p.table_ratio<=.88)) throw std::invalid_argument("Table ratio must be between 0.1 and 0.88");
    if (!(p.crown_angle_deg>=5 && p.crown_angle_deg<=75)) throw std::invalid_argument("Crown angle must be between 5 and 75 degrees");
    if (!(p.pavilion_angle_deg>=5 && p.pavilion_angle_deg<=80)) throw std::invalid_argument("Pavilion angle must be between 5 and 80 degrees");
    if (!(p.girdle_ratio>=.001 && p.girdle_ratio<=.2)) throw std::invalid_argument("Girdle ratio must be between 0.001 and 0.2");
    if (!(p.culet_ratio>=0 && p.culet_ratio<=.25 && p.culet_ratio<p.table_ratio))
        throw std::invalid_argument("Culet ratio must be between 0 and 0.25 and smaller than the table");
    if (p.lower_half_ratio) {
        if (!has_lower_halves(style)) throw std::invalid_argument("This cut has no adjustable lower halves");
        if (!(*p.lower_half_ratio>=.25 && *p.lower_half_ratio<=(star>0?.95:.90)))
            throw std::invalid_argument(star>0?"Paper lower half length must be between 0.25 and 0.95":"Lower half length must be between 0.25 and 0.90");
    }
    if (!(p.corner_ratio>=.02 && p.corner_ratio<=.45)) throw std::invalid_argument("Corner ratio must be between 0.02 and 0.45");
    std::vector<Plane> planes;
    if (style=="round" || style=="brilliant" || style=="round-brilliant") brilliant_planes(planes,p,2,1,false,star);
    else if (style=="old-european") brilliant_planes(planes,p,2,1,true,star);
    else if (style=="cushion") brilliant_planes(planes,p,3.5,p.length_ratio,false);
    else if (style=="radiant") {
        brilliant_planes(planes,p,6,p.length_ratio,false);
        for (double sx:{-1.0,1.0}) for (double sz:{-1.0,1.0})
            add_plane(planes,{sx,0,sz},1+p.length_ratio-2*p.corner_ratio);
    }
    else if (style=="emerald") emerald_planes(planes,p);
    else if (style=="oval") brilliant_planes(planes,p,2,p.length_ratio,false);
    else if (style=="pear") pear_planes(planes,p);
    else if (style=="marquise") marquise_planes(planes,p);
    else if (style=="asscher") new_step_planes(planes,p,true);
    else if (style=="baguette") new_step_planes(planes,p,false);
    else if (style=="trillion") trillion_planes(planes,p);
    else throw std::invalid_argument("Unknown cut: "+style);
    Mesh mesh=intersect_planes(planes);
    mesh.name=style;
    for (auto& v:mesh.vertices) v=v*(p.diameter_mm*.5);
    validate_mesh(mesh);
    return mesh;
}

Mesh make_cut(const std::string& style,const CutParams& p) {
    return build_cut(style,p,0);
}

Mesh make_paper_round(const CutParams& p,double star) {
    if(!(star>=.2 && star<=.9)) throw std::invalid_argument("Star length must be in [0.20, 0.90]");
    return build_cut("round",p,star);
}

MeshStats inspect_mesh(const Mesh& mesh) {
    MeshStats stats;
    stats.vertices=mesh.vertices.size(); stats.triangles=mesh.triangles.size();
    std::unordered_set<std::uint32_t> facets(mesh.facet_ids.begin(),mesh.facet_ids.end());
    stats.facets=mesh.facet_ids.empty()?mesh.triangles.size():facets.size();
    if (mesh.vertices.empty() || mesh.triangles.empty()) return stats;
    for (Vec3 v:mesh.vertices) if (!finite(v)) return stats;
    const auto b=bounds(mesh);
    const double scale=length(b.hi-b.lo);
    if (!(scale>0) || !std::isfinite(scale)) return stats;
    const Vec3 reference=(b.lo+b.hi)*.5;
    EdgeMap edges;
    std::vector<unsigned> used(mesh.vertices.size(),0);
    bool valid=true;
    stats.convex=true;
    for (std::uint32_t i=0;i<mesh.triangles.size();++i) {
        const auto t=mesh.triangles[i];
        if (t[0]>=mesh.vertices.size() || t[1]>=mesh.vertices.size() || t[2]>=mesh.vertices.size()) { valid=false; break; }
        const Vec3 a=mesh.vertices[t[0]],bb=mesh.vertices[t[1]],c=mesh.vertices[t[2]];
        const Vec3 normal=cross(bb-a,c-a);
        const double double_area=length(normal);
        if (!(double_area>scale*scale*1e-15)) { valid=false; break; }
        stats.surface_area_mm2+=double_area*.5;
        stats.volume_mm3+=dot(a-reference,cross(bb-reference,c-reference))/6.0;
        for (int e=0;e<3;++e) {
            const auto va=t[e],vb=t[(e+1)%3];
            auto& edge=edges[edge_key(va,vb)]; ++edge.count; edge.orientation+=va<vb?1:-1;
            edge.faces.push_back(i); ++used[va];
        }
        if (stats.convex) for (Vec3 v:mesh.vertices)
            if (dot(normal,v-a)>double_area*scale*2e-8) { stats.convex=false; break; }
    }
    if (!valid) { stats.convex=false; return stats; }
    stats.watertight=true; stats.consistently_oriented=true;
    std::vector<std::vector<std::uint32_t>> adjacency(mesh.triangles.size());
    for (const auto& [key,edge]:edges) {
        (void)key;
        if (edge.count!=2) stats.watertight=false;
        if (edge.count!=2 || edge.orientation!=0) stats.consistently_oriented=false;
        for (std::size_t j=1;j<edge.faces.size();++j) {
            adjacency[edge.faces[0]].push_back(edge.faces[j]);
            adjacency[edge.faces[j]].push_back(edge.faces[0]);
        }
    }
    std::vector<bool> visited(mesh.triangles.size(),false);
    std::vector<std::uint32_t> stack{0}; visited[0]=true;
    std::size_t seen=0;
    while (!stack.empty()) {
        const auto t=stack.back(); stack.pop_back(); ++seen;
        for (auto n:adjacency[t]) if (!visited[n]) { visited[n]=true; stack.push_back(n); }
    }
    stats.connected=seen==mesh.triangles.size() && std::all_of(used.begin(),used.end(),[](unsigned n){return n>0;});
    return stats;
}
void validate_mesh(const Mesh& mesh) {
    if (mesh.vertices.size()<4 || mesh.triangles.size()<4) throw std::runtime_error("Mesh must enclose a three-dimensional solid");
    if (!mesh.facet_ids.empty() && mesh.facet_ids.size()!=mesh.triangles.size()) throw std::runtime_error("Facet ID count differs from triangle count");
    for (Vec3 v:mesh.vertices) if (!finite(v)) throw std::runtime_error("Mesh contains a non-finite vertex");
    const auto stats=inspect_mesh(mesh);
    if (!stats.watertight) throw std::runtime_error("Mesh is open, degenerate, or nonmanifold; every edge must have two incident triangles");
    if (!stats.consistently_oriented) throw std::runtime_error("Mesh triangle winding is inconsistent");
    if (!stats.connected) throw std::runtime_error("Mesh must contain one connected solid without unused vertices");
    const auto b=bounds(mesh); const double scale=length(b.hi-b.lo);
    if (!(stats.volume_mm3>scale*scale*scale*1e-14)) throw std::runtime_error("Mesh has inward winding or negligible volume");
    if (!stats.convex) throw std::runtime_error("GemTrace requires a convex solid; this mesh is nonconvex or self-intersecting");
}

Mesh load_obj(const std::string& path) {
    std::ifstream in(path);
    if (!in) throw std::runtime_error("Cannot open OBJ: "+path);
    Mesh mesh; mesh.name=path;
    struct Polygon { std::vector<std::uint32_t> indices; std::uint32_t facet; };
    std::vector<Polygon> polygons;
    std::string line;
    std::size_t line_no=0;
    std::uint32_t next_facet=0,group_facet=UINT32_MAX;
    while (std::getline(in,line)) {
        ++line_no;
        const auto comment=line.find('#'); if (comment!=std::string::npos) line.resize(comment);
        std::istringstream input(line); std::string type; input>>type;
        if (type=="v") {
            Vec3 v;
            if (!(input>>v.x>>v.y>>v.z) || !finite(v)) throw std::runtime_error("Invalid OBJ vertex at line "+std::to_string(line_no));
            std::string extra;
            if (input>>extra) {
                std::istringstream value(extra); double w=1; char trailing;
                if (!(value>>w) || (value>>trailing)) throw std::runtime_error("Invalid optional OBJ homogeneous coordinate");
                if (!std::isfinite(w) || w==0) throw std::runtime_error("Invalid homogeneous OBJ coordinate");
                if (input>>extra) throw std::runtime_error("OBJ vertex colours are unsupported; provide v x y z or v x y z w");
                v=v/w;
            }
            mesh.vertices.push_back(v);
        } else if (type=="f") {
            Polygon p; std::string token;
            p.facet=group_facet==UINT32_MAX?next_facet++:group_facet;
            while (input>>token) {
                long long index=parse_index(token);
                index=index>0?index-1:static_cast<long long>(mesh.vertices.size())+index;
                if (index<0 || index>=static_cast<long long>(mesh.vertices.size())) throw std::runtime_error("OBJ index out of range at line "+std::to_string(line_no));
                p.indices.push_back(static_cast<std::uint32_t>(index));
            }
            if (p.indices.size()>3 && p.indices.front()==p.indices.back()) p.indices.pop_back();
            if (p.indices.size()<3) throw std::runtime_error("OBJ face has fewer than three vertices");
            std::unordered_set<std::uint32_t> unique(p.indices.begin(),p.indices.end());
            if (unique.size()!=p.indices.size()) throw std::runtime_error("OBJ polygon repeats a vertex");
            polygons.push_back(std::move(p));
        } else if (type=="g") {
            std::string group; input>>group; group_facet=UINT32_MAX;
            constexpr const char* prefix="gemtrace_facet_";
            if (group.rfind(prefix,0)==0) {
                const std::string suffix=group.substr(15);
                std::uint32_t value=0;
                const auto parsed=std::from_chars(suffix.data(),suffix.data()+suffix.size(),value);
                if (parsed.ec==std::errc{} && parsed.ptr==suffix.data()+suffix.size() && value<UINT32_MAX) {
                    group_facet=value; next_facet=std::max(next_facet,value+1);
                }
            }
        }
    }
    if (!in.eof()) throw std::runtime_error("Failed while reading OBJ: "+path);
    if (mesh.vertices.empty() || polygons.empty()) throw std::runtime_error("OBJ contains no solid mesh");
    const auto box=bounds(mesh); const double scale=length(box.hi-box.lo);
    if (!std::isfinite(scale) || scale<=0) throw std::runtime_error("OBJ has invalid bounds");
    for (const auto& p:polygons) {
        Vec3 center{},newell{};
        for (auto i:p.indices) center+=mesh.vertices[i];
        center=center/static_cast<double>(p.indices.size());
        for (std::size_t i=0;i<p.indices.size();++i)
            newell+=cross(mesh.vertices[p.indices[i]]-center,mesh.vertices[p.indices[(i+1)%p.indices.size()]]-center);
        if (length(newell)<scale*scale*1e-14) throw std::runtime_error("OBJ contains a degenerate polygon");
        const Vec3 normal=normalize(newell);
        for (auto index:p.indices) if (std::abs(dot(normal,mesh.vertices[index]-center))>scale*1e-8)
            throw std::runtime_error("OBJ polygon is nonplanar; triangulate it explicitly before importing");
        for (std::size_t i=0;i<p.indices.size();++i) {
            Vec3 a=mesh.vertices[p.indices[i]],b=mesh.vertices[p.indices[(i+1)%p.indices.size()]];
            for (auto index:p.indices)
                if (dot(cross(b-a,mesh.vertices[index]-a),normal)<-scale*scale*1e-12)
                    throw std::runtime_error("OBJ polygon is concave or self-intersecting");
            if (length(b-a)<scale*1e-12) throw std::runtime_error("OBJ polygon has a zero-length edge");
        }
        if (p.indices.size()==3) {
            mesh.triangles.push_back({p.indices[0],p.indices[1],p.indices[2]}); mesh.facet_ids.push_back(p.facet);
        } else {
            const auto ci=static_cast<std::uint32_t>(mesh.vertices.size()); mesh.vertices.push_back(center);
            for (std::size_t i=0;i<p.indices.size();++i) {
                mesh.triangles.push_back({ci,p.indices[i],p.indices[(i+1)%p.indices.size()]}); mesh.facet_ids.push_back(p.facet);
            }
        }
    }
    compact_vertices(mesh);
    const auto stats=inspect_mesh(mesh);
    if (stats.watertight && stats.consistently_oriented && stats.volume_mm3<0)
        for (auto& t:mesh.triangles) std::swap(t[1],t[2]);
    validate_mesh(mesh);
    return mesh;
}
void save_obj(const Mesh& mesh,const std::string& path) {
    validate_mesh(mesh);
    std::ofstream out(path);
    if (!out) throw std::runtime_error("Cannot write OBJ: "+path);
    out<<"# GemTrace mesh; coordinates in millimetres; Y is up\n"<<std::setprecision(17);
    for (Vec3 v:mesh.vertices) out<<"v "<<v.x<<' '<<v.y<<' '<<v.z<<'\n';
    std::uint32_t previous=UINT32_MAX;
    for (std::size_t i=0;i<mesh.triangles.size();++i) {
        const auto facet=mesh.facet_ids.empty()?static_cast<std::uint32_t>(i):mesh.facet_ids[i];
        if (facet!=previous) { out<<"g gemtrace_facet_"<<facet<<'\n'; previous=facet; }
        const auto t=mesh.triangles[i]; out<<"f "<<t[0]+1<<' '<<t[1]+1<<' '<<t[2]+1<<'\n';
    }
    if (!out) throw std::runtime_error("Failed while writing OBJ: "+path);
}

Bvh::Bvh(const Mesh& mesh) {
    validate_mesh(mesh);
    if (mesh.triangles.size()>UINT32_MAX/2) throw std::runtime_error("Mesh exceeds BVH index capacity");
    primitives_.reserve(mesh.triangles.size()); nodes_.reserve(mesh.triangles.size()*2);
    for (std::uint32_t i=0;i<mesh.triangles.size();++i) {
        const auto t=mesh.triangles[i];
        const Vec3 a=mesh.vertices[t[0]],b=mesh.vertices[t[1]],c=mesh.vertices[t[2]];
        Primitive prim;
        prim.a=a; prim.e1=b-a; prim.e2=c-a; prim.normal=normalize(cross(prim.e1,prim.e2));
        prim.centroid=(a+b+c)/3.0; prim.original_index=i;
        prim.box.lo=min_components(a,min_components(b,c)); prim.box.hi=max_components(a,max_components(b,c));
        const double pad=std::max(1e-12,length(prim.box.hi-prim.box.lo)*1e-12);
        prim.box.lo=prim.box.lo-Vec3{pad}; prim.box.hi=prim.box.hi+Vec3{pad};
        primitives_.push_back(prim);
    }
    build(0,static_cast<std::uint32_t>(primitives_.size()));
}
std::uint32_t Bvh::build(std::uint32_t first,std::uint32_t count) {
    const auto index=static_cast<std::uint32_t>(nodes_.size()); nodes_.push_back({});
    Aabb box,centroid_box;
    for (std::uint32_t i=first;i<first+count;++i) {
        box.lo=min_components(box.lo,primitives_[i].box.lo); box.hi=max_components(box.hi,primitives_[i].box.hi);
        centroid_box.lo=min_components(centroid_box.lo,primitives_[i].centroid);
        centroid_box.hi=max_components(centroid_box.hi,primitives_[i].centroid);
    }
    nodes_[index].box=box;
    if (count<=4) { nodes_[index].first=first; nodes_[index].count=count; return index; }
    const Vec3 extent=centroid_box.hi-centroid_box.lo;
    const int axis=extent.x>=extent.y && extent.x>=extent.z?0:(extent.y>=extent.z?1:2);
    const std::uint32_t middle=first+count/2;
    std::nth_element(primitives_.begin()+first,primitives_.begin()+middle,primitives_.begin()+first+count,
        [axis](const Primitive& a,const Primitive& b){return a.centroid[axis]<b.centroid[axis];});
    const auto left=build(first,middle-first),right=build(middle,first+count-middle);
    nodes_[index].left=left; nodes_[index].right=right;
    return index;
}
bool Bvh::intersect(const Ray& ray,double tmin,double tmax,Hit& hit) const {
    if (nodes_.empty() || !finite(ray.origin) || !finite(ray.direction) || !(dot(ray.direction,ray.direction)>0)) return false;
    const double direction_length=length(ray.direction);
    std::array<std::uint32_t,128> stack{}; std::size_t top=1; stack[0]=0;
    bool found=false;
    while (top) {
        const Node& node=nodes_[stack[--top]];
        if (!box_intersection(node.box,ray,tmin,tmax)) continue;
        if (!node.count) { stack[top++]=node.left; stack[top++]=node.right; continue; }
        for (std::uint32_t i=node.first;i<node.first+node.count;++i) {
            const auto& p=primitives_[i];
            if (std::abs(dot(p.normal,ray.direction))<1e-12*direction_length) continue;
            const Vec3 pv=cross(ray.direction,p.e2);
            const double det=dot(p.e1,pv), inv=1.0/det;
            const Vec3 tv=ray.origin-p.a;
            const double u=dot(tv,pv)*inv;
            if (u< -1e-11 || u>1+1e-11) continue;
            const Vec3 qv=cross(tv,p.e1);
            const double v=dot(ray.direction,qv)*inv;
            if (v< -1e-11 || u+v>1+1e-11) continue;
            const double t=dot(p.e2,qv)*inv;
            if (t<tmin || t>tmax) continue;
            tmax=t; found=true;
            hit={t,ray.origin+ray.direction*t,p.normal,p.original_index,dot(ray.direction,p.normal)<0};
        }
    }
    return found;
}
} // namespace gemtrace
