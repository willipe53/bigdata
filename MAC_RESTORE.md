# New Mac Restore Runbook (`BIGDATA`)

Step-by-step procedure for restoring Pete's or Jen's Mac onto a fresh or replacement Mac from `BIGDATA` using `restic`, without requiring internet access for the restore binary or repository.

## Machine & Account Reference

| Person | macOS Short Username | `BIGDATA` Repo Path | Notes |
| --- | --- | --- | --- |
| Pete | `willipe` | `rest:http://willipe@BIGDATA.local:8000/willipe/` | Also captures `~/brew_leaves.txt` |
| Jen | `jenniferwilliams2` | `rest:http://jen@BIGDATA.local:8000/jen/` | macOS account is `jenniferwilliams2`. The Restic repo account stays `jen`. iCloud handles Keychain, Contacts, Calendar, Safari |

Keep the Restic repository passphrases and `rest-server` HTTP passwords on the printed paper recovery sheet stored at the apartment (never commit secrets to git).

## Prerequisites

- `BIGDATA` powered on and connected to the home LAN (`BIGDATA.local`, or use its static LAN IP if mDNS is unavailable).
- Optional for speed: connect the new Mac to the router over Ethernet instead of WiFi.
- Printed paper recovery sheet with the `rest-server` password and Restic repository encryption passphrase.

---

## Step 1: Apple Setup Assistant (~5 min)

1. Power on the new Mac and connect to home WiFi (or Ethernet).
2. Skip **Transfer Information to This Mac** (Migration Assistant).
3. Create the macOS user account using the **exact short username** from the table above (`willipe` for Pete, `jenniferwilliams2` for Jen).
4. Sign into the user's **Apple Account / iCloud** (when internet is available) so Contacts, Calendars, Notes, WiFi networks, Safari bookmarks/tabs, and iCloud Keychain passwords sync back automatically.

---

## Step 2: Pull the `restic` Binary from `BIGDATA` (~1 min)

`BIGDATA` stores pre-downloaded static macOS `restic` binaries under `/tank/tools/` (also exported read-only over SMB at `smb://BIGDATA.local/tools`) so restores work with zero internet access.

Pick **Option A (SSH/SCP)** or **Option B (Finder SMB)** on the new Mac:

### Option A: Copy via `scp` (Terminal)

```bash
ARCH=$(uname -m)
if [ "$ARCH" = "arm64" ]; then
  BIN="restic_darwin_arm64"
else
  BIN="restic_darwin_amd64"
fi

scp "willipe@BIGDATA.local:/tank/tools/${BIN}" /tmp/restic
chmod +x /tmp/restic
xattr -dr com.apple.quarantine /tmp/restic 2>/dev/null || true
sudo install -m 0755 /tmp/restic /usr/local/bin/restic
restic version
```

### Option B: Copy via Finder SMB (no SSH key needed)

1. In Finder, press **Cmd+K**, connect to `smb://BIGDATA.local/tools`.
2. Copy `restic_darwin_arm64` (Apple Silicon) or `restic_darwin_amd64` (Intel) to `/tmp/restic`, then install it in Terminal:

```bash
chmod +x /tmp/restic
xattr -dr com.apple.quarantine /tmp/restic 2>/dev/null || true
sudo install -m 0755 /tmp/restic /usr/local/bin/restic
restic version
```

---

## Step 3: Restore Latest Snapshot to a Staging Folder (~10–25 min)

Restore into `/tmp/restore` first rather than directly over `/Users/<user>` so live macOS system files and Keychain databases are not clobbered while logged in.

Set variables for the Mac being restored:

```bash
# For Pete:
SHORT_USER="willipe"
REPO_NAME="willipe"

# For Jen (uncomment these and comment out Pete's lines):
# SHORT_USER="jenniferwilliams2"
# REPO_NAME="jen"

export RESTIC_REPOSITORY="rest:http://${REPO_NAME}@BIGDATA.local:8000/${REPO_NAME}/"
```

