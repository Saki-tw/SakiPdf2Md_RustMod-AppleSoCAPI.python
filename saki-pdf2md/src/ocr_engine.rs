// OCR 引擎模組：影像 → 文字 + 座標
// 使用 ocr-rs (PaddleOCR + MNN，支援 Metal GPU 加速)

use anyhow::{Context, Result};
use image::DynamicImage;
use ocr_rs::{OcrEngine, OcrEngineConfig, Backend};
use std::path::Path;

/// OCR 辨識結果（單個文字區塊）
#[derive(Debug, Clone)]
pub struct OcrTextBlock {
    /// 辨識文字
    pub text: String,
    /// 信心度 (0.0 ~ 1.0)
    pub confidence: f32,
    /// 邊界框左上角 X
    pub x: f32,
    /// 邊界框左上角 Y
    pub y: f32,
    /// 邊界框寬度
    pub width: f32,
    /// 邊界框高度
    pub height: f32,
}

/// OCR 引擎封裝
pub struct OcrProcessor {
    engine: OcrEngine,
}

impl OcrProcessor {
    /// 建立 OCR 引擎，自動載入模型
    pub fn new(models_dir: &Path) -> Result<Self> {
        let det_path = models_dir.join("PP-OCRv5_mobile_det.mnn");
        let rec_path = models_dir.join("PP-OCRv5_mobile_rec.mnn");
        let keys_path = models_dir.join("ppocr_keys_v5.txt");

        // 檢查模型檔案是否存在
        if !det_path.exists() || !rec_path.exists() || !keys_path.exists() {
            anyhow::bail!(
                "OCR 模型檔案不齊全。需要以下檔案位於 {:?}：\n\
                 - det_model.mnn（文字偵測模型）\n\
                 - rec_model.mnn（文字辨識模型）\n\
                 - ppocr_keys.txt（字元集）\n\n\
                 請從 PaddleOCR 下載並轉換為 MNN 格式。",
                models_dir
            );
        }

        // 使用 Metal GPU 加速（macOS）
        let config = OcrEngineConfig::new()
            .with_backend(Backend::Metal);

        let engine = OcrEngine::new(
            det_path.to_str().unwrap(),
            rec_path.to_str().unwrap(),
            keys_path.to_str().unwrap(),
            Some(config),
        ).context("無法初始化 OCR 引擎")?;

        eprintln!("OCR 引擎已初始化：PaddleOCR + Metal GPU");

        Ok(Self { engine })
    }

    /// 對影像執行 OCR，回傳所有文字區塊
    pub fn recognize(&self, image: &DynamicImage) -> Result<Vec<OcrTextBlock>> {
        let results = self.engine.recognize(image)
            .context("OCR 辨識失敗")?;

        let blocks: Vec<OcrTextBlock> = results
            .into_iter()
            .map(|r| OcrTextBlock {
                text: r.text,
                confidence: r.confidence,
                x: r.bbox.rect.left() as f32,
                y: r.bbox.rect.top() as f32,
                width: r.bbox.rect.width() as f32,
                height: r.bbox.rect.height() as f32,
            })
            .collect();

        Ok(blocks)
    }
}
