#include "gemtrace/geometry.hpp"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <map>
#include <set>
#include <stdexcept>

namespace gemtrace {
namespace {
using Edge=std::pair<unsigned,unsigned>;
struct Face {
    std::set<Edge> edges;
    Vec3 normal,centre;
    double area=0,angle=0,azimuth=0;
    const char* side="Girdle";
    std::vector<unsigned> points;
};

std::map<unsigned,Face> outlines(const Mesh& mesh) {
    std::map<unsigned,Face> faces;
    for(std::size_t i=0;i<mesh.triangles.size();++i) {
        const auto& t=mesh.triangles[i];
        auto& f=faces[mesh.facet_ids.empty()?unsigned(i):mesh.facet_ids.at(i)];
        const auto a=mesh.vertices[t[0]],b=mesh.vertices[t[1]],c=mesh.vertices[t[2]];
        const auto n=cross(b-a,c-a);
        f.normal+=n;
        f.area+=.5*length(n);
        // Cancel shared diagonals. The remaining directed edges form one perimeter.
        for(int j=0;j<3;++j) {
            const auto x=t[j],y=t[(j+1)%3];
            if(!f.edges.erase({y,x}))f.edges.insert({x,y});
        }
    }
    for(auto& [id,f]:faces) {
        f.normal=normalize(f.normal);
        std::map<unsigned,unsigned> next;
        for(auto [x,y]:f.edges)next.emplace(x,y);
        if(next.empty())throw std::runtime_error("Missing facet boundary");
        auto x=next.begin()->first;
        for(std::size_t i=0;i<f.edges.size();++i) {
            f.points.push_back(x);
            f.centre+=mesh.vertices[x];
            x=next.at(x);
        }
        if(x!=f.points.front())throw std::runtime_error("Open facet boundary");
        f.centre=f.centre/double(f.points.size());
        const auto n=f.normal;
        f.angle=std::acos(std::clamp(std::abs(n.y),0.,1.))*180/pi;
        f.azimuth=std::fmod(std::atan2(n.z,n.x)*180/pi+360.,360.);
        if(f.azimuth>359.99999999)f.azimuth=0;
        if(n.y>1e-8)f.side=f.angle<1e-6?"Table":"Crown";
        if(n.y< -1e-8)f.side=f.angle<1e-6?"Culet":"Pavilion";
    }
    return faces;
}
} // namespace

void write_diagram(const Mesh& mesh,const std::string& prefix) {
    validate_mesh(mesh);
    const auto faces=outlines(mesh);
    const auto bb=bounds(mesh);
    const Vec3 size=bb.hi-bb.lo,mid=(bb.hi+bb.lo)*.5;
    std::ofstream csv(prefix+"-facets.csv"),svg(prefix+".svg");
    csv<<"facet,side,slope_deg,azimuth_deg,index_96,offset_mm,area_mm2,nx,ny,nz,vertices_mm_x_y_z\n"
       <<std::setprecision(16);
    for(const auto& [id,f]:faces) {
        csv<<id<<','<<f.side<<','<<f.angle<<',';
        if(f.angle>1e-6)csv<<f.azimuth<<','<<f.azimuth*96/360;
        else csv<<',';
        csv<<','<<dot(f.normal,f.centre)<<','<<f.area<<','<<f.normal.x<<','<<f.normal.y<<','<<f.normal.z<<",\"";
        for(auto j:f.points) {
            auto v=mesh.vertices[j];
            csv<<v.x<<' '<<v.y<<' '<<v.z<<' ';
        }
        csv<<"\"\n";
    }
    const int height=872+22*int((faces.size()+1)/2);
    svg<<"<svg xmlns='http://www.w3.org/2000/svg' width='1140' height='"<<height
       <<"' viewBox='0 0 1140 "<<height<<"'>\n"
       <<"<rect width='100%' height='100%' fill='#fafbf8'/>"
       <<"<g font-family='sans-serif' fill='#152a31'><text x='38' y='46' font-size='26' font-weight='bold'>"
       <<"GemTrace   /   Faceting diagram</text>"<<std::fixed<<std::setprecision(4)
       <<"<text x='38' y='77' font-size='16'>Width "<<size.x<<" mm   ·   Length "<<size.z<<" mm   ·   Height "
       <<size.y<<" mm   ·   "<<faces.size()<<" facets   ·   Orthographic projections</text>\n";
    for(int view=0;view<3;++view) {
        const double s=view==2?std::min(370./size.x,142./size.y):448./std::max(size.x,size.z);
        const double X=view==0?290:view==1?850:237,Y=view==2?685:344;
        auto px=[&](Vec3 v){return X+(v.x-mid.x)*s;};
        auto py=[&](Vec3 v){return Y-(view==2?v.y-mid.y:(v.z-mid.z)*(view==0?1:-1))*s;};
        svg<<"<text x='"<<X<<"' y='"<<(view==2?602:108)<<"' text-anchor='middle' font-size='16'>"
           <<(view==0?"Crown · +Z up":view==1?"Pavilion · −Z up":"Profile · looking from +Z")<<"</text>";
        for(const auto& [id,f]:faces) {
            const auto n=f.normal;
            if((view==0?n.y:view==1?-n.y:n.z)<=1e-8)continue;
            svg<<"<polygon stroke='#203f4d' stroke-width='1' points='";
            for(auto j:f.points)svg<<px(mesh.vertices[j])<<','<<py(mesh.vertices[j])<<' ';
            svg<<"' fill='"<<(std::abs(n.y)>.999999?"#fff1ca":f.angle>89.99?"#e2e1db":view==1?"#cee0f2":"#c7e6dd")
               <<"'><title>F"<<id<<" · "<<f.angle<<"°</title></polygon>\n";
            if(view!=2 && f.area*std::abs(n.y)*s*s>125)
                svg<<"<text font-size='11' text-anchor='middle' x='"<<px(f.centre)<<"' y='"<<py(f.centre)+4<<"'>"<<id<<"</text>";
        }
    }
    svg<<"<g font-size='15'>"
       <<"<text x='458' y='620'>+Y is up the stone. All views have +X to the right.</text>"
       <<"<text x='458' y='648'>Slope from the girdle plane. Azimuth from +X toward +Z.</text>"
       <<"<text x='458' y='676'>96 positions per turn. Index 0 = 96. Keep fractional positions.</text>"
       <<"<text x='458' y='704'>Offset is the outward normal dotted with a point on the plane.</text>"
       <<"<text x='458' y='732'>The CSV contains the exact vertices and normals in model coordinates.</text>"
       <<"<text x='458' y='760'>Confirm index direction, transfer and meet points with the cutter.</text></g>";
    const int rows=int((faces.size()+1)/2);
    int row=0;
    for(const auto& [id,f]:faces) {
        const int x=row>=rows?585:38,y=830+(row%rows)*22;
        if(row%rows==0)svg<<"<text x='"<<x<<"' y='803' font-size='14' font-family='monospace' xml:space='preserve'>"
                            <<"ID   Facet          Slope°  Azimuth°   Index 96    Offset mm</text>";
        svg<<"<text x='"<<x<<"' y='"<<y<<"' font-size='14' font-family='monospace' xml:space='preserve'>"
           <<std::left<<std::setw(5)<<id<<std::setw(11)<<f.side<<std::right<<std::setw(9)<<f.angle;
        if(f.angle>1e-6)svg<<std::setw(11)<<f.azimuth<<std::setw(11)<<f.azimuth*96/360;
        else svg<<std::setw(11)<<"-"<<std::setw(11)<<"-";
        svg<<std::setw(12)<<dot(f.normal,f.centre)<<"</text>\n";
        ++row;
    }
    svg<<"</g></svg>\n";
    csv.close();svg.close();
    if(!csv||!svg)throw std::runtime_error("Cannot write facet export");
}
} // namespace gemtrace
