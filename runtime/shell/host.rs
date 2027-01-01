//! 殻の外部の Rust(docs/phase5a.md §2)。Rattle の `main`(`src/main.rt`)から呼ばれる。
//!
//! このファイルは rustc がコンパイルする。Rattle は検査しない。Rattle の側には、外部の関数ごとに
//! 公理が1つ増える。どの関数にも契約は書いていないので、公理は「型に合う値を返す」と
//! 「プロセスを終了させない」だけである。
//!
//! スレッドは2つ起こす。標準入力の枠を読むスレッドと、効果を実行するスレッド(試験のための偽物)
//! である。どちらも、読んだものを1つのチャネルに入れる。Rattle のコードを呼ぶのは主スレッドだけ
//! で、`wait` がチャネルから受け取る(設計書 §6.6)。
//!
//! 起動のしかた。
//!
//!   uar_shell                 標準入力の枠を入力として、ラウンドを続ける
//!   uar_shell replay FILE     入力ログ FILE を再生し、出力がログと同じかを確かめる
//!   uar_shell bench N         プロセスの中で N 回(その前に 1,000 回を捨てる)、1周期の時間を測る
//!
//! 環境変数。`UAR_TRACE=1` で観測イベントも標準出力に出す。`UAR_LOG=FILE` で入力ログを FILE に
//! 書く。FILE がすでにあって空でなければ、落ちた後の復旧から始める(docs/phase5a.md §15)。
//! `UAR_SYNC` は、入力ログを永続にする方法: `data`(既定。fdatasync)、`full`(fsync)、`none`
//! (OS に渡すだけ。プロセスが落ちても残るが、OS が落ちるか電源が切れれば失われうる)。
//! `UAR_EFFECT_DELAY_MS` は、偽の効果の実行が結果を返すまでのミリ秒(既定 20)。
//! `UAR_EFFECTS=stdout` なら、効果の要求を、偽の効果の実行ではなく標準出力へ `[0x84][出力]` の枠で
//! 書く。結果は、外の実行者が標準入力へ効果の結果の枠として返す。
//!
//! 試験のための `UAR_CRASH=EVENT:K` は、K 回目の EVENT で、自分に SIGKILL を送る。EVENT は
//! `before-sync`(ログを書き出す前)、`after-sync`(永続にした後、外界へ渡す前)、`after-effect`
//! (効果の要求を渡した後)、`at-reply`(標準入力から効果の結果を受け取った時、ログに書く前)。
//!
//! 偽の効果の実行は、渡された本体を、決めた時間の後にそのまま返す。Rattle の側が、それを、要求を
//! 出した世代への結果にする。

use std::fs::{File, OpenOptions};
use std::io::{BufReader, BufWriter, Read, Seek, SeekFrom, Write};
use std::sync::mpsc::{channel, Receiver, RecvTimeoutError, Sender};
use std::time::{Duration, Instant};

/// 入力の出どころ: 標準入力の枠、効果の結果。`wait` は、本体の前にこの1バイトを置く。
const FROM_INPUT: u8 = 0;
const FROM_EFFECT: u8 = 1;

/// 標準出力への効果の要求の枠の種類(`UAR_EFFECTS=stdout`)。
const EFFECT_OUT: u8 = 0x84;

/// 入力ログを永続にする方法。
#[derive(Clone, Copy, PartialEq)]
enum Durability {
    None,
    Data,
    Full,
}

/// 試験のために、自分に SIGKILL を送る時。
#[derive(Clone, Copy, PartialEq)]
enum Crash {
    BeforeSync,
    AfterSync,
    AfterEffect,
    AtReply,
}

unsafe extern "C" {
    fn kill(pid: i32, signal: i32) -> i32;
}

/// `wait` の答え。0 は期限まで何も来なかったこと。
const CLOSED: u64 = u64::MAX;
const TOO_LONG: u64 = u64::MAX - 1;

enum Item {
    Frame(Vec<u8>),
    Closed,
}

pub struct Host {
    origin: Instant,
    mode: u8,
    inputs: Option<Receiver<Item>>,
    effects: Option<Sender<(Instant, Vec<u8>)>>,
    delay: Duration,
    log: Option<BufWriter<File>>,
    log_path: Option<String>,
    sync: Durability,
    syncs: Vec<u64>,
    to_stdout: bool,
    crash: Option<(Crash, u64)>,
    counts: [u64; 4],
    replay: Option<BufReader<File>>,
    samples: Vec<u64>,
    wanted: usize,
    warm_up: usize,
}

