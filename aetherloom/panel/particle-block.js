// Each face carries a sparse cloud of illuminated points in model space.
(() => {
  const surfaces = Array.from(document.querySelectorAll(".point-field"), canvas => ({
    canvas, context: canvas.getContext("2d"), visible: false,
  })).filter(surface => surface.context);
  if (!surfaces.length) return;

  const definitions = [
    {origin:[-1,1,1],  u:[2,0,0],  v:[0,0,-2], normal:[0,1,0], material:"grass"},
    {origin:[-1,-1,-1],u:[2,0,0],  v:[0,0,2],  normal:[0,-1,0],material:"soil"},
    {origin:[-1,1,1],  u:[2,0,0],  v:[0,-2,0], normal:[0,0,1], material:"side"},
    {origin:[1,1,-1],  u:[-2,0,0], v:[0,-2,0], normal:[0,0,-1],material:"side"},
    {origin:[1,1,1],   u:[0,0,-2], v:[0,-2,0], normal:[1,0,0], material:"side"},
    {origin:[-1,1,-1], u:[0,0,2],  v:[0,-2,0], normal:[-1,0,0],material:"side"},
  ];
  const resolution=96;
  const daylight={
    grass:["#477c27","#578431","#6e993e","#80a34c","#4d7129"],
    soil:["#85502f","#905c3b","#a06b46","#b67d52","#684a36"],
  };
  const dusk={
    grass:["#83bd50","#a9d66a","#b5e47d","#d9f4ac","#6fa65a"],
    soil:["#b9875b","#cb9c72","#d0ab85","#e5c49e","#aa8068"],
  };
  function noise(x,y,seed){
    let hash=Math.imul(x+19+seed,73856093)^Math.imul(y+37,19349663);
    hash=Math.imul(hash^(hash>>>16),0x45d9f3b);
    return (hash^(hash>>>16))>>>0;
  }
  const faces=definitions.map((face,index)=>{
    const seed=index*997;
    const bins=Array.from({length:10},()=>[]);
    const luminous=[];
    for(let y=0;y<resolution;y++)for(let x=0;x<resolution;x++){
      const value=noise(x,y,seed);
      if(value%12<4)continue;
      const turf=face.material==="grass"||face.material==="side"&&y<18+noise(Math.floor(x/4),0,seed)%9;
      const jitterX=.18+((value>>>9)&31)/50;
      const jitterY=.18+((value>>>15)&31)/50;
      const group=(turf?0:5)+(value>>>22)%5;
      const point=[(x+jitterX)/resolution,(y+jitterY)/resolution,((value>>>4)&7)/7];
      bins[group].push(point);
      if(noise(x,y,seed+311)%101<(turf?5:3))luminous.push(point);
    }
    return {...face,bins,luminous};
  });
  function glowSprite(tint){
    const canvas=document.createElement("canvas");
    canvas.width=canvas.height=24;
    const brush=canvas.getContext("2d");
    const glow=brush.createRadialGradient(12,12,0,12,12,12);
    glow.addColorStop(0,"#fffbe8");
    glow.addColorStop(.19,tint);
    glow.addColorStop(.47,tint+"65");
    glow.addColorStop(1,tint+"00");
    brush.fillStyle=glow;
    brush.fillRect(0,0,24,24);
    return canvas;
  }
  const glows={grass:glowSprite("#b9f488"),soil:glowSprite("#ffd39a")};
  const reduced=matchMedia("(prefers-reduced-motion: reduce)");
  const elevation=.42, vertical=Math.sin(elevation), horizontal=Math.cos(elevation);
  let frame=0;
  let lastDraw=-Infinity;

  function paint({canvas,context},angle){
    const {width,height}=canvas;
    if(!width||!height)return;
    const c=Math.cos(angle), s=Math.sin(angle);
    const scale=Math.min(width,height)*.235;
    const project=([x,y,z])=>[(x*c-z*s)*scale,((x*s+z*c)*vertical-y*horizontal)*scale];
    const depth=([x,y,z])=>(x*s+z*c)*horizontal+y*vertical;
    const light=([x,y,z])=>Math.max(0,-.34*(x*c-z*s)+.76*y+.48*(x*s+z*c));
    context.clearRect(0,0,width,height);
    const lightMode=document.documentElement.dataset.theme==="light";
    const palette=lightMode?daylight:dusk;
    const colors=[...palette.grass,...palette.soil];
    const small=scale<65;
    const radius=Math.min(1.65,Math.max(.38,scale/resolution*(small?.88:.56)));
    for(const face of faces){
      const facing=depth(face.normal);
      if(facing<=.035)continue;
      const [x,y]=project(face.origin), [ux,uy]=project(face.u), [vx,vy]=project(face.v);
      const centerX=width/2+x,centerY=height/2+y;
      const lightness=light(face.normal);
      const alpha=(.48+lightness*.43)*Math.min(1,facing*3.4);
      const glowRadius=Math.max(2.2,Math.min(5.4,scale*.023));
      context.globalAlpha=(lightMode?.44:.83)*Math.min(1,facing*3.4);
      for(let i=0;i<face.luminous.length;i+=small?3:1){
        const [u,v,variation]=face.luminous[i];
        const rx=centerX+u*ux+v*vx, ry=centerY+u*uy+v*vy;
        const r=glowRadius*(.74+variation*.4);
        const sprite=face.material==="grass"||face.material==="side"&&v<.23?glows.grass:glows.soil;
        context.drawImage(sprite,rx-r,ry-r,r*2,r*2);
      }
      for(let i=0;i<face.bins.length;i++){
        context.fillStyle=colors[i];
        context.globalAlpha=alpha;
        context.beginPath();
        const dots=face.bins[i];
        for(let j=0;j<dots.length;j+=small?3:1){
          const [u,v,variation]=dots[j], rx=centerX+u*ux+v*vx, ry=centerY+u*uy+v*vy;
          const r=radius*(.53+variation*.52);
          context.moveTo(rx+r,ry);
          context.arc(rx,ry,r,0,2*Math.PI);
        }
        context.fill();
      }
    }
    context.globalAlpha=1;
  }

  function schedule(){
    if(!frame&&!document.hidden&&surfaces.some(surface=>surface.visible)){
      frame=requestAnimationFrame(now=>{
        frame=0;
        if(reduced.matches||now-lastDraw>=30){
          lastDraw=now;
          for(const surface of surfaces)if(surface.visible)paint(surface,reduced.matches?.66:.66+now*.00017);
        }
        if(!reduced.matches)schedule();
      });
    }
  }
  const resize=new ResizeObserver(entries=>{
    for(const {target,contentRect:{width,height}} of entries){
      const dpr=Math.min(2,devicePixelRatio||1);
      target.width=Math.round(width*dpr);
      target.height=Math.round(height*dpr);
    }
    schedule();
  });
  const visibility=new IntersectionObserver(entries=>{
    for(const entry of entries)surfaces.find(surface=>surface.canvas===entry.target).visible=entry.isIntersecting;
    schedule();
  });
  for(const {canvas} of surfaces){
    resize.observe(canvas);
    visibility.observe(canvas);
  }
  new MutationObserver(schedule).observe(document.documentElement,{attributes:true,attributeFilter:["data-theme"]});
  document.addEventListener("visibilitychange",schedule);
  reduced.addEventListener("change",schedule);
})();
