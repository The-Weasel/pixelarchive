# PixelArchive 3.6.3

Self-hosted video game collection manager for retro and modern consoles. Deutsch / English, dark / light theme, local SQLite storage, IGDB integration and HTTPS. No commercial services or ROM files are included. Version 3.6.3 introduces a tested rolling release tag for normal Docker updates.

![PixelArchive collection screenshot](assets/screenshot-collection.webp)

## Features

- Search IGDB (Twitch) for games, platforms, covers and metadata with your own credentials.
- Catalog physical and digital games, condition, region, completeness, edition, purchase price, rating, notes and playthrough status.
- Customize collection statuses and their icons; warn about potential duplicates without prohibiting multiple copies.
- Console details, local original pixel-art hardware images, custom aliases and adjustable sidebar/card sizes.
- Local password-protected accounts, audit log and persistent HTTPS certificates.
- JSON collection backup and restore, CSV import/export, configurable persistent storage.

## Unraid: installation

Install PixelArchive through Unraid Community Applications. No manual chown or mkdir is needed with the current template. Use a dedicated Appdata directory, not a shared directory used by other containers.

- Image: `ghcr.io/the-weasel/pixelarchive:latest` (tested releases; numbered tags remain available).
- Network: bridge (default); choose another network if needed.
- WebUI HTTPS Port: host port 8443 (adjust if occupied). Internal HTTPS port is fixed at 8443.
- Appdata directory: default `/mnt/user/appdata/pixelarchive`, mapped to `/data`. PixelArchive automatically creates `/data/data` for the database and certificates.
- Your own initial administrator name and strong password (10+ characters). No default password.
- TLS_HOST: your LAN IP address or DNS hostname without protocol/port.
- Website language (`APP_LANGUAGE`): auto, de or en.
- Optional IGDB client ID and secret.

Open `https://<your-unraid-ip>:8443` (or your selected host port). With a dedicated br0 IP, the container listens on its internal port 8443. A unique self-signed certificate is created at first start inside `/data/data/tls`; verify and trust it on your own devices or configure your own trusted certificate. Changing TLS_HOST after initialization does not automatically regenerate that certificate. Do not expose the app directly to the internet; prefer a private network/VPN.

### Updates from 3.6.3 onward

New CA installations use `ghcr.io/the-weasel/pixelarchive:latest`. Each newest successfully tested numbered release is also published under this tag. Unraid can then detect new images via **Docker → Check for Updates**. Updating a Docker image does not depend on the Installed badge in the CA search or the name of the container.

If you installed 3.6.2 (or another numbered version), first back up the entire existing Appdata directory with the container stopped. Once 3.6.3 and latest are published, edit your existing container in Unraid and change only the Repository to `ghcr.io/the-weasel/pixelarchive:latest`; keep the same network, IP, HTTPS mapping, Appdata, credentials and Extra Parameters. Apply and check the version in the WebUI. Do not reinstall over another collection.

You can still use a fixed numbered tag such as `3.6.3` if you prefer manual upgrades. Older numbered releases remain available, but downgrading an existing database is not guaranteed; keep a pre-update backup.

### Storage layout

```text
/mnt/user/appdata/pixelarchive/
└── data/
    ├── pixelarchive.sqlite3
    └── tls/
        ├── server.crt
        └── server.key
```

The new template starts a small initialization routine as root with only CHOWN, DAC_OVERRIDE, FOWNER, SETUID and SETGID capabilities, restricted to the dedicated mount and its immediate data folder. It switches to UID/GID 10001:10001 before opening the database or starting the web server. The root filesystem remains read-only, with no privileged mode or Docker socket. Do not map the whole appdata share to this container. Explicit Docker console commands can run as the configured startup user; for application maintenance, use `docker exec -u 10001:10001 PixelArchive python access.py reset admin` (adjust names).

### Upgrading from 3.6 or 3.6.1

1. Stop the old container and back up the entire existing Appdata directory, including any SQLite WAL files and TLS files. A collection-only JSON export is not a full backup.
2. Keep the existing Appdata host mapping unchanged. Do **not** append /data to the host path or remove the old database. Stop any other container using that directory.
3. Recreate the container using image 3.6.3 or latest. The startup routine copies a consistent SQLite snapshot and the existing generated TLS certificate/key into the new subdirectory and switches to that copy atomically. The original root-level database and TLS files remain as a pre-update backup. Subsequent changes are stored only under data/.
4. Check your games, settings, logins and HTTPS. Keep your separate backup. If both layouts have databases without a migration marker, the container refuses to start rather than choosing a collection silently.

