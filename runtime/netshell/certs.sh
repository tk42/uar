#!/bin/bash
# 127.0.0.1 の試験に使う証明書を作る(spike/rattle/portnet/certs.sh と同じ。docs/phase5a.md §11)。
#
#   certs.sh DIR
#
# DIR に、認証局 ca.der、それが署名したサーバの証明書 leaf.der と鍵 leaf.key.der、サーバの
# 証明書に署名していない別の認証局 other.der を置く。PEM の leaf.pem と leaf.key も残す(Python の
# サーバが使う)。有効期間は2日。鍵は DIR の外に出さない。
set -euo pipefail

dir=$1
mkdir -p "$dir"
cd "$dir"

authority() {
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
    -keyout "$1.key" -out "$1.pem" -days 2 -subj "/CN=uar test $1" 2> /dev/null
  openssl x509 -in "$1.pem" -outform der -out "$1.der"
}

authority ca
authority other
openssl req -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
  -keyout leaf.key -out leaf.csr -subj "/CN=localhost" 2> /dev/null
printf 'subjectAltName=DNS:localhost,IP:127.0.0.1\nbasicConstraints=CA:FALSE\n' > leaf.ext
openssl x509 -req -in leaf.csr -CA ca.pem -CAkey ca.key -CAcreateserial \
  -out leaf.pem -days 2 -extfile leaf.ext 2> /dev/null
openssl x509 -in leaf.pem -outform der -out leaf.der
openssl pkcs8 -topk8 -nocrypt -in leaf.key -outform der -out leaf.key.der
ls "$PWD"