/// 試験の時 `what` を数え、K 回目なら自分に SIGKILL を送る。
fn crash_at(host: &mut Host, what: Crash) {
    let Some((when, at)) = host.crash else { return };
    if when != what {
        return;
    }
    let slot = what as usize;
    host.counts[slot] += 1;
    if host.counts[slot] == at {
        let _ = std::io::stdout().flush();
        unsafe {
            kill(std::process::id() as i32, 9);
        }
        loop {
            std::thread::sleep(Duration::from_secs(1));
        }
    }
}

fn read_frame(input: &mut impl Read) -> Option<Vec<u8>> {
    let mut header = [0u8; 4];
    input.read_exact(&mut header).ok()?;
    let size = u32::from_be_bytes(header) as usize;
    let mut body = vec![0u8; size];
    input.read_exact(&mut body).ok()?;
    Some(body)
}

fn write_frame(output: &mut impl Write, body: &[u8]) -> bool {
    let size = (body.len() as u32).to_be_bytes();
    output.write_all(&size).is_ok() && output.write_all(body).is_ok()
}

fn tagged(source: u8, body: &[u8]) -> Vec<u8> {
    let mut item = Vec::with_capacity(body.len() + 1);
    item.push(source);
    item.extend_from_slice(body);
    item
}

/// 標準入力を読むスレッドと、偽の効果の実行のスレッドを起こす。
fn start_threads(host: &mut Host) {
    let (to_main, inputs) = channel();
    let from_effects = to_main.clone();
    std::thread::Builder::new()
        .name("uar-input".into())
        .spawn(move || {
            let mut input = std::io::stdin().lock();
            while let Some(body) = read_frame(&mut input) {
                if to_main.send(Item::Frame(tagged(FROM_INPUT, &body))).is_err() {
                    return;
                }
            }
            let _ = to_main.send(Item::Closed);
        })
        .expect("a thread for the input");
    let (effects, requests) = channel::<(Instant, Vec<u8>)>();
    std::thread::Builder::new()
        .name("uar-effects".into())
        .spawn(move || {
            while let Ok((due, body)) = requests.recv() {
                let now = Instant::now();
                if due > now {
                    std::thread::sleep(due - now);
                }
                if from_effects.send(Item::Frame(tagged(FROM_EFFECT, &body))).is_err() {
                    return;
                }
            }
        })
        .expect("a thread for the effects");
    host.inputs = Some(inputs);
    host.effects = Some(effects);
}

/// 起動の引数と環境変数を読み、スレッドを起こす。モードは、下位4ビットが種類(0 実行、1 再生、
/// 2 測定、3 復旧してから実行)、0x10 が観測イベントを出すこと、0x20 が入力ログを書くことである。
/// 復旧では、スレッドは `resume` で起こす。
pub fn open() -> Host {
    // どのスレッドのパニックも、プロセスごと止める(docs/phase5a.md §11.7)。既定では、主スレッド
    // 以外のパニックはそのスレッドだけを終わらせ、主スレッドは入力の来ないまま待ち続ける。
    let report = std::panic::take_hook();
    std::panic::set_hook(Box::new(move |info| {
        report(info);
        std::process::abort();
    }));
    let words: Vec<String> = std::env::args().collect();
    let mut host = Host {
        origin: Instant::now(),
        mode: 0,
        inputs: None,
        effects: None,
        delay: Duration::from_millis(
            std::env::var("UAR_EFFECT_DELAY_MS").ok().and_then(|it| it.parse().ok()).unwrap_or(20),
        ),
        log: None,
        log_path: None,
        sync: match std::env::var("UAR_SYNC").as_deref() {
            Ok("none") => Durability::None,
            Ok("full") => Durability::Full,
            _ => Durability::Data,
        },
        syncs: Vec::new(),
        to_stdout: std::env::var("UAR_EFFECTS").map(|it| it == "stdout").unwrap_or(false),
        crash: std::env::var("UAR_CRASH").ok().and_then(|it| {
            let (what, at) = it.split_once(':')?;
            let what = match what {
                "before-sync" => Crash::BeforeSync,
                "after-sync" => Crash::AfterSync,
                "after-effect" => Crash::AfterEffect,
                "at-reply" => Crash::AtReply,
                _ => return None,
            };
            Some((what, at.parse().ok()?))
        }),
        counts: [0; 4],
        replay: None,
        samples: Vec::new(),
        wanted: 0,
        warm_up: 1000,
    };
    match words.get(1).map(String::as_str) {
        Some("replay") => {
            host.mode = 1;
            match words.get(2).and_then(|path| File::open(path).ok()) {
                Some(file) => host.replay = Some(BufReader::new(file)),
                None => host.mode = 15,
            }
            return host;
        }
        Some("bench") => {
            host.mode = 2;
            host.wanted = words.get(2).and_then(|it| it.parse().ok()).unwrap_or(100_000);
            host.samples.reserve(host.wanted + host.warm_up);
            return host;
        }
        Some(_) => {
            host.mode = 15;
            return host;
        }
        None => {}
    }
    if std::env::var("UAR_TRACE").map(|it| it == "1").unwrap_or(false) {
        host.mode |= 0x10;
    }
    if let Ok(path) = std::env::var("UAR_LOG") {
        // すでにあって空でないログは、切り詰めずに、復旧で読む。
        let existing = std::fs::metadata(&path).map(|it| it.len() > 0).unwrap_or(false);
        if existing {
            match File::open(&path) {
                Ok(file) => {
                    host.replay = Some(BufReader::new(file));
                    host.log_path = Some(path);
                    host.mode = (host.mode & 0xF0) | 0x20 | 3;
                }
                Err(_) => host.mode = 15,
            }
            return host;
        }
        match File::create(&path) {
            Ok(file) => {
                host.log = Some(BufWriter::new(file));
                host.log_path = Some(path);
                host.mode |= 0x20;
            }
            Err(_) => host.mode = 15,
        }
    }
    start_threads(&mut host);
    host
}

