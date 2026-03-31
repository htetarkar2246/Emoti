# Termux TLS Relay Setup (Android -> Backend)

This guide configures encrypted camera streaming from Android to backend using:

- IP Webcam (camera source)
- Termux Python relay (TLS 1.3)
- Backend secure stream proxy

## 1) Install on Android

Install:

- IP Webcam
- Termux
- Termux:Boot

In Termux:

```bash
pkg update -y
pkg install -y python openssl termux-api
pip install aiohttp
```

Disable battery optimization for Termux and IP Webcam.

## 2) Copy relay files into Termux home

Copy from this repo:

- `termux/relay.py` -> `$HOME/emoti/relay.py`
- `termux/start_relay.sh` -> `$HOME/emoti/start_relay.sh`
- `termux/generate_cert.sh` -> `$HOME/emoti/generate_cert.sh`
- `termux/boot/start_relay_boot.sh` -> `$HOME/.termux/boot/start_relay_boot.sh`

Make scripts executable:

```bash
mkdir -p "$HOME/emoti" "$HOME/.termux/boot"
chmod +x "$HOME/emoti/start_relay.sh" "$HOME/emoti/generate_cert.sh" "$HOME/.termux/boot/start_relay_boot.sh"
```

## 3) Start IP Webcam

In IP Webcam app:

- set username/password
- start server
- note local source URL (example `http://127.0.0.1:8080/video` in phone context)

## 4) Generate TLS cert on Android

Get Android/Tailscale IP and generate cert with SAN IP:

```bash
IP=100.101.102.103
bash "$HOME/emoti/generate_cert.sh" "$HOME/emoti/certs" "$IP"
```

This creates:

- `$HOME/emoti/certs/relay.crt`
- `$HOME/emoti/certs/relay.key`

## 5) Start relay with watchdog

```bash
export IPWEBCAM_URL="http://127.0.0.1:8080/video"
export IPWEBCAM_USER="your_ipcam_user"
export IPWEBCAM_PASS="your_ipcam_pass"
export RELAY_PORT="9443"
export RELAY_CERT_PATH="$HOME/emoti/certs/relay.crt"
export RELAY_KEY_PATH="$HOME/emoti/certs/relay.key"
bash "$HOME/emoti/start_relay.sh"
```

Health check from another device:

```bash
curl -k https://<PHONE_IP>:9443/health
```

## 6) Configure backend trust

Copy `relay.crt` from Android to backend machine (safe channel).

Set in `backend/.env`:

```env
STREAM_SOURCE_URL=https://<PHONE_IP>:9443/video
STREAM_SOURCE_USERNAME=
STREAM_SOURCE_PASSWORD=
STREAM_SOURCE_VERIFY_TLS=true
STREAM_SOURCE_CA_CERT_PATH=D:/Emoti/certs/relay.crt
STREAM_ENFORCE_PRIVATE_SOURCE=true
STREAM_ALLOWED_SOURCE_NETS=100.64.0.0/10,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16
STREAM_DISABLE_ACCESS_TOKEN_QUERY=true
```

Restart backend after env changes.

## 7) Auto start after reboot

Termux:Boot executes scripts under `$HOME/.termux/boot`.
With `start_relay_boot.sh` in place, relay starts after Android reboot.

## 8) Troubleshooting

- If stream is offline:
  - ensure IP Webcam is running and reachable in phone
  - check `$HOME/emoti/logs/relay.log`
  - verify backend can reach `https://<PHONE_IP>:9443/health`
- If TLS fails:
  - regenerate cert using current phone IP
  - replace backend CA cert file with new `relay.crt`
- If relay dies:
  - `start_relay.sh` watchdog should restart automatically
  - keep battery optimization disabled for Termux/IP Webcam
