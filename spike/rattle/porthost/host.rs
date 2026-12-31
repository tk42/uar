//! Phase 0 の項目10 の変形(a): Rust で書いた入出力の殻。Rattle のライブラリ(`src/lib.rt`)を呼ぶ。
//!
//! 枠と終了コードは `../portd/src/main.rt` と同じである。このファイルは rustc がコンパイル
//! する。Rattle は検査しない。

use std::io::{Read, Write};

#[repr(C)]
pub struct Core {
    _opaque: [u8; 0],
}

unsafe extern "C" {
    fn uar_port_open(cap: usize) -> *mut Core;
    fn uar_port_answer(core: *mut Core, request: *const [u8; 9], reply: *mut [u8; 13]);
}

fn serve() -> i32 {
    let core = unsafe { uar_port_open(16) };
    let mut input = std::io::stdin().lock();
    let mut output = std::io::stdout().lock();
    let mut header = [0u8; 4];
    let mut request = [0u8; 9];
    let mut reply = [0u8; 13];
    loop {
        if input.read_exact(&mut header).is_err() {
            return 0;
        }
        if u32::from_be_bytes(header) != 9 {
            return 2;
        }
        if input.read_exact(&mut request).is_err() {
            return 3;
        }
        unsafe { uar_port_answer(core, &request, &mut reply) };
        if output.write_all(&reply).is_err() || output.flush().is_err() {
            return 4;
        }
    }
}

fn main() {
    std::process::exit(serve());
}
