//! Phase 0 の項目10: Rust で書いた枠の読み書き。外部のクレート `byteorder` を使う。
//!
//! Rattle の `main`(`src/main.rt`)から呼ばれる。このファイルは rustc がコンパイルする。Rattle
//! は検査しない。

use byteorder::{BigEndian, ByteOrder};
use std::io::{Read, Write};

/// バッファを標準入力から埋める。埋まる前に入力が終われば false。
pub fn fill(buffer: &mut [u8]) -> bool {
    std::io::stdin().lock().read_exact(buffer).is_ok()
}

/// 4バイトの長さを読む。4バイトでなければ 0。
pub fn length(header: &[u8]) -> u32 {
    if header.len() == 4 { BigEndian::read_u32(header) } else { 0 }
}

/// 応答の枠を標準出力に書く。書けなければ false。
pub fn emit(reply: &[u8]) -> bool {
    let mut output = std::io::stdout().lock();
    output.write_all(reply).is_ok() && output.flush().is_ok()
}
