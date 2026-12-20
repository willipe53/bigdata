# Time Machine on prusa

Operational runbook for the Raspberry Pi 5 Time Machine share. The share is retired. `prusa/deploy.py` no longer installs it. This file is the record of how the share worked.

The Ovechkin PDF in this directory is historical. Fruit settings in [`smb.conf`](smb.conf) were what the share used.

## Destination

| | |
| --- | --- |
| Host | `prusa.local` or `prusa` |
| Share | `backups` |
| User | `keeper` (Samba password; set on first deploy, not the Unix login) |
| Share path | `/mnt/backups/backups` |
| Disk | USB SSD labeled `backups`, mounted at `/mnt/backups` (about 3.6 TB). That SSD now lives in BIGDATA as scratch. |
| Advertised cap | `fruit:time machine max size = 3T` |

On the Mac: **System Settings → General → Time Machine**, connect to the server, pick the `backups` share, user `keeper`.

The live path is **WiFi to WiFi** (SSID `Williams`). That is fine. What kills a first backup is an interrupted write: rebooting the Pi (panel **Reset**, `deploy.py --reboot`, power pull) while Time Machine is copying, or the USB adapter going to sleep. An unclean ext4 remount is enough to mark a new sparsebundle unfit. Keep the Mac awake until the first snapshot exists. The Pi WiFi power save is turned off (`wifi-powersave-off.conf`) so the radio does not nap mid-copy.

## Why the 3 TB cap exists

Time Machine thins old snapshots when **it** thinks the destination is full. Without `fruit:time machine max size`, macOS created a **16 TB** sparsebundle (`Info.plist` `size = 16000000000000`) on a **3.6 TB** ext4 volume. Inside the image there were still many terabytes free, so Time Machine never deleted history. Writes kept adding bands until ext4 was actually exhausted. The in-progress backup died, later verification set `VerificationState` to `2`, and Time Machine demanded a new backup that no longer fit.

The 3 TB cap is about 83% of the USB disk. That leaves hundreds of GB of ext4 headroom for an in-progress backup, and it is what makes thinning actually run.

