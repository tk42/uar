//! Phase 0 の項目10 の変形(b): Rust で書いた枠の読み書き。Rattle の `main` から呼ばれる。
//!
//! このファイルは rustc がコンパイルする。Rattle は検査しない。

use std::io::{Read, Write};

/// バッファを標準入力から埋める。埋まる前に入力が終われば false。
pub fn fill(buffer: &mut [u8]) -> bool {
    std::io::stdin().lock().read_exact(buffer).is_ok()
}

/// 応答の枠を標準出力に書く。書けなければ false。
pub fn emit(reply: &[u8]) -> bool {
    let mut output = std::io::stdout().lock();
    output.write_all(reply).is_ok() && output.flush().is_ok()
}
