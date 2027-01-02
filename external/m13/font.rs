use crate::terminal::Size;
use ab_glyph::{Font, FontVec, ScaleFont, VariableFont, point};
use alacritty_terminal::event::WindowSize;
use anyhow::Result;
use std::{collections::HashMap, fs};
use winit::dpi::PhysicalSize;

#[derive(Clone, Copy, Default)]
pub struct Glyph {
    pub xy: [f32; 2],
    pub offset: [f32; 2],
    pub extent: [f32; 2],
}

// Atlas coordinates are integer texels. The shader uses textureLoad, so adjacent
// masks require neither filtering nor a border. A size change invalidates them.
pub struct Fonts {
    mono: FontVec,
    noto: FontVec,
    px: f32,
    cache: HashMap<char, Glyph>,
    x: u32,
    y: u32,
    shelf: u32,
}

impl Fonts {
    pub fn new() -> Result<Self> {
        let mono = FontVec::try_from_vec(fs::read("/usr/share/fonts/dejavu/DejaVuSansMono.ttf")?)?;
        let mut noto = FontVec::try_from_vec(fs::read("/usr/share/fonts/noto/NotoSansSC-VF.ttf")?)?;
        noto.set_variation(b"wght", 450.);
        Ok(Self {
            mono,
            noto,
            px: 0.,
            cache: HashMap::new(),
            x: 0,
            y: 0,
            shelf: 0,
        })
    }

    pub fn clear(&mut self) {
        self.cache.clear();
        (self.x, self.y, self.shelf) = (0, 0, 0);
    }

    pub fn layout(&mut self, size: PhysicalSize<u32>, px: f32) -> Size {
        if self.px != px {
            self.clear();
            self.px = px;
        }
        let f = self
            .mono
            .as_scaled(self.mono.pt_to_px_scale(px * 0.75).unwrap());
        let w = f.h_advance(f.glyph_id('M')).round().max(1.) as u16;
        let h = (f.height() + px * 0.12).ceil().max(1.) as u16;
        Size(WindowSize {
            num_cols: (size.width / w as u32).max(2) as u16,
            num_lines: (size.height / h as u32).max(1) as u16,
            cell_width: w,
            cell_height: h,
        })
    }

    // None means the caller needs to evict the atlas and regenerate visible rows.
    pub fn glyph(&mut self, c: char, queue: &wgpu::Queue, atlas: &wgpu::Texture) -> Option<Glyph> {
        if let Some(g) = self.cache.get(&c) {
            return Some(*g);
        }
        let font = if self.mono.glyph_id(c).0 != 0 {
            &self.mono
        } else {
            &self.noto
        };
        let scale = font.pt_to_px_scale(self.px * 0.75).unwrap();
        let f = font.as_scaled(scale);
        let id = f.glyph_id(c);
        let Some(mask) = f.outline_glyph(id.with_scale_and_position(scale, point(0., 0.))) else {
            self.cache.insert(c, Glyph::default());
            return Some(Glyph::default());
        };
        let bounds = mask.px_bounds();
        let (w, h) = (bounds.width() as u32, bounds.height() as u32);
        if self.x + w > atlas.width() {
            self.x = 0;
            self.y += self.shelf;
            self.shelf = 0;
        }
        if self.y + h > atlas.height() {
            return None;
        }

        let mut alpha = vec![0u8; (w * h) as usize];
        mask.draw(|x, y, v| alpha[(y * w + x) as usize] = (v * 255.).round() as u8);
        let mut dst = atlas.as_image_copy();
        dst.origin = wgpu::Origin3d {
            x: self.x,
            y: self.y,
            z: 0,
        };
        queue.write_texture(
            dst,
            &alpha,
            wgpu::TexelCopyBufferLayout {
                bytes_per_row: Some(w),
                ..Default::default()
            },
            wgpu::Extent3d {
                width: w,
                height: h,
                depth_or_array_layers: 1,
            },
        );

        let glyph = Glyph {
            xy: [self.x as f32, self.y as f32],
            offset: [
                bounds.min.x - f.h_advance(id) * 0.5,
                bounds.min.y + f.ascent() - f.height() * 0.5,
            ],
            extent: [w as f32, h as f32],
        };
        self.x += w;
        self.shelf = self.shelf.max(h);
        self.cache.insert(c, glyph);
        Some(glyph)
    }
}
