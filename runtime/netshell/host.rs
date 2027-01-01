//! 接続と子プロセスを持つ殻の外部の Rust(docs/phase5a.md §11、§16)。Rattle の `main` から呼ばれる。
//! 2つの実行ファイルが使う: `uar_netshell`(`src/main.rt`。WebSocket と HTTP のサンプル `uar_feed`)
//! と `uar_netshell_sensors`(`sensors/src/main.rt`。設計書 §12.2.1 のサンプル `uar_sensors`)。
//!
//! このファイルは rustc がコンパイルする。Rattle は検査しない。Rattle の側には、外部の関数ごとに
//! 公理が1つ増える。どの関数にも契約は書いていないので、公理は「型に合う値を返す」と
//! 「プロセスを終了させない」だけである。
//!
//! スレッド。標準入力の枠を読むスレッド、接続を読み書きするスレッド(接続ごとに1つ)、HTTP の要求
//! ごとに1つ、子プロセスの標準出力を読むスレッドと標準入力に書くスレッド。読んだものは、どれも
//! 上限のある1つのチャネル(`sync_channel`、既定の上限 1,024、`UAR_CHANNEL` で変えられる)に入れ、
//! Rattle の main が `wait` で受け取る。Rattle のコードを呼ぶのは主スレッドだけである(設計書
//! §6.6)。チャネルが満杯なら、入れるスレッドは空くまで待つ。捨てるものは無い。
//!
//! 起動のしかた。
//!
//!   uar_netshell                 接続、HTTP、標準入力の枠を入力として、ラウンドを続ける
//!   uar_netshell replay FILE     入力ログ FILE を再生し、出力がログと同じかを確かめる
//!   uar_netshell port            ポート形態: 標準入力からラウンドの入力を受け、出力を返す
//!   uar_netshell probe           接続を1度だけ開き(TLS ならハンドシェイクを1度)、結果を報告する
//!   uar_netshell script          refine/ の筋書きのラウンドを行い、その出力を書く(sensors だけ)
//!
//! 環境変数。
//!
//!   UAR_LINK        接続先。`ws://HOST:PORT/PATH`、`wss://HOST:PORT/PATH`(WebSocket)、
//!                   `tcp://HOST:PORT`、`tls://HOST:PORT`(長さ付きの枠)
//!   UAR_LINK_CA     TLS で信頼する認証局の証明書(DER)のパス。`webpki` なら、クレート
//!                   webpki-roots が持つ公開の認証局(Mozilla の一覧)を信頼する
//!   UAR_WS_MAX      WebSocket のメッセージの上限(バイト。既定 65,536、上限も 65,536)
//!   UAR_HTTP        HTTP の要求の宛先。`http://HOST:PORT` か `https://HOST:PORT`
//!   UAR_HTTP_CA     HTTPS で信頼する認証局(UAR_LINK_CA と同じ形)
//!   UAR_HTTP_TIMEOUT_MS  HTTP の1つの要求の読み書きの上限(既定 10,000)。資源を守るためのもので、
//!                   答えを待つ期限はコアが決める
//!   UAR_SEED        揺らぎの種(無ければ /dev/urandom から読む)
//!   UAR_CHILD       子プロセスのコマンド(空白で分ける。sensors だけ)
//!   UAR_TRACE=1     観測イベントも標準出力に出す
//!   UAR_LOG=FILE    入力ログを FILE に書く。FILE がすでにあって空でなければ、落ちた後の復旧から
//!                   始める(uar_netshell。uar_netshell_sensors は 64 で終わる)
//!   UAR_SYNC        入力ログを永続にする方法: none(既定。write(2) で OS に渡すだけ)、data
//!                   (fdatasync)、full(fsync)。ほかの値なら 64 で終わる
//!   UAR_SYNC_INTERVAL_MS  none のとき、別のスレッドがログを fdatasync する間隔(既定 1,000。0 なら
//!                   行わない)
//!   UAR_STOP_GRACE_MS  止める合図の後、主スレッドが終わるのを待つ上限(既定 5,000。0 なら上限なし)。
//!                   過ぎるか2つ目の合図が来れば、ログを fdatasync して 65 で終わる
//!   UAR_CHANNEL     チャネルの上限(既定 1,024)
//!   UAR_HANDOFF=1   入力が読まれてから `wait` が返すまでの時間を測り、終わりに報告する
//!   UAR_PANIC       試験用。`main` なら主スレッドの `wait` が、`thread` なら標準入力を読む
//!                   スレッドが、本体 [0x7E] の枠を受けたときにパニックする
//!   UAR_CRASH       試験用。`EVENT:K` の K 回目の EVENT で、自分に SIGKILL を送る(`EVENT:K:SIG`
//!                   なら、シグナル SIG を送って続ける)。EVENT は
//!                   `before-request-sync`、`after-request-sync`(K 番目の HTTP の要求を渡す
//!                   ラウンドの、永続にする前と後)、`after-request`(K 番目の要求を書き終えた後)、
//!                   `at-response`(K 番目の答えを `wait` が受け取った時、ログに書く前)、
//!                   `after-response-sync`(K 番目の答えのラウンドを永続にした後)
//!
//! 止める合図(SIGTERM、SIGINT、SIGHUP、SIGQUIT、SIGPWR、SIGXCPU)は、どのスレッドでも受けないように
//! 塞ぎ、1つのスレッドが `sigwait` で受ける(docs/phase5a.md §17)。受けたら、新しい入力を取らず、
//! いまのラウンドを終えて、ログを fdatasync し、WebSocket に閉じる枠(1001)を送り、接続、子プロセス、
//! HTTP の要求を閉じて、128 + シグナルの番号で終わる。パニックのフックも、abort の前にログを
//! fdatasync する。

use std::collections::HashMap;
use std::fs::{File, OpenOptions};
use std::io::{BufReader, BufWriter, ErrorKind, Read, Seek, SeekFrom, Write};
use std::net::{Shutdown, TcpStream, ToSocketAddrs};
use std::os::fd::AsRawFd;
use std::os::unix::net::UnixStream;
use std::os::unix::process::CommandExt;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicI32, AtomicU64, AtomicU8, Ordering};
use std::sync::mpsc::{Receiver, RecvTimeoutError, SyncSender, TrySendError, sync_channel};
use std::sync::{Arc, Mutex, OnceLock};
use std::time::{Duration, Instant};

/// 入力の出どころ。`wait` は、本体の前にこの1バイトを置く。
const FROM_INPUT: u8 = 0;
const FROM_STATUS: u8 = 1;
const FROM_LINK: u8 = 2;
const FROM_CHILD: u8 = 3;
const FROM_PONG: u8 = 4;
const FROM_HTTP: u8 = 5;

/// `wait` の答え。0 は期限まで何も来なかったこと。
const CLOSED: u64 = u64::MAX;
const TOO_LONG: u64 = u64::MAX - 1;

/// 接続、子プロセス、HTTP の状態のコード。0 は開いたこと。
const UP: u64 = 0;
const PEER_CLOSED: u64 = 1;
const CANNOT_OPEN: u64 = 2;
const HANDSHAKE: u64 = 3;
const READ_ERROR: u64 = 4;
const BAD_FRAME: u64 = 5;
const WS_REFUSED: u64 = 6;
const PROTOCOL: u64 = 9;
const BAD_REQUEST: u64 = 10;
const BUSY: u64 = 11;
const KILLED: u64 = 15;
const EXITED: u64 = 16;

/// 長さ付きの枠の本体の上限(tcp://、tls://、子プロセス)。
const FRAME_MAX: usize = 4096;

/// WebSocket のメッセージと、HTTP の答え(頭と本体)の上限。Rattle の main の読みのバッファ
/// (65,600 バイト)に、出どころと識別子を付けて入る大きさである。
const WS_MAX: usize = 65536;
const HTTP_MAX: usize = 65536;

/// 同時に動く HTTP の要求の上限。越えれば、渡さずに、届かなかった(コード 11)と答える。
const REQUESTS_MAX: usize = 64;

#[repr(C)]
struct PollFd {
    fd: i32,
    events: i16,
    revents: i16,
}

const POLLIN: i16 = 0x1;
const POLLOUT: i16 = 0x4;

