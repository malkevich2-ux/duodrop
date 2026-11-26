# DuoDrop — send files between your phone and your PC

![DuoDrop](docs/screenshot_en.png)

The program shows a QR code. Your phone scans it, opens a page in the
browser, takes a photo with the regular camera app and sends it to your
computer. The file appears in a queue — you look at a preview and decide
whether to save it to a folder or reject it. The second tab works the
other way round: files, text and links go from the computer to the phone.

Nothing is installed on the phone. No apps, no accounts, no internet
required: just the same Wi-Fi network for the phone and the computer.

Windows, Linux and macOS · Python 3.11+ · free, no ads, no subscriptions.

**Author: Malkevich.**

**Russian version of this file: [README.ru.md](README.ru.md).**

---

## Quick start

```powershell
cd path\to\duodrop
py duodrop.py
```

Needs Python 3.11+ and four packages: `qrcode`, `pillow`, `pillow-heif` and
`tkinter` (bundled with Python on Windows).

`pillow-heif` is only needed for HEIC photos — without it everything else
works, HEIC files are just saved as they are.

For dragging files into the window, install `tkinterdnd2`:

```powershell
py -m pip install tkinterdnd2
```

It is optional: without it the program still works, files are chosen with
the “Add files…” button instead of being dragged in.

A ready-to-run Windows build is attached to the
[Releases](../../releases) page: `DuoDrop.exe` — a single file,
no console window, no installation.

## Downloads

