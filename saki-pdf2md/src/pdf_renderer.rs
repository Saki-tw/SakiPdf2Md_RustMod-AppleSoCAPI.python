// PDF 渲染模組：PDF → 高解析度影像
// 使用 pdfium-render（動態連結 pdfium 庫）

use anyhow::{Context, Result};
use image::DynamicImage;
use pdfium_render::prelude::*;
use std::path::Path;

/// PDF 文件渲染器
pub struct PdfRenderer {
    pdfium: Pdfium,
}

impl PdfRenderer {
    /// 建立渲染器，自動搜尋系統上的 pdfium 動態庫
    pub fn new() -> Result<Self> {
        let pdfium = Pdfium::new(
            Pdfium::bind_to_library(
                Pdfium::pdfium_platform_library_name_at_path("./")
            )
            .or_else(|_| Pdfium::bind_to_system_library())
            .context("找不到 pdfium 動態庫。請下載：https://github.com/nicbarker/pdfium-binaries")?
        );
        Ok(Self { pdfium })
    }

    /// 渲染 PDF 的所有頁面為影像
    pub fn render_pages(&self, pdf_path: &Path, dpi: u32) -> Result<Vec<PageImage>> {
        let document = self.pdfium.load_pdf_from_file(pdf_path, None)
            .context("無法開啟 PDF 檔案")?;

        let total = document.pages().len();
        let mut pages = Vec::with_capacity(total as usize);

        for (i, page) in document.pages().iter().enumerate() {
            let width_pts = page.width().value;
            let height_pts = page.height().value;

            // 計算像素尺寸
            let scale = dpi as f32 / 72.0;
            let pixel_width = (width_pts * scale) as i32;
            let pixel_height = (height_pts * scale) as i32;

            // 渲染為 RGBA 影像
            let bitmap = page.render_with_config(
                &PdfRenderConfig::new()
                    .set_target_width(pixel_width)
                    .set_target_height(pixel_height)
            )
            .context(format!("渲染第 {} 頁失敗", i + 1))?;

            let image = bitmap.as_image();

            // 檢查頁面是否有文字層
            let has_text = page.text()
                .map(|t| {
                    let text = t.all();
                    text.trim().len() >= 10  // 至少 10 字元才算有文字層
                })
                .unwrap_or(false);

            let text_content = if has_text {
                page.text().ok().map(|t| t.all())
            } else {
                None
            };

            pages.push(PageImage {
                index: i,
                image,
                has_text_layer: has_text,
                text_content,
                width_pts,
                height_pts,
            });

            eprintln!("  渲染第 {}/{} 頁 ({:.0}×{:.0} pt → {}×{} px) {}",
                i + 1, total,
                width_pts, height_pts,
                pixel_width, pixel_height,
                if has_text { "[文字層]" } else { "[掃描件]" }
            );
        }

        Ok(pages)
    }
}

/// 渲染後的頁面資料
pub struct PageImage {
    /// 頁面索引（0-based）
    pub index: usize,
    /// 渲染後的影像
    pub image: DynamicImage,
    /// 是否含有文字層
    pub has_text_layer: bool,
    /// 文字層內容（如有）
    pub text_content: Option<String>,
    /// 頁面寬度（PDF 點數）
    pub width_pts: f32,
    /// 頁面高度（PDF 點數）
    pub height_pts: f32,
}
