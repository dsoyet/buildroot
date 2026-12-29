use crate::{
    font::Fonts,
    terminal::{self, Size, Update, indexed, rgb},
};
use alacritty_terminal::{
    index::{Column, Line, Point},
    term::cell::Flags,
    vte::ansi::CursorShape,
};
use anyhow::{Context, Result, bail};
use std::sync::Arc;
use unicode_width::UnicodeWidthChar;
use wgpu as gpu;
use winit::{dpi::PhysicalSize, window::Window};

#[repr(C)]
#[derive(Clone, Copy, bytemuck::Pod, bytemuck::Zeroable)]
struct Quad {
    rect: [f32; 4],
    uv: [f32; 4],
    rgba: [u8; 4],
}

struct Batch<'a> {
    fonts: &'a mut Fonts,
    queue: &'a gpu::Queue,
    atlas: &'a gpu::Texture,
    pixel: [f32; 2],
    quads: Vec<Quad>,
}

impl Batch<'_> {
    fn quad(&mut self, [x, y, w, h]: [f32; 4], uv: [f32; 4], [r, g, b]: [u8; 3]) {
        let [dx, dy] = self.pixel;
        self.quads.push(Quad {
            rect: [x * dx - 1., 1. + y * dy, w * dx, h * dy],
            uv,
            rgba: [r, g, b, 255],
        });
    }

    fn fill(&mut self, rect: [f32; 4], rgb: [u8; 3]) {
        self.quad(rect, [-1., 0., 0., 0.], rgb);
    }

    fn glyph(&mut self, [x, y, w, h]: [f32; 4], c: char, color: [u8; 3]) -> Option<()> {
        if c != ' ' {
            let glyph = self.fonts.glyph(c, self.queue, self.atlas)?;
            let [u, v] = glyph.xy;
            let [gw, gh] = glyph.extent;
            let left = (x + w / 2. + glyph.offset[0]).round();
            let top = (y + h / 2. + glyph.offset[1]).round();
            self.quad([left, top, gw, gh], [u, v, gw, gh], color);
        }
        Some(())
    }

    fn row(
        &mut self,
        data: &Update,
        size: Size,
        row: usize,
        preedit: &str,
        focused: bool,
    ) -> Option<()> {
        let (line, cells) = &data.rows[row];
        let cw = size.0.cell_width as f32;
        let ch = size.0.cell_height as f32;
        let thick = (ch / 18.).ceil();
        let y = *line as f32 * ch;
        let top = Line(*line as i32 - data.offset as i32);
        for (col, cell) in cells.iter().enumerate() {
            let flags = cell.flags;
            if flags.contains(Flags::WIDE_CHAR_SPACER) {
                continue;
            }
            let wide = flags.contains(Flags::WIDE_CHAR);
            let point = Point::new(top, Column(col));
            let x = col as f32 * cw;
            let width = if wide { 2. * cw } else { cw };
            let rect = [x, y, width, ch];
            let mut fg = rgb(&data.colors, cell.fg);
            let mut bg = rgb(&data.colors, cell.bg);
            if flags.contains(Flags::DIM) {
                fg = fg.map(|c| c / 2);
            }
            if flags.contains(Flags::INVERSE) {
                std::mem::swap(&mut fg, &mut bg);
            }
            if data.selection.is_some_and(|s| {
                s.contains(point) || (wide && s.contains(Point::new(top, Column(col + 1))))
            }) {
                fg = [248, 250, 255];
                bg = [60, 88, 131];
            }
            let cursor = if data.cursor.point != point {
                CursorShape::Hidden
            } else if !focused && data.cursor.shape != CursorShape::Hidden {
                CursorShape::Underline
            } else {
                data.cursor.shape
            };
            let accent = indexed(&data.colors, 258);
            if cursor == CursorShape::Block {
                fg = terminal::BACKGROUND;
                bg = accent;
            }
            if bg != terminal::BACKGROUND {
                self.fill(rect, bg);
            }
            if !flags.contains(Flags::HIDDEN) {
                self.glyph(rect, cell.c, fg)?;
                if flags.contains(Flags::BOLD) {
                    self.glyph([x + 1., y, width, ch], cell.c, fg)?;
                }
                for c in cell.zerowidth().unwrap_or_default() {
                    self.glyph(rect, *c, fg)?;
                }
            }
            if flags.intersects(Flags::ALL_UNDERLINES) {
                self.fill([x, y + ch - 2. * thick, width, thick], fg);
            }
            if flags.contains(Flags::STRIKEOUT) {
                self.fill([x, y + (ch / 2.).round(), width, thick], fg);
            }
            match cursor {
                CursorShape::Beam => self.fill([x, y, thick, ch], accent),
                CursorShape::Underline | CursorShape::HollowBlock => {
                    self.fill([x, y + ch - thick, width, thick], accent)
                }
                _ => (),
            }
        }
        if !preedit.is_empty() && top == data.cursor.point.line {
            let mut x = data.cursor.point.column.0 as f32 * cw;
            let width = size.0.num_cols as f32 * cw;
            let length: usize = preedit.chars().filter_map(char::width).sum();
            x = x.min((width - length as f32 * cw).max(0.));
            for c in preedit.chars() {
                let w = c.width().unwrap_or(1) as f32 * cw;
                let rect = [x, y, w, ch];
                self.fill(rect, [30, 52, 74]);
                self.glyph(rect, c, [255, 255, 255])?;
                self.fill([x, y + ch - thick, w, thick], [99, 209, 224]);
                x += w;
            }
        }
        Some(())
    }
}

