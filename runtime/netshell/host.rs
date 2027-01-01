//! 接続と子プロセスを持つ殻の外部の Rust(docs/phase5a.md §11)。Rattle の `main`(`src/main.rt`)
//! から呼ばれる。
//!
//! このファイルは rustc がコンパイルする。Rattle は検査しない。Rattle の側には、外部の関数ごとに
//! 公理が1つ増える。どの関数にも契約は書いていないので、公理は「型に合う値を返す」と
//! 「プロセスを終了させない」だけである。
//!
//! スレッド。標準入力の枠を読むスレッド、接続を読むスレッド(接続ごとに1つ)、子プロセスの標準
//! 出力を読むスレッドと標準入力に書くスレッド(子プロセスごとに1つずつ)。読んだものは、どれも
//! 上限のある1つのチャネル(`sync_channel`、既定の上限 1,024、`UAR_CHANNEL` で変えられる)に入れ、
//! Rattle の main が `wait` で受け取る。Rattle のコードを呼ぶのは主スレッドだけである(設計書
//! §6.6)。チャネルが満杯なら、入れるスレッドは空くまで待つ。接続を読むスレッドが待てば、その
//! 接続からは読まないので、相手は TCP の窓が埋まったところで送れなくなる(流入元を止める)。
//! 捨てるものは無い。
//!
//! 起動のしかた。
//!
//!   uar_netshell                 接続、子プロセス、標準入力の枠を入力として、ラウンドを続ける
//!   uar_netshell replay FILE     入力ログ FILE を再生し、出力がログと同じかを確かめる
//!   uar_netshell port            ポート形態: 標準入力からラウンドの入力を受け、出力を返す
//!   uar_netshell probe           接続を1度だけ開き(TLS ならハンドシェイクを1度)、結果を報告する
//!   uar_netshell script          refine/ の筋書きのラウンドを行い、その出力を書く
//!
//! 環境変数。
//!
//!   UAR_LINK        接続先。`tls://HOST:PORT` か `tcp://HOST:PORT`
//!   UAR_LINK_CA     TLS で信頼する認証局の証明書(DER)のパス。`webpki` なら、クレート
//!                   webpki-roots が持つ公開の認証局(Mozilla の一覧)を信頼する
//!   UAR_CHILD       子プロセスのコマンド(空白で分ける)
//!   UAR_TRACE=1     観測イベントも標準出力に出す
//!   UAR_LOG=FILE    入力ログを FILE に書く
//!   UAR_CHANNEL     チャネルの上限(既定 1,024)
//!   UAR_HANDOFF=1   入力が読まれてから `wait` が返すまでの時間を測り、終わりに報告する
//!   UAR_PANIC       試験用。`main` なら主スレッドの `wait` が、`thread` なら標準入力を読む
//!                   スレッドが、本体 [0x7E] の枠を受けたときにパニックする

use std::fs::File;
use std::io::{BufReader, BufWriter, Read, Write};
use std::net::{Shutdown, TcpStream, ToSocketAddrs};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::mpsc::{Receiver, RecvTimeoutError, SyncSender, TrySendError, sync_channel};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

/// 入力の出どころ。`wait` は、本体の前にこの1バイトを置く。
const FROM_INPUT: u8 = 0;
const FROM_STATUS: u8 = 1;
const FROM_LINK: u8 = 2;
const FROM_CHILD: u8 = 3;

/// `wait` の答え。0 は期限まで何も来なかったこと。
const CLOSED: u64 = u64::MAX;
const TOO_LONG: u64 = u64::MAX - 1;

/// 接続と子プロセスの状態のコード(`status`)。0 は開いたこと。
const UP: u64 = 0;
const PEER_CLOSED: u64 = 1;
const CANNOT_OPEN: u64 = 2;
const HANDSHAKE: u64 = 3;
const READ_ERROR: u64 = 4;
const BAD_FRAME: u64 = 5;
const KILLED: u64 = 15;
const EXITED: u64 = 16;

/// 1つの枠の本体の上限。
const FRAME_MAX: usize = 4096;

enum Item {
    Frame(Vec<u8>, Instant),
    Closed,
}

/// いま開いている接続。`stream` は停止のための写しで、読むスレッドが接続の後に入れる。
struct Link {
    generation: u64,
    stream: Arc<Mutex<Option<TcpStream>>>,
}

/// いま動いている子プロセス。
struct Proc {
    generation: u64,
    child: Arc<Mutex<Child>>,
    input: SyncSender<Vec<u8>>,
}

pub struct Host {
    origin: Instant,
    mode: u8,
    inputs: Option<Receiver<Item>>,
    to_main: Option<SyncSender<Item>>,
    link: Option<Link>,
    proc_: Option<Proc>,
    log: Option<BufWriter<File>>,
    replay: Option<BufReader<File>>,
    samples: Vec<u64>,
    handoff: Option<Vec<u64>>,
    panic_main: bool,
    opened: u64,
    spawned: u64,
    refused_puts: u64,
}

