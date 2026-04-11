// 文字後處理模組：OCR 結果排序、合併行、跨頁合併

use crate::ocr_engine::OcrTextBlock;

/// 將 OCR 結果依座標排序並合併為行文字
pub fn blocks_to_lines(blocks: &[OcrTextBlock]) -> Vec<String> {
    if blocks.is_empty() {
        return Vec::new();
    }

    // 按 Y 座標排序（上到下），同行按 X 座標（左到右）
    let mut sorted = blocks.to_vec();
    sorted.sort_by(|a, b| {
        let y_cmp = a.y.partial_cmp(&b.y).unwrap_or(std::cmp::Ordering::Equal);
        if y_cmp == std::cmp::Ordering::Equal {
            a.x.partial_cmp(&b.x).unwrap_or(std::cmp::Ordering::Equal)
        } else {
            y_cmp
        }
    });

    // 將相近 Y 座標的區塊合併為同一行
    let mut lines: Vec<String> = Vec::new();
    let mut current_line_parts: Vec<String> = Vec::new();
    let mut current_y: f32 = -1.0;

    for block in &sorted {
        let y_threshold = block.height * 0.5;

        if current_y < 0.0 || (block.y - current_y).abs() > y_threshold {
            // 新行
            if !current_line_parts.is_empty() {
                lines.push(current_line_parts.join(""));
            }
            current_line_parts = vec![block.text.clone()];
            current_y = block.y;
        } else {
            // 同行
            current_line_parts.push(block.text.clone());
        }
    }

    if !current_line_parts.is_empty() {
        lines.push(current_line_parts.join(""));
    }

    lines
}

/// 清理頁面邊緣雜訊：行號、條碼、頁碼
pub fn clean_noise(lines: &[String]) -> Vec<String> {
    lines.iter()
        .filter_map(|line| {
            let stripped = line.trim();

            // 跳過條碼/案號行（全英數混合，長度 >= 10）
            if stripped.len() >= 10 && stripped.chars().all(|c| c.is_ascii_alphanumeric()) {
                return None;
            }

            // 跳過純數字行（頁碼）
            if stripped.len() <= 3 && stripped.chars().all(|c| c.is_ascii_digit()) {
                return None;
            }

            // 清理行尾行號
            let cleaned = strip_line_numbers(stripped);

            if cleaned.is_empty() {
                Some(String::new())
            } else {
                Some(cleaned)
            }
        })
        .collect()
}

/// 移除行首/行尾的行號（UTF-8 安全版）
fn strip_line_numbers(line: &str) -> String {
    let chars: Vec<char> = line.chars().collect();

    // 移除行尾數字（1~2 位，前面有空格）
    let mut end = chars.len();
    // 從尾部跳過數字
    let mut trailing_digits = 0;
    while end > 0 && chars[end - 1].is_ascii_digit() {
        end -= 1;
        trailing_digits += 1;
    }
    // 如果有 1~2 位數字且前面有空格，則移除
    if trailing_digits >= 1 && trailing_digits <= 2 && end > 0 && chars[end - 1] == ' ' {
        // 也移除前面的空格
        while end > 0 && chars[end - 1] == ' ' {
            end -= 1;
        }
    } else {
        // 不移除，恢復
        end = chars.len();
    }

    let trimmed_tail: String = chars[..end].iter().collect();

    // 移除行首數字（1~2 位，後面有空格）
    let chars2: Vec<char> = trimmed_tail.chars().collect();
    let mut start = 0;
    let mut leading_digits = 0;
    while start < chars2.len() && chars2[start].is_ascii_digit() {
        start += 1;
        leading_digits += 1;
    }
    if leading_digits >= 1 && leading_digits <= 2 && start < chars2.len() && chars2[start] == ' ' {
        // 也跳過後面的空格
        while start < chars2.len() && chars2[start] == ' ' {
            start += 1;
        }
        chars2[start..].iter().collect()
    } else {
        trimmed_tail
    }
}

/// 跨頁文字合併
pub fn merge_cross_page(pages: &[Vec<String>]) -> Vec<(Vec<String>, usize)> {
    let sentence_enders = ['。', '！', '？', '；', '.', '!', '?'];

    let mut result: Vec<(Vec<String>, usize)> = Vec::new();

    for (i, page_lines) in pages.iter().enumerate() {
        if i == 0 {
            result.push((page_lines.clone(), i));
            continue;
        }

        let prev = &mut result.last_mut().unwrap().0;
        let curr = page_lines;

        // 取前頁最後一個非空行
        let last_non_empty = prev.iter().rposition(|l| !l.trim().is_empty());
        let first_non_empty = curr.iter().position(|l| !l.trim().is_empty());

        if let (Some(last_idx), Some(first_idx)) = (last_non_empty, first_non_empty) {
            let last_line = prev[last_idx].trim();
            let first_line = curr[first_idx].trim();

            let needs_merge = !last_line.is_empty()
                && !last_line.ends_with(sentence_enders.as_slice())
                && !last_line.starts_with('#')
                && !first_line.starts_with('#')
                && last_line.len() > 5;

            if needs_merge {
                let merged = format!("{}{}", last_line, first_line);
                prev[last_idx] = merged;

                // 從 curr 中移除已合併的首行
                let mut new_curr: Vec<String> = curr.clone();
                new_curr.remove(first_idx);
                result.push((new_curr, i));

                eprintln!("  [跨頁合併] 第{}頁末 + 第{}頁首", i, i + 1);
                continue;
            }
        }

        result.push((curr.clone(), i));
    }

    result
}

/// 計算 CJK 字元數
pub fn count_cjk(text: &str) -> usize {
    text.chars().filter(|&c| {
        ('\u{4e00}'..='\u{9fff}').contains(&c) || ('\u{3400}'..='\u{4dbf}').contains(&c)
    }).count()
}
