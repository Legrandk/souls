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
