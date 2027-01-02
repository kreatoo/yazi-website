# HTTPS and installing the web chat as an app

A browser installs a web app and runs its service worker only on a **secure
origin**: `https://...`, or `http://localhost`. `http://192.168.1.5:44174` is not
one, so on a phone or another machine the install option never appears and the
offline screen never exists. Turning HTTPS on fixes both, and it does not change
the port: the chat listener serves TLS and plain HTTP on the same socket and
redirects plain requests to `https://` (`NewSniffListener` and `HTTPSRedirect` in
`internal/webui/tls/sniff.go`).

This page covers the certificate choices, installing the app on each platform,
the offline screen, and what to check when installation is refused. The service
process itself is described in [The yazi web service](yazi-web.md).

## The five choices

Set them in the web UI under **Settings → Devices → HTTPS**, in the TUI's
`/settings` on the HTTPS row, in `config.json`'s `web` block, or through
home-manager ([Home Manager](home-manager.md)). Automatic is the default.

| Choice | `web.https` | What it does | Needs |
| --- | --- | --- | --- |
| Automatic | unset | Picks Tailscale when this machine has a tailnet DNS name and HTTPS certificates are enabled for the tailnet; otherwise Off | - |
| Off | `"off"` | Plain HTTP | - |
| Tailscale | `"tailscale"` | Fetches and renews a certificate for the machine's tailnet name from the Tailscale local API | Tailscale running, HTTPS certificates enabled |
| Certificate files | `"files"` | Serves `web.cert_file` and `web.key_file` | Two absolute paths, a readable certificate, a key only you can read |
| yazi local CA | `"local_ca"` | Makes its own CA and issues a one-year server certificate from it | Installing `ca.crt` on each device |

The empty mode is Automatic, not Off: the service resolves it at start and an
explicit mode always wins (`configuredMode` and `tailscalePass` in
`internal/webui/tls/manager.go`; `TestAutomaticHTTPSResolution`). The status line under the HTTPS row shows the
mode, the certificate's subject and expiry, or what went wrong in one line -
"Tailscale is not reachable from yazi", for example - with "Serving HTTP until
this is fixed" under it. A broken mode never takes the chat down: it keeps the
last certificate only while that certificate came from the same mode and has
not expired, and otherwise serves plain HTTP with the reason
(`TestBrokenModeFallsBackToHTTPAndSaysSo`,
`TestBrokenModeNeverServesAnotherModesCertificate`).

## Curios share the chat's certificate

A curio is served on its own port, and when the chat is HTTPS the curio is too,
with the same certificate. The panel frames the curio inside the HTTPS chat, so
an HTTP curio would be blocked as mixed content; and the token link's cookie
would not survive the redirect between two sites. This holds for every mode -
files, local CA and Tailscale - and a renewal reaches open curios without a
restart.

The chat and the curios can be different processes (`yazi-web` owns the
certificate, the daemon owns the curios), so the handoff is a file and never key
material over a socket: `web-tls/state.json` (0600, in the 0700 `web-tls`
directory) records `serving`, `cert_file` and `key_file` for the pair the chat
is serving, and the daemon reads that pair as the same user. The private key
stays in the file it was already in, and nothing is written to a log or
answered over an RPC.

An explicit `curio_tls_cert`/`curio_tls_key` wins over this. When the chat is
HTTP, curios are HTTP. When the chat is HTTPS but the pair cannot be read, the
curio falls back to HTTP and the web panel says so instead of showing an empty
frame. Turning HTTPS on or off applies to curios created afterwards: reopen an
open one.

## The app certificate

yazi Lite, the phone app, does not need HTTPS to be on. yazi has a certificate of
its own for it, and the pairing link carries that certificate's fingerprint
(`key=`). The app sends nothing, not even the one-time code, before the computer
that answers has shown the certificate with this fingerprint.

There is nothing to set up. Browsers never see this certificate, and it changes
nothing about HTTPS for them: links stay `http://` while HTTPS is off. Its key is
made once and kept in `web-tls/app.key` (0600) in the state directory, whatever
the HTTPS setting is. If you delete that file, connect your phones again. If yazi
cannot read it, the log says so, and links work as they did before, without
`at=` and `key=`.

## Automatic and Tailscale

Tailscale gives every machine a name like `box.tailnet.ts.net` and can issue a
publicly trusted certificate for it. Automatic uses that when it can:
`certsEnabled` (`internal/webui/tls/tailscale.go`) reads the Tailscale local API
and asks whether the machine's DNS name appears in `CertDomains`. yazi reaches
the local API the way the `tailscale` command does
(`internal/webui/tls/tailscale_local.go`): the tailscaled socket (`$TS_SOCKET`,
then the platform default), on macOS the Tailscale app's own local API, and
last the `tailscale` command itself.

