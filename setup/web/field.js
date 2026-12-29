"use strict";

/* The lattice behind the owl: the facial disc of a barn owl is a dish that
   gathers faint sounds, so this is a dish too. It is dark at first and lights up
   around the apps that are really running.
   Raw WebGL, no library. Without WebGL the map simply has no lattice.
   Sleeps in a hidden tab, and lowers its own cost on a slow machine. */

function createField(canvas) {
  const gl = canvas.getContext("webgl", { alpha: true, antialias: true, powerPreference: "low-power" });
  if (!gl) return null;
  const names = Object.keys(NODES);
  const SPREAD = 1.5; // the canvas is this many times wider than the map

  const vertex = `
    precision highp float;
    attribute vec2 place; attribute float seed;
    uniform float time, grow, size, pulseAge; uniform vec2 tilt, pulseAt;
    uniform vec3 apps[${names.length}];
    varying float glow, light;
    void main() {
      float r = length(place);
      vec3 p = vec3(place, 0.55 * r * r - 0.25);
      p.z += 0.035 * sin(place.x * 5.0 + time * 0.5) * cos(place.y * 4.0 - time * 0.4);
      float heat = 0.0;
      for (int i = 0; i < ${names.length}; i++) {
        float d = distance(place, apps[i].xy);
        heat += apps[i].z * exp(-d * d * 26.0);
      }
      float wave = distance(place, pulseAt) - pulseAge * 1.3;
      float ring = exp(-wave * wave * 60.0) * exp(-pulseAge * 1.5) * step(0.0, pulseAge);
      p.z -= ring * 0.16;
      heat += ring * 0.8;
      float cy = cos(tilt.x), sy = sin(tilt.x), cx = cos(tilt.y), sx = sin(tilt.y);
      p = vec3(p.x * cy + p.z * sy, p.y, -p.x * sy + p.z * cy);
      p = vec3(p.x, p.y * cx - p.z * sx, p.y * sx + p.z * cx);
      gl_Position = vec4(p.xy * (2.6 / (2.6 + p.z)) / ${SPREAD.toFixed(1)}, 0.0, 1.0);
      float edge = 1.0 - smoothstep(0.72, 1.42, r);
      float face = smoothstep(0.26, 0.42, r);
      glow = clamp(heat, 0.0, 1.0);
      light = edge * face * (0.5 + 0.5 * seed + glow) * smoothstep(r - 0.25, r + 0.05, grow * 1.8);
      gl_PointSize = size * (1.0 + glow * 0.9 + step(0.96, seed));
    }`;
  const fragment = `
    precision mediump float;
    varying float glow, light; uniform float dots;
    void main() {
      float a = dots > 0.5 ? smoothstep(0.5, 0.15, length(gl_PointCoord - 0.5)) * light * 0.62
                           : light * (0.10 + glow * 0.30);
      vec3 color = mix(vec3(0.937, 0.925, 0.902), vec3(1.0, 0.31, 0.0), glow);
      gl_FragColor = vec4(color * a, a);
    }`;
  const program = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null;
  gl.useProgram(program);

  // Triangular lattice, cut to a disc.
  const step = (navigator.hardwareConcurrency || 8) <= 4 || innerWidth < 720 ? 0.075 : 0.054;
  const rows = Math.ceil(1.42 / (step * 0.866));
  const points = [], index = new Map(), pairs = [];
  let random = 7;
  for (let j = -rows; j <= rows; j++) {
    for (let i = -40; i <= 40; i++) {
      const x = (i + (j & 1) / 2) * step, y = j * step * 0.866;
      if (Math.hypot(x, y) > 1.42) continue;
      random = (random * 16807) % 2147483647;
      index.set(`${i},${j}`, points.length / 3);
      points.push(x, y, random / 2147483647);
    }
  }
  for (const [key, from] of index) {
    const [i, j] = key.split(",").map(Number), odd = j & 1;
    for (const other of [`${i + 1},${j}`, `${i + odd},${j + 1}`, `${i - 1 + odd},${j + 1}`]) {
      if (index.has(other)) pairs.push(from, index.get(other));
    }
  }
  const lines = new Uint16Array(pairs);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(points), gl.STATIC_DRAW);
  for (const [name, size, offset] of [["place", 2, 0], ["seed", 1, 8]]) {
    const at = gl.getAttribLocation(program, name);
    gl.enableVertexAttribArray(at);
    gl.vertexAttribPointer(at, size, gl.FLOAT, false, 12, offset);
  }
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, lines, gl.STATIC_DRAW);
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  const at = Object.fromEntries(["time", "grow", "size", "pulseAge", "pulseAt", "tilt", "apps", "dots"]
    .map((name) => [name, gl.getUniformLocation(program, name)]));

  const spot = (id) => [NODES[id][1] / 300 - 1, 1 - NODES[id][2] / 300];
  const goal = Object.fromEntries(names.map((id) => [id, 0]));
  const heat = { ...goal };
  let pointed = [], lean = [0, 0], leaning = [0, 0], wave = { at: [0, 0], since: -1e9 };
  let sharp = Math.min(devicePixelRatio || 1, 1.5), request = 0, last = 0, slow = 0, seen = true;
  const born = performance.now();

  function resize() {
    canvas.width = Math.round(canvas.clientWidth * sharp);
    canvas.height = Math.round(canvas.clientHeight * sharp);
    gl.viewport(0, 0, canvas.width, canvas.height);
  }

  function draw(now) {
    const still = calm.matches;
    const flat = new Float32Array(names.length * 3);
    names.forEach((id, i) => {
      const want = Math.max(goal[id], pointed.includes(id) ? 0.35 : 0);
      heat[id] += (want - heat[id]) * (still ? 1 : 0.07);
      flat.set([...spot(id), heat[id]], i * 3);
    });
    for (const k of [0, 1]) leaning[k] += (lean[k] - leaning[k]) * 0.05;
    const age = (now - wave.since) / 1000;
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform1f(at.time, still ? 3 : (now - born) / 1000);
    gl.uniform1f(at.grow, still ? 1 : Math.min(1, (now - born) / 1400));
    gl.uniform1f(at.size, 2.3 * sharp);
    gl.uniform1f(at.pulseAge, still || age > 4 ? -1 : age);
    gl.uniform2f(at.pulseAt, ...wave.at);
    gl.uniform2f(at.tilt, ...(still ? [0, 0] : leaning));
    gl.uniform3fv(at.apps, flat);
    gl.uniform1f(at.dots, 0);
    gl.drawElements(gl.LINES, lines.length, gl.UNSIGNED_SHORT, 0);
    gl.uniform1f(at.dots, 1);
    gl.drawArrays(gl.POINTS, 0, points.length / 3);
  }

  function loop(now) {
    request = 0;
    if (document.hidden || !seen) return;
    request = requestAnimationFrame(loop);
    const gap = now - last;
    if (gap < 30) return; // 30 images a second are plenty for this slow swell
    last = now;
    // Too slow for this machine: fewer pixels first, then a still picture.
    if (gap < 1000) slow = gap > 60 ? slow + 1 : Math.max(0, slow - 0.2);
    if (slow > 12) {
      slow = 0;
      if (sharp > 0.75) { sharp /= 2; resize(); } else { draw(now); cancelAnimationFrame(request); request = 0; return; }
    }
    draw(now);
  }
  const wake = () => {
    if (calm.matches) return requestAnimationFrame(draw);
    if (!request && !document.hidden && seen) request = requestAnimationFrame(loop);
  };

  new ResizeObserver(() => { resize(); wake(); }).observe(canvas);
  new IntersectionObserver(([entry]) => { seen = entry.isIntersecting; wake(); }).observe(canvas);
  document.addEventListener("visibilitychange", wake);
  calm.addEventListener("change", wake);
  canvas.addEventListener("webglcontextlost", () => { canvas.hidden = true; });

  return {
    power(values) { Object.assign(goal, Object.fromEntries(names.map((id) => [id, values[id] || 0]))); wake(); },
    point(ids) { pointed = ids; wake(); },
    pulse(id) { wave = { at: id ? spot(id) : [0, 0], since: performance.now() }; wake(); },
    tilt(x, y) { lean = [x * 0.3, y * 0.24]; },
  };
}