Verify connectivity and list recent snapshots (prompts for the `rest-server` HTTP password if not embedded, then the Restic repo passphrase):

```bash
restic snapshots
```

Restore the latest snapshot (or replace `latest` with a specific snapshot ID):

```bash
mkdir -p /tmp/restore
restic restore latest --target /tmp/restore
```

---

## Step 4: Move User Files Into Place (~5 min)

Copy standard user folders from `/tmp/restore/Users/${SHORT_USER}/` into `/Users/${SHORT_USER}/`:

```bash
SRC="/tmp/restore/Users/${SHORT_USER}"
DST="/Users/${SHORT_USER}"

for dir in Desktop Documents Downloads Pictures Movies Music; do
  if [ -d "${SRC}/${dir}" ]; then
    rsync -aE "${SRC}/${dir}/" "${DST}/${dir}/"
  fi
done
```

### Selective `~/Library` Restore (Skip Keychains & Caches)

Do **not** blindly overwrite all of `~/Library`. Copy only app data needed locally (and skip `~/Library/Keychains`, `~/Library/Caches`, and `~/Library/Cookies`):

```bash
# Local ("On My Mac") Apple Mail, if used:
[ -d "${SRC}/Library/Mail" ] && rsync -aE "${SRC}/Library/Mail/" "${DST}/Library/Mail/"

# Non-Safari browser profiles (if used):
[ -d "${SRC}/Library/Application Support/Google/Chrome" ] && \
  mkdir -p "${DST}/Library/Application Support/Google/Chrome" && \
  rsync -aE "${SRC}/Library/Application Support/Google/Chrome/" "${DST}/Library/Application Support/Google/Chrome/"

[ -d "${SRC}/Library/Application Support/Firefox" ] && \
  mkdir -p "${DST}/Library/Application Support/Firefox" && \
  rsync -aE "${SRC}/Library/Application Support/Firefox/" "${DST}/Library/Application Support/Firefox/"
```

Copy any extra custom top-level folders in `${SRC}` (for example, `~/github`, `~/.ssh`, `~/.gitconfig`, `~/.zshrc` on Pete's Mac):

```bash
ls -la "${SRC}"
```

Fix ownership on the restored home directory:

```bash
sudo chown -R "${SHORT_USER}:staff" "${DST}"
```

---

## Step 5: Reinstall Applications (~5–10 min)

Review the pre-backup app inventory captured on the old Mac:

```bash
cat "/tmp/restore/Users/${SHORT_USER}/Applications_list.txt"
```

- **App Store apps:** Open **App Store → Account → Purchased** and click download on needed apps.
- **Direct-download apps (Chrome, Zoom, Office, etc.):** Reinstall from vendor downloads (or local installers in `/tank/tools/` if offline).
- **Pete's Mac (`willipe`) Homebrew packages:**
  ```bash
  cat "/tmp/restore/Users/willipe/brew_leaves.txt"
  ```

---

## Step 6: Re-enable Silent Backups & Clean Up (~2 min)

1. Install **Backrest** on the new Mac (from `/tank/tools/` on `BIGDATA` or fresh download).
2. Grant **Full Disk Access** to the `backrest` / `restic` binary in **System Settings → Privacy & Security → Full Disk Access**.
3. Point Backrest at `rest:http://${REPO_NAME}@BIGDATA.local:8000/${REPO_NAME}/` with the existing repo passphrase and confirm a manual backup completes cleanly.
4. Remove the staging directory once everything is verified:

```bash
rm -rf /tmp/restore
```

---

## Offline / No-Internet Notes (UC3)

- If internet and iCloud are unavailable, skip Apple Account sign-in in Step 1, pull `restic` via Step 2, and restore files from `BIGDATA` over LAN.
- Full-resolution cloud photos, mirrored cloud drives, and local Maildir email archives are also directly readable without `restic` via `smb://BIGDATA.local/cloud` (read-only).