* **Windows** — a ready-to-run `DuoDrop.exe` (one file, ~38 MB, no
  installation, no console), attached to the
  [Releases](../../releases) page. Built with PyInstaller; see
  [Building the .exe](#building-the-exe) to rebuild it yourself.
* **Linux / macOS** — run it from the source: `py duodrop.py` (or
  `python3 duodrop.py`). Python 3.11+.

The program has no ads, no telemetry and no accounts — it only listens on
your own network.

## How to use

1. Start the program. The window shows a QR code and an address like
   `192.168.1.198:8765`.
2. The phone must be on the **same Wi-Fi network** as the computer.
3. Scan the QR with the phone camera and open the page.
4. Press **“Take a photo”** — the normal phone camera opens. You can take
   **as many photos as you like**: they pile up in a “Selected” list. Or
   press “Choose from gallery” and tick several files at once.
5. **“Choose files (any type)”** sends not only photos but any other
   files: documents, PDFs, archives, videos. Such a file keeps its
   original name; photos get a date and time appended.
6. The second card of the phone page is **“Send text or a link”** — for a
   long password, a tracking number or a URL. See
   [Text, links and the clipboard](#text-links-and-the-clipboard).
7. Press **“Send to computer”**. Every file shows a **progress bar**
   while uploading, then a status: “awaiting confirmation” → “saved” or
   “rejected”.
8. On the computer the files appear under “Awaiting confirmation”: photos
   with a preview, other files with an icon for their type. Press “Save”
   for one file or “Save all” for the whole batch.

**Where files go:** the default folder is `Downloads\DuoDrop`, but it can
be changed — see [HEIC photos and the target folder](#heic-photos-and-the-target-folder).

**Limit:** one file up to 64 MB. Larger files are better sent by messenger
or over the network.

## Text, links and the clipboard

The phone page has a second card: **“Send text or a link”**. Paste a long
password, a tracking number or a URL and press “Send text”. The text appears
in the same queue on the computer, marked with 📝.

Double-click that row to open a **separate window with the text** — it can
be edited there before you copy or save it. From the queue you can also:

* **Copy** the selected item to the Windows clipboard — a photo goes there
  as an image (Ctrl+V works in Word, Telegram, Photoshop), text as text,
  any other file as the file itself;
* **Save** the text as a `.txt` file in the target folder.

The clipboard belongs to Windows, so the text or the picture stays there
after the program is closed.

## HEIC photos and the target folder

iPhone photos come as `.heic`, which old sites, government portals and 1C
do not accept. The checkbox **“Convert HEIC to JPG”** next to the “Save”
button (on by default) turns such snapshots into ordinary `.jpg` files at
save time — the original stays untouched until you press “Save”. With
`pillow-heif` installed the HEIC preview shows the photo instead of an icon.

The target folder is no longer fixed. **“Change…”** opens a folder picker,
and the dropdown next to it keeps the last few folders you used, so a
project folder on the desktop is two clicks away. The choice is remembered
between runs; `Downloads\DuoDrop` stays the default.

## Sending from the computer to the phone

The program window has two tabs: **“Receive”** (what it always did) and
**“To phone”** — the reverse direction. The phone page is served by the
computer itself, so files travel back over the very same route: the local
network or the external tunnel.

**The QR code is in both tabs** — it is the same one: the phone opens the
same page, and that page carries the “From the computer” card with the
sent files and texts.

![Sending to the phone](docs/screenshot_send.png)

On the “To phone” tab you can:

* **Drag files** from Explorer into the window — or press “Add files…”. A
  folder can be dropped too: its contents go to the phone.
* **Use a source folder.** “Choose folder…” remembers a working folder and
  “Send everything from the folder” sends it in one click. The folder is
  remembered between runs.
* **Send text or a link** — typed into the box, or with one click from the
  **clipboard**: copy a password on the computer and send it to the phone.

On the phone a **“From the computer”** card appears. Every file gets a
**“Download”** button (a normal save into Files or Downloads) and a
**“Share”** button that sends the file straight into a messenger. The
share button only appears where the browser can hand over files (usually
Android with the external tunnel, that is, over https).

**Your originals are safe.** Files are copied into the program's service
folder, and the copy is deleted once the phone has downloaded it. The file
on your disk stays intact. The “Share” button keeps the copy — in case you
cancel sending it to a messenger.

## The interface

Flat design, no drop shadows and no classic Windows chrome: light grey
window, white cards, one blue accent, one primary button per action.

On the left — the QR code with the address and a short hint (“Point the
phone camera at the code”). On the right — the **“Local / Via internet”**
switch, a connection status line and a small map of the connection.
Below — the target folder and the file queue: the main action (“Save”) is
blue, the rest are grey.

The window height is chosen so that it fits on screen and the bottom hint
is never cut off. Space for the red “turn off VPN” warning and for the
public link is reserved in advance — so the window never changes size
when the tunnel is switched on or a VPN is detected.

![Interface](docs/screenshot_internet.png)

## Languages

The program window has a language switcher: **Русский / English / 中文**.
The chosen language is saved and applied everywhere at once:

* the program window (buttons, headings, statuses);
* the phone page — the language is baked right into the QR link
  (`&lang=en`), so the phone opens it in the right language immediately;
* the “About” window.

The phone page also has **RU / EN / 中文** buttons, so the language can be
switched there too, after the page is open.

## About window and donations

The **“About”** button in the top right corner opens a window with the
version, a short description, the **“Author: Malkevich”** line and a
**“Support development”** block.

It contains a ready-to-click link
**“Support on Boosty — https://boosty.to/malkevich/donate”**: click it and
the support page opens in your browser. The same link is placed in the
donation text by default.

You can edit the donation text right in that window:

* **“Save”** — the text is stored in `%APPDATA%\DuoDrop\settings.json`
  and shown next time;
* **“Copy text”** — puts the text on the clipboard, so you can send it in
  a message or on a page.

## Author

The program is written by **Malkevich**. The source code is open and
MIT licensed — feel free to change it for your own needs.

* Support page: https://boosty.to/malkevich/donate

## When the computer and the phone are on different networks

If the phone is on mobile data or on a different Wi-Fi, the ordinary QR
code will not work: the computer is behind a router, it is not visible
from the outside, and port forwarding on someone else’s router is not an
option.

The right-hand side of the window has a **“Local / Via internet”** switch
and, under it, a small map of how the phone is connected right now:

* **Local** — phone and computer on the same network: the map shows a
  phone, a router and a computer connected over Wi-Fi. The QR code points
  to the local address `192.168.1.198:8765`.
* **Via internet** — the computer gets online by itself: the map shows a
  phone, an “Internet” cloud and a computer, and the last segment is
  labelled “tunnel”. The QR code points to a public link
  `https://xxxx.trycloudflare.com`.

How it works:

1. Switch the switcher to “Via internet”. The first time, the program
   offers to download `cloudflared` (about 55 MB, downloaded once and
   never needed again).
2. The status reads “waiting for registration… (about a minute)” —
   Cloudflare creates the DNS record for the address not immediately.
   When the status turns to “working”, the QR code becomes public and the
   address appears under it, something like
   `xxxx.trycloudflare.com`. The computer went online by itself — there
   is no router to configure.
3. Scan the QR code on the phone — it opens from any network with
   internet access.

The QR code in the window is always **one**: local while the tunnel is
off, public while it is on. Only the address is shown under it (without
the code); the full link with the code is copied by clicking the address.

Switch back to “Local” and the tunnel stops, and the local QR code and
address are shown again.

The link lives as long as the program runs; on restart the address
changes and the QR code is updated. Protection is the code in the link
plus a mandatory confirmation of the file on the computer.

**Good to know about the tunnel:**

* It uses HTTP/2: QUIC/UDP to Cloudflare does not pass from this
  computer, and cloudflared detects that by itself.
* The system proxy is deliberately not used — on this computer it is
  configured but does not work, and the tunnel cannot be raised through
  it.
* The first run needs internet. If the address does not appear within
  two minutes, check the connection and switch to “Local” and back to
  “Via internet”.
* If the connection to Cloudflare drops (the Wi-Fi blinked, the network
  changed), `cloudflared` does not reconnect by itself — the program does
  it: the status reads “the tunnel dropped - reconnecting…”, the tunnel is
  raised again (up to three attempts, then “the tunnel could not be
  raised - check the internet”). Note that on reconnect Cloudflare issues
  a **new** public address, so the QR code has to be scanned again.
* The tunnel log is written to `%APPDATA%\DuoDrop\tunnel.log` — it
  shows exactly what is happening with the connection.

## VPN breaks the connection

If a VPN is enabled on the computer, a red **“turn off VPN”** warning
appears under the QR code. A VPN intercepts the traffic, and the phone
cannot reach either the local address or the public tunnel.

The program checks this by itself: every three seconds it looks at the
raised network adapters and the list of processes. Services that always
run (NordVPN, WARP, Tailscale and similar) are counted as a VPN by the
adapter only — otherwise the warning would appear on a computer with no
VPN at all.

## Windows firewall (required for the first run)

Windows blocks incoming connections by default, so the phone cannot reach
the computer.

**If you run the program as administrator** it creates the rule itself,
on every start. To check:

```powershell
Get-NetFirewallRule -DisplayName 'DuoDrop*'
```

The rule is created for the **port range 8765–8794**, not for a single
port: if the main port is taken by another program, DuoDrop takes the
next free one and the connection must not break because of that.

Without administrator rights — create the rule once by hand (PowerShell
**as administrator**):

```powershell
powershell -ExecutionPolicy Bypass -File .\setup_firewall.ps1
```

The script asks for confirmation and creates the rule. To remove it:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup_firewall.ps1 -Remove
```

If the firewall still does not let the phone through, check that the
program is started by the same interpreter the rule was created for, and
that “Allow apps to communicate through Windows Firewall” is enabled in
the network connection properties.

## The phone does not connect

| Reason | What to do |
|---|---|
| Different Wi-Fi networks | The phone and the computer must be on the same network (the PC address is shown under the QR code) |
| Mobile data on the phone | The phone should be on Wi-Fi, not on the mobile network |
| Network with client isolation (guest Wi-Fi) | Ask for permission to connect, or share the network from the phone and connect the computer to it |
| Firewall | See the section above; check that the rule exists and is enabled |
| Port is taken | The program takes the next free one (8765 → 8767, etc.), the new address is shown under the QR code |
| Old QR code | The token changes on every start — scan the QR code again |

## The Wi-Fi name in the window

Windows 11 hides the name of the current network until geolocation is
enabled (“Settings → Privacy & security → Location services”). Without
it the window shows “network name hidden by the system” — it does not
affect anything, only the IP address matters. Enable geolocation if you
want to see the network name and show it to the client.

## Security

* The page is available only with the token in the address — it is random
  and changes every hour.
* A file never lands in the folder right away: it has to be confirmed on
  the computer first.
* By default the server accepts requests only from the local network.
  Access from outside appears exclusively with the tunnel enabled and
  only with the correct code in the link.
* Token guessing is blocked: 20 failed attempts from one address — a ban
  for 5 minutes.
* Requests are not written to logs, so the token cannot leak. Only
  cloudflared output goes to `tunnel.log` — without the code from the
  link.

## Files and folders

* Where to put them — always `Downloads\DuoDrop`, the folder is created
  automatically.
* The file name is kept as on the phone (`IMG_20261122_181500.jpg`).
  Duplicates get the suffix `_2`, `_3` and so on.
* Files are not re-encoded: EXIF and orientation stay as they are.
  HEIC from an iPhone is saved as `.heic` (Windows 11 Photos opens it).
* Settings live in `%APPDATA%\DuoDrop\settings.json`, unconfirmed shots
  in `%APPDATA%\DuoDrop\pending\`, copies waiting to be sent to the phone
  in `%APPDATA%\DuoDrop\outbox\`, the tunnel log in
  `%APPDATA%\DuoDrop\tunnel.log`.

## Tests

```powershell
py -m unittest discover -s tests -t . -v
```

End-to-end check with a real window (sends a shot, takes a screenshot,
checks the saving, sends a batch of three photos in one request):

```powershell
py tools\smoke_gui.py
```

Check of the phone page JavaScript via `node --check`:

```powershell
py tools\check_js.py
```

Check of the language switcher and the “About” window on a real window:

```powershell
py tools\test_gui_lang_about.py
```

Live check of the “To phone” tab: adds a file, sends text and clipboard
content, downloads it the way the phone does and checks the cleanup:

```powershell
py tools\test_gui_send.py
```

Sending a file to a public link — this is how the internet mode is
checked without a phone:

```powershell
py tools\upload_via_url.py "https://xxxx.trycloudflare.com?t=TOKEN" photo.jpg
```

A fake VPN process — to see the red “turn off VPN”:

```powershell
py tools\fake_vpn.py 60
```

## Building the .exe

Ready build: `dist\DuoDrop.exe` (one file, ~38 MB, no console).

Rebuild after changes:

```powershell
py tools\make_icons.py phone
py -m PyInstaller --noconfirm --onefile --windowed `
  --name DuoDrop --icon duodrop.ico `
  --version-file duodrop_version.txt duodrop.py
```

The icon is drawn by code (`appicon.py`), not stored as a picture, so it
stays sharp at any size — from 16 pixels in the file list to 256 in
Explorer. Three variants are available (`qr`, `phone`, `monitor`); you can
regenerate them and look at `docs\icon_*.png`.

`cloudflared` (55 MB) is not bundled into the `.exe` — when the internet
mode is switched on for the first time, the program downloads it into
`%APPDATA%\DuoDrop\tools`. The `.exe` itself can be carried on a flash
drive: the settings, the target folder and the log live in
`%APPDATA%\DuoDrop` and `Downloads\DuoDrop`.

## Project structure

| File | Purpose |
|---|---|
| `duodrop.py` | Program window: QR, queue, confirmation, “About” |
| `server.py` | HTTP server: receiving files, statuses, decisions |
| `webui.py` | The page the phone opens |
| `i18n.py` | Translations: Russian, English, Chinese |
| `storage.py` | Receiving files, atomic write, previews |
| `outbox.py` | Sending to the phone: copies of files, texts, cleanup |
| `clipboard.py` | The Windows clipboard: text, picture, file |
| `heic.py` | HEIC decoding and conversion to JPEG |
| `netguard.py` | Token, subnets, attempt limits, port choice |
| `qrmake.py` | QR code and network name detection |
| `vpncheck.py` | Detecting an enabled VPN (adapters and processes) |
| `tunnel.py` | The cloudflared tunnel and parsing of its messages |
| `firewall.py` | The Windows firewall rule |
| `config.py` | Paths, settings, limits |
| `appicon.py` | The application icon (drawn by code) |
| `tests/` | Automated checks |
| `tools/smoke_gui.py` | End-to-end check with a real window |
| `tools/test_gui_lang_about.py` | Check of the language and the “About” window |
| `tools/test_gui_new_features.py` | Live check of text, HEIC, clipboard and the folder picker |
| `tools/test_gui_send.py` | Live check of the “To phone” tab and the download cleanup |
| `tools/shot_send.py` | Screenshot of the “To phone” tab with sample items |
| `tools/check_js.py` | Check of the page script via node --check |
| `tools/upload_via_url.py` | Sending a file to a public link |
| `tools/fake_vpn.py` | A fake VPN client process for testing |
| `tools/capture_window.py` | Screenshot of the program window by PID |
| `tools/click_window.py` | Click inside the window (by PID) |
| `tools/shot_lang.py` | Screenshot of the window in a given language (ru/en/zh) |
| `tools/make_icons.py` | Draws the icon variants and builds `duodrop.ico` |

## License

MIT — see [LICENSE](LICENSE).
