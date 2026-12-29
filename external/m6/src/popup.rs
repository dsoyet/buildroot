use crate::engine::{Engine, PAGE};
use ab_glyph::{Font, FontVec, ScaleFont, VariableFont, point};
use glow::{HasContext, PixelUnpackData};
use khronos_egl as egl;
use wayland_client::{Connection, Proxy, protocol::wl_surface::WlSurface};
use wayland_egl::WlEglSurface;

const WIDTH: usize = 224;
const HEADER: usize = 36;
const ROW: usize = 30;

// Niri constrains the input popup around the caret on each surface commit.
pub struct Popup {
    window: WlEglSurface,
    egl: egl::Instance<egl::Static>,
    display: egl::Display,
    context: egl::Context,
    surface: egl::Surface,
    gl: glow::Context,
    font: FontVec,
}

type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;

impl Popup {
    pub fn new(conn: &Connection, wl: &WlSurface) -> Result<Self> {
        let mut font =
            FontVec::try_from_vec(std::fs::read("/usr/share/fonts/noto/NotoSansSC-VF.ttf")?)?;
        font.set_variation(b"wght", 460.);
        let window = WlEglSurface::new(wl.id(), WIDTH as i32, HEADER as i32)?;
        let egl = egl::Instance::new(egl::Static);
        // The event loop keeps the native Wayland connection and role surface alive.
        let display = unsafe {
            egl.get_platform_display(
                0x31D8,
                conn.backend().display_ptr().cast(),
                &[egl::ATTRIB_NONE],
            )?
        };
        egl.initialize(display)?;
        egl.bind_api(egl::OPENGL_ES_API)?;
        let config = egl
            .choose_first_config(
                display,
                &[
                    egl::SURFACE_TYPE,
                    egl::WINDOW_BIT,
                    egl::RENDERABLE_TYPE,
                    egl::OPENGL_ES3_BIT,
                    egl::RED_SIZE,
                    8,
                    egl::GREEN_SIZE,
                    8,
                    egl::BLUE_SIZE,
                    8,
                    egl::NONE,
                ],
            )?
            .ok_or("No Wayland ES3 EGL config")?;
        let context = egl.create_context(
            display,
            config,
            None,
            &[egl::CONTEXT_CLIENT_VERSION, 3, egl::NONE],
        )?;
        let surface =
            unsafe { egl.create_window_surface(display, config, window.ptr().cast_mut(), None)? };
        egl.make_current(display, Some(surface), Some(surface), Some(context))?;
        // Hidden popups have no frame callbacks. Never block the keyboard queue on one.
        egl.swap_interval(display, 0)?;
        let gl = unsafe {
            let gl = glow::Context::from_loader_function(|name| {
                egl.get_proc_address(name)
                    .map_or(std::ptr::null(), |p| p as *const _)
            });
            eprintln!(
                "Pinyin popup renderer: {}",
                gl.get_parameter_string(glow::RENDERER)
            );
            let program = gl.create_program()?;
            for (kind, source) in [
                (glow::VERTEX_SHADER, VERTEX),
                (glow::FRAGMENT_SHADER, FRAGMENT),
            ] {
                let shader = gl.create_shader(kind)?;
                gl.shader_source(shader, source);
                gl.compile_shader(shader);
                if !gl.get_shader_compile_status(shader) {
                    return Err(gl.get_shader_info_log(shader).into());
                }
                gl.attach_shader(program, shader);
                gl.delete_shader(shader);
            }
            gl.link_program(program);
            if !gl.get_program_link_status(program) {
                return Err(gl.get_program_info_log(program).into());
            }
            gl.use_program(Some(program));
            gl.bind_texture(glow::TEXTURE_2D, Some(gl.create_texture()?));
            gl.tex_parameter_i32(
                glow::TEXTURE_2D,
                glow::TEXTURE_MIN_FILTER,
                glow::NEAREST as i32,
            );
            gl
        };
        Ok(Self {
            window,
            egl,
            display,
            context,
            surface,
            gl,
            font,
        })
    }

