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
  // Match the compact login layout and phone landscape, never a resized mouse window.
  const phone=matchMedia('(pointer: coarse) and (max-width: 760px), (pointer: coarse) and (orientation: landscape) and (max-height: 540px) and (max-width: 1000px)');
  const regularBloom=[[1.5,.64],[8.6,.77],[20,.42]];
  const phoneBloom=[[1.55,.39],[7.2,.47],[17,.21]];
  const reduce=matchMedia('(prefers-reduced-motion: reduce)');
  function smooth(x){const t=clamp(x);return t*t*(3-2*t)}
  // Locations 18 and 19 store the unit tangent phase of each strand.
  const stride=20;
  function beam(distance){
    const fall=1+distance*distance;
    return 1/(fall*fall);
  }
  const shapes=['01  /  GRASS BLOCK','02  /  HOST RELAY','03  /  INFINITY','04  /  AETHERLOOM'];
  // Sample original geometric strokes once. The mask only supplies homes,
  // so every letter can refract, twist, scatter and reform like the solids.
  let lettering;
  function wordmark(){
    if(lettering)return lettering;
    const paths={
      A:'M0 14L4 0H5L9 14M1.5 9.5H7.5',
      E:'M8 0H0V14H8M0 7H6.3',
      T:'M-.5 0H8.5M4 0V14',
      H:'M0 0V14M8 0V14M0 7H8',
      R:'M0 14V0H4Q8 0 8 4T4 8H0M4.5 8L8.5 14',
      L:'M0 0V14H8',
      O:'M0 4Q0 0 4 0T8 4V10Q8 14 4 14T0 10Z',
      M:'M0 14V0L4.5 8.5L9 0V14'
    };
    const mask=document.createElement('canvas');
    mask.width=2400;mask.height=360;
    const ink=mask.getContext('2d');
    ink.scale(20,20);ink.translate(1.5,2);ink.lineWidth=1.48;
    ink.lineJoin='round';ink.lineCap='square';
    for(const letter of 'AETHERLOOM'){
      ink.stroke(new Path2D(paths[letter]));ink.translate(12,0);
    }
    const pixels=ink.getImageData(0,0,mask.width,mask.height).data,homes=[];
    for(let i=3;i<pixels.length;i+=4)if(pixels[i]>127)homes.push(i>>2);
    lettering=new Uint32Array(homes);
    return lettering;
  }
  const tau=Math.PI*2, clamp=x=>Math.max(0,Math.min(1,x));
  const toggle=document.getElementById('motion');
  let pause=reduce.matches;
  function model(size,hero) {
    const letters=hero?wordmark():null;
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
        // A figure-eight swept round a circle with one half twist. The folds
        // become luminous where many depths project to the same pixel.
        const t=tau*rand(),fiber=tau*rand(),h=Math.sin(fiber),k=Math.sin(2*fiber);
        const half=Math.sin(t/2),turn=Math.cos(t/2);
        const ring=1.10+.46*(turn*h-half*k),z=.49*(half*h+turn*k);
        const seed=rand(),ax=dist*Math.cos(a),ay=dist*Math.sin(a);
        const bin=bins[shade+(grass?0:5)];
        bin.push(u,v,seed,ax,ay,0,0,0,0,ring*Math.cos(t),ring*Math.sin(t),z);
        if(!letters){bin.push(0,0,0,0,0,0,0,0);continue}
        // Restore the original crossing strands, independent of the folded ring.
        const spread=.05+.29*rand()**2,phase=fiber+4*t;
        const sx=Math.sin(t),cz=Math.cos(t);
        const strand=spread*Math.cos(phase)+.13*Math.sin(3*t+side*Math.PI);
        const height=spread*Math.sin(phase)+.13*Math.cos(3*t+side*Math.PI);
        const pos=letters[Math.floor(rand()*letters.length)];
        bin.push(1.54*sx-strand*Math.cos(2*t),1.49*sx*cz+strand*cz,.54*cz+height,
          (pos%2400-1200)/1200,(Math.floor(pos/2400)-180)/1200,rand(),cz,sx);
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
      uniform bool paper;
      out vec4 color;
      void main(){
        vec2 p=gl_PointCoord*2.-1.;
        float d=dot(p,p);
        float core=exp(-d*32.);
        float intensity=(core*1.32+.065*exp(-d*4.8))*light.a;
        vec3 whiteHot=mix(light.rgb,vec3(1.,.987,.94),smoothstep(.5,1.65,intensity)*.8);
        color=vec4((paper?light.rgb:whiteHot)*intensity,intensity);
      }`))return null;
    gl.linkProgram(program);
    if(!gl.getProgramParameter(program,gl.LINK_STATUS))return null;
    const paperMode=gl.getUniformLocation(program,'paper');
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
      gl.uniform1i(paperMode,light?1:0);gl.uniform2f(viewport,w,h);gl.uniform1f(factor,dpr*5.4);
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
  const veil=document.createElement('canvas'),blur=veil.getContext('2d');
  const rgb=hex=>[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255);
  const dark=['#72a06b','#9ab66d','#bdda91','#eff6c8','#fffddd','#9d6b55','#c59268','#dbad83','#ffdfb7','#ffefda'].map(rgb);
  const paper=['#20551b','#266d22','#35881b','#508717','#6d9617','#522319','#6a3521','#7b4226','#8f4928','#a06438'].map(rgb);
  const silk=['#e1ddd4','#e9e6de','#f4f0e8','#fbf8f0','#fffdf2','#e6dfd6','#e9e2db','#eee8df','#f9f7ef','#fff9ed'].map(rgb);
  const copper=['#382f29','#534439','#785a46','#906d4a','#916734','#5e2f2b','#763d23','#934727','#a44615','#ba5e35'].map(rgb);
  // Raster fallback for WebViews with GPU acceleration disabled.
  const paletteCache=new Map();
  function raster(ctx,points,len,light){
    ctx.save();ctx.globalCompositeOperation=light?'source-over':'lighter';
    const dots=paletteCache;
    for(let j=0;j<len;j+=7){
      const r=points[j+2]*2.7;
      const color=points[j+3]+','+points[j+4]+','+points[j+5];
      if(!dots.has(color)){
        if(dots.size>=520)dots.clear();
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
    let points,compact=false;
    let width=0,height=0,dpr=1,scale=0,size=0,cloud,visible=false;
    let last=0,age=0,yaw=.69,frame=0,press=false,held=0,rest=0,cycle=0;
    const ripples=[];
    // The net motion between animation frames can be zero even when the
    // mouse traced a curve. Retain a short, bounded polyline in CSS pixels.
    const stroke=[];
    let pressStart=0,lastGrip=0;
    function sweep(x,y,dx,dy){
      const prev=stroke[stroke.length-1];
      if(prev && (stroke.length>=6 || (prev.length<12 && prev.dx*dx+prev.dy*dy>0))){
        x=prev.x;y=prev.y;dx+=prev.dx;dy+=prev.dy;stroke.pop();
      }
      const length=Math.hypot(dx,dy);
      if(length>.01)stroke.push({x,y,dx,dy,length,inv:1/(length*length)});
    }
    // A lens refracts existing grains only. Keep its last centre while it
    // relaxes so leaving the canvas does not snap the particles back.
    const lens={x:0,y:0,amount:0};
    // Keep the backing resolution on slow devices. Thin the cloud only on
    // sustained frame drops and use a stable subset to avoid flickering.
    let slowFrames=0,spacing=1;
    const orbit={x:0,y:0,dx:0,dy:0,tilt:0,turn:0,vx:0,vy:0,heat:0,moved:false};
    function steer(seconds){
      const grip=press&&orbit.moved;
      const gain=1-Math.exp(-(grip?19:5.2)*seconds);
      // Integrate every event between frames, then let the model coast.
      const angular=(hero ? .115 : 1.08)/(Math.max(seconds,.01)*scale);
      const limit=value=>Math.max(-6,Math.min(6,value));
      orbit.vx+=(limit(-orbit.dx*angular)-orbit.vx)*gain;
      orbit.vy+=(limit(orbit.dy*angular)-orbit.vy)*gain;
      orbit.turn+=orbit.vx*seconds;orbit.tilt+=orbit.vy*seconds;
      orbit.heat=Math.max(orbit.heat*Math.exp(-2.4*seconds),clamp(Math.hypot(orbit.vx,orbit.vy)/5));
      if(!press){
        orbit.tilt*=Math.exp(-2.2*seconds);
        orbit.turn*=Math.exp(-1.65*seconds);
      }
      orbit.dx=orbit.dy=0;
    }
    const legend=stage.querySelector('.field-id');
    const label=legend?.lastChild;
    const next=stage.querySelector('#world-next');
    const interval=13,transition=2.5,period=interval*shapes.length;
    const switching=()=>cycle%interval>=interval-transition;
    if(next)next.onclick=()=>{
      if(switching())return;
      // Both triggers use one timeline so a queued timer cannot skip a shape.
      const end=(Math.floor(cycle/interval)+1)*interval;
      cycle=pause?end%period:end-transition;
      rest=0;wake();
    };
    // Each pointer path is sampled in canvas coordinates. The wake fades even
    // while the button is held still. Waves remain anchored to the tap.
    const trail={x:0,y:0,vx:0,vy:0};
    function ripple(x,y){
      // A tap creates a single physical wave. A second tap can overtake
      // the first without adding a second painted ring over the model.
      ripples.push({x,y,start:age});
      if(ripples.length>(hero?2:4))ripples.shift();
    }
    function wake() {
      if(!frame&&visible&&!document.hidden&&width&&height)frame=requestAnimationFrame(tick);
    }
    function hold(value) {
      if(pause||press===value)return;
      press=value;
      if(value){
        held=0;pressStart=performance.now();stroke.length=0;
        if(!pointer.active){
          pointer.x=trail.x=width/2;pointer.y=trail.y=height*(hero&&width>520?.43:.5);
          pointer.active=true;
        }
        orbit.x=pointer.x;orbit.y=pointer.y;orbit.moved=false;
      }
      rest=0;
      stage.classList.toggle('melting',value);wake();
    }
    function locate(e) {
      const rect=canvas.getBoundingClientRect();
      pointer.x=e.clientX-rect.left;pointer.y=e.clientY-rect.top;
      pointer.touch=e.pointerType==='touch';
      if(press&&pointer.id===e.pointerId){
        const dx=pointer.x-orbit.x,dy=pointer.y-orbit.y;
        if(orbit.moved||dx*dx+dy*dy>(hero?49:16)){
          if(hero)sweep(orbit.x,orbit.y,dx,dy);
          orbit.dx+=dx;orbit.dy+=dy;orbit.x=pointer.x;orbit.y=pointer.y;orbit.moved=true;
        }
      }
      if(!pointer.active){trail.x=pointer.x;trail.y=pointer.y;trail.vx=trail.vy=0}
      pointer.active=true;
    }
    function release(commit=false) {
      // Charging and then releasing, or losing capture, is not a tap.
      const tap=!hero||pointer.id===null||performance.now()-pressStart<310;
      if(commit===true&&tap&&press&&!orbit.moved)ripple(orbit.x,orbit.y);
      if(commit!==true)stroke.length=0;
      pointer.id=null;pointer.active=false;hold(false);
    }
    if(interactive){
      canvas.addEventListener('pointermove',e=>{
        if(!pause&&e.isPrimary&&(pointer.id===null||pointer.id===e.pointerId))locate(e);
      });
      canvas.addEventListener('pointerdown',e=>{
        if(pause||press||!e.isPrimary||e.button!==0)return;
        locate(e);pointer.id=e.pointerId;canvas.setPointerCapture(e.pointerId);hold(true);
      });
      for(const name of ['pointerup','pointercancel','lostpointercapture']){
        canvas.addEventListener(name,e=>{if(e.pointerId===pointer.id){
          if(e.type==='pointerup')locate(e);
          release(e.type==='pointerup');
          if(e.type==='pointerup'&&e.pointerType==='mouse'&&canvas.matches(':hover'))locate(e);
        }});
      }
      canvas.addEventListener('pointerleave',()=>{if(pointer.id===null)pointer.active=false});
      canvas.addEventListener('keydown',e=>{
        if([' ','Enter'].includes(e.key)){e.preventDefault();hold(true)}
      });
      canvas.addEventListener('keyup',e=>{if(pointer.id===null&&[' ','Enter'].includes(e.key))release(true)});
      canvas.addEventListener('blur',release);
      window.addEventListener('blur',release);
    }

    function draw(dt) {
      const light=document.documentElement.dataset.theme==='light',inks=light?paper:dark;
      ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,width,height);
      const cx=width/2,cy=height*(hero&&width>520?.43:.5);
      // Interpolate only the two active targets on the circular timeline.
      const phase=cycle%interval,from=Math.floor(cycle/interval),to=(from+1)%shapes.length;
      if(next&&next.getAttribute('aria-disabled')!==String(switching())){
        next.setAttribute('aria-disabled',String(switching()));
      }
      const blend=smooth((phase-interval+transition)/transition);
      const weight=i=>i===from?1-blend:i===to?blend:0;
      const block=weight(0),fold=weight(1),infinity=weight(2),word=weight(3);
      const loop=1-block;
      // A flat sheet seen edge-on can put thousands of additive points in
      // the same row. Keep all three faces readable during a long drag.
      const cube=hero?block:0;
      const yawArc=.785+.29*Math.sin((yaw-.89)*2.4)+.16*Math.tanh(orbit.turn);
      const turn=(yaw+orbit.turn)*(1-cube)+cube*yawArc;
      const sin=Math.sin(turn),cos=Math.cos(turn);
      const pitch=.44+.028*Math.sin(age*.55)+orbit.tilt*(1-cube)+cube*(.054+.136*Math.tanh(orbit.tilt));
      const vs=Math.sin(pitch),vc=Math.cos(pitch);
      const project=([x,y,z])=>[(x*cos-z*sin)*scale,((x*sin+z*cos)*vs-y*vc)*scale];
      const step=pause?1:spacing;
      const radius=Math.max(.55,Math.min(emit?1.59:2.14,scale/size*.97))*Math.sqrt(step);
      const hover=pointer.active&&!pause,px=pointer.x,py=pointer.y;
      const lensRadius=Math.min(44,Math.max(14,scale*.205));
      const pulling=hero&&press;
      const reach=press&&!hero?Math.max(36,scale*.95):lensRadius*1.85,reach2=reach*reach;
      const seconds=dt/60,drag=Math.exp(-6.5*seconds);
      const response=1-Math.exp(-14*seconds);
      const tx=hover?px-trail.x:0,ty=hover?py-trail.y:0;
      trail.x+=tx*response;trail.y+=ty*response;
      trail.vx+=(tx-trail.vx)*response;trail.vy+=(ty-trail.vy)*response;
      const speed=Math.hypot(trail.vx,trail.vy);
      const flow=Math.min(1,scale*.87/(speed+.001));
      const travelX=trail.vx*flow,travelY=trail.vy*flow;
      const motionHeat=clamp(speed/scale*3);
      const focusing=hover&&(pulling||(!press&&!pointer.touch));
      if(focusing){
        lens.x=px;lens.y=py;
      }
      const responseRate=focusing?14:press?19:5.5;
      lens.amount=pause?0:lens.amount+((focusing?1:0)-lens.amount)*(1-Math.exp(-responseRate*seconds));
      const bubble=lensRadius*smooth(lens.amount)*(1-.36*motionHeat)*(1-cube*(press?.06:.12));
      const influence=bubble*1.8;
      const holdStrength=press?smooth((held-.075)/.38):0;
      const entrain=press&&!hero ? 1.6+holdStrength*.72 : .52;
      // Advect only the grains crossed by the pointer. Closing the hand
      // without moving it should never press a large circular dent into a face.
      const slip=cube*Math.min(1,lensRadius/(speed+.01));
      const slide=entrain*(1-cube)+slip*.56;
      const sweepX=travelX*slide,sweepY=travelY*slide;
      const curl=1-.6*cube;
      // Heat follows the held particles, never the whole canvas. The
      // moving lens is smaller than the swept area that pulls its wake.
      const waveScale=scale*.215;
      const gripRadius=lensRadius*(2.54+.38*holdStrength),grip2=gripRadius*gripRadius;
      const strokePower=1/Math.max(1,stroke.reduce((sum,seg)=>sum+seg.length,0)/(gripRadius*1.55));
      const waveSteps=Math.max(1,Math.ceil(seconds*90)),h=seconds/waveSteps;
      const damping=Math.exp(-6.5*h);
      lastGrip=pulling?Math.min(1,lastGrip+seconds*5):lastGrip*Math.exp(-6*seconds);
      const tiltHeat=1-.78*cube;
      const glintX=Math.cos(age*1.55),glintY=Math.sin(age*1.55);
      while(ripples.length&&age-ripples[0].start>1.6)ripples.shift();
      for(const w of ripples){
        const elapsed=age-w.start;
        w.speed=scale*(hero?3.04:3.55);
        w.front=elapsed*w.speed;
        w.strength=hero?clamp(1-elapsed/1.6):(1-elapsed/1.6)**1.4;
      }
      const span=Math.min(width*.439,scale*2.42);
      const txtCos=Math.cos(orbit.turn),txtSin=Math.sin(orbit.turn);
      const tiltCos=Math.cos(orbit.tilt),tiltSin=Math.sin(orbit.tilt);
      const sway=Math.sin(age*.56),bob=Math.cos(age*.73);
      // Travel along the curve in object space so the wave follows both
      // lobes of the infinity knot even while the user rotates it.
      const phaseX=Math.cos(age*1.38),phaseY=Math.sin(age*1.38);
      const sweep=2.9*((age/4.8)%1)-1.45;
      const crestX=1.65*Math.sin(age*1.06),crestY=.84*Math.cos(age*1.06);
      if(label){
        const text=shapes[blend>.5?to:from];
        if(label.nodeValue!==text)label.nodeValue=text;
      }
      let cursor=0;
      const intro=hero&&!pause?Math.pow(clamp(1-age/1.22),3):0;
      const dissolve=Math.sin(Math.PI*blend);
      const scatter=intro+dissolve*dissolve;
      const whirl=Math.sin(age*1.9),spin=Math.cos(age*1.9);
      const precession=.73+age*.21+orbit.turn;
      const ca=Math.cos(precession),sa=Math.sin(precession);
      const incline=.69+.24*Math.sin(age*.33)+orbit.tilt;
      const ci=Math.cos(incline),si=Math.sin(incline);
      const roll=.52+.23*Math.cos(age*.27)+orbit.turn*.35;
      const cr=Math.cos(roll),sr=Math.sin(roll);
      const warmth=Math.max(orbit.heat*tiltHeat*(hero ? .14 : 1),scatter*.45);
      const ember=light?0:emit?warmth:Math.round(warmth*8)/8;
      const warm=light?copper:silk;
      if(hero){
        ctx.fillStyle=light?'#92643f':'#ffe2ac';
        for(let j=0;j<440;j++){
          let x=(j*131.87+Math.sin(j+age*.36)*14)%width;
          let y=(j*67.07+height*2-age*(2+j%7)%height)%height;
          // Sweep up the sparse background grains too. Only the part
          // of a wave crossing the figure gets enough light to bloom.
          let gain=0;
          for(const w of ripples){
            const rx=x-w.x,ry=y-w.y,r=Math.sqrt(rx*rx+ry*ry+.01);
            const behind=w.front-r;
            if(behind<=0)continue;
            const lift=1-smooth(behind/(scale*(1.02+.14*Math.cos(j))));
            const push=behind*lift/r;
            x+=rx*push;y+=ry*push;
            gain+=lift*w.strength*.52;
          }
          ctx.globalAlpha=clamp(.18+.14*Math.sin(j+age)+gain);
          ctx.fillRect(x,y,1+j%2,1+j%2);
        }
      }
      if(!hero)for(const w of ripples){
        // The wake continues into the empty space beyond the silhouette.
        ctx.fillStyle=light?'#98541c':'#ffe4c9';
        for(let i=0;i<620;i++){
          const theta=i*2.39996,r=w.front+Math.sin(i*4.24)*scale*.017;
          ctx.globalAlpha=w.strength*(.23+.2*Math.sin(i*6.74));
          ctx.fillRect(w.x+r*Math.sin(theta),w.y+r*Math.cos(theta),1.2,1.2);
        }
      }
      for(const f of cloud){
        const [nx,ny,nz]=f.n,depth=(nx*sin+nz*cos)*vc+ny*vs;
        const through=hero&&emit&&!light;
        if(!through&&depth<=0){f.hidden=true;continue}
        if(f.hidden){
          for(const bin of f.bins)for(let j=5;j<bin.length;j+=stride)bin.fill(0,j,j+4);
          f.hidden=false;
        }
        const [x,y]=project(f.origin),[ux,uy]=project(f.u),[vx,vy]=project(f.v);
        const illumination=.56+.24*ny+.19*(nz*sin-nx*cos)+.18*depth;
        const face=clamp(illumination)*clamp(depth*4);
        // Exposure follows projected area. Preserve bright individual grains
        // while preventing a grazing face from becoming a strip of white.
        const exposure=1-cube*(1-clamp(Math.max(depth,0)*1.23+.05));
        const alpha=through ? (.04+.86*face)*block*exposure+.32*fold+.31*infinity+.212*word
                            : (clamp(illumination)*block+loop*.76)*clamp(depth*4);
        for(let bin=0;bin<10;bin++){
          const data=f.bins[bin],color=inks[bin];
          const other=warm[bin],mix=emit?loop:Math.round(loop*4)/4;
          const red=color[0]+mix*(other[0]-color[0]);
          // Cooler grains and the brightest folds retain a white core in motion.
          const heatTint=ember*(.93-.49*(bin%5)/4);
          const green=(color[1]+mix*(other[1]-color[1]))*(1-.7*heatTint);
          const blue=(color[2]+mix*(other[2]-color[2]))*(1-.87*heatTint);
          for(let j=0;j<data.length;j+=stride*step){
            const u=data[j],v=data[j+1],seed=data[j+2],a=data[j+3],b=data[j+4];
            let X=cx+x+u*ux+v*vx,Y=cy+y+u*uy+v*vy;
            // A shallow shell of airborne grains softens the voxel silhouette.
            const fuzz=seed<.14?(1-seed/.14)*scale*.12:0;
            X+=a*fuzz;Y+=b*fuzz;
            let sparkle=0;
            if(hero&&block){
              const ax=(X-cx)/scale-crestX,ay=(Y-cy)/scale-crestY;
              const ribbon=ax*3.1+ay*.93+.48*Math.sin(ay*4+age*1.2);
              sparkle=block*beam(ribbon)*((.83+.52*seed)/(1+ay*ay*1.7));
            }
            if(loop>0){
              X=cx+(X-cx)*block;Y=cy+(Y-cy)*block;
              const along=data[j+18]*phaseX+data[j+19]*phaseY;
              const across=data[j+19]*phaseX-data[j+18]*phaseY;
              if(fold){
                const lx=data[j+9],ly=data[j+10],lz=data[j+11];
                const sx=ca*lx-sa*ly,sy=(sa*lx+ca*ly)*ci-lz*si;
                X+=fold*(sx*cr-sy*sr)*scale;
                Y+=fold*(sy*cr+sx*sr)*scale;
                sparkle+=fold*(1.8*beam(6*(1-along)+lz*.66)+.78*beam(9*(1+along)));
              }
              if(infinity){
                const lx=data[j+12],ly=data[j+13],lz=data[j+14];
                const drift=sway*.13*lz+Math.sin(age*.98+lx*4+lz*2)*.038;
                X+=infinity*((lx+drift)*txtCos-lz*txtSin)*scale;
                Y+=infinity*((ly+bob*.18*lz+drift*.45)*tiltCos+lz*tiltSin)*scale;
                sparkle+=infinity*(2.12*beam(10*(1-along))+.6*beam(6*(across+.37))*(along>0));
              }
              if(word){
                const wx=data[j+15],wy=data[j+16],layer=data[j+17];
                const halo=layer<.12?(1-layer/.12)*.052:.001;
                const z=(layer-.5)*.066;
                X+=word*span*((wx+a*halo)*txtCos-z*txtSin);
                Y+=word*span*((wy+b*halo+Math.sin(wx*5+age)*.006)*tiltCos+z*tiltSin);
                sparkle+=word*1.18*beam((wx-sweep+wy*.4)*7);
              }
            }
            let dx=data[j+5],dy=data[j+6],mx=data[j+7],my=data[j+8];
            let heat=0,heatLocal=0;
            if(pause){
              data[j+5]=data[j+6]=data[j+7]=data[j+8]=0;dx=dy=0;
            }else if(interactive){
              let fx=0,fy=0;
              if(scatter>.001){
                // Disperse the dim grains first. Overlap the outgoing
                // filaments and the forming shape for a luminous handoff.
                const curl=seed*2-1, phase=age*.92+5*v+curl;
                const wave=Math.sin(phase+2*a+whirl*1.2);
                // Stretch the cloud into filaments, then sweep it around the cursor.
                const line=Math.sin(phase+wave+.3*whirl), drift=.53*(1-curl*curl);
                const burst=smooth(scatter*(1.14+.54*curl));
                const knot=beam(2.2*curl);
                const spread=1-.58*knot;
                heat=burst*(.4+1.15*knot)*(.52+beam(3*(wave-.36)));
                const S=(spin*a-whirl*b+curl*b+wave*.54)*.35;
                const T=(whirl*a+spin*b-curl*a+Math.cos(phase+wave)*.49)*.31;
                fx=burst*((S*(1-.78*drift)+.38*wave*drift)*scale*3.35*spread-(X-cx)*(.58+.32*knot));
                fy=burst*((T*(1-.78*drift)+.24*line*drift)*scale*3.17*spread-(Y-cy)*(.58+.32*knot));
              }
              if(hero&&stroke.length){
                // A swept segment transfers momentum to the particles it
                // actually crossed, including a drag completed between frames.
                for(const seg of stroke){
                  const ox=X+dx-seg.x,oy=Y+dy-seg.y;
                  const t=clamp((ox*seg.dx+oy*seg.dy)*seg.inv);
                  const rx=ox-seg.dx*t,ry=oy-seg.dy*t;
                  const q=(rx*rx+ry*ry)/grip2;
                  if(q>=1)continue;
                  const coupling=(1-q)**3*strokePower*(.74+.48*seed);
                  const gripImpulse=coupling*(8.8+1.4*holdStrength);
                  mx+=(seg.dx-.19*seg.dy)*gripImpulse;
                  my+=(seg.dy+.19*seg.dx)*gripImpulse;
                }
              }
              if(pulling){
                const rx=X+dx-px,ry=Y+dy-py,q=(rx*rx+ry*ry)/grip2;
                if(q<1){
                  const fall=(1-q)**3;
                  const push=fall*(.33+.62*holdStrength),spin=fall*(.35+.7*holdStrength);
                  fx+=rx*push-ry*spin;fy+=ry*push+rx*spin;
                  heatLocal=fall*lastGrip*(.46+.54*seed);
                }
              }else if(hover){
                const rx=X-px,ry=Y-py,d=rx*rx+ry*ry;
                if(d<reach2){
                  // Pass a small amount of pointer momentum to the wake.
                  const fall=(1-d/reach2)**2;
                  const swirl=fall*(.2+.54*motionHeat+.32*holdStrength)*curl;
                  const bind=fall*(.64+.36*seed);
                  const bend=bind*(press ? .43+1.45*motionHeat+.28*holdStrength : .48*motionHeat)*(1-.91*cube);
                  const drift=scale*bind*(.021+.066*holdStrength)*curl;
                  fx+=rx*bend-ry*swirl+bind*sweepX+drift*a;
                  fy+=ry*bend+rx*swirl+bind*sweepY+drift*b;
                  heat+=fall*(.1+holdStrength*.38+motionHeat*.92)*(1-.4*cube);
                }
              }
              const spring=38+scatter*56;
              if(hero&&ripples.length){
                // Sample the moving wave at the displaced position, not at
                // the home position. Grains ride the front until the spring
                // pulls them back. Substeps prevent tunnelling at low FPS.
                for(let sub=0;sub<waveSteps;sub++){
                  for(const w of ripples){
                    const rx=X+dx-w.x,ry=Y+dy-w.y;
                    const r=Math.sqrt(rx*rx+ry*ry+.01);
                    const front=w.front-(waveSteps-sub-.5)*h*w.speed;
                    const q=(r-front)/waveScale;
                    if(Math.abs(q)>2.5)continue;
                    const force=Math.exp(-q*q)*w.strength;
                    const kick=force*scale*h*(51+7*a)/r;
                    mx+=rx*kick;my+=ry*kick;
                    heatLocal=Math.max(heatLocal,force*.74);
                  }
                  mx=(mx+spring*(fx-dx)*h)*damping;my=(my+spring*(fy-dy)*h)*damping;
                  dx+=mx*h;dy+=my*h;
                }
              }else{
                if(!hero)for(const w of ripples){
                  const rx=X-w.x,ry=Y-w.y,d=Math.sqrt(rx*rx+ry*ry+.01);
                  const q=(d-w.front)/scale;
                  if(q<-.86||q>.42)continue;
                  const crest=Math.exp(-q*q*37),wake=Math.exp(-((q+.37)**2)*24);
                  const impulse=(crest-.32*wake)*w.strength*scale*seconds*64/d;
                  mx+=rx*impulse;my+=ry*impulse;
                  heat+=w.strength*(crest*.69+.2*wake);
                }
                mx=(mx+spring*(fx-dx)*seconds)*drag;my=(my+spring*(fy-dy)*seconds)*drag;
                dx+=mx*seconds;dy+=my*seconds;
              }
              if(hero&&(lastGrip>.01||ripples.length)){
                const velocity=(mx*mx+my*my)/(scale*scale);
                heatLocal=Math.max(heatLocal,velocity/(velocity+3.2));
                heat+=heatLocal*(.14+.18*seed);
              }
              data[j+5]=dx;data[j+6]=dy;data[j+7]=mx;data[j+8]=my;
            }
            X+=dx;Y+=dy;
            if(bubble>.5){
              const rx=X-lens.x,ry=Y-lens.y,dist2=rx*rx+ry*ry;
              if(dist2<influence*influence){
                // Bend rays out to a soft moving rim. The mapping becomes the
                // identity at its outer edge, leaving the rest of the face alone.
                const r=Math.sqrt(dist2+.0001),q=r/bubble;
                const fade=1-smooth((q-.85)/.95);
                const nx=rx/r,ny=ry/r;
                const sheen=nx*glintX+ny*glintY;
                const eddy=Math.sin(age*2.1+3*sheen+seed*2);
                // Use the scatter vector, independent of brightness, to leave
                // a few bright grains drifting across the centre.
                const refraction=smooth((Math.abs(a)-.05-cube*(.072+.05*eddy))/.18);
                const rim=.93+.052*eddy+.054*a+cube*(.081*b+.054*sheen+.045*eddy);
                const target=Math.pow(q**6+rim**6,1/6);
                const offset=bubble*(target-q)*fade*refraction;
                const angle=fade*(.36*eddy+.22*b+.49*sheen+.42*(nx*travelY-ny*travelX)/lensRadius)*(1-.27*cube);
                const cosA=Math.cos(angle),sinA=Math.sin(angle);
                X=lens.x+(r+offset)*(nx*cosA-ny*sinA);
                Y=lens.y+(r+offset)*(ny*cosA+nx*sinA);
                heat+=refraction*fade*(.1+.48*sheen**8);
              }
            }
            const flicker=.83+.17*Math.sin(a*48+b*22+age*2);
            points[cursor++]=X;points[cursor++]=Y;
            const energy=heat+ember*.125+sparkle*(1-scatter)*(light?.28:1);
            points[cursor++]=radius*(.66+.53*seed+.13*energy)*(1-.19*loop-.18*word);
            const blush=light||!emit?0:heatLocal;
            points[cursor++]=red+blush*(1-red);
            points[cursor++]=green+blush*(.54-green);
            points[cursor++]=blue+blush*(.39-blue);
            points[cursor++]=alpha*flicker*(.58+.8*seed+energy*.87)*(1-.32*scatter);
          }
        }
      }
      stroke.length=0;
      ctx.globalAlpha=1;
      if(!emit?.(ctx,points,cursor,width,height,dpr,light)){
        raster(ctx,points,cursor,light);
      }
      if(interactive&&!light){
        // Low-frequency bloom comes from the accumulated light, including
        // overlapping trails. No texture or solid faces under the points.
        // Resolve the glow separately from the sharp particle cores.
        const divisor=compact?2:4;
        const w=Math.ceil(width/divisor),h=Math.ceil(height/divisor);
        if(haze.width!==w||haze.height!==h){haze.width=veil.width=w;haze.height=veil.height=h}
        diffuse.clearRect(0,0,w,h);
        diffuse.drawImage(canvas,0,0,w,h);
        ctx.save();ctx.globalCompositeOperation='lighter';
        // Blur the downsampled light buffer at multiple scales. Keep the
        // point cores crisp, with the brightest knots lighting the air.
        for(const [sigma,gain] of (compact?phoneBloom:regularBloom)){
          blur.clearRect(0,0,w,h);blur.filter='blur('+sigma+'px)';
          blur.drawImage(haze,0,0);ctx.globalAlpha=gain;
          ctx.drawImage(veil,0,0,width,height);
        }
        ctx.restore();
      }
    }
    function tick(now){
      frame=0;
      if(!visible||document.hidden||!width||!height)return;
      const elapsed=last?now-last:33;
      if(!pause&&elapsed<(hero?15:30)){wake();return}
      last=now;
      if(hero&&!pause&&spacing<3){
        slowFrames=elapsed>40?slowFrames+1:Math.max(0,slowFrames-2);
        if(slowFrames>=32){spacing++;slowFrames=0}
      }
      const dt=Math.min(3,elapsed*.06);
      if(!pause){
        age+=dt/60;
        yaw+=dt*.00225;
        if(press)held+=dt/60;
        if(interactive)steer(dt/60);
        if(press||Math.hypot(trail.vx,trail.vy)>2)rest=0;
        else rest+=dt/60;
        if(hero&&(rest>1.6||switching()))cycle=(cycle+Math.min(.1,elapsed*.001))%period;
      }
      draw(dt);
      if(!pause)wake();
    }
    function resize(){
      compact=hero&&phone.matches;
      // Supersample 1x screens and preserve high-DPI detail up to 3x.
      // Limit total pixel count so ultrawide panels keep a bounded buffer.
      const ratio=Math.max(devicePixelRatio||1,emit?1.5:1.25);
      dpr=Math.min(3,ratio,Math.sqrt(5400000/Math.max(1,width*height)));
      canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);
      scale=Math.min(width,height)*(hero?.226:.252);
      const target=hero?Math.max(70,Math.min(emit?168:100,Math.round(scale*(compact?1.22:.89)))):Math.min(resolution+16,Math.max(42,Math.round(scale*1.5)));
      if(size!==target&&width&&height){size=target;spacing=1;slowFrames=0;cloud=model(size,hero);points=new Float32Array(size*size*6*7)}
      wake();
    }
    new ResizeObserver(([entry])=>{
      ({width,height}=entry.contentRect);
      resize();
    }).observe(canvas);
    if(hero)phone.addEventListener('change',resize);
    new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;if(!visible)release();last=0;wake()}).observe(canvas);
    document.addEventListener('visibilitychange',()=>{if(document.hidden)release();last=0;wake()});
    new MutationObserver(wake).observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
    return ()=>{press=false;release();stage.classList.remove('melting');ripples.length=0;stroke.length=0;lastGrip=0;lens.amount=0;held=rest=0;if(pause){yaw=.71;cycle=Math.floor((cycle+transition/2)/interval)*interval%period;orbit.turn=orbit.tilt=orbit.dx=orbit.dy=orbit.vx=orbit.vy=orbit.heat=0}age=Math.max(age,2);wake()};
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