struct Row {
    buffer: gpu::Buffer,
    count: u32,
}

pub struct Renderer {
    instance: gpu::Instance,
    surface: gpu::Surface<'static>,
    device: gpu::Device,
    queue: gpu::Queue,
    config: gpu::SurfaceConfiguration,
    pipeline: gpu::RenderPipeline,
    atlas: gpu::Texture,
    bind: gpu::BindGroup,
    rows: Vec<Option<Row>>,
}

impl Renderer {
    pub async fn new(window: Arc<Window>) -> Result<Self> {
        let instance = gpu::Instance::new(gpu::InstanceDescriptor {
            backends: gpu::Backends::VULKAN,
            ..gpu::InstanceDescriptor::new_without_display_handle()
        });
        let size = window.inner_size();
        let surface = instance.create_surface(window)?;
        let adapter = instance
            .request_adapter(&gpu::RequestAdapterOptions {
                compatible_surface: Some(&surface),
                ..Default::default()
            })
            .await?;
        let info = adapter.get_info();
        eprintln!(
            "Terminal GPU {:?} {} {:04x}:{:04x}",
            info.backend, info.name, info.vendor, info.device
        );
        let (device, queue) = adapter.request_device(&Default::default()).await?;
        let mut config = surface
            .get_default_config(&adapter, size.width.max(1), size.height.max(1))
            .context("Unsupported Vulkan surface")?;
        // Quads carry sRGB bytes and coverage. Use the unorm Wayland swapchain.
        config.format = surface
            .get_capabilities(&adapter)
            .formats
            .into_iter()
            .find(|f| {
                matches!(
                    f,
                    gpu::TextureFormat::Bgra8Unorm | gpu::TextureFormat::Rgba8Unorm
                )
            })
            .context("Unsupported Vulkan surface format")?;
        surface.configure(&device, &config);
        let shader = device.create_shader_module(gpu::include_wgsl!("glyph.wgsl"));
        let pipeline = device.create_render_pipeline(&gpu::RenderPipelineDescriptor {
            label: None,
            layout: None,
            vertex: gpu::VertexState {
                module: &shader,
                entry_point: Some("vs"),
                compilation_options: Default::default(),
                buffers: &[Some(gpu::VertexBufferLayout {
                    array_stride: size_of::<Quad>() as u64,
                    step_mode: gpu::VertexStepMode::Instance,
                    attributes: &gpu::vertex_attr_array![0=>Float32x4,1=>Float32x4,2=>Unorm8x4],
                })],
            },
            primitive: gpu::PrimitiveState {
                topology: gpu::PrimitiveTopology::TriangleStrip,
                ..Default::default()
            },
            depth_stencil: None,
            multisample: Default::default(),
            fragment: Some(gpu::FragmentState {
                module: &shader,
                entry_point: Some("fs"),
                compilation_options: Default::default(),
                targets: &[Some(gpu::ColorTargetState {
                    format: config.format,
                    blend: Some(gpu::BlendState::ALPHA_BLENDING),
                    write_mask: gpu::ColorWrites::ALL,
                })],
            }),
            multiview_mask: None,
            cache: None,
        });
        let atlas = device.create_texture(&gpu::TextureDescriptor {
            label: Some("Glyph masks"),
            size: gpu::Extent3d {
                width: 4096,
                height: 4096,
                depth_or_array_layers: 1,
            },
            mip_level_count: 1,
            sample_count: 1,
            dimension: gpu::TextureDimension::D2,
            format: gpu::TextureFormat::R8Unorm,
            usage: gpu::TextureUsages::TEXTURE_BINDING | gpu::TextureUsages::COPY_DST,
            view_formats: &[],
        });
        let bind = device.create_bind_group(&gpu::BindGroupDescriptor {
            label: None,
            layout: &pipeline.get_bind_group_layout(0),
            entries: &[gpu::BindGroupEntry {
                binding: 0,
                resource: gpu::BindingResource::TextureView(
                    &atlas.create_view(&Default::default()),
                ),
            }],
        });
        Ok(Self {
            instance,
            surface,
            device,
            queue,
            config,
            pipeline,
            atlas,
            bind,
            rows: Vec::new(),
        })
    }

