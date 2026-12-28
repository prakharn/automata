'use strict';
// Kinetic sculpture. All geometry lives in object space, with a shared camera
// for the facets, orbital tracks, suspended flecks and depth-sorted markers.
function createRenderer(canvas,docked) {
  const {sin,cos,sqrt,PI} = Math, tau = PI*2;
  let seed = 8962;
  function random() { seed=(Math.imul(1664525,seed)+1013904223)>>>0; return seed/4294967296; }
  const dust = [];
  const shades=Array.from({length:256},(_,v)=>'rgb('+v+','+v+','+(v-2)+')');
  function corner(lat,lon) {
    return [sin(lat)*cos(lon),cos(lat),sin(lat)*sin(lon)];
  }
  const tracks=[[-.42,.32],[-.46,.26],[.63,.16]];
  const arcPoints=Array.from({length:97},(_,i)=>[cos(PI*i/96),sin(PI*i/96)]);
  // Use complete, lower-density meshes at small sizes. Skipping individual
  // tiles would leave holes in the shell and cause shimmer during rotation.
  function mesh(bands) {
    const panels=[];
    for (let i=0;i<bands;i++) {
      const lat = (i+.5)*PI/bands, count = Math.round(sin(lat)*bands*44/24)+1;
      for (let j=0;j<count;) {
        const width = Math.min(count-j,random()<.31?2:1);
        const lon = (j+width/2)*tau/count + i*.074;
        const gap = random()**6;
        const u = sin(lat)*cos(lon), v = cos(lat), w = sin(lat)*sin(lon);
        const size = 1-gap*.42;
        const aw=.47*width*tau/count*size, ah=PI/bands*.47*size;
        // Unit sphere coordinates don't change when the camera turns.
        const corners=[corner(lat-ah,lon-aw),corner(lat-ah,lon+aw),
          corner(lat+ah,lon+aw),corner(lat+ah,lon-aw)];
        panels.push({u,v,w,corners,
          radius:.88+.09*random()+gap*.18,phase:random()*tau, gloss:random(),depth:.05+.1*random()});
        j+=width;
      }
    }
    return panels;
  }
  const meshes = new Map();
  for(let i=0;i<1180;i++) {
    const v=random()*2-1,a=tau*random(),r=1+random()**2*1.1, q=sqrt(1-v*v);
    dust.push([q*cos(a)*r,v*r,q*sin(a)*r,random()**9*3.4+.45,random()]);
  }
  // Prefer CPU-backed storage. The --software profile also disables GPU compositing.
  const ctx=canvas.getContext('2d',{willReadFrequently:true});
  if(!ctx)throw new Error('2D canvas unavailable');
  let depth=0, energy=0, spin=0, pitch=0, t=0;
  let state='idle', thinking=0, writing=0, impulse=0, sweep=0;
  let clock=0, economy=0;
  // Reuse the sort records and projected vertices across frames.
  let detail, faces;
  const projected=[];
  const top=new Float64Array(8), foot=new Float64Array(8);

  function side(i,j) {
    ctx.moveTo(top[i],top[i+1]);ctx.lineTo(top[j],top[j+1]);
    ctx.lineTo(foot[j],foot[j+1]);ctx.lineTo(foot[i],foot[i+1]);ctx.closePath();
  }
  // Thinking blob. A soft spectral gradient is wrapped on a ball and swings to
  // and fro while drifting, so its colours keep travelling; an overlay-blended
  // light that swings with it makes it read as glossy. The surface is a damped
  // ripple field: slow noise, random drops, incoming chunks and pointer moves
  // set it moving, and the ripples bend both the shading and the outline.
  // It all runs on the CPU (the worker has no WebGL), shaded at about the size
  // it is drawn, in 16px steps so breathing never reallocates the texture.
  // The texture spans 1/DISC of the core's disc so the rim can bulge freely.
  const DISC=.8, BINS=96, GRID=64, STEP=1/60, SWATCH=64;
  const hexRgb=hex=>{const n=parseInt(hex.slice(1),16);return [n>>16,(n>>8)&255,n&255]};
  // Colours placed around a disc and blended smoothly. The warm set holds the
  // core colour; the blob crossfades slowly between it and a cool set.
  function swatch(keys) {
    keys=keys.map(([x,y,c])=>[x,y,hexRgb(c)]);
    const lut=new Float32Array(SWATCH*SWATCH*3);
    for(let y=0;y<SWATCH;y++)for(let x=0;x<SWATCH;x++) {
      const u=(x+.5)*2/SWATCH-1, v=(y+.5)*2/SWATCH-1;
      let r=0,g=0,b=0,w=0;
      for(const [px,py,c] of keys) {
        const k=Math.exp(-((u-px)**2+(v-py)**2)/.17);
        r+=c[0]*k;g+=c[1]*k;b+=c[2]*k;w+=k;
      }
      const i=(y*SWATCH+x)*3;
      lut[i]=r/w/255;lut[i+1]=g/w/255;lut[i+2]=b/w/255;
    }
    return lut;
  }
  const warmKeys=hot=>[[-.5,-.62,'#ffe6cf'],[.5,-.55,'#ffb08c'],[.1,.05,hot],[-.68,.12,'#ff7d7d'],
    [-.3,.66,'#ff6fb0'],[.36,.64,'#ffd23f'],[.72,.08,'#ff9a5c']];
  const coolKeys=[[-.5,-.62,'#e9e4ff'],[.5,-.55,'#ff9ccc'],[.1,.05,'#b18cff'],[-.68,.12,'#6fb7ff'],
    [-.3,.66,'#56d6c8'],[.36,.64,'#ffe27a'],[.72,.08,'#ff7eb6']];
  // Bilinear sample of a GRID-sized field at grid coordinates (gx,gy).
  function field(f,gx,gy) {
    const x=Math.min(GRID-1.001,Math.max(0,gx)), y=Math.min(GRID-1.001,Math.max(0,gy));
    const i=x|0, j=y|0, fx=x-i, fy=y-j, k=j*GRID+i;
    return (f[k]*(1-fx)+f[k+1]*fx)*(1-fy)+(f[k+GRID]*(1-fx)+f[k+GRID+1]*fx)*fy;
  }
  const pond={h:new Float32Array(GRID*GRID),last:new Float32Array(GRID*GRID),vel:new Float32Array(GRID*GRID),
    gx:new Float32Array(GRID*GRID),gy:new Float32Array(GRID*GRID),row:new Float32Array(GRID),col:new Float32Array(GRID),
    diag:new Float32Array(GRID*2),time:0,lag:0,nextDrop:0,swing:PI/2,turn:1,px:null,py:null};
  function splash(cx,cy,radius,strength) {
    const gx=(cx+1)*GRID/2, gy=(cy+1)*GRID/2, rr=radius*GRID/2, h=pond.h;
    for(let y=Math.max(0,Math.floor(gy-rr));y<=Math.min(GRID-1,Math.ceil(gy+rr));y++)
      for(let x=Math.max(0,Math.floor(gx-rr));x<=Math.min(GRID-1,Math.ceil(gx+rr));x++) {
        const d=Math.hypot(x+.5-gx,y+.5-gy)/rr;
        if(d<1)h[y*GRID+x]+=(.5+.5*cos(d*PI))*strength;
      }
  }
  function ripple(stir) {
    const {h,last,vel,row,col,diag}=pond, t=pond.time+=STEP;
    // Slow, smooth forcing (separable, so it costs a few sines per step).
    for(let i=0;i<GRID;i++) {
      const u=i*2/GRID-1;
      row[i]=sin(3.1*u+t*.83); col[i]=sin(3.7*u-t*.61);
    }
    for(let i=0;i<GRID*2;i++)diag[i]=sin(2.4*(i*2/GRID-2)+t*1.17);
    for(let y=0,k=0;y<GRID;y++)for(let x=0;x<GRID;x++,k++)h[k]+=(row[x]*col[y]+.6*diag[x+y])*.0036*stir;
    // Damped wave equation on a copy of the previous heights.
    last.set(h);
    for(let y=0,k=0;y<GRID;y++)for(let x=0;x<GRID;x++,k++) {
      const l=last[x?k-1:k], r=last[x<GRID-1?k+1:k], u=last[y?k-GRID:k], d=last[y<GRID-1?k+GRID:k];
      const v=(vel[k]+((l+r+u+d)*.25-last[k])*1.6)*.993;
      vel[k]=v;
      h[k]=Math.max(-.2,Math.min(.2,(last[k]+v)*.994));
    }
    // A drop somewhere on the ball every so often, faster while busy.
    if(t>=pond.nextDrop) {
      const a=random()*tau, r=sqrt(random())*.7;
      splash(r*cos(a),r*sin(a),.18+random()*.1,(.035+random()*.045)*stir);
      pond.nextDrop=t+.16+random()*.18/stir;
    }
    // The colours swing between two limits, as a pendulum would, and so does the light.
    pond.swing+=.6*STEP*pond.turn;
    if(pond.swing>PI-.5){pond.swing=PI-.5;pond.turn=-1}
    else if(pond.swing<.5){pond.swing=.5;pond.turn=1}
  }
  let goo;
  function blob(colour,R,dt,paused,lookX,lookY,kick) {
    const size=Math.max(48,Math.min(docked ? 144 : 224,Math.ceil(R*1.6/16)*16));
    if(!goo || goo.size!==size) {
      const surface=typeof OffscreenCanvas==='function' ? new OffscreenCanvas(size,size) : document.createElement('canvas');
      surface.width=surface.height=size;
      const brush=surface.getContext('2d',{willReadFrequently:true});
      const texels=[];
      for(let y=0;y<size;y++)for(let x=0;x<size;x++) {
        const u=(x+.5)*2/size-1, v=(y+.5)*2/size-1, r=sqrt(u*u+v*v);
        if(r>=1)continue;
        texels.push(u,v,r,(Math.atan2(v,u)/tau*BINS+BINS)%BINS,(y*size+x)*4);
      }
      goo={size,surface,brush,texels:Float32Array.from(texels),pixels:brush.createImageData(size,size),rho:new Float32Array(BINS+1)};
    }
    if(goo.colour!==colour){goo.warm=swatch(warmKeys(colour));goo.cool??=swatch(coolKeys);goo.lut=new Float32Array(SWATCH*SWATCH*3);goo.colour=colour;goo.mix=-1}
    // Pointer moves and incoming chunks stir the surface where they "land".
    if(!paused) {
      const stir=1+kick*1.5;
      if(pond.px!==null) {
        const speed=Math.hypot(lookX-pond.px,lookY-pond.py);
        if(speed>.002)splash(Math.max(-.7,Math.min(.7,lookX*2)),Math.max(-.7,Math.min(.7,lookY*2)),.2,Math.min(.05,speed*.6));
      }
      pond.px=lookX;pond.py=lookY;
      if(kick>.3 && random()<kick*.25)splash(random()*1.2-.6,random()*1.2-.6,.18,.02*kick);
      pond.lag=Math.min(.25,pond.lag+dt);
      while(pond.lag>=STEP){ripple(stir);pond.lag-=STEP}
    }
    if(goo.updated!==undefined && clock-goo.updated<1/(40-10*economy)) return goo.surface;
    goo.updated=clock;
    const {h,gx,gy}=pond;
    for(let y=0,k=0;y<GRID;y++)for(let x=0;x<GRID;x++,k++) {
      gx[k]=(h[x<GRID-1?k+1:k]-h[x?k-1:k])*GRID/4;
      gy[k]=(h[y<GRID-1?k+GRID:k]-h[y?k-GRID:k])*GRID/4;
    }
    // Drift between the warm and cool palettes, about once every half minute.
    const mix=.5-.5*cos(pond.time*.21);
    if(Math.abs(mix-goo.mix)>.004) {
      const {warm,cool,lut}=goo;
      for(let i=0;i<lut.length;i++)lut[i]=warm[i]+(cool[i]-warm[i])*mix;
      goo.mix=mix;
    }
    const {surface,brush,texels,pixels,rho,lut}=goo, data=pixels.data, edge=size/2, g2=GRID/2;
    for(let k=0;k<=BINS;k++) {
      const a=k*tau/BINS;
      rho[k]=DISC*(1+.9*field(h,(1+DISC*cos(a))*g2-.5,(1+DISC*sin(a))*g2-.5));
    }
    const swing=pond.swing, turn=swing+pond.time*.09;
    const ca=cos(turn), sa=sin(turn);
    let lx=cos(swing), ly=-sin(swing), lz=.8;
    const ln=Math.hypot(lx,ly,lz); lx/=ln;ly/=ln;lz/=ln;
    const half=SWATCH/2;
    for(let i=0;i<texels.length;i+=5) {
      const u=texels[i],v=texels[i+1],a=texels[i+3],k=a|0,p=rho[k]+(rho[k+1]-rho[k])*(a-k),j=texels[i+4];
      const q=texels[i+2]/p;
      if(q>=1){data[j+3]=0;continue}
      const su=u/p, sv=v/p, z=sqrt(1-q*q);
      const fx=(u+1)*g2-.5, fy=(v+1)*g2-.5, tx=field(gx,fx,fy), ty=field(gy,fx,fy);
      // Ripples tilt the sphere's normal.
      let nx=su-tx*1.3, ny=sv-ty*1.3, nz=z;
      const nl=1/Math.hypot(nx,ny,nz); nx*=nl;ny*=nl;nz*=nl;
      // The gradient is fixed to the surface: rotate it and let ripples drag it a little.
      const cu=(su*ca-sv*sa)-tx*.16, cv=(su*sa+sv*ca)-ty*.16;
      const X=Math.min(SWATCH-1.001,Math.max(0,(cu+1)*half-.5)), Y=Math.min(SWATCH-1.001,Math.max(0,(cv+1)*half-.5));
      const xi=X|0, yi=Y|0, ax=X-xi, ay=Y-yi, o=(yi*SWATCH+xi)*3, w00=(1-ax)*(1-ay), w10=ax*(1-ay), w01=(1-ax)*ay, w11=ax*ay;
      const light=Math.max(0,nx*lx+ny*ly+nz*lz);
      for(let c=0;c<3;c++) {
        const base=lut[o+c]*w00+lut[o+3+c]*w10+lut[o+SWATCH*3+c]*w01+lut[o+SWATCH*3+3+c]*w11;
        data[j+c]=(base<.5 ? 2*base*light : 1-2*(1-base)*(1-light))*255;
      }
      data[j+3]=Math.min(1,(1-q)*p*edge)*255;
    }
    brush.putImageData(pixels,0,0);
    return surface;
  }
  return function draw(frame) {
    const {width,height,dt,light,hot,paused,yaw,tilt,hoverX,hoverY,opened,phase,chars,pulses,busy}=frame;
    if(canvas.width!==width)canvas.width=width;
    if(canvas.height!==height)canvas.height=height;
    if(!width || !height)return;
    if(state!==phase)impulse=0;
    state=phase;
    impulse=Math.min(1,impulse+chars);
    energy=Math.min(1,energy+pulses);
    clock+=dt;
    economy+=((busy ? 1 : 0)-economy)*(paused ? 1 : 1-Math.exp(-dt*4));
    const R=Math.min(width*.255,height*(docked ? .31 : .294));
    const bands=R<33 ? 8 : R<85 ? 11 : R<205 ? 17 : 24;
    if (detail!==bands) {
      detail=bands;
      if (!meshes.has(bands)) {
        seed=8962+bands;
        meshes.set(bands,mesh(bands));
      }
      faces=meshes.get(bands).map(tile=>({tile,nx:0,ny:0,nz:0,z:0,scale:0,spread:0,band:0}));
    }
    // Fade the outer particles down gradually. Keep the mesh stable across phases.
    const density=Math.min(dust.length,Math.max(90,Math.round(R*3)));
    const particles=Math.ceil(density*(1-.65*economy));
    const ease=paused ? 1 : 1-Math.exp(-dt*6);
    thinking+=((state==='thinking'?1:0)-thinking)*ease;
    writing+=((state==='writing'?1:0)-writing)*ease;
    impulse=paused ? 0 : impulse*Math.exp(-dt*5);
    if (!paused) sweep+=dt*(.9+3*writing+impulse*4);
    const glow=Math.min(1,thinking*.78+writing*.6+impulse*.55);
    const target=opened ? 1:0;
    if(paused) { depth=target; spin=yaw; pitch=tilt; energy=0; }
    else {
      depth+=(target-depth)*(1-Math.exp(-dt*5));
      energy*=Math.exp(-dt*2.7);
      spin+=(yaw+hoverX*.56-spin)*(1-Math.exp(-dt*7));
      pitch+=(tilt+hoverY*.45-pitch)*(1-Math.exp(-dt*7));
      const speed=docked ? .68+thinking*1.45+writing*2.3+impulse*1.6+(state==='waiting' ? .55 : 0) : 1;
      t+=dt*(speed+energy*2);
    }
    ctx.resetTransform();ctx.clearRect(0,0,width,height);
    ctx.translate(width/2,height*.48+R*sin(t*.83)*.028);
    const ca=cos(t*.14+spin),sa=sin(t*.14+spin),cb=cos(pitch+.29+.08*sin(t*.5)),sb=sin(pitch+.29+.08*sin(t*.5));
    const c=cos(-.36),s=sin(-.36);
    const ink=light?'#282722':'#e0dfd0', contrast=light?'#fffdf0':'#161611';
    const breath=1+(.034+.043*thinking)*sin(t*1.38)+energy*.06+.045*impulse;
    const flare=hot;
    // Compose the camera rotations once per frame.
    const xx=ca*c-sa*sb*s, xy=-cb*s, xz=sa*c+ca*sb*s;
    const yx=sa*sb*c+ca*s, yy=cb*c, yz=sa*s-ca*sb*c;
    const zx=-sa*cb, zy=sb, zz=ca*cb;
    const focal=R*5.4;
    function dot(x,y,d,color,alpha=1) {
      ctx.globalAlpha=alpha;ctx.fillStyle=color;ctx.fillRect(x-d/2,y-d/2,d,d);
    }
    // Draw each side of the orbital tracks in its own depth pass.
    function orbit(front) {
      for(let i=0;i<3;i++) {
        const r=1.54+i*.14+depth*.08, a=tracks[i][0]+pitch*.35+.07*sin(t*.4+i);
        const k=tracks[i][1]+.08*sin(spin+t*.24+i)+thinking*.18*cos(t+i);
        const ax=r*cos(a),ay=r*sin(a),az=r*sqrt(1-k*k);
        const sign=front ? 1 : -1;
        let x,y;
        function pos(u,v) {
          const scale=focal/(5.4-az*v);
          x=(ax*u-ay*k*v)*scale;
          y=(ay*u+ax*k*v)*scale;
        }
        ctx.globalAlpha=i===0 ? .66 : .31;
        ctx.beginPath();
        for(let j=0;j<arcPoints.length;j+=docked ? 3 : 1) {
          const point=arcPoints[j];
          pos(sign*point[0],sign*point[1]);
          if(j===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);
        }
        ctx.strokeStyle=ink;ctx.lineWidth=Math.max(.6,R*.004);ctx.stroke();
        const p=((i+1)*1.88+t*(i===2?-.29:.26)+spin+tau*1000)%tau;
        if((p<PI)!==front)continue;
        pos(cos(p),sin(p));
        const px=x,py=y;
        if (glow>.02) {
          // A short tracer follows the satellite, lengthened by incoming chunks.
          ctx.globalAlpha=glow;
          const arc=Math.min(p-(front?0:PI),.34+.78*impulse);
          ctx.beginPath();ctx.moveTo(px,py);
          for(let j=1;j<20;j++) {
            const u=p-arc*j/19;
            pos(cos(u),sin(u));ctx.lineTo(x,y);
          }
          ctx.strokeStyle=hot;ctx.lineWidth=Math.max(1,R*.024);ctx.stroke();
        }
        dot(px,py,R*(.05+.045*glow),i===0||glow>.2?hot:ink);
        if(!i)dot(px,py,R*.018,contrast);
      }
      const drift=1+depth*.33+energy*.18+impulse*.16;
      for(let i=0;i<particles;i++) {
        const fleck=dust[i],x=fleck[0],y=fleck[1],z=fleck[2],alpha=fleck[4];
        const dz=zx*x+zy*y+zz*z;
        if((dz>0)!==front) continue;
        const k=focal/(5.4-dz)*(drift+thinking*.12*sin(t+alpha*tau));
        dot((xx*x+xy*y+xz*z)*k,(yx*x+yy*y+yz*z)*k,Math.max(.65,fleck[3]*R*.008),
          front&&x*x+y*y<.75?contrast:ink,(.18+.68*alpha)*Math.min(1,(particles-i)/12));
      }
    }
    orbit(false);
    ctx.globalAlpha=1;
    // The thinking blob replaces the dark disc, whose edge would show wherever a ripple dips in.
    ctx.beginPath();ctx.arc(0,0,R*(.805-.38*depth)*breath,0,tau);ctx.fillStyle=light?'#21201e':'#383934';
    ctx.globalAlpha=1-thinking;ctx.fill();ctx.globalAlpha=1;
    if (glow>.02) {
      const radial=ctx.createRadialGradient(0,0,0,0,0,R*.81);
      radial.addColorStop(0,'#fffbee');radial.addColorStop(.45,hot);radial.addColorStop(1,'#170f1d');
      ctx.fillStyle=radial;ctx.globalAlpha=frame.abstract && state==='thinking' ? 0 : glow*(1-thinking);ctx.fill();ctx.globalAlpha=1;
      if (thinking>.01) {
        const span=R*(.805-.38*depth)*breath/DISC;
        ctx.globalAlpha=thinking;
        if(frame.abstract) {
          // A small dark sphere inside a NieR-style reticle: a hairline ring where the disc's edge
          // was, and four ticks turning slowly round it.
          const r=span*DISC;
          ctx.fillStyle=light?'#2e2c27':'#4a4840';
          ctx.beginPath();ctx.arc(0,0,r*.56,0,tau);ctx.fill();
          ctx.strokeStyle=ink;ctx.globalAlpha=thinking*.55;ctx.lineWidth=Math.max(.6,R*.004);
          ctx.beginPath();ctx.arc(0,0,r*.76,0,tau);ctx.stroke();
          ctx.globalAlpha=thinking*.85;ctx.lineWidth=Math.max(1.2,R*.016);ctx.beginPath();
          for(let k=0;k<4;k++) {
            const a=t*.35+k*PI/2;
            ctx.moveTo(cos(a)*r*.83,sin(a)*r*.83);ctx.lineTo(cos(a)*r*.94,sin(a)*r*.94);
          }
          ctx.stroke();
        } else {
          ctx.drawImage(blob(hot,R,dt,paused,hoverX,hoverY,impulse),-span,-span,2*span,2*span);
        }
        ctx.globalAlpha=1;
      }
    }
    const edge=light?'#b1ae9e77':'#fffde07a', rim=Math.max(.5,R*.0036);
    const split=thinking*(.66+.05*sin(t*.8)), scan=.85*sin(sweep);
    projected.length=0;
    for(const face of faces) {
      const {u,v,w,phase,radius,gloss}=face.tile;
      const nx=xx*u+xy*v+xz*w, ny=yx*u+yy*v+yz*w, nz=zx*u+zy*v+zz*w;
      const drift=Math.max(0,nx*.8-ny*.4)**3;
      const band=writing>.001 ? Math.exp(-((ny-scan)**2)*26)*writing : 0;
      const lift=thinking*(.09+.08*sin(phase+t*1.6))+band*(.05+.10*impulse);
      const scale=lift+breath*(radius+depth*(.52*gloss-.18)+.024*sin(phase+t*.9)+energy*.09*(1+sin(phase+t*4)))+drift*gloss*.6;
      if(nz<-.24 && scale<1.13)continue;
      const separation=depth*(nx>.1 ? .32 : nx<-.1 ? -.32 : 0);
      face.spread=separation+drift*.65*gloss+Math.sign(nx)*split;
      face.scale=scale;face.nx=nx;face.ny=ny;face.nz=nz;face.band=band;face.z=nz*scale;
      projected.push(face);
    }
    projected.sort((a,b)=>a.z-b.z);
    for (const {tile,nx,ny,nz,scale,spread,band} of projected) {
      const {corners,gloss}=tile, base=scale-tile.depth;
      for(let j=0;j<4;j++) {
        const point=corners[j],x=point[0],y=point[1],z=point[2];
        const dx=xx*x+xy*y+xz*z, dy=yx*x+yy*y+yz*z, dz=zx*x+zy*y+zz*z;
        const kt=focal/(5.4-dz*scale), kb=focal/(5.4-dz*base);
        top[2*j]=(dx*scale+spread)*kt;top[2*j+1]=dy*scale*kt;
        foot[2*j]=(dx*base+spread)*kb;foot[2*j+1]=dy*base*kb;
      }
      const shade=-nx*.58-ny*.72+nz*.37;
      const spec=Math.max(0,shade)**5;
      const value=Math.round((light?20:58)+gloss*24+spec*(50+gloss*108)+Math.max(0,-nx)*13);
      ctx.beginPath();
      if(ny>0) {
        side(0,2);ctx.fillStyle='#78766d';ctx.fill();ctx.beginPath();
      } else side(4,6);
      if(nx>0)side(6,0);else side(2,4);
      ctx.fillStyle='#11110f';ctx.fill();
      ctx.beginPath();ctx.moveTo(top[0],top[1]);ctx.lineTo(top[2],top[3]);
      ctx.lineTo(top[4],top[5]);ctx.lineTo(top[6],top[7]);ctx.closePath();
      ctx.fillStyle=shades[Math.min(255,value)];ctx.fill();
      ctx.strokeStyle=edge;ctx.lineWidth=rim;ctx.stroke();
      if(band>.05 || gloss>.91) {
        ctx.beginPath();ctx.moveTo(top[0],top[1]);ctx.lineTo(top[2],top[3]);
        if(band>.05) {
          ctx.globalAlpha=band*(.45+.55*impulse);
          ctx.strokeStyle=flare;ctx.lineWidth=Math.max(1,R*.025);ctx.stroke();
          ctx.globalAlpha=1;
        }
        if(gloss>.91) {
          ctx.strokeStyle=gloss>.986?hot:'#f0ecda';ctx.lineWidth=R*.008;ctx.stroke();
        }
      }
    }
    orbit(true);ctx.globalAlpha=1;
  };
}