Previously installed CA configurations may retain their original Extra Parameters when updated. The image default remains the unprivileged user 10001, so old installations with writable Appdata can migrate without new privileges. For a fresh/unwritable directory, use the new template's Extra Parameters:

```text
--restart=unless-stopped --read-only --tmpfs /tmp --cap-drop=ALL --cap-add=CHOWN --cap-add=DAC_OVERRIDE --cap-add=FOWNER --cap-add=SETUID --cap-add=SETGID --user=0:0 --security-opt=no-new-privileges:true
```

The initializer does not recursively change ownership of existing files. If you imported files from another system with incompatible owners or explicitly configured a custom DATA_DIR, correct the permissions for the dedicated database/certificate files and retain your existing mapping; never change permissions on the entire Unraid appdata share.

## Docker Compose (any Docker host)

Copy `.env.example` to `.env` and fill in the administrator password, TLS host, optional IGDB credentials and desired dedicated appdata directory. The supplied Compose file uses the same restricted initializer as the Unraid template.

```sh
docker compose pull
docker compose up -d
```

Set `PIXELARCHIVE_IMAGE_TAG` in your .env to a numbered release if you want to pin an image instead of following latest. The existing default host mapping `./data` is retained for compatibility; the actual database now lives in `./data/data`. Use the same host path on upgrade. Direct Docker users who do not opt into the root initializer can instead pre-create a writable appdata directory for UID/GID 10001 and run the image's default non-root user.

If building from source before the published image is available:

```sh
docker build -t ghcr.io/the-weasel/pixelarchive:3.6.3 .
PIXELARCHIVE_IMAGE_TAG=3.6.3 docker compose up -d --pull never
```

## Website language / Sprache

Set `APP_LANGUAGE` in Unraid or your Compose `.env`:

| Value | Meaning |
| --- | --- |
| `auto` (default) | Keep the current application preference; on a fresh database the default remains German. |
| `de` | Switch to German when this value is first set or changed. |
| `en` | Switch to English when this value is first set or changed. |

Apply Docker configuration changes by recreating the container. Both the login page and the collection interface use the stored language. A language change from the Docker environment is applied once and logged, so an administrator can also switch languages in PixelArchive without that choice being reset on every restart. Select `auto` again to leave all subsequent choices to the application. This affects the website interface, not the language of imported IGDB metadata, game titles or user-entered custom status names.

Existing installations migrate automatically without losing games, users, settings or backups.

## IGDB setup

Create an application at https://dev.twitch.tv/console/apps using your own Twitch account (confidential client). Enter its client ID and secret in the container settings, never in the public repository. The app works without IGDB, with manual entries. IGDB metadata and cover art remain subject to the provider's terms and the rights of their respective owners; the MIT license does not apply to third-party data or artwork. No IGDB credentials, game database or downloaded game covers are included in this repository.

## Backups and migration

The `/data/data` directory contains the SQLite database, covers stored in SQLite, settings, users, audit log and TLS files. Back up the entire mounted Appdata directory (`/data`), including retained pre-upgrade files. Stop the container and back up the entire directory for a full server migration. JSON backups from the Settings dialog contain collection data but do not include accounts, sessions or the audit log. A different empty data mount starts a new collection and requires creating an administrator. Keep existing volumes and backups until a migration has been tested. For the original private Compose installation, preserve its original network settings and existing data mapping if you want to migrate; the public template intentionally uses a generic bridge network.

## Development and support

Report bugs at https://github.com/The-Weasel/pixelarchive/issues. Please include the version, Unraid release, relevant logs with secrets removed, and reproduction steps.

Run the included Python/Node smoke tests. The GitHub Actions release workflow validates the software, performs a real HTTPS Docker smoke test and publishes the image only after passing. The optional real browser test needs Playwright and Chromium.

See [PIXELART.md](PIXELART.md) for bundled hardware illustrations. Source code and original assets are licensed under [MIT](LICENSE); third-party names and trademarks remain with their owners. PixelArchive is independent of Nintendo, Twitch, IGDB and Unraid.
