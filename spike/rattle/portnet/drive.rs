//! Phase 0 の項目10 の追試: `uar_portnet` の相手になるサーバ。
//!
//!   drive BINARY CERTS [ROUNDS]
//!
//! 127.0.0.1 の空いているポートで TLS の上の WebSocket を待ち、BINARY を子プロセスとして起動
//! する。子プロセスがつないできたら、要求を送り、応答を確かめ、往復の時間を測る。CERTS は
//! `certs.sh` が作ったディレクトリである。すべての確認が通れば、終了コードは 0。
//!
//! 測るのは境界だけである。1往復は、9バイトの要求を送ってから13バイトの応答を読み終える
//! までで、子プロセスの中の2回のスレッドの受け渡し(読むスレッドから `main`、`main` から
//! 送るスレッド)を含む。

use rustls::pki_types::{CertificateDer, PrivateKeyDer, PrivatePkcs8KeyDer};
use std::fmt::Debug;
use std::net::{TcpListener, TcpStream};
use std::process::{Child, Command};
use std::sync::Arc;
use std::time::{Duration, Instant};
use tungstenite::{Message, WebSocket};

const INJECT: u8 = 1;
const TICK: u8 = 2;
const DRAIN: u8 = 3;
const ROUND: u8 = 4;
const CAPACITY: u64 = 16;

type Secure = rustls::StreamOwned<rustls::ServerConnection, TcpStream>;

fn check<T: PartialEq + Debug>(name: &str, got: T, want: T) {
    if got != want {
        println!("FAIL {name}: got {got:?}, want {want:?}");
        std::process::exit(1);
    }
    println!("ok   {name}: {got:?}");
}

fn server(certs: &str) -> Arc<rustls::ServerConfig> {
    let certificate = CertificateDer::from(std::fs::read(format!("{certs}/leaf.der")).expect("leaf.der"));
    let key = std::fs::read(format!("{certs}/leaf.key.der")).expect("leaf.key.der");
    let key = PrivateKeyDer::from(PrivatePkcs8KeyDer::from(key));
    let provider = Arc::new(rustls::crypto::ring::default_provider());
    let config = rustls::ServerConfig::builder_with_provider(provider)
        .with_safe_default_protocol_versions()
        .expect("protocol versions")
        .with_no_client_auth()
        .with_single_cert(vec![certificate], key)
        .expect("certificate and key");
    Arc::new(config)
}

/// 子プロセスを起動し、つないできた TCP の接続を TLS で包む。
fn launch(binary: &str, config: &Arc<rustls::ServerConfig>, authority: &str) -> (Secure, Child) {
    let listener = TcpListener::bind("127.0.0.1:0").expect("bind");
    let port = listener.local_addr().expect("address").port();
    let mut child = Command::new(binary)
        .env("UAR_PORTNET_URL", format!("wss://127.0.0.1:{port}/"))
        .env("UAR_PORTNET_CA", authority)
        .spawn()
        .expect("spawn");
    // 子プロセスがつながずに終わった場合に、待ち続けない。
    listener.set_nonblocking(true).expect("nonblocking");
    let stream = loop {
        match listener.accept() {
            Ok((stream, _)) => break stream,
            Err(error) if error.kind() == std::io::ErrorKind::WouldBlock => {
                if let Some(status) = child.try_wait().expect("wait") {
                    println!("FAIL the child ended before it connected: {status}");
                    std::process::exit(1);
                }
                std::thread::sleep(Duration::from_millis(1));
            }
            Err(error) => panic!("accept: {error}"),
        }
    };
    stream.set_nonblocking(false).expect("blocking");
    stream.set_nodelay(true).expect("nodelay");
    let session = rustls::ServerConnection::new(config.clone()).expect("session");
    (rustls::StreamOwned::new(session, stream), child)
}

fn status(mut child: Child) -> Option<i32> {
    for _ in 0..1000 {
        if let Some(status) = child.try_wait().expect("wait") {
            return status.code();
        }
        std::thread::sleep(Duration::from_millis(10));
    }
    let _ = child.kill();
    None
}

struct Peer {
    socket: WebSocket<Secure>,
    child: Child,
}

impl Peer {
    fn open(binary: &str, config: &Arc<rustls::ServerConfig>, certs: &str) -> Peer {
        let (stream, child) = launch(binary, config, &format!("{certs}/ca.der"));
        let socket = tungstenite::accept(stream).expect("handshake");
        Peer { socket, child }
    }

    fn send(&mut self, data: Vec<u8>) {
        self.socket.send(Message::binary(data)).expect("send");
    }

    fn receive(&mut self) -> (u8, u64) {
        loop {
            if let Message::Binary(data) = self.socket.read().expect("read") {
                assert_eq!(data.len(), 13);
                assert_eq!(&data[..4], &[0, 0, 0, 9]);
                return (data[4], u64::from_be_bytes(data[5..13].try_into().expect("eight bytes")));
            }
        }
    }

    fn call(&mut self, operation: u8, value: u64) -> (u8, u64) {
        let mut request = vec![operation];
        request.extend_from_slice(&value.to_be_bytes());
        self.send(request);
        self.receive()
    }

    /// TLS の版と暗号スイート。握手が済んでいなければ空。
    fn secured(&self) -> String {
        let session = &self.socket.get_ref().conn;
        match (session.protocol_version(), session.negotiated_cipher_suite()) {
            (Some(version), Some(suite)) => format!("{version:?} {:?}", suite.suite()),
            _ => String::new(),
        }
    }