Existing sparsebundles are **not** resized when you change Samba. A 16 TB image must be replaced (see [Reset](#reset-destructive)).

A wipe is not always “the disk filled up.” The Sep 2026 restart after the 3 TB cap still failed because the first backup never finished: the Pi rebooted mid-copy on 19 Sep (`EXT4-fs recovery complete` on `/dev/sda1`), and Time Machine set `VerificationState` to `2` on a `.incomplete` bundle with **no snapshots** and **terabytes free**. Samba also logged `fruit_tmsize_do_dirent: Processing sparsebundle [pwmacbook.sparsebundle] failed`, which means the 3 TB advertisement cannot see a healthy bundle.

`smb.conf` also sets durable SMB handles, `nt acl support = no`, `fruit:zero_file_id`, and `force user = keeper` so a brief reconnect is less likely to leave POSIX ACL `mask::r--`. `hdparm.conf` sets `spindown_time = 0` so the USB SATA adapter does not standby mid-backup.

## Confirm the live config

On the Pi:

```bash
ssh willipe@prusa
testparm -s
df -h /mnt/backups
ls -la /mnt/backups/backups
```

`testparm -s` should show `fruit:time machine max size = 3T` on `[backups]`, plus the global fruit `vfs objects`.

Confirm the Samba cap with `testparm` (`fruit:time machine max size = 3T`). A new sparsebundle from macOS often still has `Info.plist` `size` = **16 TB** (`16000000000000`). That is Apple’s network-backup default, not proof the cap failed. Do **not** edit that size after Time Machine has already formatted the image — attach will hang.

What matters for thinning is Samba’s advertised capacity. On a nearly empty disk, `com.apple.TimeMachine.Results.plist` `BytesAvailable` should be around **3 TiB** (`3296…`), not 13+ TB.

## Healthy Pi vs dead backup image

If Samba and the mount are fine, **do not reformat the USB disk** and **do not reset the `keeper` password**.

Healthy Pi:

```bash
findmnt /mnt/backups
systemctl is-active smbd nmbd avahi-daemon
df -h /mnt/backups
```

You want `/dev/sda1` (or the USB disk) mounted **rw** at `/mnt/backups`, services `active`, and `keeper` authenticating in `journalctl -u smbd` or `/var/log/samba/log.*`. WiFi power save should be off:

```bash
sudo iw dev wlan0 get power_save
# Power save: off
```

## Symptom checklist (this failure mode)

- Last completed snapshot is weeks old.
- `tmutil latestbackup` → `Failed to mount destination` (backupd code 48).
- Time Machine prefs `RESULT = 501` (old image would not mount) or `RESULT = 1008` (`BACKUP_FAILED_TARGETVOL_NOT_RECOGNIZED` — new sparsebundle UUID does not match the destination still stored on the Mac).
- Samba sessions for `keeper` open and close in a few seconds.
- `com.apple.TimeMachine.MachineID.plist` has `VerificationState` = `2` (can happen on a brand-new `.incomplete` bundle if the first copy was interrupted).
- `df` on `/mnt/backups` is nearly full, but the sparsebundle `Info.plist` still claims a huge virtual size (historically 16 TB).
- `/var/log/samba/log.pwmacbook` contains `fruit_tmsize_do_dirent: Processing sparsebundle ... failed`.
- `dmesg` shows `EXT4-fs (sda1): recovery complete` after a reboot.
- `sudo iw dev wlan0 get power_save` reports `on`.

## Diagnose

### Pi

```bash
ssh willipe@prusa
findmnt /mnt/backups
systemctl is-active smbd avahi-daemon
df -h /mnt/backups
ls -la /mnt/backups/backups
```

Then inspect the bundle (name is usually `pwmacbook.sparsebundle`):

```bash
BUNDLE=/mnt/backups/backups/pwmacbook.sparsebundle
cat "$BUNDLE/Info.plist"
cat "$BUNDLE/com.apple.TimeMachine.MachineID.plist"
# last snapshots:
python3 -c "
import plistlib
p=plistlib.load(open('/mnt/backups/backups/pwmacbook.sparsebundle/com.apple.TimeMachine.SnapshotHistory.plist','rb'))
for s in p.get('Snapshots', [])[-8:]:
    print(s)
"
```

`VerificationState` `0` is OK. `2` means Time Machine has marked the image unfit.

Samba ACL noise (`unpack_nt_owners: no security info sent` in `/var/log/samba/log.pwmacbook`) plus `getfacl` showing `mask::r--` is a bad sign for writes and thinning.

### Mac

```bash
tmutil destinationinfo
tmutil latestbackup
tmutil status
```

Destination URL is normally `smb://keeper@prusa._smb._tcp.local./backups` (Bonjour). `smb://keeper@prusa.local/backups` is the same share.

## Reset (destructive)

Wipes Time Machine history. Use when the image is marked failed **and** there is not enough free space for a replacement backup (typical: ~3 TB used, only hundreds of GB free, Mac data larger than free space).

1. On the Mac, stop any running backup:

   ```bash
   tmutil stopbackup
   sudo tmutil disable    # optional; needs your Mac password
   ```

   Unmount the share if it is mounted under `/Volumes/.timemachine/`.

2. On the Pi, delete the dead image and leftovers:

   ```bash
   ssh willipe@prusa
   sudo rm -rf /mnt/backups/backups/*.sparsebundle /mnt/backups/backups/*.incomplete
   sudo setfacl -R -b /mnt/backups/backups
   sudo chown -R keeper:keeper /mnt/backups/backups
   df -h /mnt/backups    # should show most of the 3.6T free
   ```

3. Confirm Samba still has the 3 TB cap (`testparm -s`). `prusa/deploy.py` no longer installs this share. If [`smb.conf`](smb.conf) changed, copy it and reload:

   ```bash
   scp smb.conf willipe@prusa:/tmp/smb.conf
   ssh willipe@prusa 'sudo cp /tmp/smb.conf /etc/samba/smb.conf && sudo systemctl reload smbd'
   ```

4. On the Mac, remove leftover empty stubs if they exist (they look like `d--x--x--x` and are owned by root):

   ```bash
   ls -ld /Volumes/Backups\ of\ pwmacbook*
   sudo rm -rf /Volumes/Backups\ of\ pwmacbook*
   ```

5. On the Mac, **remove the Time Machine destination and add the `backups` share again** (System Settings → General → Time Machine). The Mac stores the old APFS volume UUID (`DestinationUUIDs`). A new sparsebundle has a new UUID; if you leave the old destination, backupd fails with `BACKUP_FAILED_TARGETVOL_NOT_RECOGNIZED (1008)` after a successful mount.

   ```bash
   tmutil destinationinfo
   sudo tmutil removedestination DESTINATION-ID
   # then add smb://keeper@prusa.local/backups in System Settings, user keeper
   ```

6. Start a backup. A **new** encrypted sparsebundle should appear under `/mnt/backups/backups`. `Info.plist` may still say 16 TB; check `Results.plist` `BytesAvailable` instead.

## Salvage (keep history; only if there is still room)

Do this only if you want to keep snapshots **and** `df` still has enough free space to keep writing. It will not help if the USB disk is already too full for the next backup.

```bash
# Mac, after the SMB share is mounted in Finder (not only the hidden .timemachine path)
SHARE=/Volumes/backups   # or whatever Finder mounted
BUNDLE="$SHARE/pwmacbook.sparsebundle"

sudo chflags -R nouchg "$BUNDLE"
sudo hdiutil attach -nomount -readwrite -noverify -noautofsck "$BUNDLE"
# note the Apple_APFS or HFS device (e.g. /dev/diskNs2)
diskutil verifyVolume /dev/diskNs2
# or: sudo fsck_apfs -y /dev/diskNs2   /   sudo fsck_hfs -drfy /dev/diskNs2

# If repair succeeds, reset the unfit flag:
# In $BUNDLE/com.apple.TimeMachine.MachineID.plist
#   VerificationState: 2 → 0
#   delete RecoveryBackupDeclinedDate if present

hdiutil detach /dev/diskNs2
```

Then start Time Machine again.

## After a new backup starts

On the Pi:

```bash
ls -lt /mnt/backups/backups/*.sparsebundle/bands | head
cat /mnt/backups/backups/*.sparsebundle/Info.plist
cat /mnt/backups/backups/*.sparsebundle/com.apple.TimeMachine.Results.plist
```

`Results.plist` `BytesAvailable` should be in the 3 TB range on an empty-ish disk, not tens of terabytes. `Info.plist` may still say 16 TB.

On the Mac, `tmutil latestbackup` should eventually print a snapshot path instead of a mount error.

Thinning is working when used space approaches **3 TB** *and* oldest snapshots disappear from `SnapshotHistory.plist`. If `testparm` is missing `fruit:time machine max size = 3T`, or `BytesAvailable` is many terabytes above 3 T, the Samba cap did not take — fix `smb.conf`, reload `smbd`, and replace the image.