impl Drop for Host {
    fn drop(&mut self) {
        stop_child(self);
    }
}

fn read_frame(input: &mut impl Read) -> Option<Vec<u8>> {
    let mut header = [0u8; 4];
    input.read_exact(&mut header).ok()?;
    let size = u32::from_be_bytes(header) as usize;
    if size > FRAME_MAX {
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

fn status_body(w: u64, g: u64, code: u64) -> Vec<u8> {
    let mut body = vec![FROM_STATUS];
    body.extend_from_slice(&w.to_be_bytes());
    body.extend_from_slice(&g.to_be_bytes());
    body.extend_from_slice(&code.to_be_bytes());
    body
}

fn send(to_main: &SyncSender<Item>, body: Vec<u8>) -> bool {
    to_main.send(Item::Frame(body, Instant::now())).is_ok()
}

fn env_is(name: &str, value: &str) -> bool {
    std::env::var(name).map(|it| it == value).unwrap_or(false)
}

/// 起動の引数と環境変数を読み、標準入力のスレッドを起こす。モードは、下位4ビットが種類(0 実行、
/// 1 再生、2 ポート形態、3 接続の確認、4 筋書き、15 誤り)、0x10 が観測イベントを出すこと、0x20 が
/// 入力ログを書くことである。
pub fn open() -> Host {
    // どのスレッドのパニックも、プロセスごと止める(docs/phase5a.md §11.7)。既定では、主スレッド
    // 以外のパニックはそのスレッドだけを終わらせ、主スレッドは入力の来ないまま待ち続ける(試験で
    // 確かめた)。止めれば、監督(systemd など)が起こし直せる。子プロセスは、標準入力が閉じて終わる。
    let report = std::panic::take_hook();
    std::panic::set_hook(Box::new(move |info| {
        report(info);
        std::process::abort();
    }));
    let words: Vec<String> = std::env::args().collect();
    let capacity = std::env::var("UAR_CHANNEL").ok().and_then(|it| it.parse().ok()).unwrap_or(1024usize).max(1);
    let mut host = Host {
        origin: Instant::now(),
        mode: 0,
        inputs: None,
        to_main: None,
        link: None,
        proc_: None,
        log: None,
        replay: None,
        samples: Vec::new(),
        handoff: if env_is("UAR_HANDOFF", "1") { Some(Vec::new()) } else { None },
        panic_main: env_is("UAR_PANIC", "main"),
        opened: 0,
        spawned: 0,
        refused_puts: 0,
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
    if env_is("UAR_TRACE", "1") {
        host.mode |= 0x10;
    }
    if let Ok(path) = std::env::var("UAR_LOG") {
        match File::create(path) {
            Ok(file) => {
                host.log = Some(BufWriter::new(file));
                host.mode |= 0x20;
            }
            Err(_) => host.mode = 15,
        }
    }
    let (to_main, inputs) = sync_channel::<Item>(capacity);
    let from_input = to_main.clone();
    let panic_thread = env_is("UAR_PANIC", "thread");
    std::thread::Builder::new()
        .name("uar-input".into())
        .spawn(move || {
            let mut input = std::io::stdin().lock();
            while let Some(body) = read_frame(&mut input) {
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
    host.inputs = Some(inputs);
    host.to_main = Some(to_main);
    host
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
            Some(body) => Item::Frame(body, Instant::now()),
            None => Item::Closed,
        }
    } else {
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

// ── 接続 ────────────────────────────────────────────────────────────────────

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

/// 接続を読む。開けたら状態 0 を、終われば状態のコードを、その世代へ送る。読んだ枠は、どれも
/// 読みの本体として送る(満杯なら待つ)。
fn run_link(target: String, authority: String, w: u64, g: u64, to_main: SyncSender<Item>, slot: Arc<Mutex<Option<TcpStream>>>) {
    let report = |code: u64| send(&to_main, status_body(w, g, code));
    let (secure, address) = if let Some(rest) = target.strip_prefix("tls://") {
        (true, rest.to_string())
    } else if let Some(rest) = target.strip_prefix("tcp://") {
        (false, rest.to_string())
    } else {
        report(CANNOT_OPEN);
        return;
    };
    let host_name = address.rsplit_once(':').map(|(h, _)| h.to_string()).unwrap_or_default();
    let Some(socket) = address.to_socket_addrs().ok().and_then(|mut it| it.next()) else {
        report(CANNOT_OPEN);
        return;
    };
    let Ok(stream) = TcpStream::connect_timeout(&socket, Duration::from_secs(5)) else {
        report(CANNOT_OPEN);
        return;
    };
    let _ = stream.set_nodelay(true);
    if let Ok(copy) = stream.try_clone() {
        if let Ok(mut it) = slot.lock() {
            *it = Some(copy);
        }
    }
    if !secure {
        report(UP);
        let mut stream = stream;
        read_link(&mut stream, &to_main, &report);
        return;
    }
    let Some(config) = tls_config(&authority) else {
        report(HANDSHAKE);
        return;
    };
    let Ok(name) = rustls::pki_types::ServerName::try_from(host_name) else {
        report(HANDSHAKE);
        return;
    };
    let Ok(connection) = rustls::ClientConnection::new(config, name) else {
        report(HANDSHAKE);
        return;
    };
    let mut tls = rustls::StreamOwned::new(connection, stream);
    while tls.conn.is_handshaking() {
        if let Err(error) = tls.conn.complete_io(&mut tls.sock) {
            eprintln!("uar_netshell: the TLS handshake of ({w}, {g}) failed: {error}");
            report(HANDSHAKE);
            return;
        }
    }
    report(UP);
    read_link(&mut tls, &to_main, &report);
}

fn read_link(input: &mut impl Read, to_main: &SyncSender<Item>, report: &dyn Fn(u64) -> bool) {
    loop {
        let mut header = [0u8; 4];
        match input.read_exact(&mut header) {
            Ok(()) => {}
            Err(error) if error.kind() == std::io::ErrorKind::UnexpectedEof => {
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
        if !send(to_main, tagged(FROM_LINK, &body)) {
            return;
        }
    }
}

fn stop_link(host: &mut Host) {
    if let Some(link) = host.link.take() {
        if let Ok(mut it) = link.stream.lock() {
            if let Some(stream) = it.take() {
                let _ = stream.shutdown(Shutdown::Both);
            }
        }
    }
}

// ── 子プロセス ──────────────────────────────────────────────────────────────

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
    let spawned = Command::new(program)
        .args(words)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit())
        .spawn();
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
    let spawned = std::thread::Builder::new()
        .name("uar-child-out".into())
        .spawn(move || {
            if !send(&to_main, status_body(w, g, UP)) {
                return;
            }
            while let Some(body) = read_frame(&mut stdout) {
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
    std::thread::Builder::new().name("uar-status".into()).spawn(move || {
        send(&to_main, body);
    }).is_ok()
}

// ── 効果 ────────────────────────────────────────────────────────────────────

/// 効果「開く」: 種類 0 なら接続を、1 なら子プロセスを、世代 `g` のために開く。前のものがあれば、
/// 先に閉じる。結果は、状態としてその世代へ届く。
pub fn start(host: &mut Host, kind: u64, w: u64, g: u64) -> bool {
    if kind == 0 {
        stop_link(host);
        let Some(to_main) = host.to_main.clone() else { return false };
        let target = std::env::var("UAR_LINK").unwrap_or_default();
        let authority = std::env::var("UAR_LINK_CA").unwrap_or_default();
        let slot = Arc::new(Mutex::new(None));
        let for_thread = Arc::clone(&slot);
        host.opened += 1;
        let spawned = std::thread::Builder::new()
            .name("uar-link".into())
            .spawn(move || run_link(target, authority, w, g, to_main, for_thread));
        host.link = Some(Link { generation: g, stream: slot });
        spawned.is_ok()
    } else if kind == 1 {
        stop_child(host);
        run_child(host, w, g)
    } else {
        false
    }
}

/// 子プロセスに本体を1つ渡す(指示と取り消し)。子プロセスが無いか、渡す待ち行列(256)が満杯なら偽。
pub fn put(host: &mut Host, kind: u64, body: &[u8]) -> bool {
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
    if kind == 0 && host.link.as_ref().is_some_and(|it| it.generation == g) {
        stop_link(host);
    } else if kind == 1 && host.proc_.as_ref().is_some_and(|it| it.generation == g) {
        stop_child(host);
    }
}

/// 入力ログに本体を1つ足す。`end` なら、ファイルへ書き出す(ラウンドの終わり)。
pub fn record(host: &mut Host, body: &[u8], end: bool) -> bool {
    match host.log.as_mut() {
        Some(log) => write_frame(log, body) && (!end || log.flush().is_ok()),
        None => true,
    }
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

/// 終わりの処理。子プロセスを止め、ログを書き出し、報告を標準エラーに書く。`status` を終了コード
/// にする。`rounds` と `dropped` は、行ったラウンドの数と、アダプタが捨てた入力の数である。
pub fn finish(host: &mut Host, status: u64, rounds: u64, dropped: u64) -> u8 {
    stop_child(host);
    stop_link(host);
    if let Some(log) = host.log.as_mut() {
        let _ = log.flush();
    }
    let _ = std::io::stdout().flush();
    match host.mode & 0x0F {
        1 => {
            let mismatches: u64 = host.samples.iter().sum();
            eprintln!("replay: rounds={} mismatched={} status={}", host.samples.len(), mismatches, status);
        }
        _ => eprintln!(
            "netshell: status={status} rounds={rounds} dropped={dropped} opened={} spawned={} refused_puts={}",
            host.opened, host.spawned, host.refused_puts
        ),
    }
    if let Some(mut handoff) = host.handoff.take() {
        report("hand-off (an input read by a thread, to wait returning it)", &mut handoff);
    }
    status.min(255) as u8
}