    /// 子プロセスのスレッドの名前。
    fn threads(&self) -> Vec<String> {
        let tasks = std::fs::read_dir(format!("/proc/{}/task", self.child.id())).expect("task");
        let mut names: Vec<String> = tasks
            .filter_map(|task| std::fs::read_to_string(task.ok()?.path().join("comm")).ok())
            .map(|name| name.trim().to_string())
            .collect();
        names.sort();
        names
    }

    /// 接続を閉じ、子プロセスの終了コードを返す。
    fn close(mut self) -> Option<i32> {
        let _ = self.socket.close(None);
        while self.socket.read().is_ok() {}
        status(self.child)
    }

    /// 接続を閉じずに、子プロセスの終了コードを待つ。
    fn left(self) -> Option<i32> {
        status(self.child)
    }
}

fn behaviour(binary: &str, config: &Arc<rustls::ServerConfig>, certs: &str) {
    let mut peer = Peer::open(binary, config, certs);
    check("drain when empty", peer.call(DRAIN, 0), (1, 0));
    check("tick when idle", peer.call(TICK, 0), (1, 0));
    check("inject 5", peer.call(INJECT, 5), (0, 0));
    check("inject 6", peer.call(INJECT, 6), (0, 0));
    check("drain before a tick", peer.call(DRAIN, 0), (1, 0));
    check("tick", peer.call(TICK, 0), (0, 0));
    check("drain gives the oldest", peer.call(DRAIN, 0), (0, 5));
    check("tick", peer.call(TICK, 0), (0, 0));
    check("drain gives the next", peer.call(DRAIN, 0), (0, 6));
    let accepted: Vec<u8> = (0..=CAPACITY).map(|i| peer.call(INJECT, 100 + i).0).collect();
    let mut all_but_last = vec![0u8; CAPACITY as usize];
    all_but_last.push(1);
    check("inject until full", accepted, all_but_last.clone());
    let moved: Vec<u8> = (0..=CAPACITY).map(|_| peer.call(TICK, 0).0).collect();
    check("tick until idle", moved, all_but_last);
    let drained: Vec<(u8, u64)> = (0..=CAPACITY).map(|_| peer.call(DRAIN, 0)).collect();
    let mut in_order: Vec<(u8, u64)> = (0..CAPACITY).map(|i| (0, 100 + i)).collect();
    in_order.push((1, 0));
    check("drain in order", drained, in_order);
    check("round", peer.call(ROUND, u64::MAX), (0, u64::MAX));
    check("unknown operation", peer.call(9, 1), (255, 0));
    println!("note the connection is secured with {}", peer.secured());
    check("threads of the child", peer.threads(), vec!["uar-portnet".to_string(), "uar_portnet".to_string()]);
    check("exit status when the connection closes", peer.close(), Some(0));

    let mut peer = Peer::open(binary, config, certs);
    peer.send(vec![0u8; 10]);
    check("exit status for a message of another length", peer.left(), Some(2));

    // サーバの証明書に署名していない認証局だけを信頼させる。TLS の握手が失敗するはずである。
    let (stream, child) = launch(binary, config, &format!("{certs}/other.der"));
    check("handshake under another authority fails", tungstenite::accept(stream).is_err(), true);
    check("exit status when the server is not trusted", status(child), Some(5));
}

fn report(name: &str, mut samples: Vec<u64>) {
    samples.sort_unstable();
    let count = samples.len();
    let at = |per_mille: usize| samples[(count * per_mille / 1000).min(count - 1)] as f64 / 1000.0;
    let mean = samples.iter().sum::<u64>() as f64 / count as f64 / 1000.0;
    println!(
        "{name}: n={count} median={:.1}us p99={:.1}us p99.9={:.1}us max={:.1}us mean={mean:.1}us",
        at(500),
        at(990),
        at(999),
        samples[count - 1] as f64 / 1000.0,
    );
}

fn latency(binary: &str, config: &Arc<rustls::ServerConfig>, certs: &str, rounds: u64) {
    let mut peer = Peer::open(binary, config, certs);
    for i in 0..1000 {
        peer.call(ROUND, i);
    }

    let mut one = Vec::with_capacity(rounds as usize);
    for i in 0..rounds {
        let start = Instant::now();
        let reply = peer.call(ROUND, i);
        one.push(start.elapsed().as_nanos() as u64);
        if reply != (0, i) {
            println!("FAIL round {i}: {reply:?}");
            std::process::exit(1);
        }
    }
    report("one message (inject, tick, drain)", one);

    let mut three = Vec::with_capacity(rounds as usize);
    for i in 0..rounds {
        let start = Instant::now();
        let replies = (peer.call(INJECT, i), peer.call(TICK, 0), peer.call(DRAIN, 0));
        three.push(start.elapsed().as_nanos() as u64);
        if replies != ((0, 0), (0, 0), (0, i)) {
            println!("FAIL three messages {i}: {replies:?}");
            std::process::exit(1);
        }
    }
    report("three messages (inject; tick; drain)", three);
    check("exit status after the measurement", peer.close(), Some(0));
}

fn main() {
    let arguments: Vec<String> = std::env::args().collect();
    if arguments.len() < 3 {
        eprintln!("usage: drive BINARY CERTS [ROUNDS]");
        std::process::exit(2);
    }
    let rounds = arguments.get(3).map_or(100_000, |it| it.parse().expect("ROUNDS"));
    let config = server(&arguments[2]);
    behaviour(&arguments[1], &config, &arguments[2]);
    latency(&arguments[1], &config, &arguments[2], rounds);
}
