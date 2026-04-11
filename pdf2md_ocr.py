"""
pdf2md_ocr.py — 掃描 PDF 轉 Markdown（macOS Vision API 版）

支援掃描件（影像 PDF）與含文字層 PDF 的混合處理。
掃描頁面使用 macOS Vision Framework（硬體加速 OCR）辨識文字。

策略：最大化文字召回率 + 原生硬體加速
  - macOS Vision API：Apple 硬體加速 OCR，CJK 辨識品質極佳
  - pypdfium2：PDF → 高解析度影像渲染
  - pdfplumber：含文字層頁面的文字提取

用法：
  python3 pdf2md_ocr.py [input.pdf] [output.md]
"""

import os
import sys

import pdfplumber
import pypdfium2 as pdfium
from PIL import Image, ImageOps

# macOS Vision API
import Vision
import Quartz
from Foundation import NSData, NSURL

# ── 設定 ──────────────────────────────────────────────
RENDER_DPI = 600                        # 渲染解析度（Vision API 效率高，600 DPI 即足夠）
MIN_WORDS_FOR_TEXT_LAYER = 5            # 判定頁面有文字層的最低字數
HEADING_SIZE_THRESHOLD = 14             # pdfplumber：大於此字體視為標題
# Vision API 自動偵測語言，不需手動指定 lang


def has_text_layer(page) -> bool:
    """判斷 pdfplumber 頁面是否含有足夠的文字層。"""
    words = page.extract_words()
    return len(words) >= MIN_WORDS_FOR_TEXT_LAYER


def render_page_to_image(pdf_doc, page_index: int) -> Image.Image:
    """使用 pypdfium2 將 PDF 頁面渲染為 PIL Image。"""
    page = pdf_doc[page_index]
    scale = RENDER_DPI / 72
    bitmap = page.render(scale=scale)
    pil_image = bitmap.to_pil()
    return pil_image


def pil_to_cgimage(pil_image: Image.Image):
    """將 PIL Image 轉換為 CGImage（Vision API 輸入格式）。"""
    # 確保 RGB 模式
    if pil_image.mode != 'RGB':
        pil_image = pil_image.convert('RGB')
    
    width, height = pil_image.size
    raw_data = pil_image.tobytes()
    
    # 建立 CGImage
    bytes_per_row = width * 3
    color_space = Quartz.CGColorSpaceCreateDeviceRGB()
    
    data_provider = Quartz.CGDataProviderCreateWithData(
        None, raw_data, len(raw_data), None
    )
    
    cg_image = Quartz.CGImageCreate(
        width, height,
        8,                          # bits per component
        24,                         # bits per pixel
        bytes_per_row,
        color_space,
        Quartz.kCGBitmapByteOrderDefault,
        data_provider,
        None,                       # decode array
        False,                      # should interpolate
        Quartz.kCGRenderingIntentDefault
    )
    
    return cg_image


def ocr_page_vision(pil_image: Image.Image) -> str:
    """
    使用 macOS Vision API 對影像執行 OCR。
    
    Vision API 特性：
    - 硬體加速（Neural Engine / GPU）
    - 自動語言偵測（含 CJK）
    - 不需指定語言
    - 辨識品質遠優於 Tesseract
    """
    cg_image = pil_to_cgimage(pil_image)
    
    # 建立 OCR 請求
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    # 設定辨識語言（繁中 + 英文優先，Vision 會自動偵測但明確指定可提升準確度）
    request.setRecognitionLanguages_(["zh-Hant", "zh-Hans", "en", "ja"])
    request.setUsesLanguageCorrection_(True)
    
    # 執行 OCR
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(
        cg_image, None
    )
    
    success = handler.performRequests_error_([request], None)
    
    if not success[0]:
        print(f"  [Vision API 錯誤: {success[1]}]", end=" ")
        return ""
    
    # 提取辨識結果
    results = request.results()
    if not results:
        return ""
    
    # Vision API 回傳結果的座標原點在左下角，需要反轉 Y 軸排序
    # 按 Y 座標（反轉）→ X 座標排序，組合成行
    lines = []
    for observation in results:
        top_candidate = observation.topCandidates_(1)[0]
        text = top_candidate.string()
        confidence = top_candidate.confidence()
        
        # 取得邊界框（歸一化座標，原點左下）
        bbox = observation.boundingBox()
        y_pos = 1.0 - bbox.origin.y - bbox.size.height  # 反轉 Y 軸
        x_pos = bbox.origin.x
        
        lines.append({
            'text': text,
            'confidence': confidence,
            'y': y_pos,
            'x': x_pos,
            'height': bbox.size.height
        })
    
    # 按 Y 座標排序（上到下）
    lines.sort(key=lambda l: (l['y'], l['x']))
    
    # 組合為文字，相近 Y 座標的視為同一行
    output_lines = []
    current_line_parts = []
    current_y = -1
    
    for line in lines:
        if current_y < 0 or abs(line['y'] - current_y) > line['height'] * 0.5:
            # 新行
            if current_line_parts:
                output_lines.append(' '.join(current_line_parts))
            current_line_parts = [line['text']]
            current_y = line['y']
        else:
            # 同行
            current_line_parts.append(line['text'])
    
    if current_line_parts:
        output_lines.append(' '.join(current_line_parts))
    
    return '\n'.join(output_lines)