unsafe extern "C" {
    fn kill(pid: i32, signal: i32) -> i32;
    fn poll(fds: *mut PollFd, nfds: u64, timeout: i32) -> i32;
    fn sigemptyset(set: *mut SigSet) -> i32;
    fn sigaddset(set: *mut SigSet, signal: i32) -> i32;
    fn pthread_sigmask(how: i32, set: *const SigSet, old: *mut SigSet) -> i32;
    fn sigwait(set: *const SigSet, signal: *mut i32) -> i32;
    fn sigtimedwait(set: *const SigSet, info: *mut u8, timeout: *const TimeSpec) -> i32;
    fn _exit(status: i32) -> !;
}

/// glibc の `sigset_t`(x86-64 の Linux で 1,024 ビット)。中身は `sigemptyset` と `sigaddset` だけが触る。
#[repr(C)]
#[derive(Clone, Copy)]
struct SigSet {
    bits: [u64; 16],
}

#[repr(C)]
struct TimeSpec {
    seconds: i64,
    nanoseconds: i64,
}

const SIG_BLOCK: i32 = 0;
const SIG_UNBLOCK: i32 = 1;

/// 止める合図の集まり。
fn stop_set() -> SigSet {
    let mut set = SigSet { bits: [0; 16] };
    unsafe {
        sigemptyset(&mut set);
        for signal in STOP_SIGNALS {
            sigaddset(&mut set, signal);
        }
    }
    set
}

/// 止める合図: SIGHUP、SIGINT、SIGQUIT、SIGTERM、SIGXCPU、SIGPWR(x86-64 の Linux の番号)。
const STOP_SIGNALS: [i32; 6] = [1, 2, 3, 15, 24, 30];

/// 猶予のうちに主スレッドが終わらないか、2つ目の合図が来たときの終了コード。
const FORCED: i32 = 65;

/// 終わるときに、WebSocket の閉じる枠が書かれるのを待つ上限。
const CLOSE_WAIT: Duration = Duration::from_millis(250);

enum Item {
    Frame(Vec<u8>, Instant),
    Closed,
}

/// 接続へ渡すもの。`Close` は、殻が終わるときの閉じる枠(1001、going away)。
enum LinkCmd {
    Text(Vec<u8>),
    Binary(Vec<u8>),
    Ping(u64),
    Close,
}

/// いま開いている接続。`stream` は停止のための写しで、スレッドが接続の後に入れる。WebSocket なら、
/// `cmds` と `wake` で、送るものを接続のスレッドに渡す。
struct Link {
    generation: u64,
    stream: Arc<Mutex<Option<TcpStream>>>,
    alive: Arc<AtomicBool>,
    ended: Arc<AtomicBool>,
    cmds: Option<SyncSender<LinkCmd>>,
    wake: Option<UnixStream>,
}

/// いま動いている子プロセス。
struct Proc {
    generation: u64,
    child: Arc<Mutex<Child>>,
    input: SyncSender<Vec<u8>>,
}

/// 実行中の HTTP の要求。
struct Req {
    stream: Arc<Mutex<Option<TcpStream>>>,
    cancelled: Arc<AtomicBool>,
    done: Arc<AtomicBool>,
}

/// 入力ログを永続にする方法。
#[derive(Clone, Copy, PartialEq)]
enum Durability {
    None,
    Data,
    Full,
}

fn durability() -> Option<Durability> {
    match std::env::var("UAR_SYNC").as_deref() {
        Err(_) | Ok("none") => Some(Durability::None),
        Ok("data") => Some(Durability::Data),
        Ok("full") => Some(Durability::Full),
        Ok(_) => None,
    }
}

// ── 止める合図とログの書き出し(主スレッドの外から触るもの) ──────────────────────

/// 止める合図のシグナルの番号。0 なら来ていない。
static STOP: AtomicI32 = AtomicI32::new(0);
/// 主スレッドの `wait` を起こすための、チャネルの送り手。
static WAKE: Mutex<Option<SyncSender<Item>>> = Mutex::new(None);
/// 入力ログの写し(同じファイルの別の記述子)。背後の同期、合図のスレッド、パニックのフックが使う。
static LOG_COPY: OnceLock<File> = OnceLock::new();
/// 入力ログを OS に渡した回数と、背後の同期が済ませた回数。
static FLUSHES: AtomicU64 = AtomicU64::new(0);
static BACKGROUND_SYNCS: AtomicU64 = AtomicU64::new(0);
/// `full` なら 2(fsync)。ほかは fdatasync。
static FULL_SYNC: AtomicU8 = AtomicU8::new(0);

/// 入力ログの写しを永続にする(主スレッドの外から)。ログが無ければ真。
fn sync_copy() -> bool {
    match LOG_COPY.get() {
        Some(file) => {
            if FULL_SYNC.load(Ordering::SeqCst) == 2 { file.sync_all().is_ok() } else { file.sync_data().is_ok() }
        }
        None => true,
    }
}

/// 止める合図を、どのスレッドでも受けないように塞ぎ、1つのスレッドが `sigwait` で受ける。ハンドラは
/// 置かないので、シグナルの文脈で動くコードは無い。主スレッドの `open` で、ほかのスレッドを起こす前に
/// 呼ぶ(後で起こすスレッドは、塞いだ集まりを受け継ぐ)。塞ぎは exec をまたいで子プロセスにも
/// 受け継がれる(Rust の `Command` は解かない。VM で確かめた)ので、`run_child` が exec の前に解く。
///
/// 1つ目の合図で `STOP` を立て、主スレッドの `wait` を起こす(チャネルが満杯なら起こさない。その
/// とき主スレッドは待っていないので、次の `wait` で `STOP` を見る)。猶予 `grace` が過ぎるか、
/// 2つ目の合図が来れば、ログを永続にして `FORCED` で終わる。
fn watch_signals(grace: Option<Duration>) {
    let set = stop_set();
    unsafe {
        pthread_sigmask(SIG_BLOCK, &set, std::ptr::null_mut());
    }
    std::thread::Builder::new()
        .name("uar-signals".into())
        .spawn(move || {
            let mut signal: i32 = 0;
            if unsafe { sigwait(&set, &mut signal) } != 0 {
                return;
            }
            STOP.store(signal, Ordering::SeqCst);
            if let Ok(wake) = WAKE.lock() {
                if let Some(to_main) = wake.as_ref() {
                    let _ = to_main.try_send(Item::Closed);
                }
            }
            let second = match grace {
                Some(grace) => {
                    let timeout = TimeSpec { seconds: grace.as_secs() as i64, nanoseconds: grace.subsec_nanos() as i64 };
                    unsafe { sigtimedwait(&set, std::ptr::null_mut(), &timeout) }
                }
                None => {
                    let mut again: i32 = 0;
                    unsafe { sigwait(&set, &mut again) };
                    again
                }
            };
            let synced = sync_copy();
            let why = if second > 0 { format!("a second signal {second}") } else { "the grace period ended".to_string() };
            eprintln!("uar_netshell: stop forced by {why} after signal {signal}; input log synced: {synced}; exit {FORCED}");
            unsafe { _exit(FORCED) }
        })
        .expect("a thread for the signals");
}

/// `UAR_SYNC=none` のとき、`interval` ごとに入力ログを fdatasync するスレッド。前の回から OS に
/// 渡したものが無ければ、何もしない。主スレッドを待たせない(別の記述子で、ロックを共有しない)。
fn start_background_sync(interval: Duration) {
    if interval.is_zero() || LOG_COPY.get().is_none() {
        return;
    }
    std::thread::Builder::new()
        .name("uar-log-sync".into())
        .spawn(move || {
            let mut done = 0;
            loop {
                std::thread::sleep(interval);
                let now = FLUSHES.load(Ordering::SeqCst);
                if now != done && sync_copy() {
                    done = now;
                    BACKGROUND_SYNCS.fetch_add(1, Ordering::SeqCst);
                }
            }
        })
        .expect("a thread for the log sync");
}

/// 入力ログの、まだ OS に渡していないものを `write(2)` で渡す。
fn flush_log(log: &mut BufWriter<File>) -> bool {
    if log.buffer().is_empty() {
        return true;
    }
    let ok = log.flush().is_ok();
    FLUSHES.fetch_add(1, Ordering::SeqCst);
    ok
}