    pub fn draw(&self, engine: &Engine) -> Result<()> {
        let words = &engine.candidates[(engine.page * PAGE)..];
        let height = HEADER + words.len().min(PAGE) * ROW + 6;
        let mut mask = vec![0u8; WIDTH * height];
        let mut label = |text: &str, x: usize, y: usize, size: f32, right: usize| {
            let font = self.font.as_scaled(self.font.pt_to_px_scale(size).unwrap());
            let mut pen = point(x as f32, y as f32);
            for c in text.chars() {
                let id = font.glyph_id(c);
                if pen.x + font.h_advance(id) > right as f32 {
                    break;
                }
                if let Some(glyph) =
                    font.outline_glyph(id.with_scale_and_position(font.scale(), pen))
                {
                    let bounds = glyph.px_bounds();
                    glyph.draw(|dx, dy, coverage| {
                        let x = (bounds.min.x as i32 + dx as i32) as usize;
                        let y = (bounds.min.y as i32 + dy as i32) as usize;
                        if x < WIDTH && y < height {
                            mask[y * WIDTH + x] = (coverage * 255.) as u8;
                        }
                    });
                }
                pen.x += font.h_advance(id);
            }
        };
        label(&engine.input, 14, 24, 12., 161);
        if !words.is_empty() {
            let pages = engine.candidates.len().div_ceil(PAGE);
            label(
                &format!("{}/{}", engine.page + 1, pages),
                167,
                23,
                10.,
                WIDTH - 6,
            );
        }
        for (i, word) in words.iter().take(PAGE).enumerate() {
            let y = HEADER + i * ROW + 21;
            label(&(i + 1).to_string(), 14, y - 1, 11., 34);
            label(word, 40, y, 13.5, WIDTH - 8);
        }
        self.window.resize(WIDTH as i32, height as i32, 0, 0);
        // Only the font coverage is uploaded. The GPU shades and composites the popup.
        unsafe {
            self.gl.viewport(0, 0, WIDTH as i32, height as i32);
            self.gl.tex_image_2d(
                glow::TEXTURE_2D,
                0,
                glow::R8 as i32,
                WIDTH as i32,
                height as i32,
                0,
                glow::RED,
                glow::UNSIGNED_BYTE,
                PixelUnpackData::Slice(Some(&mask)),
            );
            self.gl.draw_arrays(glow::TRIANGLES, 0, 3);
        }
        self.egl.swap_buffers(self.display, self.surface)?;
        Ok(())
    }
}

impl Drop for Popup {
    fn drop(&mut self) {
        let _ = self.egl.make_current(self.display, None, None, None);
        let _ = self.egl.destroy_surface(self.display, self.surface);
        let _ = self.egl.destroy_context(self.display, self.context);
        let _ = self.egl.terminate(self.display);
    }
}

const VERTEX: &str = r#"#version 300 es
void main() {
    vec2 v = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    gl_Position = vec4(v * 2.0 - 1.0, 0.0, 1.0);
}"#;

const FRAGMENT: &str = r#"#version 300 es
precision highp float;
uniform sampler2D glyphs;
out vec4 color;
void main() {
    ivec2 size = textureSize(glyphs, 0);
    ivec2 p = ivec2(gl_FragCoord.xy);
    p.y = size.y - 1 - p.y;
    vec3 bg = vec3(.085,.102,.14);
    vec3 fg = vec3(.94,.96,.99);
    if (p.y < 36) fg = p.x < 164 ? vec3(.48,.86,1.) : vec3(.71,.78,.88);
    else if (p.x < 32) fg = vec3(.55,.78,1.);
    if (p.y >= 36 && p.y < 66 && size.y > 42 && p.x >= 6 && p.x < size.x-6)
        bg = vec3(.13,.26,.45);
    if (min(min(p.x, p.y), min(size.x-1-p.x, size.y-1-p.y)) == 0)
        bg = vec3(.32,.40,.54);
    color = vec4(mix(bg, fg, texelFetch(glyphs, p, 0).r), 1.);
}"#;
