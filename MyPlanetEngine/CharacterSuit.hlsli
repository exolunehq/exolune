// The fourth CharDraw word selects private surfaces (bit 0: EVA palette,
// bit 1: equipment mesh). No material indices in the CHR1 bank are changed.
// Distances and weave frequencies use metres in the undeformed garment.
float SuitLine(float distanceToCentre,float halfWidth,float aa){
    return 1.-smoothstep(halfWidth-aa,halfWidth+aa,abs(distanceToCentre));
}
float SuitPeriod(float x,float width,float aa){
    return SuitLine(frac(x+.5)-.5,width,aa)*(1.-smoothstep(.2,.48,aa));
}
void SuitFinish(CharPixel input,bool kit,bool eva,float3 n,float3 dx,float3 dy,
                inout float3 colour,inout float rough,inout float metal,inout float ao,out float relief){
    const float3 p=input.restPos;
    const float3 baseN=normalize(input.restNormal+1.e-7);
    const float2 uv=input.uv;
    const float size=max(1.e-5,sqrt(max(dot(dx,dx),dot(dy,dy))));
    const float2 aa=clamp(.65*fwidth(uv),.0001,.34);
    const float3 warp=float3(.80,.51,-.31),weft=float3(-.44,.85,.285);
    const float2 grid=float2(dot(warp,p),dot(weft,p));
    const float2 thread=grid*float2(390.,345.);
    const float2 resolve=1.-smoothstep(.19,.62,size*float2(390.,345.));
    const float twill=dot(resolve,sin(thread*6.2831853));
    const float scuff=(CelestialNoise(p*120.)-.5)*(1.-smoothstep(.18,.58,size*120.));
    const float yarn=(CelestialNoise(p*725.)-.5)*(1.-smoothstep(.18,.58,size*725.));
    const float3 paper=float3(.595,.629,.618);
    const float3 graphite=float3(.035,.048,.058);
    const float3 seal=float3(.012,.017,.023);
    const float3 copper=float3(.89,.247,.043);
    const float3 steel=float3(.33,.395,.439);
    const float3 teal=float3(.034,.256,.242);
    const float3 tape=eva?paper:float3(.119,.152,.153);
    relief=0.; rough=.68; metal=0.;ao=1.;
    float cloth=1.;
    if(kit) {
        const uint part=uint(round(input.handFinish.x*255.));
        const float stitch=SuitPeriod(uv.x*78.,.31,aa.x*78.);
        colour=graphite;
        if(part==1u) { // fitted jacket sleeve and boot gaiter
            const float edge=abs(uv.x-.5);
            const float seam=SuitLine(edge-.214,.005,aa.x);
            const float chain=SuitLine(abs(edge-.214)-.010,.0019,aa.x)*SuitPeriod(uv.y*39.,.31,aa.y*39.);
            const float panel=smoothstep(.214-aa.x,.214+aa.x,edge);
            colour=lerp(tape,eva?float3(.238,.29,.315):graphite,panel);
            colour=lerp(colour,seal,.91*seam);
            colour=lerp(colour,paper,.63*chain);
            const float stripe=SuitLine(uv.y-.688,.039,aa.y)*(1.-panel);
            colour=lerp(colour,teal,stripe);
            colour=lerp(colour,paper,SuitLine(uv.y-.641,.0045,aa.y)*(1.-panel));
            relief=-.00084*seam+.00044*chain+.00028*stripe;
        }else if(part==2u || part==11u) { // lock ring underlay and load webbing
            const float piping=SuitLine(abs(uv.y-.5)-.36,.026,aa.y);
            const float edge=SuitLine(abs(uv.y-.5)-.26,.014,aa.y)*stitch;
            colour=lerp(lerp(graphite,seal,piping),tape,edge*.72);
            const float rib=SuitPeriod(uv.x*56.,.28,aa.x*56.);
            relief=.00024*rib-.00053*piping+.00032*edge;
            colour*=1.+.21*rib;
        }else if(part==3u) { // thermoformed knee and ceramic helmet shell
            const float shell=step(1.38,p.y);
            const float border=abs(uv.x-.5)+.055*pow(abs(uv.y-.5)*2.,4.);
            const float seam=SuitLine(border-.382,.008,aa.x)*(1.-shell);
            const float inset=smoothstep(.375,.393,border)*(1.-shell);
            const float flutes=SuitPeriod(uv.y*11.,.125,aa.y*11.)*inset;
            colour=lerp(paper,steel*.48,inset);
            colour=lerp(colour,seal,.81*seam+.4*flutes);
            const float pad=SuitLine(uv.y-.284,.044,aa.y)*SuitLine(uv.x-.5,.17,aa.x)*(1.-shell);
            colour=lerp(colour,graphite,pad);
            colour=lerp(colour,copper,pad*SuitLine(uv.x-.407,.032,aa.x));
            relief=-seam*.0007-flutes*.00064+.00045*pad;
            rough=.39;cloth=0.;
        }else if(part==6u) {
            colour=steel;metal=.82;rough=.33;cloth=0.;
            const float slot=SuitPeriod(uv.x*52.,.095,aa.x*52.);
            colour*=1.-.52*slot; relief=-.00036*slot;
        }else if(part==7u) {
            // Dielectric topcoat on a gold solar visor.
            colour=float3(.285,.133,.035);rough=.152;metal=.90;cloth=0.;
        }else if(part==8u) {
            const float edge=SuitLine(uv.y-.42,.062,aa.y);
            colour=lerp(steel,graphite,smoothstep(.38,.47,uv.y));
            colour=lerp(colour,copper,edge);
            relief=-.001*edge;rough=.35;metal=.5;cloth=0.;
        }else if(part==10u){
            const float stops=SuitPeriod(uv.x*12.,.021,aa.x*12.);
            const float accent=SuitLine(uv.y-.5,.28,aa.y);
            colour=lerp(graphite,lerp(eva?copper:teal,seal,stops),accent);
            relief=.00046*accent-.00054*stops;metal=.19;rough=.40;cloth=0.;
        }else{
            colour=seal;rough=.58;cloth=.07;
        }
    }else{
        const float side=sign(p.x);
        const float ax=abs(p.x);
        const float hand=smoothstep(.18,.8,input.handFinish.x);
        const float leg=1.-smoothstep(.878,1.02,p.y);
        const float boot=1.-smoothstep(.22,.255,p.y);
        const float sleeve=smoothstep(.158,.21,ax)*smoothstep(.98,1.126,p.y);
        // Two articulated leg panels meet at the outside welt. The
        // flexible weave remains visible behind the knee and the elbow.
        const float outer=ax-(side>0?.108:.087)-.075*(.94-p.y);
        const float panel=abs(outer+.004*sin(p.y*18.))-.054;
        const float cord=SuitLine(panel,.0017,size);
        const float stitch=SuitLine(abs(panel)-.0047,.00081,size)*SuitPeriod(p.y*186.,.29,size*186.);
        const float front=smoothstep(-.45,.56,baseN.z);
        const float shell=front*(1.-smoothstep(-size,size,panel));
        const float hip=smoothstep(.073,.086,abs(p.x-.011));
        const float zip=SuitLine(p.x-.011,.006,size)*(1.-hip);
        const float web=SuitLine(abs(p.x-.011)-.093,.019,size);
        const float rib=SuitPeriod((p.y+.006*sin(45.*p.x))*49.,.27,size*49.);
        const float joint=1.-smoothstep(.064,.161,abs(p.y-.516));
        colour=lerp(paper,graphite,saturate(.89*web+.83*zip+hip*.17));
        colour=lerp(colour,steel,sleeve);
        float3 legDye=lerp(float3(.111,.145,.162),paper*.91,shell);
        legDye=lerp(legDye,graphite,.78*joint);
        legDye=lerp(legDye,seal,cord);
        legDye=lerp(legDye,paper,.8*stitch);
        const float band=SuitLine(p.y-.688,.015,size)*front;
        legDye=lerp(legDye,side>0.?teal:copper,band);
        colour=lerp(colour,legDye,leg);
        relief=lerp(-.001*zip+.0007*web, -.0009*cord+.00045*stitch+.00085*joint*rib,leg);
        if(boot>0.){
            const float tip=smoothstep(-.025,.040,p.z);
            const float welt=SuitLine(p.y-.044,.003,size);
            const float clasp=SuitLine(p.y-.123,.014,size);
            const float sole=1.-smoothstep(.034,.044,p.y);
            const float ridge=SuitPeriod(p.z*58.,.25,size*58.);
            float3 shoe=lerp(steel*.65,paper*.71,tip);
            shoe=lerp(shoe,seal,saturate(sole+clasp));
            shoe=lerp(shoe,copper,welt);
            colour=lerp(colour,shoe,boot);
            relief+=boot*(.00088*welt+.0011*clasp+.00145*ridge*sole);
            cloth*=1.-.91*boot;
            rough-=.154*boot;
        }
        if(hand>0.){
            // Preserve the actual finger-pad envelope. Replace the nail bed
            // with inset grip fabric and the knuckles with ceramic islands.
            const float dorsal=smoothstep(-.12,.64,dot(baseN,normalize(float3(side*.85,.49,.13))));
            const float jointPad=smoothstep(.35,.76,input.handFinish.z)*dorsal;
            const float stripe=SuitLine(input.handFinish.z-.49,.09,.045)*dorsal;
            const float pad=SuitPeriod((p.y+side*p.x*.23)*278.,.23,size*278.);
            const float3 glove=lerp(lerp(graphite,steel*.61,dorsal),paper,jointPad);
            colour=lerp(colour,lerp(glove,seal,stripe),hand);
            relief+=hand*(.00016*pad+.00052*jointPad-.0003*stripe);
            ao*=lerp(1.,HandOcclusion(input.pos,n,p.x<0 ? 1u : 0u),hand);
            rough=lerp(rough,.54-.125*jointPad,hand);
            cloth*=1.-.75*hand;
        }
    }
    const float gridX=SuitPeriod(grid.x*77.,.045,size*77.);
    const float gridY=SuitPeriod(grid.y*75.,.045,size*75.);
    const float ripstop=(gridX+gridY-gridX*gridY)*cloth;
    colour*=1.+cloth*(.031*twill+.115*yarn)-.058*ripstop+.055*scuff;
    rough=saturate(rough+.056*scuff+.032*yarn);
    relief+=cloth*(.000027*twill+.000041*yarn)+.000053*ripstop+.000018*scuff;
    const float dust=(1.-smoothstep(.023,.274,p.y))*(.21+.28*scuff);
    colour=lerp(colour,float3(.176,.169,.158),dust);
    rough=lerp(rough,.86,dust);
}

