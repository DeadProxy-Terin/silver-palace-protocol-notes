# Silver Palace (Global v1.0.1.1) — Pre-Launch Network Recon, Protocol Flow & Technical Notes

During pre-launch waiting for **Silver Palace** Global Launch (`2026-12-14 03:00 UTC` / `10:00 WIB`), I ran a passive network & client-artifact inspection on Linux to see whether server opening status could be monitored externally without spamming manual login attempts. well.. just to kill some time. (obviously unemployed.(and excited about this game!))

Below is a full write-up of the environment, methodology, discovered endpoints, protocol behavior, anomalies, and open technical questions.

---

## 1. Test Environment

- **OS / Shell:** Arch Linux (`zsh`)
- **Runner:** Nadare (Flatpak `io.github.frostlinuxdev.Nadare`) using `Proton-CachyOS-latest`
- **Client Version:** `1.0.1.1` (UE5 Shipping build)
- **Launcher Version:** `1.2.8.2345` (`SilverPalaceLauncherGlobal.exe`, template `template_v2_8_v20261211001_1797043291824`)
- **Tools Used:** `tcpdump`, `openssl`, `curl`, `mitmproxy`, Python `mmap` string scanner (ASCII + UTF-16LE), local log inspection (`netsilver_*.log`, `SilverPalaceLauncherGlobal` AppData)
- **Safety Constraint:** Strictly passive/network-side observation only (due to active `AntiCheatExpert` telemetry). Zero game files or memory were modified.

---

## 2. Discovered Infrastructure & Endpoints

### A. Game & Directory Servers (`*.silverpalacegame.com`)

| Hostname | Observed IP(s) | Port / Proto | Observed Behavior |
| :--- | :--- | :--- | :--- |
| `pd-release-os-globalurlsvr.silverpalacegame.com` | `43.152.118.61`, `43.152.118.171` (rotating) | `443` HTTPS (`HTTP/1.1`) | Hit at boot before Title Screen. Blocking/TLS failure triggers `Error Code: -21001 (Failed to retrieve game configuration)`. Returns Nginx `404` on `/`. |
| `pd-release-asia-dir.silverpalacegame.com` | `43.164.102.26`, `43.164.102.46` | `443` HTTPS (`HTTP/1.1`) | Asia Directory Server. Hit when clicking *Tap to Start*. Returns Nginx `404` on `/`. |
| `pd-release-asia-gatesvr01.silverpalacegame.com` | `43.164.102.149` | `30011`, `30048` TCP+UDP | Asia Gate node 01. Already `OPEN` pre-launch; accepts encrypted handshake then kicks client. |
| `pd-release-asia-gatesvr02.silverpalacegame.com` | `43.164.102.170` | `30045` TCP+UDP | Asia Gate node 02. Same behavior. |
| `pd-release-asia-gatesvr03.silverpalacegame.com` | `43.164.102.206` | `30032` TCP+UDP | Asia Gate node 03. Same behavior. |
| `sppkgprod.silverpalacegame.com` | CloudFront (`SIN2-P11`) | `443` HTTPS | Amazon S3 (`ap-northeast-1`), returns `403` on `/`. Package/patch CDN. |

### B. Launcher, Auth & Parent-Company (`Happy Elements / Elementa`) Services

| Hostname | Observed IP(s) | Server / Response | Notes |
| :--- | :--- | :--- | :--- |
| `launch-server-ob.silverpalacegame.com` | `47.245.156.124`, `47.236.184.54` (rotating) | Spring Boot / Jetty (`JSESSIONID`) | `/` returns `200 success` (7 bytes). API routes under `/api/v2/launch/*` protected by `LysCrypto`. |
| `launch-server-ob.elementagames.com` | — | `200 success` | Failover/secondary launch host (`launch_domain_state.json`). |
| `login.elementagames.com` | `45.192.11.162` | `200 success` on `/` | Account SDK `/v3`. |
| `p7m2vn8h.elementagames.com` | EdgeOne / COS | `403` (`tencent-cos`) on `/` | Serves launcher manifest/localization/banner bundles under `/lch/...`. |
| `a3f9k2xq.leyuansu.com` | — | CDN | Parent company CDN (`leyuansu` = *Le Yuan Su* / Happy Elements) under `/lch/...`. |
| `dyconfigsg.happyelements.com` | `43.164.118.223` | `nginx/1.17.7` (`200 success`) | Dynamic config endpoint hit at game launch. |
| `client-support.happyelements.com` | `43.156.104.23` | `443` HTTPS | Customer support SDK hit at launch. |
| `dp-collect.elementagames.com` | `43.152.119.90`, `43.152.118.125` | `443` HTTPS | Telemetry collection. |
| `log.elementagames.com` | `43.164.118.233` | `443` HTTPS | `/crash/crashreport/v2`, `/logservice/v4`. |
| `43.152.118.209` (no SNI) | `43.152.118.209` | `443` HTTPS | Returns K8s Ingress fake cert (`O=Acme Co, CN=ingress.local`). |
| `down.anticheatexpert.com` / `dumpintl.anticheatexpert.com` | `23.45.155.50/51`, `162.62.220.210` | `80` / `443` | AntiCheatExpert (ACE). |