def extract_text_page_markdown(page) -> str:
    """
    從含文字層的頁面提取 Markdown 格式內容。
    （保留原始 pdf2md.py 的樣式偵測邏輯）
    """
    words = page.extract_words(extra_attrs=['fontname', 'size'])
    if not words:
        return ""

    md_lines = []
    page_text_blocks = []
    current_line = []
    last_top = words[0]['top']

    for word in words:
        if abs(word['top'] - last_top) > 3:
            page_text_blocks.append(current_line)
            current_line = []

        text = word['text']
        if word['size'] > HEADING_SIZE_THRESHOLD:
            text = f"## {text}"
        elif "Bold" in word.get('fontname', '') or "MT-Bold" in word.get('fontname', ''):
            text = f"**{text}**"

        current_line.append(text)
        last_top = word['top']

    page_text_blocks.append(current_line)

    for line in page_text_blocks:
        md_lines.append(" ".join(line))

    # 表格提取
    tables = page.extract_tables()
    if tables:
        for table in tables:
            md_lines.append("")
            for i, row in enumerate(table):
                clean_row = [
                    str(cell).replace('\n', ' ').strip() if cell else ""
                    for cell in row
                ]
                md_row = "| " + " | ".join(clean_row) + " |"
                md_lines.append(md_row)
                if i == 0:
                    sep = "| " + " | ".join(["---"] * len(clean_row)) + " |"
                    md_lines.append(sep)
            md_lines.append("")

    return "\n".join(md_lines)


def format_ocr_text_as_markdown(raw_text: str) -> str:
    """
    將 OCR 原始文字整理為較佳的 Markdown 格式。
    - 合併連續非空行為段落
    - 偵測可能的標題行（短行且不含標點）
    - 保留空行作為段落分隔
    """
    lines = raw_text.split('\n')
    md_lines = []
    i = 0

    while i < len(lines):
        line = lines[i].strip()

        # 跳過空行（保留為段落分隔）
        if not line:
            if md_lines and md_lines[-1] != "":
                md_lines.append("")
            i += 1
            continue

        # 啟發式標題偵測
        is_potential_heading = (
            len(line) <= 30
            and not line.endswith(('。', '，', '；', '：', '、', '.', ',', ';', ':'))
            and not line.endswith((')', '）', '」', '』'))
            and (i == 0 or not lines[i - 1].strip())
        )

        if is_potential_heading:
            md_lines.append(f"## {line}")
        else:
            md_lines.append(line)

        i += 1

    return "\n".join(md_lines)


def clean_page_noise(text: str) -> str:
    """
    清理頁面邊緣雜訊：行號、條碼/案號標記、頁碼。
    
    典型雜訊：
    - 行尾數字（行號）：「上列抗告人即被告 07」
    - 條碼/案號：「0000TPH41633E785CDC6」
    - 純數字行（頁碼）：「1」「2」
    """
    import re
    
    lines = text.split('\n')
    cleaned = []
    
    for line in lines:
        stripped = line.strip()
        
        # 跳過條碼/案號行（全英數混合，無中文）
        if re.match(r'^[0-9A-Z]{10,}$', stripped):
            continue
        
        # 跳過純數字行（頁碼）
        if re.match(r'^\d{1,3}$', stripped):
            continue
        
        # 清理行尾的行號（兩位數字，前面有空格）
        cleaned_line = re.sub(r'\s+\d{1,2}\s*$', '', stripped)
        
        # 清理行首的行號（兩位數字，後面有空格）
        cleaned_line = re.sub(r'^\d{1,2}\s+', '', cleaned_line)
        
        if cleaned_line:
            cleaned.append(cleaned_line)
        else:
            cleaned.append('')
    
    return '\n'.join(cleaned)


