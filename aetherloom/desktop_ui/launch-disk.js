// Project narrow orbits into the plane of the dial. The back of each orbit
// bends up around the shadow, while its near side passes in front of it.
function createLaunchDisk(canvas) {
  const ctx = canvas.getContext("2d");
  if (!ctx || matchMedia("(forced-colors: active)").matches) return null;
  const dpr = Math.min(3, Math.max(1.5, devicePixelRatio));
  canvas.width = Math.round(340 * dpr);
  canvas.height = Math.round(200 * dpr);
  const tau = 2 * Math.PI;
  const dark = document.documentElement.dataset.theme === "dark";
  const accent = getComputedStyle(canvas).color;
  let seed = 1729;
  const random = () => ((seed = Math.imul(1664525, seed) + 1013904223 >>> 0) / 4294967296);
  const strands = Array.from({length: 225}, (_, i) => {
    const lane = random() ** 1.65;
    return {
      lane, radius: 86 + 70 * lane, angle: tau * random(),
      speed: (2.8 + random() * .45) / (1 + lane * 3.2),
      length: i % 4 ? .08 + .75 * random() : .008,
      width: .3 + random() ** 3 * 1.1,
      alpha: (.14 + random() * .68) * (1 - lane * .84),
      tint: [accent, "#ff915e", "#f9ba76", "#fff5da", "#fffefa"][i % 5]
    };
  });
  function flare(x, y, radius, color, strength) {
    const glow = ctx.createRadialGradient(x, y, 0, x, y, radius);
    glow.addColorStop(0, color);
    glow.addColorStop(1, "transparent");
    ctx.globalAlpha = strength;
    ctx.fillStyle = glow;
    ctx.fillRect(x-radius, y-radius, 2*radius, 2*radius);
  }
  function orbit(radius, lane, angle, length, width, color, alpha) {
    ctx.beginPath();
    const count = Math.ceil(length * 27);
    for (let i=0; i<=count; i++) {
      const t = angle + i * length / count;
      const s = Math.sin(t), x = radius * Math.cos(t);
      const lens = s < 0 ? 34 / (1 + (x/59)**2) : 11 / (1 + (x/60)**4);
      const y = s * (20 + 19*lane + lens);
      ctx.lineTo(x,y);
    }
    ctx.globalAlpha = alpha;
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.stroke();
  }
  let last = -1;
  return function render(elapsed) {
    // The instrument hand is independent of this decorative layer.
    if (elapsed < 1 && Math.abs(elapsed-last) < 1/330) return;
    last = elapsed;
    const time = 5 * elapsed;
    const energy = elapsed ** 2;
    ctx.setTransform(dpr,0,0,dpr,170*dpr,100*dpr);
    ctx.clearRect(-170,-100,340,200);
    ctx.rotate(-.225 + .045 * Math.sin(time * .85));
    ctx.lineCap = "round";
    ctx.globalCompositeOperation = "source-over";
    flare(0,0,98,accent,dark ? .23 : .1);
    flare(-72,6,68,"#ff9454",dark ? .23 : .16);
    ctx.globalAlpha = 1;
    ctx.beginPath();
    ctx.arc(0,0,51,0,tau);
    ctx.fillStyle = "#090b16";
    ctx.fill();
    ctx.globalCompositeOperation = dark ? "lighter" : "source-over";
    const tint = dark ? "#ff914a" : "#bb582c";
    for (const [width, opacity] of [[23,.035],[11,.07],[5,.14],[2.2,.24],[.8,.62]]) {
      orbit(94,.12,0,tau,width,tint,opacity);
    }
    const phase = time + .7 * energy;
    for (const line of strands) {
      const a = line.angle + phase * line.speed;
      const strength = .78 + .18 * Math.cos(a+2.7) + .14 * energy;
      const r = line.radius - 6*energy + 1.4*Math.sin(a*3);
      orbit(r,line.lane,a,line.length,line.width,line.tint,line.alpha*strength);
    }
    // Bright knots sweep through the inner material as the clock winds down.
    for (let i=0; i<3; i++) {
      const a = phase*(1.82 + .32*i) + i*2.1;
      const s = Math.sin(a), px = (92 + i*6) * Math.cos(a);
      const py = s * (22 + i*1.8 + (s < 0 ? 34 / (1 + (px/59)**2) : 11 / (1 + (px/60)**4)));
      flare(px,py,27,"#ffac60",dark ? .22 + .19*energy : .18);
      flare(px,py,8,"#fff6cd",.55 + .18*energy);
      orbit(92+i*6,.1+i*.09,a-.28,.35,1.2,"#fff7cd",.85);
    }
    // A travelling focus follows the same arc as the remaining seconds.
    const angle = -Math.PI/2 - tau * elapsed + .225 - .045*Math.sin(time*.85);
    const x = Math.cos(angle)*54, y = Math.sin(angle)*54;
    flare(x,y,39,accent,dark ? .46 + .25*energy : .2);
    flare(x,y,18,"#fff3be",dark ? .58 : .93);
    ctx.globalAlpha = .72;
    ctx.strokeStyle = "#ffedb7";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(0,0,53,angle-.33,angle+.33);
    ctx.stroke();
  };
}
