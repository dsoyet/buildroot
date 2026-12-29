// Run in an active secure test page via Runtime.evaluate (awaitPromise).
async function probe(mode) {
  const canvas = document.createElement("canvas");
  canvas.style = "width:100vw;height:100vh;display:block";
  document.body.style = "margin:0;overflow:hidden";
  document.body.replaceChildren(canvas);

  // Each live probe owns its context until stopProbe is called.
  function animate(draw, release) {
    const stats = window.frameStats = {frames: 0, sizes: [], errors: []};
    let id;
    function frame(time) {
      if (!stats.frames || canvas.width !== innerWidth || canvas.height !== innerHeight) {
        canvas.width = innerWidth;
        canvas.height = innerHeight;
        stats.sizes.push([innerWidth, innerHeight]);
      }
      try {
        draw(0.2 * Math.sin(time / 240));
        stats.frames++;
        stats.lastMs = time;
        id = requestAnimationFrame(frame);
      } catch (error) {
        stats.errors.push(String(error));
      }
    }
    window.stopProbe = async () => {
      cancelAnimationFrame(id);
      await release();
      canvas.remove();
      return stats;
    };
    frame(performance.now());
    return stats;
  }

  if (mode === "webgl" || mode === "webgl2") {
    const gl = canvas.getContext(mode, {failIfMajorPerformanceCaveat: true, antialias: false});
    if (!gl) throw Error(mode + " context unavailable");
    const ext = gl.getExtension("WEBGL_debug_renderer_info");
    const renderer = gl.getParameter(ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER);
    const program = gl.createProgram();
    function attach(type, source) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
      gl.attachShader(program, shader);
      gl.deleteShader(shader);
    }
    attach(gl.VERTEX_SHADER, `
      attribute vec2 vertex;
      uniform float dx;
      void main() { gl_Position = vec4(vertex.x + dx, vertex.y, 0., 1.); }`);
    attach(gl.FRAGMENT_SHADER, "void main() { gl_FragColor = vec4(1., 0., 0., 1.); }");
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
    gl.useProgram(program);
    const vertices = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, vertices);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-.72,-.75,.72,-.75,0,.75]), gl.STATIC_DRAW);
    const attr = gl.getAttribLocation(program, "vertex");
    gl.enableVertexAttribArray(attr);
    gl.vertexAttribPointer(attr, 2, gl.FLOAT, false, 0, 0);
    const dx = gl.getUniformLocation(program, "dx");
    function draw(shift) {
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clearColor(0, 0, 1, 1);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.uniform1f(dx, shift);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      if (gl.getError() || gl.isContextLost()) throw Error("GL draw failed");
    }
    function read(x, y) {
      const pixel = new Uint8Array(4);
      gl.readPixels(x, y, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
      return [...pixel];
    }
    function release() {
      gl.deleteBuffer(vertices);
      gl.useProgram(null);
      gl.deleteProgram(program);
      gl.getExtension("WEBGL_lose_context")?.loseContext();
    }
    draw(0);
    const center = read(canvas.width / 2, canvas.height / 2), background = read(0, 0);
    if (gl.getError() || center.join() !== "255,0,0,255" || background.join() !== "0,0,255,255")
      throw Error(JSON.stringify({center, background}));
    if (mode === "webgl2") animate(draw, release);
    else release();
    return {renderer, center, background};
  }

  if (!isSecureContext || !navigator.gpu) throw Error("WebGPU unavailable");
  const adapter = await navigator.gpu.requestAdapter();
  if (!adapter) throw Error("requestAdapter returned null");
  const {vendor, architecture, device, description, isFallbackAdapter, backend, driver} = adapter.info;
  const info = {vendor, architecture, device, description, isFallbackAdapter, backend, driver};
  if (isFallbackAdapter !== false) throw Error("Invalid adapter " + JSON.stringify(info));
  const gpu = await adapter.requestDevice();
  const resources = [];
  const cleanup = () => {
    for (const object of resources) object.destroy();
    gpu.destroy();
  };
  function buffer(size, usage) {
    const b = gpu.createBuffer({size, usage});
    resources.push(b);
    return b;
  }
  let running = false;
  try {
    gpu.pushErrorScope("validation");
    const command = gpu.createCommandEncoder();
    const B = GPUBufferUsage;
    const result = buffer(64 * 256, B.COPY_DST | B.MAP_READ);
    if (mode === "compute") {
      const data = buffer(result.size, B.STORAGE | B.COPY_SRC);
      const pipeline = await gpu.createComputePipelineAsync({
        layout: "auto",
        compute: {module: gpu.createShaderModule({code: `
          @group(0) @binding(0) var<storage, read_write> outData: array<u32>;
          @compute @workgroup_size(64)
          fn main(@builtin(global_invocation_id) id: vec3u) {
            outData[id.x] = id.x * id.x + 17u;
          }`})},
      });
      const pass = command.beginComputePass();
      pass.setPipeline(pipeline);
      pass.setBindGroup(0, gpu.createBindGroup({
        layout: pipeline.getBindGroupLayout(0),
        entries: [{binding: 0, resource: {buffer: data}}],
      }));
      pass.dispatchWorkgroups(64);
      pass.end();
      command.copyBufferToBuffer(data, 0, result, 0, result.size);
    } else {
      const live = mode === "canvas";
      if (!live && mode !== "render") throw Error(mode);
      const format = live ? navigator.gpu.getPreferredCanvasFormat() : "rgba8unorm";
      const module = gpu.createShaderModule({code: `
        @group(0) @binding(0) var<uniform> delta: vec4f;
        @vertex fn vs(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f {
          let p = array(vec2f(-0.72,-0.75),vec2f(0.72,-0.75),vec2f(0,0.75));
          return vec4f(p[i]+delta.xy,0,1);
        }
        @fragment fn fs() -> @location(0) vec4f { return vec4f(1,1,0,1); }`});
      const pipeline = await gpu.createRenderPipelineAsync({
        layout: "auto", vertex: {module}, fragment: {module, targets: [{format}]},
      });
      const offset = buffer(16, B.UNIFORM | B.COPY_DST);
      const group = gpu.createBindGroup({
        layout: pipeline.getBindGroupLayout(0),
        entries: [{binding: 0, resource: {buffer: offset}}],
      });
      function draw(encoder, texture, shift) {
        gpu.queue.writeBuffer(offset, 0, new Float32Array([shift, 0, 0, 0]));
        const pass = encoder.beginRenderPass({colorAttachments: [{
          view: texture.createView(), loadOp: "clear", storeOp: "store",
          clearValue: [0, 0, 1, 1],
        }]});
        pass.setPipeline(pipeline);
        pass.setBindGroup(0, group);
        pass.draw(3);
        pass.end();
      }
      if (live) {
        const ctx = canvas.getContext("webgpu");
        ctx.configure({device: gpu, format});
        const stats = animate(shift => {
          const encoder = gpu.createCommandEncoder();
          draw(encoder, ctx.getCurrentTexture(), shift);
          gpu.queue.submit([encoder.finish()]);
        }, async () => {
          await gpu.queue.onSubmittedWorkDone();
          ctx.unconfigure();
          cleanup();
        });
        running = true;
        gpu.onuncapturederror = e => stats.errors.push(e.error.message);
        gpu.lost.then(reason => {
          if (reason.reason !== "destroyed") stats.errors.push(reason.message);
        });
        const error = await gpu.popErrorScope();
        if (error) { await window.stopProbe(); throw error; }
        return {info, format};
      }
      const texture = gpu.createTexture({size: [64,64], format,
        usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.COPY_SRC});
      resources.push(texture);
      draw(command, texture, 0);
      command.copyTextureToBuffer({texture}, {buffer: result, bytesPerRow: 256}, [64,64]);
    }
    gpu.queue.submit([command.finish()]);
    const error = await gpu.popErrorScope();
    if (error) throw error;
    await gpu.queue.onSubmittedWorkDone();
    await result.mapAsync(GPUMapMode.READ);
    const bytes = result.getMappedRange();
    if (mode === "compute") {
      const words = new Uint32Array(bytes);
      if (!words.every((x, i) => x === i*i+17)) throw Error("compute mismatch");
      return {info, checked: words.length, first: words[0], last: words.at(-1)};
    }
    const pixel = offset => [...new Uint8Array(bytes, offset, 4)];
    const center = pixel(32*256+128), background = pixel(0);
    if (center.join() !== "255,255,0,255" || background.join() !== "0,0,255,255")
      throw Error(JSON.stringify({center, background}));
    return {info, center, background};
  } finally {
    if (!running) cleanup();
  }
}