// Preserve the travel outfit's leather and bare hands. Rest-space seams
// continue over the original texture islands and the bent knee patch.
float FieldUniform(float3 p,float3 restN,float pixel,float skin,inout float3 colour,inout float rough){
    const float ax=abs(p.x);
    const float side=sign(p.x);
    const float arm=smoothstep(.15,.23,ax)*smoothstep(.88,1.05,p.y);
    const float boot=1.-smoothstep(.184,.254,p.y);
    const float front=smoothstep(-.4,.48,restN.z);
    const float trouser=smoothstep(.17,.254,p.y)*(1.-smoothstep(.90,1.04,p.y));
    const float kneeX=ax-(side>0. ? .130 : .114)+.083*(p.y-.516);
    const float facing=front*trouser;
    const float placket=abs(kneeX+.010*sin(17.*p.y))-.057;
    const float seam=SuitLine(placket,.0015,pixel)*facing;
    const float quilt=SuitLine(abs(placket)-.0038,.0008,pixel)*SuitPeriod(p.y*168.,.25,pixel*168.)*facing;
    const float panel=facing*(1.-smoothstep(-pixel,pixel,placket));
    const float flex=SuitPeriod((p.y+.006*sin(56.*p.x))*49.,.27,pixel*49.)*panel
                    *(1.-smoothstep(.043,.112,abs(p.y-.507)));
    const float3 field=float3(.094,.128,.120);
    const float3 denim=float3(.055,.076,.098);
    const float3 binding=float3(.017,.026,.032);
    const float luminance=dot(colour,float3(.21,.72,.07));
    const float3 base=lerp(field,denim,trouser);
    float3 fabric=base*(.53+.9*sqrt(saturate(luminance)));
    fabric=lerp(fabric,fabric*1.52,panel);
    fabric=lerp(fabric,binding,.82*seam+.19*flex);
    fabric=lerp(fabric,float3(.46,.395,.273),.8*quilt);
    const float elbow=arm*SuitLine(p.y-.141*ax-1.189,.017,pixel);
    fabric=lerp(fabric,binding,elbow);
    const float3 leather=lerp(float3(.111,.062,.032),binding,1.-smoothstep(.023,.059,p.y));
    const float welt=SuitLine(p.y-.038,.0018,pixel);
    const float3 upper=lerp(leather*(.35+sqrt(luminance)),float3(.295,.182,.087),welt);
    const float mask=1.-skin;
    colour=lerp(colour,lerp(fabric,upper,boot),mask*lerp(.78,.32,boot));
    rough=lerp(rough,lerp(.71,.46,boot),.47*mask);
    return mask*(.00038*quilt-.00072*seam+.00091*flex+.00053*welt+.00075*elbow);
}
