# Maintainer checklist – PixelArchive 3.6.1

1. Create a public GitHub repository named `pixelarchive` under `The-Weasel` with Issues enabled. Upload the full contents of this folder (including hidden `.github`, `.env.example`, `.gitignore` etc.). Do not upload any live databases, credentials or configured .env files.
2. Run the workflow "Test and publish container" using Actions → Run workflow (or create tag v3.6.1 / release). It runs regression tests and an actual Docker HTTPS check before publishing the versioned amd64 image to GHCR.
3. Go to the package settings for `pixelarchive` and verify the image is **public**, allowing an anonymous pull. Test from an unauthenticated Docker host: `docker pull ghcr.io/the-weasel/pixelarchive:3.6.1`. Never add a personal token to the template.
4. Install and test the actual XML template on Unraid (bridge, custom data path, initial sign-in, IGDB with personal credentials, backup/restore, updater/restart). The XML marks this release as beta intentionally. If any test fails, fix before submitting.
5. Check https://ca.unraid.net/submit/help for current instructions. Sign in at https://ca.unraid.net/submit, enter https://github.com/The-Weasel/pixelarchive, run Validate and Scan, review the listing, then submit. The portal may require an Unraid account and additional verification. The final review/approval is performed by Unraid.
6. Maintain GitHub Issues and security updates after publication. Add a dedicated Unraid forum support thread when available.

Template: `unraid/pixelarchive.xml`. Owner profile: `ca_profile.xml`. License: MIT. Template targets amd64 and a versioned image; update the XML when shipping a new tested version. No fixed private IP is assumed.

For a later release, commit source/version changes first, run the workflow, verify the new image can be pulled, then update the CA template to the new tag. Do not point the public CA template to an image tag that is not yet available.