/// 復旧の終わり。入力ログを、最初の `bodies` 個の本体までに切り詰め、(`UAR_SYNC` が `none` で
/// なければ)永続にし、追記で開く。再生の読み手を閉じ、入力と効果の実行のスレッドを起こす。
pub fn resume(host: &mut Host, bodies: u64) -> bool {
    host.replay = None;
    let Some(path) = host.log_path.clone() else { return false };
    let Ok(mut file) = OpenOptions::new().read(true).write(true).open(&path) else { return false };
    let mut offset: u64 = 0;
    {
        let mut reader = BufReader::new(&mut file);
        for _ in 0..bodies {
            let mut header = [0u8; 4];
            if reader.read_exact(&mut header).is_err() {
                return false;
            }
            let size = u32::from_be_bytes(header) as u64;
            if reader.seek_relative(size as i64).is_err() {
                return false;
            }
            offset += 4 + size;
        }
    }
    if file.set_len(offset).is_err() || file.seek(SeekFrom::Start(offset)).is_err() {
        return false;
    }
    if host.sync != Durability::None && file.sync_all().is_err() {
        return false;
    }
    host.log = Some(BufWriter::new(file));
    start_threads(host);
    true
}

pub fn mode(host: &Host) -> u8 {
    host.mode
}

/// 単調な時計の読み: `open` からのナノ秒。
pub fn clock(host: &Host) -> u64 {
    host.origin.elapsed().as_nanos().min(u64::MAX as u128 - 2) as u64
}

/// 時計の読みが `until` になるまで、次の入力を1つ待つ。来れば、出どころの1バイトと本体を `buffer`
/// の先頭に書き、その長さを返す。来なければ 0。入力が閉じていれば、またはログが終われば
/// `u64::MAX`。`buffer` に入らなければ `u64::MAX - 1`。再生では、ログの次の本体を、待たずに返す。
pub fn wait(host: &mut Host, until: u64, buffer: &mut [u8]) -> u64 {
    let item = if let Some(replay) = host.replay.as_mut() {
        match read_frame(replay) {
            Some(body) => Item::Frame(body),
            None => Item::Closed,
        }
    } else {
        let Some(inputs) = host.inputs.as_ref() else { return CLOSED };
        let now = clock(host);
        let timeout = Duration::from_nanos(until.saturating_sub(now));
        match inputs.recv_timeout(timeout) {
            Ok(Item::Frame(body)) => {
                if body.get(0) == Some(&FROM_INPUT) && body.get(1) == Some(&2) {
                    crash_at(host, Crash::AtReply);
                }
                Item::Frame(body)
            }
            Ok(item) => item,
            Err(RecvTimeoutError::Timeout) => return 0,
            Err(RecvTimeoutError::Disconnected) => Item::Closed,
        }
    };
    match item {
        Item::Closed => CLOSED,
        Item::Frame(body) => {
            if body.is_empty() || body.len() > buffer.len() {
                return TOO_LONG;
            }
            buffer[..body.len()].copy_from_slice(&body);
            body.len() as u64
        }
    }
}