/// 外界へ何かを渡す前に呼ぶ。入力ログのうち殻のバッファにあるものを、先に OS に渡す。これで、
/// 外界へ渡したものより前のログは、どの時点でもプロセスの外(OS のキャッシュ)にある。
fn log_before_handing_out(host: &mut Host) -> bool {
    match host.log.as_mut() {
        Some(log) => flush_log(log),
        None => true,
    }
}

/// 試験のために、自分に SIGKILL を送る時。
#[derive(Clone, Copy, PartialEq)]
enum Crash {
    BeforeRequestSync,
    AfterRequestSync,
    AfterRequest,
    AtResponse,
    AfterResponseSync,
}

pub struct Host {
    origin: Instant,
    mode: u8,
    inputs: Option<Receiver<Item>>,
    to_main: Option<SyncSender<Item>>,
    capacity: usize,
    link: Option<Link>,
    proc_: Option<Proc>,
    requests: HashMap<(u64, u64, u64), Req>,
    log: Option<BufWriter<File>>,
    log_path: Option<String>,
    sync: Durability,
    interval: Duration,
    syncs: Vec<u64>,
    replay: Option<BufReader<File>>,
    samples: Vec<u64>,
    handoff: Option<Vec<u64>>,
    panic_main: bool,
    crash: Option<(Crash, u64, i32)>,
    requests_synced: u64,
    responses_synced: u64,
    responses_seen: u64,
    written: Arc<AtomicU64>,
    opened: u64,
    spawned: u64,
    refused_puts: u64,
    sent: u64,
    pinged: u64,
    asked: u64,
    aborted: u64,
}

impl Drop for Host {
    fn drop(&mut self) {
        stop_child(self);
    }
}

fn read_frame(input: &mut impl Read, limit: usize) -> Option<Vec<u8>> {
    let mut header = [0u8; 4];
    input.read_exact(&mut header).ok()?;
    let size = u32::from_be_bytes(header) as usize;
    if size > limit {
        return None;
    }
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

fn numbers(source: u8, values: &[u64]) -> Vec<u8> {
    let mut body = vec![source];
    for v in values {
        body.extend_from_slice(&v.to_be_bytes());
    }
    body
}

fn status_body(w: u64, g: u64, code: u64) -> Vec<u8> {
    numbers(FROM_STATUS, &[w, g, code])
}

fn send(to_main: &SyncSender<Item>, body: Vec<u8>) -> bool {
    to_main.send(Item::Frame(body, Instant::now())).is_ok()
}

fn env_is(name: &str, value: &str) -> bool {
    std::env::var(name).map(|it| it == value).unwrap_or(false)
}

fn env_number(name: &str, default: u64) -> u64 {
    std::env::var(name).ok().and_then(|it| it.parse().ok()).unwrap_or(default)
}

/// 試験の時 `what` を数え、`at` 回目なら自分に SIGKILL を送る。ほかのシグナルの指定なら、それを
/// 送って続ける。
fn die(signal: i32) {
    let _ = std::io::stdout().flush();
    unsafe {
        kill(std::process::id() as i32, signal);
    }
    if signal != 9 {
        return;
    }
    loop {
        std::thread::sleep(Duration::from_secs(1));
    }
}

fn crash_at(host: &Host, what: Crash, first: u64, last: u64) {
    if let Some((when, at, signal)) = host.crash {
        if when == what && first < at && at <= last {
            die(signal);
        }
    }
}

/// 標準入力を読むスレッドを起こす。
fn start_threads(host: &mut Host) {
    let (to_main, inputs) = sync_channel::<Item>(host.capacity);
    let from_input = to_main.clone();
    let panic_thread = env_is("UAR_PANIC", "thread");
    std::thread::Builder::new()
        .name("uar-input".into())
        .spawn(move || {
            let mut input = std::io::stdin().lock();
            while let Some(body) = read_frame(&mut input, FRAME_MAX) {
                if panic_thread && body == [0x7e] {
                    panic!("a panic in the thread that reads the input (UAR_PANIC=thread)");
                }
                if !send(&from_input, tagged(FROM_INPUT, &body)) {
                    return;
                }
            }
            let _ = from_input.send(Item::Closed);
        })
        .expect("a thread for the input");
    if let Ok(mut wake) = WAKE.lock() {
        *wake = Some(to_main.clone());
    }
    host.inputs = Some(inputs);
    host.to_main = Some(to_main);
}

/// 起動の引数と環境変数を読み、標準入力のスレッドを起こす。モードは、下位4ビットが種類(0 実行、
/// 1 再生、2 ポート形態、3 接続の確認、4 筋書き、5 復旧してから実行、15 誤り)、0x10 が観測
/// イベントを出すこと、0x20 が入力ログを書くことである。復旧では、スレッドは `resume` で起こす。
pub fn open() -> Host {
    // どのスレッドのパニックも、プロセスごと止める(docs/phase5a.md §11.7)。abort の前に、入力ログを
    // 永続にする(§17)。
    let report = std::panic::take_hook();
    std::panic::set_hook(Box::new(move |info| {
        report(info);
        let _ = sync_copy();
        std::process::abort();
    }));
    let sync = durability();
    let words: Vec<String> = std::env::args().collect();
    let mut host = Host {
        origin: Instant::now(),
        mode: 0,
        inputs: None,
        to_main: None,
        capacity: (env_number("UAR_CHANNEL", 1024) as usize).max(1),
        link: None,
        proc_: None,
        requests: HashMap::new(),
        log: None,
        log_path: None,
        sync: sync.unwrap_or(Durability::None),
        interval: Duration::from_millis(env_number("UAR_SYNC_INTERVAL_MS", 1000)),
        syncs: Vec::new(),
        replay: None,
        samples: Vec::new(),
        handoff: if env_is("UAR_HANDOFF", "1") { Some(Vec::new()) } else { None },
        panic_main: env_is("UAR_PANIC", "main"),
        crash: std::env::var("UAR_CRASH").ok().and_then(|it| {
            let mut parts = it.split(':');
            let what = match parts.next()? {
                "before-request-sync" => Crash::BeforeRequestSync,
                "after-request-sync" => Crash::AfterRequestSync,
                "after-request" => Crash::AfterRequest,
                "at-response" => Crash::AtResponse,
                "after-response-sync" => Crash::AfterResponseSync,
                _ => return None,
            };
            let at = parts.next()?.parse().ok()?;
            let signal = match parts.next() {
                Some(signal) => signal.parse().ok()?,
                None => 9,
            };
            Some((what, at, signal))
        }),
        requests_synced: 0,
        responses_synced: 0,
        responses_seen: 0,
        written: Arc::new(AtomicU64::new(0)),
        opened: 0,
        spawned: 0,
        refused_puts: 0,
        sent: 0,
        pinged: 0,
        asked: 0,
        aborted: 0,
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
        Some("port") => host.mode = 2,
        Some("probe") => host.mode = 3,
        Some("script") => {
            host.mode = 4;
            return host;
        }
        Some(_) => {
            host.mode = 15;
            return host;
        }
        None => {}
    }
    if host.mode == 0 {
        if sync.is_none() {
            eprintln!("uar_netshell: UAR_SYNC must be none, data or full");
            host.mode = 15;
            return host;
        }
        FULL_SYNC.store(if host.sync == Durability::Full { 2 } else { 1 }, Ordering::SeqCst);
        let grace = env_number("UAR_STOP_GRACE_MS", 5000);
        watch_signals(if grace == 0 { None } else { Some(Duration::from_millis(grace)) });
    }
    if host.mode == 0 && env_is("UAR_TRACE", "1") {
        host.mode |= 0x10;
    }
    if host.mode == 0 || host.mode == 0x10 {
        if let Ok(path) = std::env::var("UAR_LOG") {
            // すでにあって空でないログは、切り詰めずに、復旧で読む。
            let existing = std::fs::metadata(&path).map(|it| it.len() > 0).unwrap_or(false);
            if existing {
                match File::open(&path) {
                    Ok(file) => {
                        host.replay = Some(BufReader::new(file));
                        host.log_path = Some(path);
                        host.mode = (host.mode & 0xF0) | 0x20 | 5;
                    }
                    Err(_) => host.mode = 15,
                }
                return host;
            }
            match File::create(&path) {
                Ok(file) => {
                    if let Ok(copy) = file.try_clone() {
                        let _ = LOG_COPY.set(copy);
                    }
                    host.log = Some(BufWriter::new(file));
                    host.log_path = Some(path);
                    host.mode |= 0x20;
                    if host.sync == Durability::None {
                        start_background_sync(host.interval);
                    }
                }
                Err(_) => {
                    host.mode = 15;
                    return host;
                }
            }
        }
    }
    start_threads(&mut host);
    host
}

/// 復旧の終わり。入力ログを、最初の `bodies` 個の本体までに切り詰め、永続にし(`UAR_SYNC` に
/// よらない。起動のときの1度だけである)、追記で開く。再生の読み手を閉じ、標準入力のスレッドを
/// 起こす。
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
    if file.sync_all().is_err() {
        return false;
    }
    if let Ok(copy) = file.try_clone() {
        let _ = LOG_COPY.set(copy);
    }
    host.log = Some(BufWriter::new(file));
    if host.sync == Durability::None {
        start_background_sync(host.interval);
    }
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

/// 揺らぎの種。`UAR_SEED` があればその値、無ければ /dev/urandom の8バイト。コアは、これを入力として
/// 受け取り、入力ログに書く。
pub fn seed(_host: &mut Host) -> u64 {
    if let Some(it) = std::env::var("UAR_SEED").ok().and_then(|it| it.parse().ok()) {
        return it;
    }
    let mut bytes = [0u8; 8];
    match File::open("/dev/urandom").and_then(|mut f| f.read_exact(&mut bytes)) {
        Ok(()) => u64::from_be_bytes(bytes),
        Err(_) => {
            let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|it| it.as_nanos()).unwrap_or(0);
            now as u64 ^ std::process::id() as u64
        }
    }
}