---

## 3. Exact Connection Timeline on "Tap to Start" (`netsilver` + `tcpdump`)

Cross-referencing `tcpdump` packet timestamps with UE5's internal network log (`Saved/Logs/netsilver_20261214.log`) reveals a **hybrid TCP + UDP (`AES-256-GCM` / `libsodium`)** transport flow:

```text
01:41:18.787  TCP:443  -> 43.152.118.209 (K8s Ingress / global/SDK pre-check)
01:41:19.497  TCP:443  -> pd-release-asia-dir.silverpalacegame.com (43.164.102.46)
01:41:19.838  TCP:30011 -> pd-release-asia-gatesvr01.silverpalacegame.com (43.164.102.149)
01:41:19.973  [SilverNetPlugin] tcp handshake v2 start (hasToken:0, timeoutSec:20)
01:41:20.075  [SilverNetPlugin] OnPktServerHello ok (connid:..., udpPort:30011, connType:1)
01:41:20.104  [SilverSocketWorker] gate tcp keys installed
01:41:20.212  [SilverNetPlugin] OnPktServerFinished (reconnect:0)
01:41:20.246  [SilverConnection] udp first heartbeat requested for implicit register
01:41:20.255  [SilverSocketWorker] gate udp channel installed
01:41:20.262  TCP:443  -> pd-release-asia-dir.silverpalacegame.com (43.164.102.26)  <-- 7ms after UDP channel!
01:41:20.496  [SilverSocketWorker] Worker thread exiting, LoopCount=21
```

Each subsequent click round-robins/selects across `gatesvr01` (`:30011` / `:30048`), `gatesvr02` (`:30045`), or `gatesvr03` (`:30032`). Every time, the cryptographic handshake succeeds completely, the UDP channel is installed, and ~240–300ms later the worker exits (`LoopCount=21`), displaying the popup: *"Dear Detective, you have arrived ahead of..."*.

---

## 4. Launcher API & `LysCrypto` Findings

Inspecting `SilverPalaceLauncherGlobal.exe`, `launchbase_dynamic.dll`, and `libDownloader.dll` uncovered the launcher's REST endpoints and crypto layer:

- **Launcher endpoints (`launch-server-ob.silverpalacegame.com`):**
  - `/api/v2/launch/checkUpdate`
  - `/api/v2/launch/getGameDataV7`
  - `/api/v2/launch/getLaunchChangelog`
  - `/api/v2/launch/getMainPackageManifestV7`
  - `/api/v2/localization/getCurrentVersion`
  - `/api/v2/template/getCurrentVersionV2`
  - `/api/cdn/auth/getSignedUrl`
  - `/api/v3/fetchCurrentToken`, `/api/v3/safeLogin`, `/api/v3/passport/identity-token/issue`, `/api/v3/risk/checkAccount`, `/api/v3/risk/bindDevice`
- **Live probe on `/api/v2/launch/checkUpdate`:**
  - `GET` -> `{"code":1,"message":"Request method 'GET' is not supported"}`
  - `POST {}` -> `{"code":6,"message":"Request header is required: Lys-Service"}`
- **Crypto strings (`[LysCrypto]`):**
  - Headers: `Lys-Service`, `Lys-Client-Pub`, `Lys-Sign`, `Lys-Timestamp`, `Lys-Nonce`, `Lys-IdentityToken`
  - Errors: `[LysCrypto] DecryptResponse failed`, `response missing Lys-Sign, skip verify`
- **Failover state (`launch_domain_state.json`):**
  - `{"active":"primary","stickyUntilMs":0}`

---

## 5. Notable Observations & Quirks