/// 本体を1つ、長さを前に置いた枠で標準出力に書く。
pub fn emit(_host: &mut Host, body: &[u8]) -> bool {
    let mut output = std::io::stdout().lock();
    write_frame(&mut output, body) && output.flush().is_ok()
}

/// 効果の要求を、偽の効果の実行に渡す。決めた時間の後に、本体がそのまま結果として戻る。
/// `UAR_EFFECTS=stdout` なら、`[0x84][本体]` の枠で標準出力へ書く。
pub fn effect(host: &mut Host, body: &[u8]) -> bool {
    let ok = if host.to_stdout {
        let mut output = std::io::stdout().lock();
        write_frame(&mut output, &tagged(EFFECT_OUT, body)) && output.flush().is_ok()
    } else {
        match host.effects.as_ref() {
            Some(effects) => effects.send((Instant::now() + host.delay, body.to_vec())).is_ok(),
            None => false,
        }
    };
    crash_at(host, Crash::AfterEffect);
    ok
}

/// 入力ログに本体を1つ足す。`end` なら、ファイルへ書き出す(ラウンドの終わり)。
pub fn record(host: &mut Host, body: &[u8], end: bool) -> bool {
    match host.log.as_mut() {
        Some(log) => write_frame(log, body) && (!end || log.flush().is_ok()),
        None => true,
    }
}

/// 入力ログを書き出し、`UAR_SYNC` に従って永続にする(先に書く規則、docs/phase5a.md §15.1)。
/// かかった時間を記録する。
pub fn sync(host: &mut Host) -> bool {
    crash_at(host, Crash::BeforeSync);
    let start = Instant::now();
    let ok = match host.log.as_mut() {
        Some(log) => {
            log.flush().is_ok()
                && match host.sync {
                    Durability::None => true,
                    Durability::Data => log.get_ref().sync_data().is_ok(),
                    Durability::Full => log.get_ref().sync_all().is_ok(),
                }
        }
        None => true,
    };
    host.syncs.push(start.elapsed().as_nanos() as u64);
    crash_at(host, Crash::AfterSync);
    ok
}

/// 測定の値、または再生の1ラウンドの不一致(0 か 1)を1つ足す。測定で足りたら偽を返す。
pub fn note(host: &mut Host, value: u64) -> bool {
    host.samples.push(value);
    host.mode & 0x0F != 2 || host.samples.len() < host.wanted + host.warm_up
}

fn report(name: &str, samples: &mut [u64]) {
    samples.sort_unstable();
    let count = samples.len();
    if count == 0 {
        eprintln!("{name}: no samples");
        return;
    }
    let at = |per_mille: usize| samples[(count * per_mille / 1000).min(count - 1)] as f64 / 1000.0;
    let mean = samples.iter().sum::<u64>() as f64 / count as f64 / 1000.0;
    eprintln!(
        "{name}: n={count} median={:.2}us p99={:.2}us p99.9={:.2}us max={:.2}us mean={:.2}us",
        at(500),
        at(990),
        at(999),
        samples[count - 1] as f64 / 1000.0,
        mean,
    );
}

/// 終わりの処理。ログを書き出し、測定なら統計を、再生なら不一致の数を標準エラーに書く。
/// `status` を終了コードにする。
pub fn finish(host: &mut Host, status: u64) -> u8 {
    if let Some(log) = host.log.as_mut() {
        let _ = log.flush();
    }
    if !host.syncs.is_empty() {
        let mut syncs = std::mem::take(&mut host.syncs);
        report("input log sync (flush and make durable, per round that had inputs or outputs)", &mut syncs);
    }
    let _ = std::io::stdout().flush();
    match host.mode & 0x0F {
        1 => {
            let mismatches: u64 = host.samples.iter().sum();
            eprintln!("replay: rounds={} mismatched={} status={}", host.samples.len(), mismatches, status);
        }
        2 => {
            let warm_up = host.warm_up.min(host.samples.len());
            report("in-process cycle (clock, round with one inbound Echo, take_sent, encode, clock)", &mut host.samples[warm_up..]);
        }
        _ => {}
    }
    status.min(255) as u8
}
