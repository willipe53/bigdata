# BIGDATA

## Routine Commands

Remote desktop: connect a Remote Desktop client to `bigdata` port 3389 as `willipe`. `xrdp` is enabled and starts the GNOME session.

SSH from the operator Mac:

```bash
ssh willipe@bigdata
```

From the repo root, the deploy script opens the same shell:

```bash
./bigdata/deploy-bigdata.py --ssh
```

Configuration changes and new task scripts are written in this repo, then installed with `./bigdata/deploy-bigdata.py`. That script is idempotent.

Disk status, on BIGDATA. The command is `usage`, which runs `/home/willipe/usage.py`. It prints boot (`/`), `tank`, and each disk mounted under `/mnt`, including `scratch` and `spinner`.

```bash
usage
```

Disk and backup status, on BIGDATA. The command is `status`, which runs `/home/willipe/usage.py --status`. It prints the `usage` table, then one line per Mac restic repository: hostname, last successful snapshot, size, time, age, and whether a lock is held. `willipe` can read the repositories. The restic password files are in `~/.config/restic/`.

```bash
status
```

Samba shares for `willipe` are `scratch` (`/mnt/scratch`), `spinner` (`/mnt/spinner`), `boot` (`/`), and `tank` (`/tank`). From the Mac: `smb://willipe@bigdata/scratch`, `smb://willipe@bigdata/spinner`, `smb://willipe@bigdata/boot`, and `smb://willipe@bigdata/tank`.

GNOME Files places for `willipe` are Home, Desktop, Root (`/`), Scratch (`/mnt/scratch`), and Tank (`/tank`). `./bigdata/deploy-bigdata.py` installs [gtk-bookmarks](gtk-bookmarks) to `~/.config/gtk-3.0/bookmarks`, [user-dirs.dirs](user-dirs.dirs), and [user-dirs.conf](user-dirs.conf). Documents, Downloads, Music, Pictures, Videos, Templates, and Public are `$HOME`, so they are not places. `enabled=False` keeps a login from recreating those directories. Desktop stays `$HOME/Desktop`.

`nautilus -q` quits Files. The next start reads the places again.

```bash
nautilus -q
```

The optical drive is `/dev/sr0`. Mount it by hand at `/media/cdrom0`:

```bash
mount /media/cdrom0
eject /dev/sr0
```

`quiet` spins the spinner disk down. A read under `/mnt/spinner` spins it up. `quiet` runs `/home/willipe/quiet.py`. The spinner disk node is owned by `willipe` through [spinner.rules](spinner.rules), and `/usr/sbin/hdparm` has `cap_sys_rawio`, so `quiet` does not use sudo. Spinner stays mounted and quiet by default. Use `/mnt/spinner` or the `spinner` share when a task needs more swing space than scratch and tank can hold.

```bash
quiet
```

Local mail is delivered to `willipe`. `restic-snapshot-age.timer` mails only when a repository has no snapshot or the newest one is older than 48 hours. A current pair of repositories produces no mail. Outbound mail is not set up.

Rebuild record for the Debian tower that holds the ZFS mirror. This file is the configuration and the order of steps. The files themselves are on the disks. SSH passwords, WiFi passwords, Restic passphrases, and UPS monitor passwords are not written here.

Recorded 17 Dec 2026 from the running machine. `MAC_RESTORE.md` is the Mac restore procedure. It describes `rest-server` and SMB shares that are not running yet.

## What is already on this machine

- Debian 12 bookworm, kernel `6.1.0-58-amd64`, hostname `BIGDATA`, SSH user `willipe`.
- Secure Boot is disabled. Sleep, suspend, hibernate, and hybrid-sleep are masked.
- ZFS pool `tank` is `ONLINE`: a mirror of the Samsung 990 PRO 4TB and the WD Black SN7100 4TB. No read, write, or checksum errors.
- Datasets, quotas, the 100G reservation, and the archive copy are in place. File counts match scratch. There are no ZFS snapshots yet.
- `sanoid.timer` is enabled and idle, because `/etc/sanoid/sanoid.conf` does not exist.
- `smartd` is running the package `DEVICESCAN` line. The per-disk lines in this file are not installed.
- ZFS event mail is not turned on. `ZED_EMAIL_ADDR` is `root`. `ZED_EMAIL_PROG` is still commented. Local mail works: Exim is local-only, and `root` in `/etc/aliases` is `willipe`.
- The monthly scrub timer and the capacity mail timer are not installed.
- `nut` is installed and not configured. The APC was not on USB when that was last checked (`lsusb -d 051d:` printed nothing).
- Docker is installed and has no containers. Samba is running. The shares are `scratch`, `spinner`, `boot`, and `tank`.
- The cloud pull jobs, the Google Drive copy of tank, optical ripping tools, and the cold copy are not built. Mac Restic backups are running.

