@group(0) @binding(0) var atlas: texture_2d<f32>;

struct Vertex {
    @builtin(position) pos: vec4f,
    @location(0) texel: vec2f,
    @location(1) color: vec4f,
}

@vertex
fn vs(@builtin(vertex_index) index: u32,
      @location(0) rect: vec4f,
      @location(1) uv: vec4f,
      @location(2) color: vec4f) -> Vertex {
    let corner = vec2f(f32(index & 1u), f32(index >> 1u));
    return Vertex(vec4f(rect.xy + corner * rect.zw, 0., 1.),
                  uv.xy + corner * uv.zw, color);
}

@fragment
fn fs(v: Vertex) -> @location(0) vec4f {
    if v.texel.x < 0. { return v.color; }
    return vec4f(v.color.rgb, textureLoad(atlas, vec2i(v.texel), 0).r);
}
