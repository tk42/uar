//! ポート形態の外部の Rust(docs/phase5a.md §4)。Rattle の `main`(`src/main.rt`)から呼ばれる。
//!
//! このファイルは rustc がコンパイルする。Rattle は検査しない。関数に契約は書いていないので、
//! 公理は「型に合う値を返す」と「プロセスを終了させない」だけである。

use std::io::{Read, Write};

/// バッファを標準入力から埋める。埋まる前に入力が終われば false。
pub fn fill(buffer: &mut [u8]) -> bool {
    std::io::stdin().lock().read_exact(buffer).is_ok()
}

/// 本体を、4バイトの長さ(ビッグエンディアン)を前に置いた枠で標準出力に書く。書けなければ false。
pub fn emit(body: &[u8]) -> bool {
    let mut output = std::io::stdout().lock();
    let size = (body.len() as u32).to_be_bytes();
    output.write_all(&size).is_ok() && output.write_all(body).is_ok() && output.flush().is_ok()
}