/// 時計の読みが `until` になるまで、次の入力を1つ待つ。来れば、出どころの1バイトと本体を `buffer`
/// の先頭に書き、その長さを返す。来なければ 0。入力が閉じていれば、またはログが終われば
/// `u64::MAX`。`buffer` に入らなければ `u64::MAX - 1`。再生では、ログの次の本体を、待たずに返す。
pub fn wait(host: &mut Host, until: u64, buffer: &mut [u8]) -> u64 {
    let item = if let Some(replay) = host.replay.as_mut() {
        match read_frame(replay, usize::MAX) {
            Some(body) => Item::Frame(body, Instant::now()),
            None => Item::Closed,
        }
    } else {
        // 止める合図の後は、新しい入力を取らない。
        if STOP.load(Ordering::SeqCst) != 0 {
            return CLOSED;
        }
        let Some(inputs) = host.inputs.as_ref() else { return CLOSED };
        let now = clock(host);
        let timeout = Duration::from_nanos(until.saturating_sub(now));
        let got = if timeout.is_zero() {
            inputs.try_recv().map_err(|error| match error {
                std::sync::mpsc::TryRecvError::Empty => RecvTimeoutError::Timeout,
                std::sync::mpsc::TryRecvError::Disconnected => RecvTimeoutError::Disconnected,
            })
        } else {
            inputs.recv_timeout(timeout)
        };
        match got {
            Ok(item) => item,
            Err(RecvTimeoutError::Timeout) => return 0,
            Err(RecvTimeoutError::Disconnected) => Item::Closed,
        }
    };
    match item {
        Item::Closed => CLOSED,
        Item::Frame(body, made) => {
            if let Some(handoff) = host.handoff.as_mut() {
                handoff.push(made.elapsed().as_nanos().min(u64::MAX as u128) as u64);
            }
            if host.panic_main && body == [FROM_INPUT, 0x7e] {
                panic!("a panic in the main thread's wait (UAR_PANIC=main)");
            }
            if host.replay.is_none() && body.first() == Some(&FROM_HTTP) {
                host.responses_seen += 1;
                let seen = host.responses_seen;
                crash_at(host, Crash::AtResponse, seen - 1, seen);
            }
            if body.is_empty() || body.len() > buffer.len() {
                return TOO_LONG;
            }
            buffer[..body.len()].copy_from_slice(&body);
            body.len() as u64
        }
    }
}

/// 本体を1つ、長さを前に置いた枠で標準出力に書く。
pub fn emit(host: &mut Host, body: &[u8]) -> bool {
    if !log_before_handing_out(host) {
        return false;
    }
    let mut output = std::io::stdout().lock();
    write_frame(&mut output, body) && output.flush().is_ok()
}

// ── TLS ─────────────────────────────────────────────────────────────────────

fn tls_config(authority: &str) -> Option<Arc<rustls::ClientConfig>> {
    let mut roots = rustls::RootCertStore::empty();
    if authority == "webpki" {
        roots.extend(webpki_roots::TLS_SERVER_ROOTS.iter().cloned());
    } else {
        let certificate = std::fs::read(authority).ok()?;
        roots.add(rustls::pki_types::CertificateDer::from(certificate)).ok()?;
    }
    let provider = Arc::new(rustls::crypto::ring::default_provider());
    let builder = rustls::ClientConfig::builder_with_provider(provider).with_safe_default_protocol_versions().ok()?;
    Some(Arc::new(builder.with_root_certificates(roots).with_no_client_auth()))
}

/// TLS のハンドシェイクを終えた接続。失敗すれば無し。
fn tls_client(stream: TcpStream, host_name: &str, authority: &str, what: &str) -> Option<rustls::StreamOwned<rustls::ClientConnection, TcpStream>> {
    let config = tls_config(authority)?;
    let name = rustls::pki_types::ServerName::try_from(host_name.to_string()).ok()?;
    let connection = rustls::ClientConnection::new(config, name).ok()?;
    let mut tls = rustls::StreamOwned::new(connection, stream);
    while tls.conn.is_handshaking() {
        if let Err(error) = tls.conn.complete_io(&mut tls.sock) {
            eprintln!("uar_netshell: the TLS handshake of {what} failed: {error}");
            return None;
        }
    }
    Some(tls)
}

/// 宛先 `scheme://HOST:PORT/PATH` を、(安全か、HOST:PORT、HOST、PATH) にする。
fn split_target(target: &str, plain: &str, secure: &str) -> Option<(bool, String, String, String)> {
    let (is_secure, rest) = if let Some(rest) = target.strip_prefix(secure) {
        (true, rest)
    } else if let Some(rest) = target.strip_prefix(plain) {
        (false, rest)
    } else {
        return None;
    };
    let (address, path) = match rest.find('/') {
        Some(at) => (&rest[..at], &rest[at..]),
        None => (rest, "/"),
    };
    let host_name = address.rsplit_once(':').map(|(h, _)| h.to_string())?;
    Some((is_secure, address.to_string(), host_name, path.to_string()))
}

fn connect(address: &str) -> Option<TcpStream> {
    let socket = address.to_socket_addrs().ok().and_then(|mut it| it.next())?;
    let stream = TcpStream::connect_timeout(&socket, Duration::from_secs(5)).ok()?;
    let _ = stream.set_nodelay(true);
    Some(stream)
}

// ── 長さ付きの枠の接続(tcp://、tls://) ───────────────────────────────────

/// 接続を読む。開けたら状態 0 を、終われば状態のコードを、その世代へ送る。読んだ枠は、どれも
/// 読みの本体として送る(満杯なら待つ)。
fn run_framed(target: String, authority: String, w: u64, g: u64, to_main: SyncSender<Item>, slot: Arc<Mutex<Option<TcpStream>>>, alive: Arc<AtomicBool>) {
    let report = |code: u64| alive.load(Ordering::SeqCst) && send(&to_main, status_body(w, g, code));
    let Some((secure, address, host_name, _)) = split_target(&target, "tcp://", "tls://") else {
        report(CANNOT_OPEN);
        return;
    };
    let Some(stream) = connect(&address) else {
        report(CANNOT_OPEN);
        return;
    };
    if let Ok(copy) = stream.try_clone() {
        if let Ok(mut it) = slot.lock() {
            *it = Some(copy);
        }
    }
    if !secure {
        report(UP);
        let mut stream = stream;
        read_framed(&mut stream, &to_main, &report, &alive);
        return;
    }
    let Some(mut tls) = tls_client(stream, &host_name, &authority, &format!("({w}, {g})")) else {
        report(HANDSHAKE);
        return;
    };
    report(UP);
    read_framed(&mut tls, &to_main, &report, &alive);
}

