# Souls Desktop — development preview

Close the TUI before opening Desktop (the Python transfer cache is shared).

From the repository root, create a Python 3.10+ environment and install the project:
```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
cd desktop
npm install
npm run dev
```
On Windows use `py -3 -m venv .venv` and `.venv\Scripts\python.exe -m pip install -e .`. Node.js 22 recommended. Electron will use the root virtual environment or the executable specified by SOULS_PYTHON.

Open Settings, enter your account details and choose Save and connect. Existing credentials can be read from the system keyring. Linux may require a working keyring service.

## Packaging (experimental)
On each target OS/architecture, from the repository root, install PyInstaller into the environment and run:
```sh
.venv/bin/python -m pip install pyinstaller
.venv/bin/python -m PyInstaller --clean --onefile --name souls-backend --collect-all aioslsk --collect-all keyring --distpath desktop/backend-bin desktop/backend_entry.py
cd desktop
npm run package
```
Use the Windows virtual environment executable on Windows. The backend executable is bundled as an extra resource. Builds are unsigned development artifacts until signing/notarization and platform testing are configured. Do not distribute before verification.

## Validation
`npm run typecheck`, `npm run build`, and from the repository root `python -m unittest discover -s tests -v`. Real login, search, download, restart persistence and native builds must be verified manually. The Electron version must be reviewed against currently supported security releases before distribution; Big Sur is not supported by this baseline.

## macOS beta release

The release runtime is Electron 44.13.3 and requires macOS 13 or later. Big Sur development remains local-only with Electron 37 (unsupported; do not redistribute). Do not commit the local legacy dependency lockfile.

The native macOS build workflow is `.github/workflows/desktop-macos.yml`. Push a tag matching `desktop-v*` from the exact commit to release, with its version matching desktop/package.json. The two jobs build Python and Electron natively on Intel and Apple Silicon, smoke-test the packaged backend, typecheck the renderer, create DMGs, verify their disk images and upload checksums. Download the artifacts from Actions and test the actual DMGs on their target architectures before manually publishing a GitHub pre-release. No credentials or local transfer caches are bundled.

The beta is not Developer ID signed or notarized. Gatekeeper may reject it; do not disable system security or distribute it as a stable app. Developer ID signing and notarization are required for normal public distribution. The minimum OS setting is not a substitute for testing on that OS.
