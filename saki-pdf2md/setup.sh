#!/bin/bash
# saki-pdf2md setup script
# 下載運行時依賴：pdfium 動態庫 + PaddleOCR MNN 模型

set -e
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "=== saki-pdf2md 依賴安裝 ==="
echo ""

# ── 1. pdfium 動態庫 ────────────────────────
echo "📦 下載 pdfium 動態庫 (macOS arm64)..."

PDFIUM_VERSION="chromium/7725"
# 使用 Homebrew 安裝 pdfium（如果可用）
if command -v brew &>/dev/null; then
    echo "  嘗試 Homebrew..."
    if brew list pdfium &>/dev/null 2>&1; then
        echo "  ✅ pdfium 已透過 Homebrew 安裝"
        PDFIUM_LIB=$(brew --prefix pdfium)/lib/libpdfium.dylib
    else
        # Homebrew 不一定有 pdfium，使用手動下載
        echo "  Homebrew 無 pdfium formula，使用手動下載..."
    fi
fi

if [ -z "$PDFIUM_LIB" ]; then
    PDFIUM_URL="https://github.com/nicbarker/pdfium-binaries/releases/latest/download/pdfium-mac-arm64.tgz"
    PDFIUM_DIR="$SCRIPT_DIR/pdfium"
    
    if [ -f "$PDFIUM_DIR/lib/libpdfium.dylib" ]; then
        echo "  ✅ pdfium 已存在於 $PDFIUM_DIR"
    else
        echo "  ⚠️  自動下載失敗時，請手動操作："
        echo "     1. 前往 https://github.com/nicbarker/pdfium-binaries/releases"
        echo "        或 https://github.com/nicbarker/nicbarker.github.io/releases"
        echo "     2. 下載 pdfium-mac-arm64.tgz"
        echo "     3. 解壓至 $PDFIUM_DIR/"
        echo ""
        echo "  嘗試自動下載..."
        mkdir -p "$PDFIUM_DIR"
        curl -sL -o /tmp/pdfium-mac-arm64.tgz "$PDFIUM_URL" && \
            tar -xzf /tmp/pdfium-mac-arm64.tgz -C "$PDFIUM_DIR" && \
            echo "  ✅ pdfium 下載成功" || \
            echo "  ❌ 下載失敗，請手動下載"
    fi
    PDFIUM_LIB="$PDFIUM_DIR/lib/libpdfium.dylib"
fi

echo ""

# ── 2. PaddleOCR MNN 模型 ────────────────────
echo "📦 下載 PaddleOCR MNN 模型（PP-OCRv5）..."

MODELS_DIR="$SCRIPT_DIR/models"
mkdir -p "$MODELS_DIR"

# 從 zibo-chen/rust-paddle-ocr releases 下載預轉換模型
# 或從 PaddleOCR 官方下載後用 paddle2onnx + MNNConvert 轉換
if [ -f "$MODELS_DIR/det_model.mnn" ] && [ -f "$MODELS_DIR/rec_model.mnn" ] && [ -f "$MODELS_DIR/ppocr_keys.txt" ]; then
    echo "  ✅ MNN 模型已存在於 $MODELS_DIR"
else
    echo "  ⚠️  MNN 模型需手動取得："
    echo "     方法 A（推薦）："
    echo "       1. git clone https://github.com/nicbarker/rust-paddle-ocr"
    echo "       2. 複製 models/ 目錄下的 .mnn 檔案至 $MODELS_DIR/"
    echo ""
    echo "     方法 B（從 PaddleOCR 官方轉換）："
    echo "       1. pip install paddleocr paddle2onnx"
    echo "       2. 下載 PP-OCRv5_mobile_det + PP-OCRv5_mobile_rec 模型"
    echo "       3. paddle2onnx 轉為 ONNX"
    echo "       4. MNNConvert 轉為 MNN"
    echo "       5. 複製至 $MODELS_DIR/"
fi

echo ""

# ── 3. 編譯 ──────────────────────────────
echo "🔨 編譯 saki-pdf2md..."
if [ -n "$PDFIUM_LIB" ] && [ -f "$PDFIUM_LIB" ]; then
    export PDFIUM_DYNAMIC_LIB_PATH="$(dirname "$PDFIUM_LIB")"
fi

cd "$SCRIPT_DIR"
cargo build --release 2>&1

echo ""
echo "✅ 完成！"
echo "   執行: ./target/release/saki-pdf2md input.pdf -o output.md --models $MODELS_DIR"
