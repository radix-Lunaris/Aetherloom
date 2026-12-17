// Six textured faces. Particles keep their own velocity relative to their projected home.
// The small desktop login uses the same model without the Web interaction layer.
(() => {
  'use strict';
  const faces = [
    {origin:[-1,1,1], u:[2,0,0], v:[0,0,-2], n:[0,1,0]},
    {origin:[-1,-1,-1], u:[2,0,0], v:[0,0,2], n:[0,-1,0]},
    {origin:[-1,1,1], u:[2,0,0], v:[0,-2,0], n:[0,0,1]},
    {origin:[1,1,-1], u:[-2,0,0], v:[0,-2,0], n:[0,0,-1]},
    {origin:[1,1,1], u:[0,0,-2], v:[0,-2,0], n:[1,0,0]},
    {origin:[-1,1,-1], u:[0,0,2], v:[0,-2,0], n:[-1,0,0]}
  ];
  const resolution=96;
  const reduce=matchMedia('(prefers-reduced-motion: reduce)');
  const tau=Math.PI*2, clamp=x=>Math.max(0,Math.min(1,x));
  const toggle=document.getElementById('motion');
  let pause=reduce.matches;
  function model(size) {
    let seed=1337;
    const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296);
    return faces.map((f,side)=>{
      const bins=Array.from({length:10},()=>[]);
      const edge=Array.from({length:16},()=>.14+Math.floor(rand()*3.65)/16);
      const patches=Array.from({length:256},rand);
      for(let y=0;y<size;y++)for(let x=0;x<size;x++){
        if(rand()<.12)continue;
        const u=(x+rand())/size,v=(y+rand())/size;
        const ix=Math.floor(u*16);
        const grass=side===0||(side>1&&v<edge[ix]);
        const shade=Math.floor((patches[ix+16*Math.floor(v*16)]*.67+rand()*.33)*5);
        const a=rand()*tau, dist=.27+rand()*.94;
        bins[shade+(grass?0:5)].push(u,v,rand(),dist*Math.cos(a),dist*Math.sin(a),0,0,0,0);
      }
      return {...f,bins:bins.map(a=>new Float32Array(a))};
    });
  }
  // All points are light sources. Accumulate their soft wings and bright cores
  // in a premultiplied buffer. A dimmer, larger lobe comes from nearby lights.
  function lights() {
    const target=document.createElement('canvas');
    target.addEventListener('webglcontextlost',event=>event.preventDefault());
    target.addEventListener('webglcontextrestored',()=>{emit=lights()});
    const gl=target.getContext('webgl2',{antialias:false,depth:false,alpha:true,premultipliedAlpha:true});
    if(!gl)return null;
    const program=gl.createProgram();
    function compile(type,src){
      const shader=gl.createShader(type);
      gl.shaderSource(shader,src);gl.compileShader(shader);
      if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))return false;
      gl.attachShader(program,shader);gl.deleteShader(shader);return true;
    }
    if(!compile(gl.VERTEX_SHADER,`#version 300 es
      layout(location=0) in vec3 point;
      layout(location=1) in vec4 tint;
      uniform vec2 viewport;
      uniform float scale;
      out vec4 light;
      void main(){
        gl_Position=vec4(point.xy/viewport*vec2(2.,-2.)+vec2(-1.,1.),0.,1.);
        gl_PointSize=point.z*scale;
        light=tint;
      }`)||!compile(gl.FRAGMENT_SHADER,`#version 300 es
      precision highp float;
      in vec4 light;
      out vec4 color;
      void main(){
        vec2 p=gl_PointCoord*2.-1.;
        float d=dot(p,p);
        float core=exp(-d*28.);
        float intensity=(core+.087*exp(-d*4.5))*light.a;
        color=vec4(light.rgb*intensity,intensity);
      }`))return null;
    gl.linkProgram(program);
    if(!gl.getProgramParameter(program,gl.LINK_STATUS))return null;
    const buf=gl.createBuffer();
    gl.useProgram(program);gl.bindBuffer(gl.ARRAY_BUFFER,buf);
    gl.enableVertexAttribArray(0);gl.enableVertexAttribArray(1);
    gl.vertexAttribPointer(0,3,gl.FLOAT,false,28,0);
    gl.vertexAttribPointer(1,4,gl.FLOAT,false,28,12);
    gl.enable(gl.BLEND);
    const viewport=gl.getUniformLocation(program,'viewport'),factor=gl.getUniformLocation(program,'scale');
    return (g,points,len,w,h,dpr,light)=>{
      if(gl.isContextLost())return false;
      if(target.width!==g.canvas.width||target.height!==g.canvas.height){
        target.width=g.canvas.width;target.height=g.canvas.height;
      }
      gl.viewport(0,0,target.width,target.height);
      gl.uniform2f(viewport,w,h);gl.uniform1f(factor,dpr*5.4);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.blendFunc(gl.ONE,light?gl.ONE_MINUS_SRC_ALPHA:gl.ONE);
      gl.bufferData(gl.ARRAY_BUFFER,points,gl.STREAM_DRAW,0,len);
      gl.drawArrays(gl.POINTS,0,len/7);
      g.globalAlpha=1;g.drawImage(target,0,0,w,h);
      return true;
    };
  }
  let emit=lights();
  const haze=document.createElement('canvas'),diffuse=haze.getContext('2d');
  const rgb=hex=>[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255);
  const dark=['#53983f','#85b44d','#a5d876','#d3ed93','#fbffbd','#925536','#ba6f41','#cf9460','#efb677','#ffdcad'].map(rgb);
  const paper=['#20551b','#266d22','#35881b','#508717','#6d9617','#522319','#6a3521','#7b4226','#8f4928','#a06438'].map(rgb);
  // Raster fallback for WebViews with GPU acceleration disabled.
  const paletteCache=new Map();
  function raster(ctx,points,len,light){
    ctx.save();ctx.globalCompositeOperation=light?'source-over':'lighter';
    const dots=paletteCache;
    for(let j=0;j<len;j+=7){
      const r=points[j+2]*2.7;
      const color=points[j+3]+','+points[j+4]+','+points[j+5];
      if(!dots.has(color)){
        const sprite=document.createElement('canvas');sprite.width=sprite.height=32;
        const brush=sprite.getContext('2d');
        const tint=[3,4,5].map(n=>Math.round(points[j+n]*255)).join(',');
        const gradient=brush.createRadialGradient(16,16,0,16,16,16);
        for(const [d,a] of [[0,1],[.19,.46],[.36,.08],[1,0]])gradient.addColorStop(d,'rgba('+tint+','+a+')');
        brush.fillStyle=gradient;brush.fillRect(0,0,32,32);dots.set(color,sprite);
      }
      ctx.globalAlpha=clamp(points[j+6]);ctx.drawImage(dots.get(color),points[j]-r,points[j+1]-r,2*r,2*r);
    }
    ctx.restore();
  }

  function field(canvas) {
    const ctx=canvas.getContext('2d');
    if(!ctx)return;
    const hero=canvas.hasAttribute('data-world');
    const interactive=hero||!!canvas.closest('.overview-hero');
    const stage=canvas.parentElement, pointer={x:0,y:0,active:false,id:null};
    let points;
    let width=0,height=0,dpr=1,scale=0,size=0,cloud,visible=false;
    let last=0,age=0,yaw=.69,frame=0,dissolve=0,velocity=0,press=false,burst=0;
    function wake() {
      if(!frame&&visible&&!document.hidden&&width&&height)frame=requestAnimationFrame(tick);
    }
    function hold(value) {
      if(pause||press===value)return;
      press=value;
      if(value)burst=1;
      stage.classList.toggle('melting',value);wake();
    }
    function locate(e) {
      const rect=canvas.getBoundingClientRect();
      pointer.x=e.clientX-rect.left;pointer.y=e.clientY-rect.top;pointer.active=true;
    }
    function release() {
      pointer.id=null;pointer.active=false;hold(false);
    }
    if(interactive){
      canvas.addEventListener('pointermove',e=>{
        if(!pause&&(pointer.id===null||pointer.id===e.pointerId))locate(e);
      });
      canvas.addEventListener('pointerdown',e=>{
        if(pause||!e.isPrimary||e.button!==0)return;
        locate(e);pointer.id=e.pointerId;canvas.setPointerCapture(e.pointerId);hold(true);
      });
      for(const name of ['pointerup','pointercancel','lostpointercapture']){
        canvas.addEventListener(name,e=>{if(e.pointerId===pointer.id)release()});
      }
      canvas.addEventListener('pointerleave',()=>{if(pointer.id===null)pointer.active=false});
      canvas.addEventListener('keydown',e=>{
        if([' ','Enter'].includes(e.key)){e.preventDefault();hold(true)}
      });
      canvas.addEventListener('keyup',e=>{if([' ','Enter'].includes(e.key))release()});
      canvas.addEventListener('blur',release);
      window.addEventListener('blur',release);
    }

    function draw(dt) {
      const light=document.documentElement.dataset.theme==='light',inks=light?paper:dark;
      ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,width,height);
      const cx=width/2,cy=height*(hero&&width>520?.43:.5);
      const sin=Math.sin(yaw),cos=Math.cos(yaw),pitch=.44+.028*Math.sin(age*.55);
      const vs=Math.sin(pitch),vc=Math.cos(pitch);
      const project=([x,y,z])=>[(x*cos-z*sin)*scale,((x*sin+z*cos)*vs-y*vc)*scale];
      const radius=Math.max(.48,Math.min(1.67,scale/size*.96));
      const hover=pointer.active&&!pause,px=pointer.x,py=pointer.y;
      const reach=Math.max(35,scale*.54),reach2=reach*reach;
      const pull=press?.032:.076,drag=Math.pow(press?.9:.77,dt);
      let cursor=0;
      const intro=hero&&!pause?Math.pow(clamp(1-age/1.22),3):0;
      const scatter=dissolve+intro;
      const whirl=Math.sin(age*1.9),spin=Math.cos(age*1.9);
      if(hero){
        ctx.fillStyle=light?'#92643f':'#ffe2ac';
        for(let j=0;j<440;j++){
          let x=(j*131.87+Math.sin(j+age*.36)*14)%width;
          let y=(j*67.07+height*2-age*(2+j%7)%height)%height;
          ctx.globalAlpha=.18+.14*Math.sin(j+age);
          ctx.fillRect(x,y,1+j%2,1+j%2);
        }
        if(hover){
          const glow=ctx.createRadialGradient(px,py,0,px,py,reach*2);
          glow.addColorStop(0,light?'#e66b2026':'#ffae5a3d');glow.addColorStop(1,'#ff902000');
          ctx.fillStyle=glow;ctx.globalAlpha=1;ctx.fillRect(px-2*reach,py-2*reach,4*reach,4*reach);
        }
      }
      for(const f of cloud){
        const [nx,ny,nz]=f.n,depth=(nx*sin+nz*cos)*vc+ny*vs;
        if(depth<=0)continue;
        const [x,y]=project(f.origin),[ux,uy]=project(f.u),[vx,vy]=project(f.v);
        const illumination=.56+.24*ny+.19*(nz*sin-nx*cos)+.18*depth;
        const alpha=clamp(illumination)*clamp(depth*4);
        for(let bin=0;bin<10;bin++){
          const data=f.bins[bin],color=inks[bin];
          for(let j=0;j<data.length;j+=9){
            const u=data[j],v=data[j+1],seed=data[j+2],a=data[j+3],b=data[j+4];
            let X=cx+x+u*ux+v*vx,Y=cy+y+u*uy+v*vy;
            // A shallow shell of airborne grains softens the voxel silhouette.
            const fuzz=seed<.14?(1-seed/.14)*scale*.12:0;
            X+=a*fuzz;Y+=b*fuzz;
            let dx=data[j+5],dy=data[j+6],mx=data[j+7],my=data[j+8];
            let heat=0;
            if(pause){
              data[j+5]=data[j+6]=data[j+7]=data[j+8]=0;dx=dy=0;
            }else if(interactive){
              let fx=0,fy=0;
              if(scatter>.001){
                const curl=seed*2-1, phase=age*(.55+.38*seed)+5*v+curl;
                const wave=Math.sin(phase+2*a+whirl*1.2);
                // Stretch the cloud into filaments, then sweep it around the cursor.
                const line=Math.sin(phase+wave+.3*whirl), drift=1-curl*curl;
                const S=(spin*a-whirl*b+curl*b+wave*.54)*.35;
                const T=(whirl*a+spin*b-curl*a+Math.cos(phase+wave)*.49)*.31;
                fx=scatter*((S*(1-.78*drift)+.38*wave*drift)*width-(X-cx)*.78);
                fy=scatter*((T*(1-.78*drift)+.24*line*drift)*height-(Y-cy)*.78);
              }
              if(hover){
                const rx=X+dx-px,ry=Y+dy-py,d=rx*rx+ry*ry;
                if(d<reach2){
                  heat=1-d/reach2;
                  const force=reach*1.45*heat*heat/Math.sqrt(d+4);
                  fx+=(rx-.4*ry)*force;fy+=(ry+.4*rx)*force;
                }
              }
              if(burst>.01){fx+=a*burst*scale;fy+=b*burst*scale}
              mx=(mx+(fx-dx)*pull*dt)*drag;my=(my+(fy-dy)*pull*dt)*drag;
              dx+=mx*dt;dy+=my*dt;
              data[j+5]=dx;data[j+6]=dy;data[j+7]=mx;data[j+8]=my;
            }
            X+=dx;Y+=dy;
            const flicker=.83+.17*Math.sin(a*48+b*22+age*2);
            points[cursor++]=X;points[cursor++]=Y;
            points[cursor++]=radius*(.68+.65*seed+.75*heat);
            points[cursor++]=color[0];points[cursor++]=color[1];points[cursor++]=color[2];
            points[cursor++]=alpha*flicker*(.61+.74*seed+heat*1.25)*(1-.36*dissolve);
          }
        }
      }
      ctx.globalAlpha=1;
      if(!emit?.(ctx,points,cursor,width,height,dpr,light)){
        raster(ctx,points,cursor,light);
      }else if(hero&&!light){
        // Low-frequency bloom comes from the accumulated light, including
        // overlapping trails. No texture or solid faces under the points.
        const w=Math.ceil(width/5),h=Math.ceil(height/5);
        if(haze.width!==w||haze.height!==h){haze.width=w;haze.height=h}
        diffuse.clearRect(0,0,w,h);
        diffuse.drawImage(canvas,0,0,w,h);
        ctx.save();ctx.globalCompositeOperation='lighter';
        ctx.globalAlpha=.39;ctx.filter='blur('+Math.round(11*dpr)+'px)';
        ctx.drawImage(haze,0,0,width,height);ctx.restore();
      }
    }
    function tick(now){
      frame=0;
      if(!visible||document.hidden||!width||!height)return;
      const elapsed=last?now-last:33;
      if(!pause&&elapsed<(hero?15:30)){wake();return}
      last=now;
      const dt=Math.min(2,elapsed*.06);
      if(!pause){
        age+=dt/60;
        yaw+=dt*(.00225+.008*dissolve);
        velocity=(velocity+((press?1:0)-dissolve)*.032*dt)*Math.pow(.76,dt);
        dissolve+=velocity*dt;burst*=Math.pow(.77,dt);
      }
      draw(dt);
      if(!pause)wake();
    }
    new ResizeObserver(([entry])=>{
      ({width,height}=entry.contentRect);
      dpr=Math.min(devicePixelRatio||1,2);
      canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);
      scale=Math.min(width,height)*(hero?.226:.252);
      const target=hero?Math.max(64,Math.min(144,Math.round(scale*.77))):Math.min(resolution,Math.max(36,Math.round(scale*1.3)));
      if(size!==target&&width&&height){size=target;cloud=model(size);points=new Float32Array(size*size*3*7)}
      wake();
    }).observe(canvas);
    new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;if(!visible)release();last=0;wake()}).observe(canvas);
    document.addEventListener('visibilitychange',()=>{if(document.hidden)release();last=0;wake()});
    new MutationObserver(wake).observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
    return ()=>{press=false;release();stage.classList.remove('melting');dissolve=velocity=burst=0;if(pause)yaw=.71;age=Math.max(age,2);wake()};
  }
  const fields=Array.from(document.querySelectorAll('.point-field'),field).filter(Boolean);
  function motion(value){
    pause=value;
    if(toggle){
      toggle.setAttribute('aria-pressed',String(!pause));
      toggle.querySelector('span').textContent=window.AetherloomI18n.t(pause?'开启动效':'暂停动效');
    }
    fields.forEach(reset=>reset());
  }
  if(toggle)toggle.onclick=()=>motion(!pause);
  reduce.addEventListener('change',()=>motion(reduce.matches));
  if(pause)motion(true);
})();