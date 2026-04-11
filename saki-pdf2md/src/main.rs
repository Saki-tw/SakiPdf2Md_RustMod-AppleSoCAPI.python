use anyhow::{Context, Result};
use clap::Parser;
use std::fs;
use std::path::PathBuf;
use std::time::Instant;

mod ocr_engine;
mod pdf_renderer;
mod text_processor;
mod markdown_writer;

/// SakiPdf2Md — 掃描 PDF 轉 Markdown CLI 工具
#[derive(Parser, Debug)]
#[command(name = "saki-pdf2md", version, about = "掃描 PDF 轉 Markdown（PaddleOCR + Metal GPU）")]
struct Args {
    /// 輸入 PDF 檔案路徑
    input: PathBuf,

    /// 輸出 Markdown 檔案路徑
    #[arg(short, long, default_value = "output.md")]
    output: PathBuf,

    /// 渲染解析度（DPI）
    #[arg(short, long, default_value_t = 600)]
    dpi: u32,

    /// OCR 模型目錄（包含 det_model.mnn、rec_model.mnn、ppocr_keys.txt）
    #[arg(short, long, default_value = "models")]
    models: PathBuf,
}

fn main() -> Result<()> {
    let args = Args::parse();
    let start = Instant::now();

    eprintln!("正在處理: {:?} ...", args.input);
    eprintln!("OCR 引擎: PaddleOCR + Metal GPU | 渲染: {} DPI", args.dpi);

    // 1. 初始化渲染器
    let renderer = pdf_renderer::PdfRenderer::new()?;

    // 2. 初始化 OCR 引擎
    let ocr = ocr_engine::OcrProcessor::new(&args.models)?;

    // 3. 渲染 PDF 所有頁面
    let pages = renderer.render_pages(&args.input, args.dpi)?;

    // 4. 對每頁執行 OCR 或提取文字層
    let mut all_page_lines: Vec<Vec<String>> = Vec::new();

    for page in &pages {
        if page.has_text_layer {
            // 直接使用文字層
            if let Some(text) = &page.text_content {
                let lines: Vec<String> = text.lines().map(String::from).collect();
                let cleaned = text_processor::clean_noise(&lines);
                let cjk = text_processor::count_cjk(&cleaned.join(""));
                eprintln!("  第 {} 頁 [文字層] (CJK {} 字)", page.index + 1, cjk);
                all_page_lines.push(cleaned);
            }
        } else {
            // OCR 辨識
            let blocks = ocr.recognize(&page.image)?;
            let lines = text_processor::blocks_to_lines(&blocks);
            let cleaned = text_processor::clean_noise(&lines);
            let text = cleaned.join("");
            let cjk = text_processor::count_cjk(&text);
            eprintln!("  第 {} 頁 [OCR] (CJK {} 字 / 全 {} 字)",
                page.index + 1, cjk, text.len());
            all_page_lines.push(cleaned);
        }
    }

    // 5. 跨頁文字合併
    eprintln!("  跨頁合併處理中...");
    let merged = text_processor::merge_cross_page(&all_page_lines);

    // 6. 組裝 Markdown 文件
    let document = markdown_writer::assemble_document(&merged);

    // 7. 寫入檔案
    fs::write(&args.output, &document)
        .context("無法寫入輸出檔案")?;

    let elapsed = start.elapsed();
    eprintln!("\n成功！轉換後的檔案位於: {:?}", args.output);
    eprintln!("總耗時: {:.2}s", elapsed.as_secs_f64());

    Ok(())
}