// Use the same drawing code for a dedicated worker and the compatibility path.
// The worker receives only animation inputs, never messages or model output.
if (typeof document==='undefined') {
  let draw, latest, own=null;
  self.onmessage=({data})=>{
    if(data.own) {  // draws here, and hands each finished picture to the page to show
      own=new OffscreenCanvas(1,1);
      draw=createRenderer(own,data.docked);
      return;
    }
    if(data.canvas) {
      draw=createRenderer(data.canvas,data.docked);
      data.canvas.addEventListener('contextrestored',()=>{if(latest)draw({...latest,dt:0,chars:0,pulses:0})});
      return;
    }
    draw(latest=data);
    if(!own){self.postMessage(null);return}
    const picture=own.transferToImageBitmap();
    self.postMessage(picture,[picture]);
  };
} else {
  const motion=matchMedia('(prefers-reduced-motion: reduce)');
  const root=document.documentElement;
  const still=()=>motion.matches || root.dataset.motion==='reduce';
  // Android's WebView (the phone app) accepts a canvas handed to a worker but never shows what the
  // worker draws, leaving a blank box. There the worker keeps its own canvas and sends each finished
  // picture back, so the drawing still stays off the thread that scrolls and types.
  const androidWebView=/Android/.test(navigator.userAgent) && /\bwv\b/.test(navigator.userAgent);
  let workersAvailable=typeof Worker==='function' && typeof OffscreenCanvas==='function' &&
    typeof HTMLCanvasElement.prototype.transferControlToOffscreen==='function';
  window.createCore=function createCore(canvas) {
    const software=root.dataset.software==='true', docked=canvas.id==='chat-core';
    let yaw=0, tilt=0, hoverX=0, hoverY=0, drag=null, opened=false;
    let width=0, height=0, phase='idle', chars=0, pulses=0;
    let worker=null, draw=null, transferred=false, pending=false, dirty=false, elapsed=0, disposed=false;
    let complete=null, nextComplete=null, screen=null, checked=0;
    const button=canvas.closest('button');

    function failWorker(event) {
      event?.preventDefault();
      if(disposed)return;
      workersAvailable=false;
      worker?.terminate();
      worker=null;
      if(transferred || screen) {
        // A transferred surface cannot acquire a main-thread context again.
        const fresh=canvas.cloneNode(false);
        canvas.replaceWith(fresh);
        window.Automata.mount();
      } else useLocal();
    }
    // The first pictures are checked: a device that sends empty ones gets the page's own drawing instead.
    function blank(picture) {
      const probe=document.createElement('canvas');
      probe.width=probe.height=24;
      const ctx=probe.getContext('2d',{willReadFrequently:true});
      ctx.drawImage(picture,0,0,24,24);
      const seen=ctx.getImageData(0,0,24,24).data.some((v,i)=>i%4===3 && v);
      if(seen)checked=4;
      return !seen;
    }
    function useLocal() {
      canvas.dataset.renderer='local';
      draw=createRenderer(canvas,docked);
    }
    if(workersAvailable) {
      try {
        worker=new Worker('/core.js',{name:'Automata core'});
        worker.onerror=failWorker;
        worker.onmessageerror=failWorker;
        worker.onmessage=({data})=>{
          if(disposed){data?.close();return}
          if(data) {
            if(checked<3 && blank(data) && ++checked===3){data.close();failWorker();return}
            screen.transferFromImageBitmap(data);
          }
          pending=false;
          complete?.();
          complete=null;
          if(dirty) {
            const callback=nextComplete;
            nextComplete=null;
            render(0,callback);
          }
        };
        if(androidWebView) {
          screen=canvas.getContext('bitmaprenderer');
          if(!screen)throw new Error('No bitmap canvas');
          worker.postMessage({own:true,docked});
        } else {
          const surface=canvas.transferControlToOffscreen();
          transferred=true;
          worker.postMessage({canvas:surface,docked},[surface]);
        }
        canvas.dataset.renderer='worker';
      } catch {
        if(transferred || screen)queueMicrotask(failWorker);
        else failWorker();
      }
    } else useLocal();

    // Never build a queue of old frames. Merge elapsed time and input while
    // the previous frame is drawing, including a final reduced-motion redraw.
    function render(dt=0, onComplete=null) {
      if(disposed || !width || !height)return;
      elapsed=Math.min(.08,elapsed+dt);
      if(pending) {dirty=true;nextComplete=onComplete;return}
      const busy=phase==='waiting' || phase==='thinking' || phase==='writing' ||
        Boolean(S.stream || S.state?.generating?.length);
      const packet={width,height,abstract:docked && root.dataset.thinkingAnimation==='abstract',dt:elapsed,paused:still(),light:root.dataset.tone==='light',
        hot:root.dataset.coreColor || '#f67743',yaw,tilt,hoverX,hoverY,opened,phase,chars,pulses,busy};
      chars=pulses=elapsed=0;
      dirty=false;
      if(worker) {
        pending=true;
        complete=onComplete;
        worker.postMessage(packet);
      } else {
        draw(packet);
        onComplete?.();
      }
    }
    const resize=()=>{
      const w=canvas.clientWidth, h=canvas.clientHeight;
      const ratio=Math.min(software ? 1 : 1.5,devicePixelRatio,(docked ? 360 : software ? 720 : 900)/Math.max(1,w,h));
      const nextWidth=Math.round(w*ratio), nextHeight=Math.round(h*ratio);
      if(width===nextWidth && height===nextHeight)return;
      width=nextWidth;height=nextHeight;
      render();
    };
    const observer=new ResizeObserver(resize);observer.observe(canvas);resize();
    canvas.addEventListener('contextrestored',renderRestored);
    function renderRestored(){render()}
    if(button) {
      // A conversation change reuses the dock button with a new sculpture.
      button.setAttribute('aria-pressed','false');
      button.title='Expand core';
      let moved=false;
      button.onpointerdown=e=>{
        if(e.button!==0)return;
        drag=[e.clientX,e.clientY,yaw,tilt];moved=false;button.setPointerCapture(e.pointerId);
      };
      button.onpointermove=e=>{
        if(!drag)return;
        const dx=e.clientX-drag[0], dy=e.clientY-drag[1];
        moved ||= Math.hypot(dx,dy)>5;
        yaw=drag[2]+dx*.014;tilt=drag[3]-dy*.012;
        if(still()) render();
      };
      button.onlostpointercapture=()=>{drag=null};
      button.onclick=e=>{
        if(moved && e.detail)return;
        opened=!opened;
        button.setAttribute('aria-pressed',String(opened));
        button.title=opened?'Reassemble core':'Expand core';
        if(still())render();
      };
    }

    function react(next,count=0) {
      const changed=phase!==next;
      phase=next;
      if(changed)chars=0;
      if(count && !still())chars=Math.min(1,chars+.25+Math.min(count,48)/64);
      if(changed && still())render();
    }
    return {render,react,canvas,point(x,y){hoverX=x;hoverY=y},pulse(){pulses=Math.min(1,pulses+.46)},dispose(){
      disposed=true;
      worker?.terminate();
      observer.disconnect();
      canvas.removeEventListener('contextrestored',renderRestored);
      if(button)button.onpointerdown=button.onpointermove=button.onlostpointercapture=button.onclick=null;
      if((transferred || screen) && canvas.isConnected) {
        const fresh=canvas.cloneNode(false);
        fresh.removeAttribute('data-renderer');
        canvas.replaceWith(fresh);
      } else if(!transferred && !screen)canvas.width=canvas.height=0;
    }};
  };
}