fn read_framed(input: &mut impl Read, to_main: &SyncSender<Item>, report: &dyn Fn(u64) -> bool, alive: &AtomicBool) {
    loop {
        let mut header = [0u8; 4];
        match input.read_exact(&mut header) {
            Ok(()) => {}
            Err(error) if error.kind() == ErrorKind::UnexpectedEof => {
                report(PEER_CLOSED);
                return;
            }
            Err(_) => {
                report(READ_ERROR);
                return;
            }
        }
        let size = u32::from_be_bytes(header) as usize;
        if size > FRAME_MAX {
            report(BAD_FRAME);
            return;
        }
        let mut body = vec![0u8; size];
        if input.read_exact(&mut body).is_err() {
            report(READ_ERROR);
            return;
        }
        if !alive.load(Ordering::SeqCst) || !send(to_main, tagged(FROM_LINK, &body)) {
            return;
        }
    }
}

// ── WebSocket の接続(ws://、wss://) ────────────────────────────────────────

/// tungstenite の誤りを状態のコードにする。閉じる枠を受けていれば、そのコード(1000〜4999)。
fn ws_code(error: &tungstenite::Error, closed: Option<u64>) -> u64 {
    use tungstenite::Error;
    match error {
        Error::ConnectionClosed | Error::AlreadyClosed => closed.unwrap_or(PEER_CLOSED),
        Error::Capacity(_) => BAD_FRAME,
        Error::Io(e) if e.kind() == ErrorKind::UnexpectedEof => closed.unwrap_or(PEER_CLOSED),
        Error::Io(_) => closed.unwrap_or(READ_ERROR),
        Error::Tls(_) => HANDSHAKE,
        Error::Protocol(tungstenite::error::ProtocolError::ResetWithoutClosingHandshake) => closed.unwrap_or(PEER_CLOSED),
        _ => closed.unwrap_or(PROTOCOL),
    }
}

fn is_would_block(error: &tungstenite::Error) -> bool {
    matches!(error, tungstenite::Error::Io(e) if e.kind() == ErrorKind::WouldBlock || e.kind() == ErrorKind::TimedOut)
}

/// WebSocket の接続を開き、読み書きする。開けたら状態 0 を、終われば状態のコードを、その世代へ送る。
/// 読んだテキストとバイナリのメッセージは、種類(1 か 2)を前に置いて送る。相手の ping には、
/// tungstenite が自動で pong を返す(RFC 6455 §5.5.2 の「返さなければならない」)。こちらの ping は、
/// コアが求めたときだけ送り(`ping`)、その答えの pong を、番号(8バイト)の形なら、その世代へ送る。
#[allow(clippy::too_many_arguments)]
fn run_ws(
    target: String, authority: String, w: u64, g: u64, to_main: SyncSender<Item>, slot: Arc<Mutex<Option<TcpStream>>>,
    alive: Arc<AtomicBool>, cmds: Receiver<LinkCmd>, wake: UnixStream, limit: usize,
) {
    let report = |code: u64| alive.load(Ordering::SeqCst) && send(&to_main, status_body(w, g, code));
    let Some((secure, address, host_name, _)) = split_target(&target, "ws://", "wss://") else {
        report(CANNOT_OPEN);
        return;
    };
    let Some(stream) = connect(&address) else {
        report(CANNOT_OPEN);
        return;
    };
    let fd = stream.as_raw_fd();
    let control = stream.try_clone().ok();
    if let Some(copy) = control.as_ref().and_then(|it| it.try_clone().ok()) {
        if let Ok(mut it) = slot.lock() {
            *it = Some(copy);
        }
    }
    let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
    let _ = stream.set_write_timeout(Some(Duration::from_secs(5)));
    let config = tungstenite::protocol::WebSocketConfig::default()
        .max_message_size(Some(limit))
        .max_frame_size(Some(limit));
    let url = target.clone();
    let go_nonblocking = |control: &Option<TcpStream>| {
        if let Some(it) = control {
            let _ = it.set_read_timeout(None);
            let _ = it.set_nonblocking(true);
        }
    };
    if secure {
        let Some(tls) = tls_client(stream, &host_name, &authority, &format!("({w}, {g})")) else {
            report(HANDSHAKE);
            return;
        };
        match tungstenite::client::client_with_config(url.as_str(), tls, Some(config)) {
            Ok((ws, _)) => {
                report(UP);
                go_nonblocking(&control);
                ws_loop(ws, fd, w, g, &to_main, &report, &alive, &cmds, &wake);
            }
            Err(error) => {
                eprintln!("uar_netshell: the WebSocket handshake of ({w}, {g}) failed: {error}");
                report(WS_REFUSED);
            }
        }
    } else {
        match tungstenite::client::client_with_config(url.as_str(), stream, Some(config)) {
            Ok((ws, _)) => {
                report(UP);
                go_nonblocking(&control);
                ws_loop(ws, fd, w, g, &to_main, &report, &alive, &cmds, &wake);
            }
            Err(error) => {
                eprintln!("uar_netshell: the WebSocket handshake of ({w}, {g}) failed: {error}");
                report(WS_REFUSED);
            }
        }
    }
}

#[allow(clippy::too_many_arguments)]
fn ws_loop<S: Read + Write>(
    mut ws: tungstenite::WebSocket<S>, fd: i32, w: u64, g: u64, to_main: &SyncSender<Item>, report: &dyn Fn(u64) -> bool,
    alive: &AtomicBool, cmds: &Receiver<LinkCmd>, wake: &UnixStream,
) {
    use tungstenite::Message;
    let mut closed: Option<u64> = None;
    let mut want_write = false;
    let mut wake = wake;
    loop {
        // 送るもの(コアが求めたメッセージと ping)。
        loop {
            let cmd = match cmds.try_recv() {
                Ok(cmd) => cmd,
                Err(_) => break,
            };
            let message = match cmd {
                LinkCmd::Text(bytes) => match String::from_utf8(bytes) {
                    Ok(text) => Message::text(text),
                    Err(_) => continue,
                },
                LinkCmd::Binary(bytes) => Message::binary(bytes),
                LinkCmd::Ping(n) => Message::Ping(n.to_be_bytes().to_vec().into()),
                LinkCmd::Close => {
                    close_ws(&mut ws, fd);
                    return;
                }
            };
            if let Err(error) = ws.write(message) {
                if !is_would_block(&error) {
                    report(ws_code(&error, closed));
                    return;
                }
            }
        }
        // 読めるだけ読む。
        loop {
            if !alive.load(Ordering::SeqCst) {
                return;
            }
            match ws.read() {
                Ok(Message::Text(text)) => {
                    let mut body = numbers(FROM_LINK, &[w, g]);
                    body.push(1);
                    body.extend_from_slice(text.as_bytes());
                    if !send(to_main, body) {
                        return;
                    }
                }
                Ok(Message::Binary(bytes)) => {
                    let mut body = numbers(FROM_LINK, &[w, g]);
                    body.push(2);
                    body.extend_from_slice(&bytes);
                    if !send(to_main, body) {
                        return;
                    }
                }
                Ok(Message::Pong(bytes)) => {
                    if bytes.len() == 8 {
                        let mut n = [0u8; 8];
                        n.copy_from_slice(&bytes);
                        if !send(to_main, numbers(FROM_PONG, &[w, g, u64::from_be_bytes(n)])) {
                            return;
                        }
                    }
                }
                Ok(Message::Close(frame)) => {
                    closed = Some(frame.map(|it| u16::from(it.code) as u64).unwrap_or(1005));
                }
                Ok(_) => {}
                Err(error) if is_would_block(&error) => break,
                Err(error) => {
                    report(ws_code(&error, closed));
                    return;
                }
            }
        }
        // 書きかけのもの(自動の pong、閉じる枠の答えを含む)を流す。
        match ws.flush() {
            Ok(()) => want_write = false,
            Err(error) if is_would_block(&error) => want_write = true,
            Err(error) => {
                report(ws_code(&error, closed));
                return;
            }
        }
        // 接続が読めるか、送るものが来るまで待つ。
        let mut fds = [
            PollFd { fd, events: POLLIN | if want_write { POLLOUT } else { 0 }, revents: 0 },
            PollFd { fd: wake.as_raw_fd(), events: POLLIN, revents: 0 },
        ];
        unsafe {
            poll(fds.as_mut_ptr(), 2, 1000);
        }
        let mut drain = [0u8; 64];
        while let Ok(n) = wake.read(&mut drain) {
            if n == 0 {
                break;
            }
        }
    }
}

