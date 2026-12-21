# CareerOS Desktop for Windows

Build on Windows x64 with WebView2, Rust MSVC and the C++ build tools, Node 24, and an isolated Python 3.11 environment. From the repository root run

```powershell
python -m pip install -r requirements.txt
python -m pip install pyinstaller==6.22.3 psutil
npm ci --prefix frontend
./desktop/build_full.ps1
python -m tests.desktop_runtime desktop/out/runtime/runtime.exe
python -m tests.desktop_smoke desktop/out/CareerOS.exe
```

Keep CareerOS.exe beside the entire runtime directory. The preview has its own build script and separate storage. Browser automation requires a compatible installed browser. The desktop bundle includes the Playwright driver and Node for local scoring.

On first launch choose a new workspace or a trusted, stopped single-user installation. Existing CV paths must remain accessible. Check the imported history and uncertain sends. Reconnect Gmail and reconfigure schedules manually. Never import account server data. Desktop data, including the last active draft, remains in %LOCALAPPDATA%\CareerOS\workspace. Protect this directory as personal data.

Run the following commands from desktop/out in a terminal.

* `runtime/runtime.exe --doctor` checks resources, driver, worker startup and local scoring.
* `runtime/runtime.exe --credentials` sets provider and OAuth client values in the Windows vault. Use your own Google desktop OAuth client.
* `runtime/runtime.exe --review` releases the import hold after explicit confirmation. It does not send anything.
* For Codex or Claude configure the absolute path to `runtime/runtime.exe` as the stdio command with one argument `--mcp`. Complete first launch before connecting. The first client owns the service lifetime. If it exits, reopen the window or reconnect the client.
* Close the window and MCP before switching data. `runtime/runtime.exe --retire` moves the current workspace aside and prints its path. To undo, move any newer workspace aside first, then run `runtime/runtime.exe --reinstate "PATH"` using the previous path. Retired directories still contain personal data.
