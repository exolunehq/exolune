// Metric signed speed, home bearing and live steering / grade bars.
// UVs are local to the panel so each rover carries its own readouts.
float RoverStroke(float2 p,float2 a,float2 b,float width,float aa){
    float2 d=b-a;
    float t=saturate(dot(p-a,d)/dot(d,d));
    return 1-smoothstep(width-aa,width+aa,length(p-a-t*d));
}
float RoverDigit(float2 p,uint digit,float aa){
    static const uint segments[10]={63,6,91,79,102,109,125,7,127,111};
    uint code=segments[min(digit,9u)];
    float2 q=abs(p);
    uint h=p.y<-.15?1u:p.y>.15?8u:64u;
    uint v=p.x<0?(p.y<0?32u:16u):(p.y<0?2u:4u);
    float horizontal=max(q.x-.092,min(q.y,abs(q.y-.29))-.02);
    float upright=max(abs(q.x-.125)-.02,abs(q.y-.145)-.112);
    return 1-smoothstep(-aa,aa,min((code&h)?horizontal:1.,(code&v)?upright:1.));
}
float3 RoverPanel(uint role,float2 uv,float3 motion,float yaw,float2 location){
    float2 p=(uv-.5)*float2(2,1);
    float aa=max(.002,.5*max(fwidth(p.x),fwidth(p.y)));
    float3 ink=float3(.52,1.,.94), amber=float3(1,.39,.07);
    // Smoked cover, slight falloff under the mask around the screen.
    float3 result=float3(.005,.016,.023)*(1.12-.28*p.y);
    if(role==42){
        const float kph=abs(motion.x)*3.6;
        uint speed=min(99u,uint(kph+.5));
        result+=ink*(RoverDigit(p+float2(.21,0),speed/10,aa)+RoverDigit(p-float2(.17,0),speed%10,aa));
        if(motion.x<-.02)result+=amber*RoverStroke(p,float2(-.65,0),float2(-.5,0),.023,aa);
        // Ten segments of 10 km/h on both instrument clusters.
        float fill=saturate(kph/100.);
        float bar=RoverStroke(p,float2(.57,.32),float2(.57,-.32),.041,aa);
        const float gap=abs(frac((p.y+.32)*15.625)-.5);
        result+=bar*lerp(ink*.16,ink,step(.32-.64*fill,p.y))*(1-smoothstep(.35,.5,gap));
        result+=ink*.33*RoverStroke(float2(p.x,abs(p.y)),float2(.656,.32),float2(.72,.32),.01,aa);
    }else if(role==43){
        float2 home=-location/max(.01,length(location));
        float2 axis=float2(cos(yaw),sin(yaw));
        float2 dir=float2(dot(home,float2(axis.y,-axis.x)),-dot(home,axis));
        float2 side=float2(-dir.y,dir.x);
        float ring=1-smoothstep(.006,.006+aa,abs(length(p)-.36));
        const float a=atan2(p.x,p.y)*2.546479;
        const float major=1-step(.5,abs(a-4*round(a*.25)));
        const float tick=abs(a-round(a))*.14;
        const float lengthTick=lerp(.014,.034,major);
        const float dial=max(tick-.007,abs(length(p)-.401)-lengthTick);
        result+=ink*(.38+.44*major)*(1-smoothstep(-aa,aa,dial));
        result+=ink*(ring*.65+RoverStroke(p,float2(0,-.43),float2(0,-.36),.018,aa));
        float2 q=float2(dot(p,side),dot(p,dir));
        float arrow=RoverStroke(q,float2(0,-.23),float2(0,.25),.02,aa);
        result+=amber*max(arrow,RoverStroke(float2(abs(q.x),q.y),float2(.1,.13),float2(0,.25),.02,aa));
    }else{
        float2 q=float2(abs(p.x),abs(p.y)-.17);
        float scale=RoverStroke(q,float2(.01,0),float2(.75,0),.023,aa);
        float gridTick=max(abs(frac(q.x/.18+.5)-.5)*.18-.007,abs(q.y)-.06);
        result+=ink*.32*(1-smoothstep(-aa,aa,gridTick))*step(q.x,.75);
        float demand=p.y<0?-motion.y:clamp(motion.z*2.,-1.,1.);
        result+=scale*ink*.28+amber*RoverStroke(p-float2(.74*demand,p.y<0?-.17:.17),
                                             float2(0,-.10),float2(0,.10),.026,aa);
    }
    return result;
}
