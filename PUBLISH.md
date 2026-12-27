# Maintainer checklist – PixelArchive 3.6.2

This is an update to the existing public repository and approved CA listing. There is no need to submit the repository again. Keep the existing CA template on 3.6.1 until the new image is published and tested.

## Phase 1 – source and Docker image

1. Back up your local Git checkout and verify it is up to date. Extract the update and merge the contents of the included pixelarchive folder into the existing Git checkout, including hidden files. Preserve .git, local .env files, and all live appdata.
2. Stage source changes, **excluding** unraid/pixelarchive.xml. Inspect the staged changes and make sure no live credentials or data are present.
3. Commit and push source; create and push tag v3.6.2. The GitHub Actions workflow runs the Python/Node regressions followed by real Docker tests using Unraid-like permissions, HTTPS, and legacy storage. Only on success does it publish ghcr.io/the-weasel/pixelarchive:3.6.2.
4. Verify the workflow succeeded and the GHCR package is public. From an unauthenticated Docker host, pull the image.

## Phase 2 – test and update CA

5. Test using the included candidate unraid/pixelarchive.xml or a disposable Docker instance on Unraid. Use an empty, separate Appdata path, available port, strong test password and appropriate TLS_HOST. The new template must create the data subfolder without manual chown. Verify HTTPS, log in, language, IGDB, storage and restart.
6. Stop the test container. Verify an upgrade with a **copy** of existing Appdata (not your only backup).
7. Only then commit and push unraid/pixelarchive.xml with image 3.6.2. Unraid can read the existing repository; check the submission dashboard and use its validation/scan controls if available. Do not submit a duplicate repository.
8. Keep the published 3.6.1 image available for users with pre-update backups.

No fixed private IP is assumed. The template retains the existing icon, screenshot, support URL and MIT license. Version 3.6.2 is still labeled beta.

Do not upload actual .env, application data, certificates, API keys or passwords.