1. **Both HTTP Endpoints & `.pak` Configs Are Locked Down:**
   - Even `pakchunk0-BaseTableData-WindowsClient.pak` (410 KB) and `pakchunk0_ScriptRelease-WindowsClient.pak` (19 MB) contain no plaintext URLs (encrypted/compressed).
   - Under `mitmproxy`, **every** TLS endpoint hit by the UE5 binary (`globalurlsvr`, `dyconfigsg`, `dp-collect`, `client-support`, `events.appsflyer.com`) aborted with `tlsv1 alert unknown ca`, even after adding the proxy CA via Wine `inetcpl.cpl` and setting `SSL_CERT_FILE` / `CURL_CA_BUNDLE`.
2. **Funny Dev Typo in `app.conf.dat`:**
   - The game install path key is literally named `"SilverPalacerPath"` (`[{"SilverPalacerPath":".../SilverPalaceGamesGlobal/Silver Palace"},...]`).
3. **Leftover / Internal Strings in Global Binary:**
   - Scanning UTF-16LE + ASCII strings in `Binaries/Win64/*.exe` showed `WhiteServerList` / `whiteServerList`, `SilverPalaceGameTW`, and `GrpcLb` (`third_party/openssl/boringssl/src/crypto/x509/by_dir.cc`).
4. **TCP Port Monitoring Alone Isn't Enough for Launch Detection:**
   - Because `gatesvr01/02/03` already accept TCP+UDP handshakes pre-launch, monitoring TCP `OPEN` alone won't tell you when servers go live—unless ops bounce/restart the gate nodes right before opening (`OPEN -> CLOSED -> OPEN`) or `dir-server` toggles an unauthenticated route.

---

## 6. Open Technical Questions (Curiosity / Research)

1. **Why does the client complete a full `AES-256-GCM` TCP+UDP gate handshake before getting kicked (`LoopCount=21`)?**
   - If `pd-release-asia-dir` already knows the region is in pre-launch/maintenance, why let un-whitelisted clients proceed to `gatesvr` and establish a `connid` + UDP channel at all? Does `dir-server` return an open/maintenance flag that is bypassed/ignored client-side, or is the open-time / `WhiteServerList` check strictly enforced inside `gatesvr` after receiving the first encrypted login packet?
2. **What is that second `pd-release-asia-dir` call 7ms *after* `gate udp channel installed`?**
   - Notice `01:41:20.255` (`gate udp channel installed`) followed almost immediately at `01:41:20.262` by a fresh TLS connection to `43.164.102.26` (`pd-release-asia-dir`). Is the client fetching the localized maintenance popup text (`"arrived ahead of..."`) dynamically after `gatesvr` returns an error code, reporting connection telemetry, or querying a fallback node?
3. **Where does UE5's `GrpcLb` + `boringssl` fit alongside `SilverNetPlugin` (`libsodium`)?**
   - Is `gRPC` actively used in production for `dir-server` / cross-zone / matchmaking RPCs, or is it just an unused third-party plugin artifact (e.g., from telemetry/SDK)?
4. **How is UE5 validating TLS certificates in `SilverPalaceClient-Win64-Shipping.exe`?**
   - Given that `events.appsflyer.com` and `dyconfigsg.happyelements.com` failed alongside `globalurlsvr` when tested under Proton with `SSL_CERT_FILE` and Windows cert store imports, is UE5's `FSslCertificateManager` exclusively reading an embedded `cacert.pem` packed inside `.pak`, or is `Crypt32` behavior differing under Wine/Proton (`inetcpl.cpl` writing to `HKCU` while UE5 checks `HKLM`)?
5. **Has anyone reversed `LysCrypto` in `launchbase_dynamic.dll` yet?**
   - Specifically, how `Lys-Client-Pub` + `Lys-Sign` are generated and what `Lys-Service` identifier string the launcher expects—which would allow clean querying of `/api/v2/launch/getGameDataV7` and `/api/v2/launch/checkUpdate` for automated patch/manifest tracking without running the Windows launcher.
6. **How is initial player UID assigned at launch?**
   - Does `gatesvr01`/`02`/`03` assign UIDs sequentially on first `scene-server` character creation, per-gate-shard, or are UIDs pre-derived from Elementa SDK `/v3` account IDs / region prefixes?

---

## See More Of My Search And Questions:
[LINUX_RX580_COMPABILITY](./LINUX_RX580_COMPATIBILITY.md)