To enable it:

1. Open the [Tailscale admin console](https://login.tailscale.com/admin/dns) →
   **DNS**.
2. Turn on **MagicDNS** if it is off.
3. Turn on **HTTPS Certificates**. Tailscale then issues certificates for your
   tailnet's `*.ts.net` names.
4. Leave `web.https` unset (Automatic) or choose Tailscale, and reopen the web
   chat at `https://<machine>.<tailnet>.ts.net:<port>`, the name the Tailscale
   certificate covers; the other device must be on your tailnet. Pairing links
   and QR codes use that name, or with your own certificate files a name from
   the certificate (this machine's hostname first). They keep the address when
   there are only wildcard names, or over SSH when several names could be meant.

The admin console's own guide is <https://tailscale.com/kb/1153/enabling-https>.
If Tailscale runs but certificates are off, Automatic stays Off and the status
line says so ("Tailscale is available but HTTPS certificates are not enabled for
this tailnet"). An explicitly chosen Tailscale records the same reason as a
status error instead, and the chat stays on HTTP either way
(`TestExplicitTailscaleWithoutCertsIsAStatusError`).

The first certificate for a machine is issued through ACME and can take a
minute or two. Until it arrives the web chat stays on plain HTTP; Settings shows
"Getting a certificate from Tailscale" and refreshes when it is ready. Later
fetches use Tailscale's cache and are quick.

The certificate is cached in `web-tls/tailscale.crt` and
`web-tls/tailscale.key`, so a restart without the network keeps serving a valid
one (`TestTailscaleCacheSurvivesRestartWithoutNetwork`). Renewal happens when
the certificate is within 14 days of expiry, checked every six hours
(`TestTailscaleCertRenewsBeforeExpiry`).

## Your own certificate files

Choose **Certificate files** and give two absolute paths:

```json
{
  "web": {
    "https": "files",
    "cert_file": "/run/secrets/yazi-web.crt",
    "key_file": "/run/secrets/yazi-web.key"
  }
}
```

The certificate may be a chain; the key must not be readable by group or other
(0600, or tighter). yazi checks that before saving the setting and again when it
loads the pair (`WebConfig.CheckFiles` in `internal/config/web.go`;
`TestFilesKeyPermissionsAreChecked`). The files are read in place, never copied,
and polled every two seconds: a renewed pair is swapped without rebinding the
listener (`TestCertFilesReloadOnChange`).

With [sops-nix](https://github.com/Mic92/sops-nix), keep the key in sops and let
sops-nix install it at activation:

```nix
sops.secrets."yazi-web-key" = { };
sops.secrets."yazi-web-cert" = { mode = "0444"; };

programs.yazi-agent.settings.web = {
  https = "files";
  cert_file = config.sops.secrets."yazi-web-cert".path;
  key_file = config.sops.secrets."yazi-web-key".path;
};
```

A file that is not decrypted yet is not a daemon failure: the web chat falls
back to HTTP and Settings shows the reason, so you can fix the secret and retry
without losing the chat.

## yazi's local CA

Choose **yazi local CA** when you have no Tailscale and no certificate of your
own. yazi creates an ECDSA P-256 CA valid for ten years and issues the chat a
one-year certificate from it (`newLocalCA` in `internal/webui/tls/localca.go`).
The CA file is `<state-dir>/web-tls/ca.crt` - the TUI's HTTPS row shows that
path. In the web UI, with **yazi local CA** chosen under **Settings → Devices**,
**Download CA** saves it, and the QR code beside it encodes the same download
link (`http://<host>:<port>/yazi-ca.crt`), so a phone can scan it instead of
copying a file. The route serves only the public certificate - never `ca.key` -
and it answers over plain HTTP too, because a device that does not trust the CA
yet cannot open the HTTPS page that would hand it over (`serveLocalCA` and
`caDownloadPath` in `internal/remoteui/localca.go`;
`TestLocalCADownloadServesTheCACertificate`).

The certificate covers `127.0.0.1`, `::1`, `localhost`, the machine's hostname,
`<hostname>.local`, every interface address, and the Tailscale DNS name when
known (`desiredSANs`; `TestLocalCASANSet`). It is re-issued when that set changes
or 30 days before expiry, checked hourly (`TestLocalCAReissuesAtThirtyDays`).
Open the page at a name the certificate covers.

Install `ca.crt` on each device:

**iOS / iPadOS**

1. Get `ca.crt` onto the device: scan the QR in Settings → Devices, tap
   **Download CA**, or AirDrop the file. If you serve it yourself, serve only
   that file - never the whole `web-tls` directory, which holds `ca.key`.
2. Tap it and allow the profile: **Settings → General → VPN & Device Management
   → yazi local CA → Install**.
3. **Settings → General → About → Certificate Trust Settings**, and turn on full
   trust for **yazi local CA**. The page is only there after the profile is
   installed, and the certificate is not trusted without this second step.
4. Open the chat in Safari and add it to the home screen (below).

**Android**

1. Scan the QR in Settings → Devices, or download `ca.crt` and copy it to the
   device.
2. **Settings → Security → Encryption & credentials → Install a certificate →
   CA certificate**, then **Install anyway** and pick the file. The path differs
   by vendor (some show **Settings → Security → Install certificate**); it is
   the user CA store you want, not the VPN or Wi-Fi one.
3. Open the chat in Chrome and install it (below).

**macOS / Windows** (optional): add `ca.crt` to the login or System keychain and
set it to "Always Trust" on macOS, or to "Trusted Root Certification Authorities"
with `certmgr.msc` on Windows.

## Installing the app

The page is a PWA: a manifest at `manifest.webmanifest` (name, `start_url` `/`,
scope `/`, standalone display, 192 and 512 icons plus a maskable one) and a
service worker that caches the app shell (`web/public/manifest.webmanifest`,
`web/src/pwa/sw.ts`). `web/index.html` carries
the Apple touch icon and the web-app meta tags.

- **iOS / iPadOS Safari**: open the page in Safari (Chrome on iOS cannot install
  it), then **Share → Add to Home Screen**.
- **Android Chrome**: open the page, tap the **⋮** menu, choose **Install app**
  (or **Add to Home screen** when the install prompt does not appear).
- **Desktop Chrome / Edge**: click the install icon in the address bar, or
  Chrome's **⋮ → Cast, save, and share → Install page as app**, or Edge's
  **… → Apps → Install this site as an app**.

## Offline: the "Reconnecting…" screen

Once the app is installed, the service worker precaches the shell (the page,
icons, manifest, hashed scripts and styles). A page load is network first, and
when the request itself fails the worker serves `offline.html`, which shows the
yazi mark and **Reconnecting…** (`web/public/offline.html`; the worker is
`web/src/pwa/sw.ts`, pinned by `web/tests/pwa_sw.test.ts`).

It caches the shell and nothing else: `/api`, uploads, plugin pages and curios
are never stored, because the worker never writes to its cache - it serves what
install precached and goes to the network for everything else. The screen means
"the page shell is here, the server is not": it is a shell, not an offline mode. Your conversation returns
when the web service and the daemon answer again.

The worker exists only on a secure origin: registration checks
`window.isSecureContext` and does nothing on plain HTTP (`shouldRegister` in
`web/src/pwa/register.ts`; `web/tests/pwa_register.test.ts`). A new build
installs a new, build-stamped cache and deletes the old one on activation.

## Troubleshooting "This app cannot be installed"

Work down these three, in order:

1. **HTTP origin.** Look at the address bar. `http://<lan-ip>:44174` cannot
   install, on any browser. Turn HTTPS on, or open it through `https://`. While
   HTTPS is off, Settings itself says "Turn on HTTPS to install yazi as an app"
   (`showInstallHint` in `web/src/lib/webconfig.ts` decides when;
   `web/src/ui/settings/DevicesSection.svelte` has the line).
2. **Untrusted CA.** With the local CA, an uninstalled or untrusted `ca.crt`
   gives a certificate warning, and a page with a warning is not a secure origin.
   Install the CA and, on iOS, turn on trust in Certificate Trust Settings.
3. **Wrong host name.** The certificate must cover the name in the address bar.
   Use `localhost`, the hostname, `<hostname>.local`, an interface address or
   the tailnet name - the names `desiredSANs` issues. A mismatch is refused
   before the page loads. For the local CA, see what the certificate carries:

   ```sh
   openssl x509 -in "${YAZI_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/yazi}/web-tls/server.crt" \
     -noout -text | grep -A1 "Subject Alternative Name"
   ```

If the page loads over HTTPS and the install option is still missing, check
that the manifest and the service worker are reachable (`/manifest.webmanifest`
and `/sw.js`), and that you are on the chat page itself, not a plugin page or a
curio: only the chat page registers the worker.
