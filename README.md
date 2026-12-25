# PixelArchive 3.6.1

Self-hosted video game collection manager for retro and modern consoles. Deutsch / English, dark / light theme, local SQLite storage, IGDB integration and HTTPS. No commercial services or ROM files are included. Public release (beta). Version 3.6.1 adds a Docker-selectable website language.

## Screenshot

![PixelArchive collection overview](assets/screenshot-collection.webp)

## Features

- Search IGDB (Twitch) for games, platforms, covers and metadata with your own credentials.
- Catalog physical and digital games, condition, region, completeness, edition, purchase price, rating, notes and playthrough status.
- Customize collection statuses and their icons; warn about potential duplicates without prohibiting multiple copies.
- Console details, local original pixel-art hardware images, custom aliases and adjustable sidebar/card sizes.
- Local password-protected accounts, audit log and persistent HTTPS certificates.
- JSON collection backup and restore, CSV import/export, configurable persistent storage.

## Unraid: installation

PixelArchive runs as the non-root user UID/GID **10001:10001**. Before installing, prepare a dedicated data directory (do not change permissions of an existing shared folder):

```sh
mkdir -p /mnt/user/appdata/pixelarchive
chown 10001:10001 /mnt/user/appdata/pixelarchive
chmod 700 /mnt/user/appdata/pixelarchive
```

Install via the Community Apps template once approved. If testing before approval, download the template from `unraid/pixelarchive.xml` and import it into your Unraid Docker templates only after the GHCR image is public. Set the following values:

- Image: `ghcr.io/the-weasel/pixelarchive:3.6.1`.
- Bridge networking, host HTTPS port (default 8443), container port 8443.
- Appdata directory mapped to `/data` (change the host path as needed; use the same path in the mkdir/chown/chmod commands).
- Your own initial administrator name and a strong password (10+ characters). No default password.
- TLS_HOST: your server's actual LAN IP or DNS name without protocol/port.
- Website language (`APP_LANGUAGE`): choose `auto`, `de` or `en` in the Unraid install form.
- Optional IGDB client ID and secret.

Open `https://<your-unraid-ip>:8443`. A unique self-signed certificate is created at first start inside `/data/tls`; verify and trust it on your own devices or configure your own trusted certificate. If you change TLS_HOST after initialization, make a backup and renew the generated certificate; changing TLS_HOST alone will not reissue it. Do not expose the app directly to the internet. Prefer a private network/VPN. The app does not need privileged mode, a host network or the Docker socket.

## Docker Compose (any Docker host)

Copy `.env.example` to `.env` and fill in the administrator password, TLS host, optional IGDB credentials and desired host directory. Prepare that directory for UID 10001:

```sh
mkdir -p data
sudo chown 10001:10001 data
sudo chmod 700 data
docker compose pull
docker compose up -d
```

For a custom data directory, adapt the commands accordingly. If building from source before the published image is available:

```sh
docker build -t ghcr.io/the-weasel/pixelarchive:3.6.1 .
docker compose up -d --pull never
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

The `/data` directory contains the SQLite database, covers stored in SQLite, settings, users, audit log and TLS files. Stop the container and back up the entire directory for a full server migration. JSON backups from the Settings dialog contain collection data but do not include accounts, sessions or the audit log. A different empty data mount starts a new collection and requires creating an administrator. Keep existing volumes and backups until a migration has been tested. For the original private Compose installation, preserve its original network settings and existing data mapping if you want to migrate; the public template intentionally uses a generic bridge network.

## Development and support

Report bugs at https://github.com/The-Weasel/pixelarchive/issues. Please include the version, Unraid release, relevant logs with secrets removed, and reproduction steps.

Run the included Python/Node smoke tests. The GitHub Actions release workflow validates the software, performs a real HTTPS Docker smoke test and publishes the image only after passing. The optional real browser test needs Playwright and Chromium.

See [PIXELART.md](PIXELART.md) for bundled hardware illustrations. Source code and original assets are licensed under [MIT](LICENSE); third-party names and trademarks remain with their owners. PixelArchive is independent of Nintendo, Twitch, IGDB and Unraid.