## Hardware

|                 |                                                                                                                                                                                                     |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Board           | MSI MAG B760 TOMAHAWK WIFI DDR4, model `MS-7D96`, BIOS `1.20`                                                                                                                                       |
| CPU             | Intel Core i5-12600K                                                                                                                                                                                |
| RAM             | 32 GB (31 GiB visible)                                                                                                                                                                              |
| Boot SSD        | PNY `SSD2SC480G1CS1754D117-533`, serial `PNY45150000934861420`, by-id `ata-SSD2SC480G1CS1754D117-533_PNY45150000934861420`                                                                          |
| Scratch SSD     | PNY CS900 4TB SSD, serial `PNY2508250221010004A`, by-id `ata-PNY_CS900_4TB_SSD_PNY2508250221010004A`                                                                                                |
| Spinner HDD     | HGST `HUS726040ALE614` 4 TB, serial `K3HA791L`, WWN `wwn-0x5000cca25cd2be96`                                                                                                                        |
| Mirror member 0 | Samsung SSD 990 PRO 4TB, serial `S7KGNT0L402631P`, by-id `nvme-Samsung_SSD_990_PRO_4TB_S7KGNT0L402631P`, firmware `8B2QJXD7`                                                                        |
| Mirror member 1 | WD_BLACK SN7100 4TB, serial `25384G805782`, by-id `nvme-WD_BLACK_SN7100_4TB_25384G805782`, firmware `7613H0WD`                                                                                      |
| Optical         | PIONEER BD-RW BDR-212V, `/dev/sr0`                                                                                                                                                                  |
| Ethernet        | `enp3s0`, MAC `04:7c:16:89:fe:b0`. On this date the link had no carrier.                                                                                                                            |
| WiFi            | `wlo1`, MAC `98:59:7a:b8:ae:16`, NetworkManager connection `Williams`, address `192.168.50.19/24` on this date                                                                                      |
| UPS             | APC Smart-UPS C 1000 with SmartConnect (`SMC1000C`). Three data jacks: USB-A for local monitoring, RJ50 serial, and the SmartConnect Ethernet jack marked NETWORK. Local `nut` uses the USB-A jack. |

The two NVMe drives sit in `M2_1` and `M2_2`. Both are 4000787030016 bytes. The `*_1` by-id links are the same namespace a second time. Do not give those links to `zpool`.

Samsung 990 PRO firmware below `4B2QJXD7` is the early-wear series. This drive is `8B2QJXD7`. On a replacement Samsung, stop and update the firmware before `zpool create` or `zpool replace` if the version string is lower than `4B2QJXD7`.

BIOS settings that have to stay this way for ZFS:

- Secure Boot disabled. Confirmed on the running machine (`mokutil --sb-state`).
- Intel VMD / RST disabled. The drives enumerate as `nvme0n1` and `nvme1n1`, which is that result.
- Fan curves live only in the BIOS. This file cannot read them back.

## Which rebuild this is

Read `zpool import` before creating anything.

**Boot disk replaced, NVMe disks intact.** Install Debian on the 480G PNY SSD only. Do not partition the NVMe disks, the CS900, or the HGST. After ZFS is installed, `sudo zpool import` should list `tank`. Import it. Mount scratch and spinner from the fstab lines below. Then apply the health files in this document. The archive is already on the pool.

**One NVMe replaced.** Boot as usual. `zpool status` shows the missing member. Attach the new blank disk and replace the missing by-id with the new by-id:

```bash
sudo zpool replace tank \
  /dev/disk/by-id/nvme-OLD \
  /dev/disk/by-id/nvme-NEW
zpool status tank
```

Leave the resilver alone until `scan:` says it finished with 0 errors.

