# BIGDATA backups

`BIGDATA` holds the ZFS mirror `tank` and the two Mac Restic repositories. This file is the operator note for that backup path. Rebuild steps and disk identity are in [`BIGDATA.md`](../BIGDATA.md). Restoring a Mac is [`MAC_RESTORE.md`](../MAC_RESTORE.md).

Cloud pulls, the Google Drive document master, and the UPS battery are not part of this setup.

## Repositories

`rest-server` listens on port 8000. It is `--append-only` and `--private-repos`. Do not forward port 8000 on the router.

| Mac | Plan | HTTP user | Repository |
| --- | --- | --- | --- |
| Pete (`willipe`) | `pwmac-home` | `willipe` | `rest:http://BIGDATA.local:8000/willipe/` |
| Jen (`jenniferwilliams2`) | `home` | `jen` | `rest:http://BIGDATA.local:8000/jen/` |

Both Backrest plans are keep-all. A Mac does not run `restic forget`. Deletion runs only on BIGDATA, weekly, via `restic-prune.timer` at 03:30 on Sunday. That job uses the ZFS paths `/tank/backups/willipe` and `/tank/backups/jen` and keeps 24 hourly, 14 daily, 8 weekly, and 12 monthly snapshots.

Quotas: `tank/backups/willipe` 1000G, `tank/backups/jen` 400G. `tank/reserved` holds a 100G refreservation and is not mounted. ZFS snapshots are not taken of `tank/backups`.

## What a Mac backup includes

Each plan backs up that user's home directory once an hour. Backrest passes `--exclude-cloud-files`, so online-only iCloud and other cloud placeholders are skipped. Excludes also cover caches, trash, `node_modules`, `.venv`, Docker disk images, `Library/CloudStorage`, `Library/Mobile Documents`, and a few unreadable system paths. Full Disk Access is granted to `/usr/local/bin/backrest`.

Before each snapshot, `~/bin/backup-prehook.sh` writes `~/Applications_list.txt`. On Pete's Mac it also writes `~/brew_leaves.txt`.

## Missed-backup mail

`restic-snapshot-age.timer` runs once a day. It sends no mail when both repositories have a snapshot newer than 48 hours. It mails `root` when a repository has no snapshot or the newest one is older than 48 hours. Local Exim delivers `root` to `willipe`.

## Checks

On BIGDATA, `status` prints disk use and the latest snapshot in each Mac repository. It runs `/home/willipe/usage.py --status`. The restic password files for that command are in `~/.config/restic/`.

On BIGDATA, as root:

```bash
sudo /path/to/vault/verify.sh
```

The script checks that `tank` is healthy and under 80% full, that the 100G reservation is present, that `rest-server` is active and refuses `forget` over HTTP, that each repository's newest snapshot is under 24 hours old, and that Samba is active, does not export `/mnt/raid` or `[homes]`, and exports `scratch`, `spinner`, `boot`, and `tank`.

A 5% data read is separate:

```bash
sudo RESTIC_PASSWORD_FILE=/root/restic-pass-willipe restic -r /tank/backups/willipe check --read-data-subset=5%
sudo RESTIC_PASSWORD_FILE=/root/restic-pass-jen restic -r /tank/backups/jen check --read-data-subset=5%
```

## Samba

The Samba shares are `scratch` (`/mnt/scratch`), `spinner` (`/mnt/spinner`), `boot` (`/`), and `tank` (`/tank`). There is no `[homes]` share. `/tank/tools` is on the `tank` share. Copy the Mac `restic` binaries with `scp`.