def merge_cross_page_text(pages_text: list[str]) -> str:
    """
    跨頁文字合併：偵測頁面邊界處的斷句並合併。
    
    原理：
    - 若前頁最後一行不以句末標點結尾（。！？）→ 句子被分頁截斷
    - 將前頁末行與後頁首行合併
    - 插入分頁標記（保留參考）
    
    範例：
    Page 1 末: 「...有臺灣臺北地」
    Page 2 首: 「方檢察署（下稱臺北地檢署）...」
    合併後:   「...有臺灣臺北地方檢察署（下稱臺北地檢署）...」
    """
    SENTENCE_ENDERS = ('。', '！', '？', '；', '.', '!', '?')
    
    merged_parts = []
    
    for i, page_text in enumerate(pages_text):
        if i == 0:
            merged_parts.append(page_text)
            merged_parts.append(f"\n--- (第 {i + 1} 頁結束) ---\n")
            continue
        
        prev_text = merged_parts[-2] if len(merged_parts) >= 2 else ""  # 前頁內容
        
        # 取前頁最後一個非空行
        prev_lines = [l for l in prev_text.split('\n') if l.strip()]
        curr_lines = [l for l in page_text.split('\n') if l.strip()]
        
        if prev_lines and curr_lines:
            last_line = prev_lines[-1].strip()
            first_line = curr_lines[0].strip()
            
            # 判斷是否需要合併：前頁末行不以句末標點結尾
            needs_merge = (
                last_line
                and not last_line.endswith(SENTENCE_ENDERS)
                and not last_line.startswith('#')      # 不合併 Markdown 標題
                and not first_line.startswith('#')      # 下頁首行也不是標題
                and len(last_line) > 5                  # 排除太短的雜訊行
            )
            
            if needs_merge:
                # 合併：前頁末行 + 後頁首行
                merged_line = last_line + first_line
                
                # 替換前頁最後一行
                prev_lines[-1] = merged_line
                merged_parts[-2] = '\n'.join(prev_lines)
                
                # 移除後頁首行（已合併）
                curr_lines = curr_lines[1:]
                page_text = '\n'.join(curr_lines)
                
                print(f"  [跨頁合併] 第{i}頁末 + 第{i+1}頁首：...{last_line[-10:]}{first_line[:10]}...")
        
        merged_parts.append(page_text)
        merged_parts.append(f"\n--- (第 {i + 1} 頁結束) ---\n")
    
    return '\n'.join(merged_parts)


def pdf_to_markdown_ocr(input_pdf: str, output_md: str):
    """
    主流程：將 PDF（掃描件或含文字層）轉換為 Markdown。
    自動偵測每頁類型，選擇 pdfplumber 或 Vision API OCR。
    後處理：清理雜訊 + 跨頁文字合併。
    """
    if not os.path.exists(input_pdf):
        print(f"錯誤：找不到檔案 {input_pdf}")
        return

    print(f"正在處理: {input_pdf} ...")
    print(f"OCR 引擎: macOS Vision API（硬體加速）| 渲染: {RENDER_DPI} DPI")

    pages_raw = []  # 每頁的原始 OCR 文字

    pdfium_doc = pdfium.PdfDocument(input_pdf)
    total_pages = len(pdfium_doc)

    with pdfplumber.open(input_pdf) as plumber_pdf:
        for page_num in range(total_pages):
            plumber_page = plumber_pdf.pages[page_num]
            print(f"  處理第 {page_num + 1}/{total_pages} 頁 ...", end=" ")

            if has_text_layer(plumber_page):
                print("[文字層] → pdfplumber")
                page_md = extract_text_page_markdown(plumber_page)
            else:
                print("[掃描件] → Vision API", end=" ")
                pil_image = render_page_to_image(pdfium_doc, page_num)
                raw_text = ocr_page_vision(pil_image)
                # 清理雜訊後再格式化
                cleaned_text = clean_page_noise(raw_text)
                page_md = format_ocr_text_as_markdown(cleaned_text)
                # 統計 CJK 字元數
                cjk_count = sum(1 for ch in cleaned_text if '\u4e00' <= ch <= '\u9fff' or '\u3400' <= ch <= '\u4dbf')
                print(f"(CJK {cjk_count} 字 / 全 {len(cleaned_text)} 字)")

            pages_raw.append(page_md)

    pdfium_doc.close()

    # 跨頁文字合併
    print("  跨頁合併處理中...")
    final_text = merge_cross_page_text(pages_raw)

    with open(output_md, "w", encoding="utf-8") as f:
        f.write(final_text)

    print(f"\n成功！轉換後的檔案位於: {output_md}")


if __name__ == "__main__":
    input_filename = sys.argv[1] if len(sys.argv) > 1 else "input.pdf"
    output_filename = sys.argv[2] if len(sys.argv) > 2 else "output.md"

    pdf_to_markdown_ocr(input_filename, output_filename)