**Both NVMe disks blank, scratch intact.** Create the pool with the command in [Create the pool](#create-the-pool). Copy the three archive directories from scratch. `iTunes` (the 793G directory), `movies` (1.2T), and `bird` exist only on scratch.

**Pool and scratch both gone.** This file cannot bring the bytes back. There is no cold copy yet. Spinner is overflow space, not a copy of `tank`.

## Debian on the boot SSD

The installer originally called this disk `sda`. It is `sdb` now. Identify it by the PNY model, not by `sda` or `sdb`.

| Partition | Size   | Filesystem | UUID                                   | Mount       |
| --------- | ------ | ---------- | -------------------------------------- | ----------- |
| 1         | 512M   | vfat       | `D198-3657`                            | `/boot/efi` |
| 2         | 445.7G | ext4       | `b3060ce3-22df-4476-918d-59db6b1be13a` | `/`         |
| 3         | 977M   | swap       | `10a4ae7e-021c-47b4-915d-fb38efcf48a5` | swap        |

A fresh install gets new UUIDs. Keep the same three partitions on the 480G PNY SSD. Scratch is the CS900, one ext4 partition, label `scratch`, mounted by by-id so the port can change. The HGST is one ext4 partition, label `spinner`, UUID `239623c8-bdca-404a-9bf8-79e98af3b1c0`, mounted by WWN so the port can change.

`/etc/fstab` entries that matter:

```fstab
UUID=b3060ce3-22df-4476-918d-59db6b1be13a /               ext4    errors=remount-ro 0       1
UUID=D198-3657  /boot/efi       vfat    umask=0077      0       1
UUID=10a4ae7e-021c-47b4-915d-fb38efcf48a5 none            swap    sw              0       0
/dev/sr0        /media/cdrom0   udf,iso9660 user,noauto     0       0
# /dev/disk/by-uuid/955468d8-93e1-4c74-b8aa-1126bc8a96df /mnt/raid auto nosuid,nodev,nofail,x-gvfs-show 0 0
/dev/disk/by-id/ata-PNY_CS900_4TB_SSD_PNY2508250221010004A-part1 /mnt/scratch auto nosuid,nodev,nofail,x-gvfs-show 0 0
/dev/disk/by-id/wwn-0x5000cca25cd2be96-part1 /mnt/spinner auto nosuid,nodev,nofail,x-gvfs-show 0 0
```

The commented UUID is the old `md0` of the two WD Reds. Those disks are destroyed. Do not assemble an array. On a new install, omit the `/mnt/raid` line and add the scratch and spinner lines.

`/etc/hdparm.conf` spins the spinner disk down after it has been idle. The active lines are:

```
quiet

/dev/disk/by-id/wwn-0x5000cca25cd2be96 {
    apm = 127
    spindown_time = 241
}
```

The manual command is `quiet`, which runs `/home/willipe/quiet.py`. That script names the spinner disk by `wwn-0x5000cca25cd2be96`, prints the chassis fan speeds, and runs `hdparm -y` on that WWN. Identify disks by model and by-id. Do not pass a kernel name such as `sda` or `sdb` to `hdparm`. `./bigdata/deploy-bigdata.py` installs [spinner.rules](spinner.rules) so that disk node is owned by `willipe`.

`./bigdata/deploy-bigdata.py` installs `/home/willipe/quiet.py` and the `quiet` alias. Re-running it is safe. It installs `dkms`, the running kernel's `linux-headers` package, `git`, `build-essential`, `psmisc`, and `hdparm`. It installs the Fred78290 `nct6687d` DKMS package, whose kernel module is `nct6687`, and blacklists the in-kernel `nct6683` driver so the two do not both claim the board's fan controller.

## SSH

From the operator Mac, `willipe@bigdata` uses `~/.ssh/id_ed25519.pub`. A rebuilt machine needs that key before `./bigdata/deploy-bigdata.py`:

```bash
ssh-copy-id -i ~/.ssh/id_ed25519.pub willipe@bigdata
```

Jen's Mac is one of the hosts this machine backs up. Remote Login is on. `ssh-copy-id -i ~/.ssh/id_ed25519.pub jenniferwilliams2@macbook-pro-5.local` was run from the operator Mac on 18 Dec 2026 and added one key.

Apt sources need `contrib` so `zfs-dkms` installs. The bookworm line is:

```
deb http://deb.debian.org/debian/ bookworm main contrib non-free non-free-firmware
```

Packages:

```bash
sudo apt-get update
sudo apt-get install -y zfsutils-linux zfs-dkms smartmontools sanoid nut samba \
  ca-certificates curl
```

Docker's own repo is installed, and the packages are `docker-ce` `5:29.10.2-1~debian.12~bookworm` and `docker-compose-plugin` `5.8.1-1~debian.12~bookworm`. Recreate the repo, then install:

```bash
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian bookworm stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo usermod -aG docker willipe
```

Versions that match this record: `zfs-2.1.11-1+deb12u1` for both the module and the utils, `sanoid` `2.1.0-1.1`, `nut` `2.8.0-7`, `smartmontools` `7.3-1+b1`, `samba` `2:4.17.12+dfsg-0+deb12u4`. `zpool --version` must show the same version for `zfs` and `zfs-kmod`

Mask sleep so a closed lid or an idle timer cannot power the mirror off:

```bash
sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target
```

Avahi is active, so the hostname is `BIGDATA.local` when mDNS works.

## Import an existing pool

```bash
sudo modprobe zfs
sudo zpool import
sudo zpool import tank
zpool status -v tank
zfs list -o name,used,quota,refreservation,recordsize,canmount,mountpoint
```

`zfs-import-cache.service`, `zfs-mount.service`, and `zfs-zed.service` are enabled. After the first import they mount `tank` on boot.

Expected pool properties: `ashift` 12, `autotrim` on, `compression` lz4, `atime` off, `xattr` sa, `acltype` posix. `zfs get acltype` prints `posix`. That is the value set by `acltype=posixacl` at create time, and it cannot be changed later.

## Create the pool

Run this only when `zpool import` does not list `tank` and `wipefs` on both NVMe disks prints nothing.

```bash
sudo zpool create \
  -o ashift=12 \
  -o autotrim=on \
  -O compression=lz4 \
  -O atime=off \
  -O xattr=sa \
  -O acltype=posixacl \
  tank mirror \
  /dev/disk/by-id/nvme-Samsung_SSD_990_PRO_4TB_S7KGNT0L402631P \
  /dev/disk/by-id/nvme-WD_BLACK_SN7100_4TB_25384G805782

sudo zfs create tank/backups
sudo zfs create tank/backups/willipe
sudo zfs create tank/backups/jen
sudo zfs create tank/tools
sudo zfs create tank/archive
sudo zfs create tank/archive/gdrive-master
sudo zfs create tank/cloud
sudo zfs create tank/cloud/icloud_photos_you
sudo zfs create tank/cloud/icloud_photos_wife
sudo zfs create tank/cloud/drives
sudo zfs create tank/cloud/email
sudo zfs create tank/media
sudo zfs create tank/media/optical
sudo zfs create -o canmount=off -o refreservation=100G tank/reserved

sudo zfs set recordsize=1M \
  tank/archive tank/archive/gdrive-master \
  tank/backups tank/backups/willipe tank/backups/jen \
  tank/cloud/icloud_photos_you tank/cloud/icloud_photos_wife \
  tank/cloud/drives tank/media/optical

sudo zfs set quota=1000G tank/backups/willipe
sudo zfs set quota=400G tank/backups/jen
sudo zfs set quota=400G tank/cloud/icloud_photos_you
sudo zfs set quota=250G tank/cloud/icloud_photos_wife
sudo zfs set quota=150G tank/cloud/drives
sudo zfs set quota=40G tank/cloud/email
sudo zfs set quota=400G tank/media/optical

sudo chown willipe:willipe \
  /tank/archive /tank/archive/gdrive-master /tank/tools \
  /tank/cloud /tank/cloud/icloud_photos_you /tank/cloud/icloud_photos_wife \
  /tank/cloud/drives /tank/cloud/email \
  /tank/media /tank/media/optical
sudo chmod 755 /tank \
  /tank/archive /tank/archive/gdrive-master /tank/tools \
  /tank/cloud /tank/cloud/icloud_photos_you /tank/cloud/icloud_photos_wife \
  /tank/cloud/drives /tank/cloud/email \
  /tank/media /tank/media/optical
sudo chown root:root /tank/backups /tank/backups/willipe /tank/backups/jen
sudo chmod 750 /tank/backups /tank/backups/willipe /tank/backups/jen
```

There is no `-f`. If create complains that a disk has a signature, stop.

`tank` is the pool name. Every dataset path starts with it. Restic does not require that name. The backup directories are `/tank/backups/willipe` and `/tank/backups/jen`.

| Dataset                         | Quota or reservation              | recordsize | Owner               | Role                                                                          |
| ------------------------------- | --------------------------------- | ---------- | ------------------- | ----------------------------------------------------------------------------- |
| `tank/backups/willipe`          | 1000G                             | 1M         | root:root, mode 750 | Pete's Restic repo. No ZFS snapshots.                                         |
| `tank/backups/jen`              | 400G                              | 1M         | root:root, mode 750 | Jen's Restic repo. No ZFS snapshots.                                          |
| `tank/tools`                    | none                              | 128K       | willipe:willipe     | Static Mac `restic` binaries `restic_darwin_arm64` and `restic_darwin_amd64`. |
| `tank/archive`                  | none                              | 1M         | willipe:willipe     | Family copy from scratch.                                                     |
| `tank/archive/gdrive-master`    | none                              | 1M         | willipe:willipe     | Checked local copy of the Drive set. Empty.                                   |
| `tank/cloud/icloud_photos_you`  | 400G                              | 1M         | willipe:willipe     | Empty.                                                                        |
| `tank/cloud/icloud_photos_wife` | 250G                              | 1M         | willipe:willipe     | Empty.                                                                        |
| `tank/cloud/drives`             | 150G                              | 1M         | willipe:willipe     | Unused. Empty.                                                                |
| `tank/cloud/email`              | 40G                               | 128K       | willipe:willipe     | Maildir. Empty.                                                               |
| `tank/media/optical`            | 400G                              | 1M         | willipe:willipe     | Disc rips. Empty.                                                             |
| `tank/reserved`                 | 100G refreservation, canmount off | 128K       | root                | Unmounted spacer so a full pool can still delete data and prune.              |

`zfs list` shows `mountpoint` `/tank/reserved` even though `canmount` is `off` and the dataset is not mounted. The mountpoint column is the property, not a mounted filesystem. Pool size is 3.62T. Parent `available` is lower than that by the 100G reservation plus ZFS slop.

Quotas include snapshots. Do not snapshot `tank/backups`. A snapshot there would keep pack files that `restic prune` had already deleted.

## Archive copy

Copied from `/mnt/scratch/from_raid/` onto `/tank/archive/`:

| Directory        | Scratch `du` | File count, both sides |
| ---------------- | ------------ | ---------------------- |
| `Video Projects` | 525G         | 1900                   |
| `Jen Files`      | 170G         | 119655                 |
| `iTunes Media`   | 60G          | 67084                  |

`du` on the pool reports allocated space after lz4, so the pool copies read smaller (517G, 134G, 60G) while `zfs list` shows `tank/archive` at about 709G used. Compare with file counts, `du --apparent-size`, or the dry-run below. Equal `du` numbers are not the check.

Left on scratch, not copied: `iTunes` (793G, a different directory from `iTunes Media`), `movies` (1.2T), `bird`, `.Trash-1000`.

The copy command, for a blank pool while scratch still has the files:

```bash
sudo rsync -aHAX --info=progress2 \
  "/mnt/scratch/from_raid/Video Projects" \
  "/mnt/scratch/from_raid/Jen Files" \
  "/mnt/scratch/from_raid/iTunes Media" \
  /tank/archive/
sudo chown -R willipe:willipe \
  "/tank/archive/Video Projects" \
  "/tank/archive/Jen Files" \
  "/tank/archive/iTunes Media"

sudo rsync -aHAX --dry-run --stats \
  "/mnt/scratch/from_raid/Video Projects" \
  "/mnt/scratch/from_raid/Jen Files" \
  "/mnt/scratch/from_raid/iTunes Media" \
  /tank/archive/ | grep -E 'Number of|Total file size'
```

`Number of regular files transferred` should be 0. This copy does not delete scratch.

## Health jobs to apply

These are not on the machine yet. Apply them after `tank` is imported or created.

### Monthly scrub

```bash
sudo systemctl enable --now zfs-scrub-monthly@tank.timer
```

That is the Debian unit. It is monthly, persistent, waits if a scrub is already running, and skips the run on battery. To scrub once by hand: `sudo zpool scrub tank`. Finished state is `scrub repaired 0B with 0 errors`.

### sanoid

`sanoid.timer` is already enabled on this machine. It runs every 15 minutes once the conf file exists. The cron file in the package does nothing while systemd is running. Snapshots cover the archive, `gdrive-master`, the cloud datasets, and optical rips. They do not cover `tank/backups`, `tank/tools`, or `tank/reserved`.

```bash
sudo mkdir -p /etc/sanoid
sudo tee /etc/sanoid/sanoid.conf >/dev/null <<'EOF'
[template_cloud]
        frequently = 0
        hourly = 0
        daily = 30
        weekly = 8
        monthly = 6
        yearly = 0
        autosnap = yes
        autoprune = yes

[template_archive]
        frequently = 0
        hourly = 0
        daily = 14
        weekly = 8
        monthly = 12
        yearly = 0
        autosnap = yes
        autoprune = yes

[tank/cloud/icloud_photos_you]
        use_template = cloud

[tank/cloud/icloud_photos_wife]
        use_template = cloud

[tank/cloud/drives]
        use_template = cloud
        recursive = yes

[tank/cloud/email]
        use_template = cloud
        recursive = yes

[tank/media/optical]
        use_template = archive
        recursive = yes

[tank/archive]
        use_template = archive
        recursive = yes
EOF
sudo chmod 644 /etc/sanoid/sanoid.conf
sudo systemctl start sanoid.service
zfs list -t snapshot
```

### smartd

Replace `DEVICESCAN`, because that directive ignores every line after it. The HGST line does not spin the disk up. Mail goes to `root`, which Exim delivers to `willipe`.

```bash
sudo cp -a /etc/smartd.conf /etc/smartd.conf.bak
sudo sed -i 's/^DEVICESCAN /# DEVICESCAN /' /etc/smartd.conf
sudo tee -a /etc/smartd.conf >/dev/null <<'EOF'
/dev/disk/by-id/nvme-Samsung_SSD_990_PRO_4TB_S7KGNT0L402631P -a -o on -S on -s (S/../.././02|L/../../6/03) -m root -M exec /usr/share/smartmontools/smartd-runner
/dev/disk/by-id/nvme-WD_BLACK_SN7100_4TB_25384G805782 -a -o on -S on -s (S/../.././02|L/../../6/03) -m root -M exec /usr/share/smartmontools/smartd-runner
/dev/disk/by-id/ata-HGST_HUS726040ALE614_K3HA791L -a -n standby,q -W 4,45,55 -m root -M exec /usr/share/smartmontools/smartd-runner
/dev/disk/by-id/ata-SSD2SC480G1CS1754D117-533_PNY45150000934861420 -a -o on -S on -s (S/../.././02|L/../../6/03) -m root -M exec /usr/share/smartmontools/smartd-runner
/dev/disk/by-id/ata-PNY_CS900_4TB_SSD_PNY2508250221010004A -a -o on -S on -s (S/../.././02|L/../../6/03) -m root -M exec /usr/share/smartmontools/smartd-runner
EOF
sudo systemctl restart smartd
sudo smartctl -H /dev/nvme0n1
sudo smartctl -H /dev/nvme1n1
```

Both health lines should say `PASSED`.

### ZFS event mail

Syslog notifications already run. These two lines turn on local mail. Leave `ZED_NOTIFY_VERBOSE` commented so a healthy pool does not mail every event.

```bash
sudo cp -a /etc/zfs/zed.d/zed.rc /etc/zfs/zed.d/zed.rc.bak
sudo sed -i \
  -e 's/^#ZED_EMAIL_PROG=/ZED_EMAIL_PROG=/' \
  -e 's/^#ZED_EMAIL_OPTS=/ZED_EMAIL_OPTS=/' \
  /etc/zfs/zed.d/zed.rc
sudo systemctl restart zfs-zed.service
echo "BIGDATA mail path works" | mail -s "BIGDATA mail test" root
```

This machine's `bsd-mailx` rejects `mail -H`. The message is in the local mailbox:

```bash
grep '^Subject:' /var/mail/willipe
```

Outbound mail and ntfy are not set up.

### Capacity mail

Once a day. Under 75% it only writes the journal. At 75% the subject says `WARNING`. At 85% the subject says `CRITICAL`.

```bash
sudo tee /usr/local/sbin/tank-capacity-alert >/dev/null <<'EOF'
#!/bin/sh
set -eu
cap=$(zpool list -H -o capacity tank | tr -d '%')
logger -t tank-capacity "tank is ${cap}% full"
if [ "$cap" -ge 85 ]; then
  echo "tank is ${cap}% full" | mail -s "CRITICAL: BIGDATA tank is ${cap}% full" root
elif [ "$cap" -ge 75 ]; then
  echo "tank is ${cap}% full" | mail -s "WARNING: BIGDATA tank is ${cap}% full" root
fi
EOF
sudo chmod 755 /usr/local/sbin/tank-capacity-alert

sudo tee /etc/systemd/system/tank-capacity-alert.service >/dev/null <<'EOF'
[Unit]
Description=Mail when ZFS pool tank crosses 75% or 85%
After=zfs.target
Requires=zfs.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/tank-capacity-alert
EOF

sudo tee /etc/systemd/system/tank-capacity-alert.timer >/dev/null <<'EOF'
[Unit]
Description=Daily tank capacity check

[Timer]
OnCalendar=daily
Persistent=true

[Install]
WantedBy=timers.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now tank-capacity-alert.timer
sudo systemctl start tank-capacity-alert.service
```

### UPS

This unit has no USB-B jack. Use the USB-A jack and the USB cable that came with the UPS, into a USB port on `BIGDATA`. The RJ50 jack is serial and needs APC's own cable. A plain serial or Ethernet cable in that jack can shut the UPS down. The Ethernet jack marked NETWORK is SmartConnect cloud monitoring. It does not speak local SNMP, so `nut` does not use it. USB and serial cannot be connected at the same time.

```bash
lsusb -d 051d:
```

An empty result means the USB cable is not enumerating. Stop. A connected APC shows `051d:0002` or `051d:0003`. The driver stays `usbhid-ups`.

`nut` ships with `MODE=none`, which is why the enabled services stay inactive. The monitor password is generated on the machine and stored in `/root/nut-upsmon-password`. It is not in this file.

```bash
sudo cp -a /etc/nut/nut.conf /etc/nut/nut.conf.bak
sudo cp -a /etc/nut/ups.conf /etc/nut/ups.conf.bak
sudo cp -a /etc/nut/upsd.users /etc/nut/upsd.users.bak
sudo cp -a /etc/nut/upsmon.conf /etc/nut/upsmon.conf.bak

if sudo grep -q '^MODE=' /etc/nut/nut.conf; then
  sudo sed -i 's/^MODE=.*/MODE=standalone/' /etc/nut/nut.conf
else
  echo 'MODE=standalone' | sudo tee -a /etc/nut/nut.conf >/dev/null
fi

MONPASS=$(openssl rand -base64 18)
echo "$MONPASS" | sudo tee /root/nut-upsmon-password >/dev/null
sudo chmod 600 /root/nut-upsmon-password

sudo tee -a /etc/nut/ups.conf >/dev/null <<'EOF'

[apc]
    driver = usbhid-ups
    port = auto
    desc = "APC Smart-UPS C 1000"
    override.battery.charge.low = 20
    override.battery.runtime.low = 300
EOF

sudo tee -a /etc/nut/upsd.users >/dev/null <<EOF

[upsmon]
    password = ${MONPASS}
    upsmon master
EOF

echo "MONITOR apc@localhost 1 upsmon ${MONPASS} master" | sudo tee -a /etc/nut/upsmon.conf >/dev/null

sudo chown root:nut /etc/nut/nut.conf /etc/nut/ups.conf /etc/nut/upsd.users /etc/nut/upsmon.conf
sudo chmod 640 /etc/nut/nut.conf /etc/nut/ups.conf /etc/nut/upsd.users /etc/nut/upsmon.conf

sudo systemctl restart nut-driver-enumerator.service
sudo systemctl enable --now nut-driver@apc.service
sudo systemctl restart nut-server.service nut-monitor.service
upsc apc
```

Shutdown happens when `upsmon` sees low battery: charge at 20%, or runtime at 5 minutes. `upsc apc` should show `ups.status: OL` and no `RB`. `RB` means the front-panel battery-replaced flag was not saved (`rb.0` to `rb.1` on the UPS).

After a battery swap, charge on wall AC for 4–12 hours, run the front-panel self-test, and confirm a small lamp stays up on battery before plugging `BIGDATA` into the UPS.

## Samba as it is now

`smbd` and `nmbd` are running. `./bigdata/deploy-bigdata.py` installs [smb.conf](smb.conf). The shares are `scratch` (`/mnt/scratch`), `spinner` (`/mnt/spinner`), `boot` (`/`), and `tank` (`/tank`), for user `willipe`. There is no `[homes]` share. `[raid]` pointed at `/mnt/raid` and stays removed. Samba also advertises `IPC$`. That entry is the protocol pipe, not a disk.

## Laptop backups

Running. `rest-server` listens on port 8000 with `--append-only` and `--private-repos`. Repos: `rest:http://BIGDATA.local:8000/willipe/` and `rest:http://BIGDATA.local:8000/jen/`. Jen's macOS short name is `jenniferwilliams2`. The Restic account stays `jen`. Backrest plans are `pwmac-home` on Pete's Mac and `home` on Jen's. Both plans are keep-all. They do not run `restic forget`. A weekly timer, `restic-prune.timer`, runs `forget --prune` on the ZFS paths. Retention there is 24 hourly, 14 daily, 8 weekly, and 12 monthly. `restic-snapshot-age.timer` runs once a day and mails `root` only when a repo has no snapshot or the newest one is older than 48 hours. Exim delivers that mail to `willipe`. On BIGDATA, `status` prints disk use and the latest snapshot in each repository. Each Mac backs up `/Users/<short name>` hourly, with Full Disk Access on `/usr/local/bin/backrest`, `--exclude-cloud-files`, and excludes for caches, trash, `node_modules`, `.venv`, Docker disk images, cloud-storage folders, and a few unreadable system paths. A pre-backup hook writes `~/Applications_list.txt`, and on Pete's Mac also `~/brew_leaves.txt`. Passphrases stay on the printed sheet at the apartment. Restore steps are in `MAC_RESTORE.md`. Operator notes are in `vault/BACKUPS.md`.

## Not built

The decisions below are settled. The unit files, `docker-compose.yml`, SMB exports for the cloud and optical datasets, and helper scripts are not.

**Cloud pulls.** `icloudpd` in Docker, one container per Apple Account, originals only, and a local file is kept when iCloud deletes it. Apple expires the auth cookie about every 30–60 days. `mbsync` into `tank/cloud/email/<account>` as Maildir. There is no Dropbox pull and no Fullbor OneDrive pull. `tank/cloud/drives` stays unused. Google Drive is not part of that one-way sync.

**Google Drive copy of tank.** Account: `pwilliams2048@gmail.com`. Scope is My Drive, plus Other computers on that account. Shared drives stay out until My Drive is clean. `peter@ditchnavigation.com` is out. The end state is every file in that set stored both on Google Drive and on BIGDATA, and kept in sync. The set includes `Video Projects`, `iTunes Media`, `Jen Files`, and `movies`. Documents go first. Media follows after inventory. On 19 Dec 2026 `rclone about` reported 19.206 TiB free on that Drive. `movies` and `iTunes` stay on tank unless tank needs the space, in which case they can live on scratch. `bird` can be deleted and stays out of the Drive set. Sources, read-only until the master exists: `rclone` from that account, `tank/archive`, and `/mnt/scratch/movies` until that tree is copied to `/tank/archive/movies`. The Mac Drive for Desktop folders under `~/Library/CloudStorage` are not sources.

A file is a stub when the size is 0, or one copy is shorter than another copy of the same relative path. Drive's upload-complete status is not an input. Inventory goes to `tank/archive/gdrive-master/_inventory/` with no copies and no deletes. The master is the largest complete copy of each path, under `tank/archive/gdrive-master/<account>/`. Upload with `rclone copy` one directory at a time, then `rclone check`. A mismatch stops that directory. `rclone sync` and `rclone bisync` are not the tools for the first assembly. Two-way copy starts only after Drive and the local tree match the master, and a shorter cloud object is not downloaded over the local file. For `movies` and `iTunes`, the local tree is tank, or scratch if tank needed the space.

**Optical.** `/dev/sr0` is the Pioneer. `ddrescue`, `abcde`, `flac`, and `HandBrakeCLI` are installed. `makemkvcon` and `rip-disc.sh` are not. `tank/media/optical` is empty.

**Cold copy.** The former Prusa Time Machine SSD, PNY CS900 4TB serial `PNY2508250221010004A`, is now scratch in this tower. The Time Machine volume on that disk was wiped. Spinner is the HGST, mounted at `/mnt/spinner`, and stays quiet unless a task needs the extra space. Neither disk is a ZFS backup of `tank`. The Mac backups that run are the Restic repos above. See `../archive/TIME_MACHINE.md`.

## Checks

```bash
zpool status -v tank
zfs list -o name,used,quota,refreservation,canmount,mountpoint
systemctl is-enabled zfs-scrub-monthly@tank.timer sanoid.timer tank-capacity-alert.timer
systemctl is-active smartd zfs-zed.service
find "/tank/archive/Video Projects" "/tank/archive/Jen Files" "/tank/archive/iTunes Media" -type f | wc -l
```

On 17 Dec 2026 the file-count total was 188639 (1900 + 119655 + 67084). The pool was `ONLINE` with 0 errors. The three timers were not all enabled, because the scrub and capacity units were not installed yet, and `sanoid` had no snapshots.
