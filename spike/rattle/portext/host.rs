//! Phase 0 の項目10: 形(a)に外部のクレートを足したもの。Rust で書いた `main`。
//!
//! 核は Rattle のライブラリ(`../porthost/src/lib.rt`)で、同じ実行ファイルに入る。外部の
//! クレート `byteorder` を使う。このファイルは rustc がコンパイルする。Rattle は検査しない。
//!
//!   uar_portext_rust               標準入出力で枠を往復させる(`../portd/src/main.rt` と同じ)
//!   uar_portext_rust tcp [ROUNDS]  127.0.0.1 のソケットで枠を往復させ、時間を測る
//!
//! `tcp` では、同じプロセスの別スレッドが相手になり、届いた枠をそのまま返す。主スレッドは
//! 1周ごとに、要求の枠を相手に送り、返ってきた枠を核に渡す(inject、tick、drain)。

use byteorder::{BigEndian, ByteOrder};
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::time::Instant;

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
        if BigEndian::read_u32(&header) != 9 {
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

fn report(name: &str, mut samples: Vec<u64>) {
    samples.sort_unstable();
    let count = samples.len();
    let at = |per_mille: usize| samples[(count * per_mille / 1000).min(count - 1)] as f64 / 1000.0;
    let mean = samples.iter().sum::<u64>() as f64 / count as f64 / 1000.0;
    println!(
        "{name}: n={count} median={:.2}us p99={:.2}us p99.9={:.2}us max={:.2}us mean={:.2}us",
        at(500),
        at(990),
        at(999),
        samples[count - 1] as f64 / 1000.0,
        mean,
    );
}

fn measure(rounds: usize) -> i32 {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let address = listener.local_addr().unwrap();
    let peer = std::thread::spawn(move || {
        let (mut stream, _) = listener.accept().unwrap();
        stream.set_nodelay(true).unwrap();
        let mut frame = [0u8; 13];
        while stream.read_exact(&mut frame).is_ok() {
            if stream.write_all(&frame).is_err() {
                break;
            }
        }
    });
    let mut stream = TcpStream::connect(address).unwrap();
    stream.set_nodelay(true).unwrap();
    let core = unsafe { uar_port_open(16) };

    let warm_up = 1000;
    let mut socket = Vec::with_capacity(rounds);
    let mut cycle = Vec::with_capacity(rounds);
    let mut total = Vec::with_capacity(rounds);
    let mut sent = [0u8; 13];
    let mut received = [0u8; 13];
    let mut request = [0u8; 9];
    let mut reply = [0u8; 13];
    for round in 0..warm_up + rounds {
        let value = 0x0102_0304_0506_0000 + round as u64;
        BigEndian::write_u32(&mut sent[0..4], 9);
        sent[4] = 4;
        BigEndian::write_u64(&mut sent[5..13], value);

        let start = Instant::now();
        if stream.write_all(&sent).is_err() || stream.read_exact(&mut received).is_err() {
            return 5;
        }
        let arrived = Instant::now();
        if BigEndian::read_u32(&received[0..4]) != 9 {
            return 6;
        }
        request.copy_from_slice(&received[4..13]);
        unsafe { uar_port_answer(core, &request, &mut reply) };
        let done = Instant::now();

        if reply[4] != 0 || BigEndian::read_u64(&reply[5..13]) != value {
            return 7;
        }
        if round >= warm_up {
            socket.push((arrived - start).as_nanos() as u64);
            cycle.push((done - arrived).as_nanos() as u64);
            total.push((done - start).as_nanos() as u64);
        }
    }
    drop(stream);
    peer.join().unwrap();
    report("socket round trip on 127.0.0.1 (13 bytes each way)", socket);
    report("in-process cycle (inject, tick, drain)", cycle);
    report("both", total);
    0
}

fn main() {
    let words: Vec<String> = std::env::args().collect();
    let status = match words.get(1).map(String::as_str) {
        None => serve(),
        Some("tcp") => measure(words.get(2).and_then(|it| it.parse().ok()).unwrap_or(100_000)),
        Some(_) => 64,
    };
    std::process::exit(status);
}