/// 殻が終わるときの閉じる枠(1001、going away)を書く。相手の答えの閉じる枠は待たない。書き切るまで
/// 待つのは `CLOSE_WAIT` まで。
fn close_ws<S: Read + Write>(ws: &mut tungstenite::WebSocket<S>, fd: i32) {
    use tungstenite::protocol::frame::{CloseFrame, coding::CloseCode};
    let frame = CloseFrame { code: CloseCode::Away, reason: "".into() };
    let end = Instant::now() + CLOSE_WAIT;
    let mut result = ws.close(Some(frame));
    loop {
        match result {
            Err(ref error) if is_would_block(error) && Instant::now() < end => {
                let mut fds = [PollFd { fd, events: POLLOUT, revents: 0 }];
                unsafe {
                    poll(fds.as_mut_ptr(), 1, 10);
                }
                result = ws.flush();
            }
            _ => return,
        }
    }
}

/// 殻が終わるとき、WebSocket の接続があれば、閉じる枠を送らせ、接続のスレッドが終わるのを
/// `CLOSE_WAIT` まで待つ。接続が無ければ無し。終わったかを返す。
fn close_link(host: &mut Host) -> Option<bool> {
    let link = host.link.as_mut()?;
    let (Some(cmds), Some(wake)) = (link.cmds.as_ref(), link.wake.as_mut()) else { return None };
    if link.ended.load(Ordering::SeqCst) || cmds.try_send(LinkCmd::Close).is_err() {
        return None;
    }
    let _ = wake.write(&[1]);
    let end = Instant::now() + CLOSE_WAIT;
    while !link.ended.load(Ordering::SeqCst) && Instant::now() < end {
        std::thread::sleep(Duration::from_millis(1));
    }
    Some(link.ended.load(Ordering::SeqCst))
}

fn stop_link(host: &mut Host) {
    if let Some(link) = host.link.take() {
        link.alive.store(false, Ordering::SeqCst);
        if let Ok(mut it) = link.stream.lock() {
            if let Some(stream) = it.take() {
                let _ = stream.shutdown(Shutdown::Both);
            }
        }
        if let Some(mut wake) = link.wake {
            let _ = wake.write(&[1]);
        }
    }
}

// ── 子プロセス(sensors) ─────────────────────────────────────────────────────

fn stop_child(host: &mut Host) {
    if let Some(proc_) = host.proc_.take() {
        if let Ok(mut child) = proc_.child.lock() {
            let _ = child.kill();
        }
    }
}

/// 子プロセスを起動する。標準出力の枠を結果の本体として送り、終われば終了コードを状態として送る。
fn run_child(host: &mut Host, w: u64, g: u64) -> bool {
    let Some(to_main) = host.to_main.clone() else { return false };
    let command = std::env::var("UAR_CHILD").unwrap_or_default();
    let mut words = command.split_whitespace();
    let Some(program) = words.next() else {
        return later(to_main, status_body(w, g, CANNOT_OPEN));
    };
    let mut command = Command::new(program);
    command.args(words).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::inherit());
    // 殻が塞いだ止める合図を、子プロセスでは解く(fork の後、exec の前。`sigprocmask` は
    // async-signal-safe で、ここではそれだけを呼ぶ)。
    let set = stop_set();
    unsafe {
        command.pre_exec(move || {
            pthread_sigmask(SIG_UNBLOCK, &set, std::ptr::null_mut());
            Ok(())
        });
    }
    let spawned = command.spawn();
    let mut child = match spawned {
        Ok(child) => child,
        Err(_) => return later(to_main, status_body(w, g, CANNOT_OPEN)),
    };
    host.spawned += 1;
    let stdin: ChildStdin = child.stdin.take().expect("the child's input");
    let mut stdout = child.stdout.take().expect("the child's output");
    let child = Arc::new(Mutex::new(child));
    let (input, requests) = sync_channel::<Vec<u8>>(256);
    std::thread::Builder::new()
        .name("uar-child-in".into())
        .spawn(move || {
            let mut stdin = stdin;
            while let Ok(body) = requests.recv() {
                if !(write_frame(&mut stdin, &body) && stdin.flush().is_ok()) {
                    return;
                }
            }
        })
        .expect("a thread for the child's input");
    let watched = Arc::clone(&child);
    let spawned = std::thread::Builder::new().name("uar-child-out".into()).spawn(move || {
        if !send(&to_main, status_body(w, g, UP)) {
            return;
        }
        while let Some(body) = read_frame(&mut stdout, FRAME_MAX) {
            if !send(&to_main, tagged(FROM_CHILD, &body)) {
                return;
            }
        }
        let code = loop {
            let polled = watched.lock().ok().and_then(|mut it| it.try_wait().ok());
            match polled {
                Some(Some(status)) => break status.code().map(|c| EXITED + c as u64).unwrap_or(KILLED),
                Some(None) => std::thread::sleep(Duration::from_millis(2)),
                None => break KILLED,
            }
        };
        send(&to_main, status_body(w, g, code));
    });
    host.proc_ = Some(Proc { generation: g, child, input });
    spawned.is_ok()
}

/// 主スレッドからはチャネルに入れない(満杯なら主スレッドが自分を待つことになる)。別のスレッドに
/// 入れさせる。
fn later(to_main: SyncSender<Item>, body: Vec<u8>) -> bool {
    std::thread::Builder::new()
        .name("uar-status".into())
        .spawn(move || {
            send(&to_main, body);
        })
        .is_ok()
}

// ── 効果 ────────────────────────────────────────────────────────────────────

/// 効果「開く」: 種類 0 なら接続を、1 なら子プロセスを、世代 `g` のために開く。前のものがあれば、
/// 先に閉じる。結果は、状態としてその世代へ届く。接続の形は `UAR_LINK` の前置きで決まる。
pub fn start(host: &mut Host, kind: u64, w: u64, g: u64) -> bool {
    if !log_before_handing_out(host) {
        return false;
    }
    if kind == 0 {
        stop_link(host);
        let Some(to_main) = host.to_main.clone() else { return false };
        let target = std::env::var("UAR_LINK").unwrap_or_default();
        let authority = std::env::var("UAR_LINK_CA").unwrap_or_default();
        let slot = Arc::new(Mutex::new(None));
        let alive = Arc::new(AtomicBool::new(true));
        let ended = Arc::new(AtomicBool::new(false));
        host.opened += 1;
        let (for_thread, live) = (Arc::clone(&slot), Arc::clone(&alive));
        if target.starts_with("ws://") || target.starts_with("wss://") {
            let (cmds, cmd_rx) = sync_channel::<LinkCmd>(256);
            let Ok((wake_tx, wake_rx)) = UnixStream::pair() else { return false };
            let _ = wake_tx.set_nonblocking(true);
            let _ = wake_rx.set_nonblocking(true);
            let limit = (env_number("UAR_WS_MAX", WS_MAX as u64) as usize).clamp(1, WS_MAX);
            let over = Arc::clone(&ended);
            let spawned = std::thread::Builder::new().name("uar-ws".into()).spawn(move || {
                run_ws(target, authority, w, g, to_main, for_thread, live, cmd_rx, wake_rx, limit);
                over.store(true, Ordering::SeqCst);
            });
            host.link = Some(Link { generation: g, stream: slot, alive, ended, cmds: Some(cmds), wake: Some(wake_tx) });
            spawned.is_ok()
        } else {
            let spawned = std::thread::Builder::new()
                .name("uar-link".into())
                .spawn(move || run_framed(target, authority, w, g, to_main, for_thread, live));
            host.link = Some(Link { generation: g, stream: slot, alive, ended, cmds: None, wake: None });
            spawned.is_ok()
        }
    } else if kind == 1 {
        stop_child(host);
        run_child(host, w, g)
    } else {
        false
    }
}