    pub fn resize(&mut self, size: PhysicalSize<u32>) {
        if size.width > 0
            && size.height > 0
            && (self.config.width, self.config.height) != (size.width, size.height)
        {
            self.config.width = size.width;
            self.config.height = size.height;
            self.surface.configure(&self.device, &self.config);
        }
    }

    pub fn update(
        &mut self,
        data: &Update,
        fonts: &mut Fonts,
        size: Size,
        preedit: &str,
        focused: bool,
    ) -> Option<()> {
        let mut batch = Batch {
            fonts,
            queue: &self.queue,
            atlas: &self.atlas,
            quads: Vec::new(),
            pixel: [
                2. / self.config.width as f32,
                -2. / self.config.height as f32,
            ],
        };
        self.rows.resize_with(size.0.num_lines.into(), || None);
        for (index, (line, _)) in data.rows.iter().enumerate() {
            batch.quads.clear();
            batch.row(data, size, index, preedit, focused)?;
            let slot = &mut self.rows[*line];
            if batch.quads.is_empty() {
                *slot = None;
                continue;
            }
            let bytes = bytemuck::cast_slice(&batch.quads);
            if slot
                .as_ref()
                .is_none_or(|row| row.buffer.size() < bytes.len() as u64)
            {
                let buffer = self.device.create_buffer(&gpu::BufferDescriptor {
                    label: None,
                    size: bytes.len().next_power_of_two() as u64,
                    mapped_at_creation: false,
                    usage: gpu::BufferUsages::VERTEX | gpu::BufferUsages::COPY_DST,
                });
                *slot = Some(Row { buffer, count: 0 });
            }
            let row = slot.as_mut().unwrap();
            row.count = batch.quads.len() as u32;
            self.queue.write_buffer(&row.buffer, 0, bytes);
        }
        Some(())
    }

    pub fn draw(&mut self, window: &Arc<Window>) -> Result<()> {
        use gpu::CurrentSurfaceTexture::*;
        let frame = match self.surface.get_current_texture() {
            Success(frame) | Suboptimal(frame) => frame,
            status @ (Outdated | Lost | Timeout) => {
                if matches!(status, Lost) {
                    self.surface = self.instance.create_surface(window.clone())?;
                }
                self.surface.configure(&self.device, &self.config);
                window.request_redraw();
                return Ok(());
            }
            Occluded => return Ok(()),
            Validation => bail!("Vulkan swapchain validation failed"),
        };
        let view = frame.texture.create_view(&Default::default());
        let mut encoder = self.device.create_command_encoder(&Default::default());
        let [r, g, b] = terminal::BACKGROUND.map(|v| f64::from(v) / 255.);
        let mut pass = encoder.begin_render_pass(&gpu::RenderPassDescriptor {
            color_attachments: &[Some(gpu::RenderPassColorAttachment {
                view: &view,
                resolve_target: None,
                depth_slice: None,
                ops: gpu::Operations {
                    load: gpu::LoadOp::Clear(gpu::Color { r, g, b, a: 1. }),
                    store: gpu::StoreOp::Store,
                },
            })],
            ..Default::default()
        });
        pass.set_pipeline(&self.pipeline);
        pass.set_bind_group(0, &self.bind, &[]);
        for row in self.rows.iter().flatten() {
            pass.set_vertex_buffer(0, row.buffer.slice(..));
            pass.draw(0..4, 0..row.count);
        }
        drop(pass);
        self.queue.submit([encoder.finish()]);
        window.pre_present_notify();
        self.queue.present(frame);
        Ok(())
    }
}
