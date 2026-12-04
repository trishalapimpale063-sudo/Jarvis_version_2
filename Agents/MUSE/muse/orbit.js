(() => {
  "use strict";
  const canvas = document.getElementById("viewport");
  const elevation = document.querySelector(".stage svg");
  const controls = document.getElementById("controls");
  const status = document.getElementById("status");
  const model = JSON.parse(canvas.dataset.model);
  const home = {yaw: -0.55, pitch: 0.18};
  let yaw = home.yaw;
  let pitch = home.pitch;
  let pointer = null;
  let renderer = null;
  let frame = null;

  function fallback(message) {
    renderer = null;
    pointer = null;
    canvas.hidden = true;
    controls.hidden = true;
    elevation.removeAttribute("hidden");
    status.textContent = message;
  }

  function createRenderer(gl) {
    const vertex = [
      "attribute vec3 position;",
      "attribute float light;",
      "uniform vec2 angle;",
      "uniform vec4 camera;", // distance, vertical focal length, aspect, depth scale
      "varying mediump float shade;",
      "void main() {",
      "  float x = cos(angle.x)*position.x + sin(angle.x)*position.z;",
      "  float z = -sin(angle.x)*position.x + cos(angle.x)*position.z;",
      "  float y = cos(angle.y)*position.y - sin(angle.y)*z;",
      "  float depth = camera.x - (sin(angle.y)*position.y + cos(angle.y)*z);",
      "  gl_Position = vec4(x*camera.y/camera.z, y*camera.y,",
      "                     camera.w*depth - (camera.w+1.0)*0.1, depth);",
      "  shade = light;",
      "}"
    ].join("\n");
    const fragment = [
      "precision mediump float;",
      "uniform vec3 color;",
      "varying mediump float shade;",
      "void main() { gl_FragColor = vec4(color * shade, 1.0); }"
    ].join("\n");

    const program = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error("Shader unavailable");
      gl.attachShader(program, shader);
      gl.deleteShader(shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error("Program unavailable");
    gl.useProgram(program);

    const lights = model.lights.map(([direction, weight]) => {
      const magnitude = Math.hypot(...direction) || 1;
      return [direction.map(axis => axis / magnitude), weight];
    });
    const vertices = [];
    for (const [a,b,c] of model.triangles) {
      const u = b.map((v,i) => v-a[i]);
      const v = c.map((n,i) => n-a[i]);
      const normal = [u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0]];
      const magnitude = Math.hypot(...normal) || 1;
      let brightness = 0.58;
      for (const [direction, weight] of lights) {
        const dot = direction.reduce((total, axis, i) => total + axis*normal[i], 0) / magnitude;
        brightness += 0.62 * weight * Math.max(0, dot);
      }
      for (const p of [a,b,c]) vertices.push(...p, Math.min(1.4, brightness));
    }
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(vertices), gl.STATIC_DRAW);
    for (const [name, size, offset] of [["position",3,0],["light",1,12]]) {
      const index = gl.getAttribLocation(program,name);
      gl.enableVertexAttribArray(index);
      gl.vertexAttribPointer(index,size,gl.FLOAT,false,16,offset);
    }
    gl.uniform3fv(gl.getUniformLocation(program,"color"), model.color);
    const angle = gl.getUniformLocation(program,"angle");
    const camera = gl.getUniformLocation(program,"camera");
    gl.clearColor(228/255,233/255,226/255,1);
    gl.enable(gl.DEPTH_TEST);
    const focal = 1 / Math.tan(model.fov * Math.PI / 360);
    return () => {
      const rect = canvas.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      const scale = Math.min(devicePixelRatio || 1, 2, 1400/rect.width, 1400/rect.height);
      const width = Math.max(1, Math.round(rect.width*scale));
      const height = Math.max(1, Math.round(rect.height*scale));
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
      }
      const aspect = width/height;
      const limitingFocal = focal/Math.min(1,aspect);
      const distance = 1.12 * Math.hypot(1,limitingFocal);
      const far = distance+2;
      gl.viewport(0,0,width,height);
      gl.uniform4f(camera,distance,focal,aspect,(far+0.1)/(far-0.1));
      gl.uniform2f(angle,yaw,pitch);
      gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
      gl.drawArrays(gl.TRIANGLES,0,vertices.length/4);
    };
  }

  function repaint() {
    if (frame !== null || !renderer || document.hidden) return;
    frame = requestAnimationFrame(() => {
      frame = null;
      if (renderer && !document.hidden) renderer();
    });
  }

  function orbit(dx,dy) {
    yaw = (yaw+dx) % (2*Math.PI);
    pitch = Math.max(-1.35, Math.min(1.35, pitch+dy));
    repaint();
  }
  function reset() {
    yaw=home.yaw;
    pitch=home.pitch;
    repaint();
  }
  function start() {
    try {
      const gl=canvas.getContext("webgl",{alpha:false,antialias:true,depth:true,powerPreference:"low-power"});
      if (!gl) throw new Error("WebGL unavailable");
      renderer=createRenderer(gl);
      elevation.setAttribute("hidden","");
      canvas.hidden=false;
      controls.hidden=false;
      status.textContent="Interactive geometry preview";
      repaint();
    } catch {
      fallback("3D rendering is unavailable. Showing the front elevation.");
    }
  }
  canvas.addEventListener("webglcontextlost", e => {
    e.preventDefault();
    fallback("3D rendering was interrupted. Showing the front elevation.");
  });
  canvas.addEventListener("webglcontextrestored",start);
  document.getElementById("left").onclick = () => orbit(-Math.PI/6,0);
  document.getElementById("right").onclick = () => orbit(Math.PI/6,0);
  for (const [id,angle] of [["front",0],["rear",Math.PI]]) {
    document.getElementById(id).onclick = () => { yaw=angle; pitch=0; repaint(); };
  }
  document.getElementById("reset").onclick = reset;
  canvas.addEventListener("keydown", e => {
    const moves={ArrowLeft:[-0.2,0],ArrowRight:[0.2,0],ArrowUp:[0,-0.15],ArrowDown:[0,0.15]};
    if (e.key === "Home") reset();
    else if (Object.hasOwn(moves,e.key)) orbit(...moves[e.key]);
    else return;
    e.preventDefault();
  });
  canvas.addEventListener("pointerdown", e => {
    if (!e.isPrimary || e.button!==0) return;
    pointer={id:e.pointerId,x:e.clientX,y:e.clientY};
    canvas.setPointerCapture(e.pointerId);
    canvas.focus({preventScroll:true});
  });
  canvas.addEventListener("pointermove", e => {
    if (pointer?.id!==e.pointerId) return;
    orbit((e.clientX-pointer.x)*0.009,(e.clientY-pointer.y)*0.009);
    pointer.x=e.clientX;
    pointer.y=e.clientY;
  });
  canvas.addEventListener("lostpointercapture", () => { pointer=null; });
  new ResizeObserver(repaint).observe(canvas.parentElement);
  document.addEventListener("visibilitychange",repaint);
  start();
})();
