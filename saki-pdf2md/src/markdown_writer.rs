// Markdown 格式化輸出模組

/// 將清理後的文字行格式化為 Markdown
pub fn format_as_markdown(lines: &[String]) -> String {
    let mut md_lines: Vec<String> = Vec::new();

    for (i, line) in lines.iter().enumerate() {
        let trimmed = line.trim();

        // 保留空行作為段落分隔
        if trimmed.is_empty() {
            if md_lines.last().map_or(true, |l: &String| !l.is_empty()) {
                md_lines.push(String::new());
            }
            continue;
        }

        // 啟發式標題偵測
        let is_heading = trimmed.len() <= 30
            && !trimmed.ends_with(&['。', '，', '；', '：', '、', '.', ',', ';', ':'][..])
            && !trimmed.ends_with(&[')', '）', '」', '』'][..])
            && (i == 0 || lines.get(i.wrapping_sub(1)).map_or(true, |l| l.trim().is_empty()));

        if is_heading {
            md_lines.push(format!("## {}", trimmed));
        } else {
            md_lines.push(trimmed.to_string());
        }
    }

    md_lines.join("\n")
}

/// 組合多頁內容為最終 Markdown 文件
pub fn assemble_document(pages: &[(Vec<String>, usize)]) -> String {
    let mut parts: Vec<String> = Vec::new();

    for (page_lines, page_idx) in pages {
        let page_md = format_as_markdown(page_lines);
        parts.push(page_md);
        parts.push(format!("\n--- (第 {} 頁結束) ---\n", page_idx + 1));
    }

    parts.join("\n")
}