fn to_link(host: &mut Host, g: u64, cmd: LinkCmd) -> bool {
    if !log_before_handing_out(host) {
        return false;
    }
    let Some(link) = host.link.as_mut() else { return false };
    if link.generation != g {
        return false;
    }
    let (Some(cmds), Some(wake)) = (link.cmds.as_ref(), link.wake.as_mut()) else { return false };
    let ok = cmds.try_send(cmd).is_ok();
    let _ = wake.write(&[1]);
    ok
}

/// 世代 `g` の WebSocket の接続に、メッセージを1つ送る(種類 1 テキスト、2 バイナリ)。接続が無いか、
/// 別の世代のものか、送る待ち行列(256)が満杯なら偽。
pub fn send_message(host: &mut Host, g: u64, kind: u64, body: &[u8]) -> bool {
    let cmd = if kind == 1 { LinkCmd::Text(body.to_vec()) } else { LinkCmd::Binary(body.to_vec()) };
    let ok = to_link(host, g, cmd);
    if ok {
        host.sent += 1;
    }
    ok
}

/// 世代 `g` の WebSocket の接続に、番号 `n` の ping を送る。
pub fn ping(host: &mut Host, g: u64, n: u64) -> bool {
    let ok = to_link(host, g, LinkCmd::Ping(n));
    if ok {
        host.pinged += 1;
    }
    ok
}

/// 子プロセスに本体を1つ渡す(指示と取り消し)。子プロセスが無いか、渡す待ち行列(256)が満杯なら偽。
pub fn put(host: &mut Host, kind: u64, body: &[u8]) -> bool {
    if !log_before_handing_out(host) {
        return false;
    }
    let sent = match (kind, host.proc_.as_ref()) {
        (1, Some(proc_)) => match proc_.input.try_send(body.to_vec()) {
            Ok(()) => true,
            Err(TrySendError::Full(_)) | Err(TrySendError::Disconnected(_)) => false,
        },
        _ => false,
    };
    if !sent {
        host.refused_puts += 1;
    }
    sent
}

/// 世代 `g` のための接続(種類 0)か子プロセス(種類 1)が残っていれば、閉じる。
pub fn stop(host: &mut Host, kind: u64, g: u64) {
    let _ = log_before_handing_out(host);
    if kind == 0 && host.link.as_ref().is_some_and(|it| it.generation == g) {
        stop_link(host);
    } else if kind == 1 && host.proc_.as_ref().is_some_and(|it| it.generation == g) {
        stop_child(host);
    }
}

// ── HTTP ────────────────────────────────────────────────────────────────────

/// コアが作った要求(「メソッド 空白 パス LF (名前: 値 LF)* LF 本体」)を、HTTP/1.1 の要求の
/// バイト列にする。Host、Content-Length、Connection: close を足す。形が崩れているか、CR や
/// 制御文字を含めば無し。
fn http_bytes(spec: &[u8], authority: &str) -> Option<Vec<u8>> {
    let mut lines = Vec::new();
    let mut at = 0;
    let body_at = loop {
        let end = spec[at..].iter().position(|&b| b == b'\n')? + at;
        let line = &spec[at..end];
        at = end + 1;
        if line.is_empty() {
            break at;
        }
        if line.iter().any(|&b| b < 0x20 || b == 0x7f) {
            return None;
        }
        lines.push(line);
    };
    let body = &spec[body_at..];
    let first = std::str::from_utf8(lines.first()?).ok()?;
    let (method, path) = first.split_once(' ')?;
    if method.is_empty() || !method.bytes().all(|b| b.is_ascii_uppercase()) || !path.starts_with('/') || path.contains(' ') {
        return None;
    }
    let mut out = format!("{method} {path} HTTP/1.1\r\nHost: {authority}\r\n").into_bytes();
    for line in &lines[1..] {
        if !line.contains(&b':') {
            return None;
        }
        out.extend_from_slice(line);
        out.extend_from_slice(b"\r\n");
    }
    out.extend_from_slice(format!("Content-Length: {}\r\nConnection: close\r\n\r\n", body.len()).as_bytes());
    out.extend_from_slice(body);
    Some(out)
}

/// 要求を書き、答えを読む。(状態コード, 頭, 本体) か、届かなかった理由のコード。
fn http_round_trip<S: Read + Write>(stream: &mut S, request: &[u8], written: &dyn Fn()) -> Result<(u64, Vec<u8>, Vec<u8>), u64> {
    if stream.write_all(request).is_err() || stream.flush().is_err() {
        return Err(READ_ERROR);
    }
    written();
    let mut all: Vec<u8> = Vec::new();
    let mut piece = [0u8; 8192];
    let mut head_end: Option<usize> = None;
    let mut length: Option<usize> = None;
    let mut chunked = false;
    let mut status: u64 = 0;
    loop {
        if let (Some(end), Some(n)) = (head_end, length) {
            if all.len() >= end + n {
                all.truncate(end + n);
                break;
            }
        }
        let n = match stream.read(&mut piece) {
            Ok(0) => break,
            Ok(n) => n,
            Err(e) if e.kind() == ErrorKind::UnexpectedEof => break,
            Err(_) => return Err(READ_ERROR),
        };
        all.extend_from_slice(&piece[..n]);
        if all.len() > HTTP_MAX {
            return Err(BAD_FRAME);
        }
        if head_end.is_none() {
            let mut headers = [httparse::EMPTY_HEADER; 64];
            let mut response = httparse::Response::new(&mut headers);
            match response.parse(&all) {
                Ok(httparse::Status::Complete(end)) => {
                    head_end = Some(end);
                    status = response.code.unwrap_or(0) as u64;
                    for h in response.headers.iter() {
                        if h.name.eq_ignore_ascii_case("content-length") {
                            length = std::str::from_utf8(h.value).ok().and_then(|it| it.trim().parse().ok());
                        } else if h.name.eq_ignore_ascii_case("transfer-encoding") {
                            chunked = std::str::from_utf8(h.value).map(|it| it.to_ascii_lowercase().contains("chunked")).unwrap_or(false);
                        }
                    }
                    if chunked {
                        length = None;
                    }
                }
                Ok(httparse::Status::Partial) => {}
                Err(_) => return Err(PROTOCOL),
            }
        }
    }
    let Some(end) = head_end else { return Err(PROTOCOL) };
    if status == 0 {
        return Err(PROTOCOL);
    }
    let head = all[..end].to_vec();
    let raw = &all[end..];
    let body = if chunked { dechunk(raw).ok_or(PROTOCOL)? } else { raw.to_vec() };
    Ok((status, head, body))
}

/// chunked の本体を戻す。
fn dechunk(mut raw: &[u8]) -> Option<Vec<u8>> {
    let mut out = Vec::new();
    loop {
        let end = raw.windows(2).position(|it| it == b"\r\n")?;
        let size_text = std::str::from_utf8(&raw[..end]).ok()?;
        let size = usize::from_str_radix(size_text.split(';').next()?.trim(), 16).ok()?;
        raw = &raw[end + 2..];
        if size == 0 {
            return Some(out);
        }
        if raw.len() < size + 2 {
            return None;
        }
        out.extend_from_slice(&raw[..size]);
        raw = &raw[size + 2..];
    }
}

/// HTTP の答えの本体: 位置、世代、通し番号、状態コード、理由、頭の長さ、頭、本体。
fn response_body(w: u64, g: u64, s: u64, got: Result<(u64, Vec<u8>, Vec<u8>), u64>) -> Vec<u8> {
    match got {
        Ok((status, head, body)) => {
            let mut out = numbers(FROM_HTTP, &[w, g, s, status, 0, head.len() as u64]);
            out.extend_from_slice(&head);
            out.extend_from_slice(&body);
            out
        }
        Err(code) => numbers(FROM_HTTP, &[w, g, s, 0, code, 0]),
    }
}

