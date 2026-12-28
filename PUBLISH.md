# Maintainer checklist – PixelArchive 3.6.3

Update the existing public repository and approved CA listing. There is no need to submit the repository again. Keep the existing CA template on 3.6.2 until both new image tags are published and verified.

## Phase 1 – source and Docker image

1. Back up your local Git checkout and verify it is up to date. Extract the update and merge the contents of the included pixelarchive folder into the existing Git checkout, including hidden files. Preserve .git, local .env files, and all live appdata.
2. Stage source changes, **excluding** unraid/pixelarchive.xml. Inspect the staged changes and make sure no live credentials or data are present.
3. Commit and push source; create and push tag v3.6.3. The tagged GitHub Actions workflow runs Python/Node regressions followed by real Docker tests using Unraid-like permissions, HTTPS, and legacy storage. Only on success does it publish ghcr.io/the-weasel/pixelarchive:3.6.3 and, if v3.6.3 is the newest numeric release tag on origin, promote the **same built image** to ghcr.io/the-weasel/pixelarchive:latest. Older tagged reruns cannot roll latest back. A manual workflow run on a branch tests but does not publish; select a release tag for a manual retry.
4. Verify the workflow succeeded, including the latest promotion step, and the GHCR package is public. From an unauthenticated Docker host, pull both tags and verify their image IDs match. Never change appdata ownership manually unless troubleshooting a dedicated existing path.

## Phase 2 – test and update CA

5. Test using the included candidate unraid/pixelarchive.xml or a disposable Docker instance on Unraid. Use an empty, separate Appdata path, available port, strong test password and appropriate TLS_HOST. The template must create the data subfolder without manual chown. Verify HTTPS, WebUI shortcut, login, language, IGDB, storage and restart.
6. Verify updating an existing 3.6.2 installation with a **copy** of existing Appdata (not your only backup).
7. Only then copy tests/fixtures/pixelarchive-3.6.3.xml.txt to unraid/pixelarchive.xml, commit and push that single file. It uses latest and omits the Beta tag. Unraid can read the existing repository; check the submission dashboard and use its validation/scan controls if available. Do not submit a duplicate repository.
8. Keep the published numbered images available for users with pre-update backups.

The existing WebUI URL, port, permissions and all other template configuration remain unchanged. No fixed private IP is assumed. The template retains the existing icon, screenshot, support URL and MIT license.

Do not upload actual .env, application data, certificates, API keys or passwords.
