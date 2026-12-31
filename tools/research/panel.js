let tab="angles",prefs={},csv=[];
$("home").hidden=!live;
function select(id,label,items,pretty=x=>x,initial=0){
    const el=document.createElement("label");el.textContent=label;
    const input=document.createElement("select");input.id=id;
    const key=tab+"."+id;
    items.forEach(v=>input.add(new Option(pretty(v),v)));
    input.value=items.map(String).includes(prefs[key])?prefs[key]:String(items[initial]??items[0]);
    input.onchange=()=>{prefs[key]=input.value;renderTab();$(id)?.focus({preventScroll:true})};
    el.append(input);$("filters").append(el);return input.value;
}
function link(name,g,yaw=25,tilt=8){
    if(!live||!Array.isArray(g)||g.length!==6)return esc(name);
    const q=new URLSearchParams({decision:name.split("-")[0],geometry:g.join(","),yaw,tilt,
      "detector-field":data.protocol.field,"detector-blur":data.protocol.blur});
    return '<a target="_blank" rel="noopener" href="/?'+esc(q)+'">'+esc(name)+' ↗</a>';
}
function table(head,rows,extra=false){
    if(!extra)csv=[head,...rows];
    const text='<table><thead><tr>'+head.map(h=>'<th>'+esc(h)+'</th>').join("")+'</tr></thead><tbody>'+
      rows.map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join("")+'</tr>').join("")+'</tbody></table>';
    if(extra)$("extra").insertAdjacentHTML("beforeend",'<div class="table">'+text+'</div>');
    else $("table").innerHTML=text;
}
$("export").onclick=()=>{
    const clean=x=>{
        const e=document.createElement("div");
        e.innerHTML=String(x);
        let text=e.textContent.replace(" ↗","");
        if(/^[=+@\t\r]|^-[^0-9.]/.test(text))text="'"+text;
        return '"'+text.replaceAll('"','""')+'"';
    };
    const u=URL.createObjectURL(new Blob([csv.map(r=>r.map(clean).join(",")).join("\n")],{type:"text/csv"}));
    const a=document.createElement("a");a.href=u;a.download="GemTrace-"+tab+".csv";a.click();setTimeout(()=>URL.revokeObjectURL(u),2000)
};
function plot(title,axis,series,line=null,log=false){
    const pts=series.flatMap(x=>x[1]).filter(p=>p[1]!=null);
    if(!pts.length)return;
    const xs=unique(pts.map(p=>p[0])).sort((a,b)=>a-b),ys=pts.map(p=>p[1]);
    if(line!==null)ys.push(line);
    const min=Math.min(...ys),max=Math.max(...ys),pad=(max-min||Math.max(.001,Math.abs(min)))*.105;
    const lo=min-pad,hi=max+pad;
    const scale=log?Math.log2:x=>x;
    const px=x=>xs.length===1?285:76+(scale(x)-scale(xs[0]))/(scale(xs.at(-1))-scale(xs[0]))*406;
    const py=y=>210-(y-lo)/(hi-lo)*180;
    const tick=v=>Math.abs(v)<1e-12?"0":String(Number(v.toPrecision(4)));
    let g='<svg class="plot" role="img" aria-label="'+esc(title)+'" viewBox="0 0 510 269">';
    for(let j=0;j<5;j++){
        let v=lo+(hi-lo)*j/4;
        g+='<path stroke="#d9e3e2" d="M72 '+py(v)+' H493"/><text x="65" y="'+(py(v)+4)+'" text-anchor="end" fill="currentColor">'+tick(v)+'</text>'
    }
    if(line!==null)g+='<path stroke="#ad3654" stroke-dasharray="5 4" stroke-width="1.7" d="M72 '+py(line)+' H493"/>';
    let last=-100;
    xs.forEach((x,i)=>{const pos=px(x);if(i<xs.length-1&&(pos-last<53||px(xs.at(-1))-pos<48))return;
        last=pos;g+='<text x="'+pos+'" y="229" text-anchor="middle" fill="currentColor">'+esc(Number(x.toFixed(__X_DECIMALS__)))+'</text>'});
    let legend='';
    series.forEach(([name,points,dashed],i)=>{
        const a=points.filter(p=>p[1]!=null).sort((a,b)=>a[0]-b[0]);
        if(!a.length)return;
        const c=colors[i%colors.length];
        legend+='<span><i style="background:'+c+'"></i>'+esc(name)+'</span>';
        if(name==="Shift range"){
            for(const x of unique(a.map(p=>p[0]))){
                const ys=a.filter(p=>p[0]===x).map(p=>p[1]);
                g+='<path stroke="'+c+'" stroke-width="2" d="M'+px(x)+' '+py(Math.min(...ys))+' V'+py(Math.max(...ys))+'"/>';
            }
        }else g+='<polyline fill="none" stroke="'+c+'" stroke-width="2.3" '+(dashed?'stroke-dasharray="5 4"':'')+' points="'+a.map(([x,y])=>px(x)+','+py(y)).join(" ")+'"/>';
        a.forEach(([x,y])=>g+='<circle cx="'+px(x)+'" cy="'+py(y)+'" r="3.9" fill="'+c+'" stroke="white"><title>'+esc(name+" · "+x+" → "+num(y,7))+'</title></circle>');
    });
    g+='<text x="282" y="258" fill="currentColor" text-anchor="middle">'+esc(axis)+'</text></svg>';
    $("charts").insertAdjacentHTML("beforeend",'<div class="chart"><h3>'+esc(title)+'</h3>'+g+'<div class="legend">'+legend+'</div></div>');
}
const points=(rows,x,y,f=1)=>rows.map(r=>[r[x],r[y]==null?null:r[y]*f]);
function heading(title,desc){$("title").textContent=title;$("desc").textContent=desc}
function note(text){$("insight").textContent=text}
function badge(pass){return pass?'<span class="pass">Pass</span>':'<span class="fail">Fail</span>'}
const cuts={"oec-steep":"Short N2 +0.2°","oec-guard22":"Guard 22","oec-p093":"P093","oec-p008":"P008 · 50.65%","oec-5375":"N2 · 53.75%","oec-n2":"N2 · original","oec-r5":"R5","round-40":"Round · 40%","oec-55":"OEC · 55%","round-n4":"Round N4"};
const cutName=name=>cuts[name]||name;
const sorted=values=>unique(values).sort((a,b)=>a-b);
const scaled=(x,scale=1000,d=5)=>x==null?"—":num(x*scale,d);
const statusText={pass:"Pass",fail:"Fail",unresolved:"Unresolved"};
function gate(s){
    const status=Object.hasOwn(statusText,s)?s:"unresolved";
    return '<span class="'+status+'">'+statusText[status]+'</span>';
}
function angles(){
    heading("Which views satisfy all three limits?","Each cell combines return, windowing and extinction. Colour shows the joint decision. Numbers are percentages. Choose a cell to inspect the underlying grids.");
    if(!data.angles?.length)return;
    const m=data.protocol;
    const name=select("geometry","Cut",unique(data.angles.map(r=>r.name)),cutName);
    const rows=data.angles.filter(r=>r.name===name);
    const split=select("split","Directions",["all",...unique(rows.map(r=>r.split))],v=>({all:"All views",select:"Selection",audit:"Interleaved audit"})[v]);
    const metrics={
        min_return:["Return", "base_return",m.limits[0],"return"],
        window:["Windowing","base_window",m.limits[2],"window"],
        max_extinction:["Extinction","base_extinction",m.limits[1],null]
    };
    const metric=select("metric","Value in cells",Object.keys(metrics),k=>metrics[k][0]);
    const [label,base,limit,measure]=metrics[metric];
    const z=rows.filter(r=>split==="all"||r.split===split).sort((a,b)=>a.tilt-b.tilt||a.yaw-b.yaw);
    const ys=sorted(z.map(r=>r.yaw)),ts=sorted(z.map(r=>r.tilt));
    const pos=r=>r.tilt+"|"+r.yaw;
    const worst=z.reduce((a,b)=>(metric==="min_return"?b[metric]<a[metric]:b[metric]>a[metric])?b:a);
    const chosen=z.find(r=>pos(r)===prefs.angle)||worst;
    const count=s=>z.filter(r=>r.status===s).length;
    const bins=new Map(z.map(r=>[pos(r),r]));
    const key=Object.keys(statusText).map(k=>'<span class="chip '+k+'">'+count(k)+' '+statusText[k]+'</span>').join("");
    const matrix=ts.map(t=>{
        const cells=ys.map(y=>{
            const r=bins.get(t+"|"+y);
            if(!r)return "<td>—</td>";
            const text=label+" "+pct(r[metric])+", "+r.tilt+"° tilt, "+r.yaw+"° yaw, "+r.split+", "+r.status;
            return '<td><button type="button" data-pos="'+esc(pos(r))+'" class="'+esc(r.status)+'" aria-pressed="'+(r===chosen)+'" aria-label="'+esc(text)+'" title="'+esc(text)+'">'+scaled(r[metric],100,2)+'</button></td>';
        }).join("");
        return '<tr><th scope="row">'+esc(t)+'°</th>'+cells+'</tr>';
    }).join("");
    $("map").innerHTML='<div class="map-head"><h3>'+label+' (%) · '+z.length+' views</h3><div class="legend">'+key+'</div></div>'+
        '<div class="matrix"><table aria-label="Joint view decisions" style="min-width:'+(70+51*ys.length)+'px"><thead><tr><th>Tilt / yaw</th>'+
        ys.map(y=>'<th scope="col">'+esc(y)+'°</th>').join("")+'</tr></thead><tbody>'+matrix+'</tbody></table></div><div id="focus"></div>';
    for(const button of $("map").querySelectorAll("button"))button.onclick=()=>{
        const scroll=$("map").querySelector(".matrix").scrollLeft;
        prefs.angle=button.dataset.pos;
        renderTab();
        $("map").querySelector(".matrix").scrollLeft=scroll;
        $("map").querySelector('[aria-pressed="true"]').focus({preventScroll:true});
    };
    const g=m.anchors?.[name];
    $("focus").innerHTML=link(name,g,chosen.yaw,chosen.tilt)+" · "+esc(chosen.yaw)+"° yaw · "+esc(chosen.tilt)+"° tilt · "+
      esc(chosen.split)+" · "+gate(chosen.status)+" · "+pct(chosen.min_return)+" return · "+pct(chosen.window)+" windowing · "+pct(chosen.max_extinction)+" extinction";
    const slice=z.filter(r=>r.tilt===chosen.tilt);
    plot(label+" at "+chosen.tilt+"° tilt (%)","Yaw (degrees)",[
        ["Initial",points(slice,"yaw",base,100),true],
        ["Retained",points(slice,"yaw",metric,100)]],limit*100);
    const grids=(data.probes||[]).filter(r=>r.name===name&&r.tilt===chosen.tilt&&r.yaw===chosen.yaw);
    const reference=m.limits;
    if(measure&&grids.some(r=>r[measure]!=null)){
        plot(label+" at "+chosen.yaw+"° yaw (%)","Probes per axis",[
            ["Centered",points(grids.filter(r=>r.dx===.5&&r.dy===.5),"density",measure,100)],
            ["Shift range",points(grids.filter(r=>r.dx!==.5||r.dy!==.5),"density",measure,100)]],limit*100,true);
    }else{
        plot("Extinction across tilts at "+chosen.yaw+"° yaw (%)","Tilt (degrees)",[
            ["Initial",points(z.filter(r=>r.yaw===chosen.yaw),"tilt","base_extinction",100),true],
            ["Retained",points(z.filter(r=>r.yaw===chosen.yaw),"tilt","max_extinction",100)]],reference[1]*100);
    }
    note("The red dashed line marks the relevant limit. Return must reach "+reference[0]*100+"%, windowing must stay at or below "+num(reference[2]*100,1)+"% and extinction at or below "+num(reference[1]*100,1)+"%. An unresolved view lies within the grid or spectral sensitivity margin. Decisions use full precision. The table compares initial and retained tests.");
    table(["Geometry","Set","Yaw °","Tilt °","Decision","Return","Window","Extinction","Return grid","Window grid","spp","Initial return","Initial window","Initial extinction","Raw gate changed","Decision reason"],
      z.map(r=>[link(r.name,g,r.yaw,r.tilt),esc(r.split),esc(r.yaw),esc(r.tilt),gate(r.status),pct(r.min_return),pct(r.window),pct(r.max_extinction),
      integer(r.return_grid),integer(r.window_grid),integer(r.spp),pct(r.base_return),pct(r.base_window),pct(r.base_extinction),r.flipped?"Yes":"No",esc(r.reason||"—")]));
    const checks=(data.checks||[]).filter(r=>r.name===name);
    if(checks.length)table(["Set","Views","Joint","Min return","Max window","Max extinction","Refined","Flips","Unresolved"],checks.map(r=>[
        esc(r.split),integer(r.views),gate(r.status),pct(r.min_return),pct(r.window),pct(r.max_extinction),integer(r.refined),integer(r.flips),integer(r.unresolved)]),true);
    if(grids.length){
        const d=document.createElement("details");
        const title=document.createElement("summary");
        title.textContent="Probe counts at "+chosen.yaw+"° yaw and "+chosen.tilt+"° tilt";
        d.append(title);
        table(["Probes per axis","Shift x","Shift y","Hits","Direct","Window","Return"],grids.map(r=>[
            integer(r.density),num(r.dx,2),num(r.dy,2),integer(r.hits),integer(r.direct),pct(r.window),pct(r.return)]),true);
        d.append($("extra").lastElementChild);
        $("extra").append(d);
    }
}