/// 効果「HTTP の要求」: 識別子 (w, g, s) の要求を、`UAR_HTTP` の宛先へ、別のスレッドで送る。答えは、
/// その世代への結果として届く。接続は要求ごとに1つで、答えの後に閉じる(Connection: close。持続的な
/// 接続と接続の使い回しはしない)。
pub fn request(host: &mut Host, w: u64, g: u64, s: u64, spec: &[u8]) -> bool {
    if !log_before_handing_out(host) {
        return false;
    }
    let Some(to_main) = host.to_main.clone() else { return false };
    host.requests.retain(|_, it| !it.done.load(Ordering::SeqCst));
    host.asked += 1;
    let target = std::env::var("UAR_HTTP").unwrap_or_default();
    let split = split_target(&target, "http://", "https://");
    let built = split.as_ref().and_then(|(_, address, _, _)| http_bytes(spec, address));
    let failure = if split.is_none() {
        Some(CANNOT_OPEN)
    } else if built.is_none() {
        Some(BAD_REQUEST)
    } else if host.requests.len() >= REQUESTS_MAX {
        Some(BUSY)
    } else {
        None
    };
    if let Some(code) = failure {
        return later(to_main, response_body(w, g, s, Err(code)));
    }
    let (secure, address, host_name, _) = split.expect("a target");
    let bytes = built.expect("a request");
    let authority = std::env::var("UAR_HTTP_CA").unwrap_or_default();
    let timeout = Duration::from_millis(env_number("UAR_HTTP_TIMEOUT_MS", 10000).max(1));
    let slot = Arc::new(Mutex::new(None));
    let cancelled = Arc::new(AtomicBool::new(false));
    let done = Arc::new(AtomicBool::new(false));
    let (for_slot, for_cancel, for_done) = (Arc::clone(&slot), Arc::clone(&cancelled), Arc::clone(&done));
    let written = Arc::clone(&host.written);
    let crash = host.crash;
    let spawned = std::thread::Builder::new().name("uar-http".into()).spawn(move || {
        let after_write = || {
            let count = written.fetch_add(1, Ordering::SeqCst) + 1;
            if let Some((Crash::AfterRequest, at, signal)) = crash {
                if count == at {
                    die(signal);
                }
            }
        };
        let got = match connect(&address) {
            None => Err(CANNOT_OPEN),
            Some(stream) => {
                let _ = stream.set_read_timeout(Some(timeout));
                let _ = stream.set_write_timeout(Some(timeout));
                if let Ok(copy) = stream.try_clone() {
                    if let Ok(mut it) = for_slot.lock() {
                        *it = Some(copy);
                    }
                }
                if secure {
                    match tls_client(stream, &host_name, &authority, &format!("the request ({w}, {g}, {s})")) {
                        None => Err(HANDSHAKE),
                        Some(mut tls) => http_round_trip(&mut tls, &bytes, &after_write),
                    }
                } else {
                    let mut stream = stream;
                    http_round_trip(&mut stream, &bytes, &after_write)
                }
            }
        };
        for_done.store(true, Ordering::SeqCst);
        if !for_cancel.load(Ordering::SeqCst) {
            send(&to_main, response_body(w, g, s, got));
        }
    });
    host.requests.insert((w, g, s), Req { stream: slot, cancelled, done });
    spawned.is_ok()
}

/// 効果「取り消し」: 識別子 (w, g, s) の要求がまだ動いていれば、打ち切る。打ち切った要求の答えは
/// 届かない。
pub fn abort(host: &mut Host, w: u64, g: u64, s: u64) {
    let _ = log_before_handing_out(host);
    if let Some(req) = host.requests.remove(&(w, g, s)) {
        if !req.done.load(Ordering::SeqCst) {
            host.aborted += 1;
        }
        req.cancelled.store(true, Ordering::SeqCst);
        if let Ok(mut it) = req.stream.lock() {
            if let Some(stream) = it.take() {
                let _ = stream.shutdown(Shutdown::Both);
            }
        }
    }
}

// ── 入力ログ ────────────────────────────────────────────────────────────────

/// 入力ログに本体を1つ足す。`end` なら、ファイルへ書き出す(ラウンドの終わり)。
pub fn record(host: &mut Host, body: &[u8], end: bool) -> bool {
    match host.log.as_mut() {
        Some(log) => write_frame(log, body) && (!end || flush_log(log)),
        None => true,
    }
}

/// 入力ログを書き出し、`UAR_SYNC` に従って永続にする(先に書く規則、docs/phase5a.md §15.1)。
/// `requests` と `responses` は、そのラウンドが渡す HTTP の要求の数と、入力に含む答えの数で、
/// 試験のために落とす時を決めるのに使う。かかった時間を記録する。
pub fn sync(host: &mut Host, requests: u64, responses: u64) -> bool {
    let (r0, r1) = (host.requests_synced, host.requests_synced + requests);
    let (a0, a1) = (host.responses_synced, host.responses_synced + responses);
    crash_at(host, Crash::BeforeRequestSync, r0, r1);
    let start = Instant::now();
    let ok = match host.log.as_mut() {
        Some(log) => {
            flush_log(log)
                && match host.sync {
                    Durability::None => true,
                    Durability::Data => log.get_ref().sync_data().is_ok(),
                    Durability::Full => log.get_ref().sync_all().is_ok(),
                }
        }
        None => true,
    };
    host.syncs.push(start.elapsed().as_nanos() as u64);
    host.requests_synced = r1;
    host.responses_synced = a1;
    crash_at(host, Crash::AfterRequestSync, r0, r1);
    crash_at(host, Crash::AfterResponseSync, a0, a1);
    ok
}

/// 再生の1ラウンドの不一致(0 か 1)を1つ足す。
pub fn note(host: &mut Host, value: u64) {
    host.samples.push(value);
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

/// 終わりの処理。ログを書き出して永続にし(`UAR_SYNC` によらず fdatasync、`full` なら fsync)、
/// WebSocket の接続に閉じる枠を送り、子プロセスと接続を止め、動いている HTTP の要求を打ち切り、
/// 報告を標準エラーに書く。`status` を終了コードにする。止める合図で終わるなら(`status` が 0 なら)、
/// 128 + シグナルの番号にする。`rounds` と `dropped` は、行ったラウンドの数と、アダプタが捨てた入力の
/// 数である。
pub fn finish(host: &mut Host, status: u64, rounds: u64, dropped: u64) -> u8 {
    let signal = STOP.load(Ordering::SeqCst);
    let mut log_line = None;
    if let Some(log) = host.log.as_mut() {
        let written = flush_log(log);
        let synced = if host.sync == Durability::Full { log.get_ref().sync_all() } else { log.get_ref().sync_data() };
        log_line = Some(format!(
            "input log at exit: written {written}, synced ({}) {}; background syncs {}",
            if host.sync == Durability::Full { "fsync" } else { "fdatasync" },
            synced.is_ok(),
            BACKGROUND_SYNCS.load(Ordering::SeqCst),
        ));
    }
    let closed_ws = close_link(host);
    stop_child(host);
    stop_link(host);
    let keys: Vec<(u64, u64, u64)> = host.requests.keys().cloned().collect();
    for (w, g, s) in keys {
        abort(host, w, g, s);
    }
    let _ = std::io::stdout().flush();
    if let Some(line) = log_line {
        eprintln!("{line}");
    }
    if let Some(ended) = closed_ws {
        eprintln!("websocket at exit: close frame 1001 sent, connection thread ended {ended}");
    }
    if !host.syncs.is_empty() {
        let mut syncs = std::mem::take(&mut host.syncs);
        report("input log sync (flush and make durable, per round that had inputs or outputs)", &mut syncs);
    }
    match host.mode & 0x0F {
        1 => {
            let mismatches: u64 = host.samples.iter().sum();
            eprintln!("replay: rounds={} mismatched={} status={}", host.samples.len(), mismatches, status);
        }
        _ => eprintln!(
            "netshell: status={status} rounds={rounds} dropped={dropped} opened={} spawned={} refused_puts={} sent={} pinged={} requests={} aborted={}",
            host.opened, host.spawned, host.refused_puts, host.sent, host.pinged, host.asked, host.aborted
        ),
    }
    if let Some(mut handoff) = host.handoff.take() {
        report("hand-off (an input read by a thread, to wait returning it)", &mut handoff);
    }
    if signal != 0 {
        let code = if status == 0 { 128 + signal as u64 } else { status.min(255) };
        eprintln!("uar_netshell: stopped by signal {signal} (status {status}); exit {code}");
        return code as u8;
    }
    status.min(255) as u8
}
