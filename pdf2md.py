import pdfplumber
import os

def pdf_to_markdown(input_pdf, output_md):
    """
    讀取指定 PDF 並轉換為 Markdown，包含表格與文字樣式偵測。
    """
    if not os.path.exists(input_pdf):
        print(f"錯誤：找不到檔案 {input_pdf}")
        return

    print(f"正在處理: {input_pdf} ...")

    md_content = []

    with pdfplumber.open(input_pdf) as pdf:
        for page_num, page in enumerate(pdf.pages):
            # --- 1. 提取文字並嘗試識別樣式 (標題/粗體) ---
            # 獲取頁面上的字體對象來判斷樣式
            words = page.extract_words(extra_attrs=['fontname', 'size'])
            
            if words:
                line_text = ""
                last_top = words[0]['top']
                last_size = words[0]['size']
                
                page_text_blocks = []
                current_line = []

                for word in words:
                    # 如果垂直位置偏移較大，視為新行
                    if abs(word['top'] - last_top) > 3:
                        page_text_blocks.append(current_line)
                        current_line = []
                    
                    # 簡單樣式微調：字體較大者視為標題
                    text = word['text']
                    if word['size'] > 14: # 假設大於 14pt 為標題
                        text = f"## {text}"
                    elif "Bold" in word['fontname'] or "MT-Bold" in word['fontname']:
                        text = f"**{text}**"
                    
                    current_line.append(text)
                    last_top = word['top']
                
                page_text_blocks.append(current_line)
                
                for line in page_text_blocks:
                    md_content.append(" ".join(line))

            # --- 2. 提取表格 ---
            tables = page.extract_tables()
            if tables:
                for table in tables:
                    md_content.append("\n")
                    for i, row in enumerate(table):
                        # 清理儲存格內容：移除換行並處理空值
                        clean_row = [
                            str(cell).replace('\n', ' ').strip() if cell else "" 
                            for cell in row
                        ]
                        
                        # 組成 Markdown 表格行
                        md_row = "| " + " | ".join(clean_row) + " |"
                        md_content.append(md_row)
                        
                        # 加入表格分隔線 (Header Separator)
                        if i == 0:
                            sep = "| " + " | ".join(["---"] * len(clean_row)) + " |"
                            md_content.append(sep)
                    md_content.append("\n")

            md_content.append(f"\n--- (第 {page_num + 1} 頁結束) ---\n")

    # 寫入 Markdown 檔案
    with open(output_md, "w", encoding="utf-8") as f:
        f.write("\n".join(md_content))

    print(f"成功！轉換後的檔案位於: {output_md}")

if __name__ == "__main__":
    # --- 在此指定檔案名稱 ---
    input_filename = "input.pdf"  # 指定你的 PDF 檔名
    output_filename = "output.md"  # 指定輸出的 MD 檔名
    
    pdf_to_markdown(input_filename, output_filename)