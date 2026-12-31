//! Phase 0 の項目10 の追試: Rust で書いたネットワークの部分。Rattle の `main` から呼ばれる。
//!
//! TLS の上の WebSocket のクライアントである。`open` が接続し、スレッドを1つ起こす。その
//! スレッドが tokio のランタイムを持ち、届いたメッセージをチャネルに入れ、`give` が渡した応答を
//! 送る。`take` は主スレッドで次のメッセージを待つ。
//!
//! 接続先と信頼する証明書は環境変数から読む。
//!
//!   UAR_PORTNET_URL   接続先。例: wss://127.0.0.1:4433/
//!   UAR_PORTNET_CA    信頼する認証局の証明書(DER)のパス
//!
//! このファイルは rustc がコンパイルする。Rattle は検査しない。

use futures_util::{SinkExt, StreamExt};
use std::sync::mpsc::{self, Receiver};
use std::sync::{Arc, Mutex, OnceLock};
use tokio::sync::mpsc::{UnboundedSender, unbounded_channel};
use tokio_tungstenite::Connector;
use tokio_tungstenite::tungstenite::Message;

struct Link {
    inbound: Mutex<Receiver<Vec<u8>>>,
    outbound: UnboundedSender<Vec<u8>>,
}

static LINK: OnceLock<Link> = OnceLock::new();

fn config(authority: &str) -> Option<rustls::ClientConfig> {
    let certificate = std::fs::read(authority).ok()?;
    let mut roots = rustls::RootCertStore::empty();
    roots.add(rustls::pki_types::CertificateDer::from(certificate)).ok()?;
    let provider = Arc::new(rustls::crypto::ring::default_provider());
    let builder = rustls::ClientConfig::builder_with_provider(provider)
        .with_safe_default_protocol_versions()
        .ok()?;
    Some(builder.with_root_certificates(roots).with_no_client_auth())
}

/// 接続し、読み書きのスレッドを起こす。接続できなければ false。
pub fn open() -> bool {
    let (Ok(url), Ok(authority)) = (std::env::var("UAR_PORTNET_URL"), std::env::var("UAR_PORTNET_CA")) else {
        return false;
    };
    let Some(config) = config(&authority) else {
        return false;
    };
    let (to_main, inbound) = mpsc::channel::<Vec<u8>>();
    let (outbound, mut from_main) = unbounded_channel::<Vec<u8>>();
    let (opened, wait) = mpsc::channel::<bool>();
    let spawned = std::thread::Builder::new().name("uar-portnet".into()).spawn(move || {
        let Ok(runtime) = tokio::runtime::Builder::new_current_thread().enable_all().build() else {
            let _ = opened.send(false);
            return;
        };
        runtime.block_on(async move {
            let connector = Connector::Rustls(Arc::new(config));
            let connected =
                tokio_tungstenite::connect_async_tls_with_config(url.as_str(), None, true, Some(connector)).await;
            let Ok((socket, _)) = connected else {
                let _ = opened.send(false);
                return;
            };
            let _ = opened.send(true);
            let (mut sink, mut stream) = socket.split();
            let writer = tokio::spawn(async move {
                while let Some(reply) = from_main.recv().await {
                    if sink.send(Message::binary(reply)).await.is_err() {
                        break;
                    }
                }
            });
            while let Some(Ok(message)) = stream.next().await {
                match message {
                    Message::Binary(data) => {
                        if to_main.send(data.to_vec()).is_err() {
                            break;
                        }
                    }
                    Message::Close(_) => break,
                    _ => {}
                }
            }
            drop(to_main);
            writer.abort();
        });
    });
    if spawned.is_err() || wait.recv() != Ok(true) {
        return false;
    }
    LINK.set(Link { inbound: Mutex::new(inbound), outbound }).is_ok()
}

/// 次のメッセージを待ち、バッファに写す。接続が閉じていれば 0、写せば 1、長さがバッファと
/// 違えば 2。
pub fn take(buffer: &mut [u8]) -> u8 {
    let Some(link) = LINK.get() else {
        return 0;
    };
    let Ok(inbound) = link.inbound.lock() else {
        return 0;
    };
    match inbound.recv() {
        Err(_) => 0,
        Ok(data) if data.len() == buffer.len() => {
            buffer.copy_from_slice(&data);
            1
        }
        Ok(_) => 2,
    }
}

/// 応答を送る側のスレッドに渡す。渡せなければ false。
pub fn give(reply: &[u8]) -> bool {
    LINK.get().is_some_and(|link| link.outbound.send(reply.to_vec()).is_ok())
}
