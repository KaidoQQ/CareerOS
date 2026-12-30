#![windows_subsystem = "windows"]

use std::{
    io::{self, BufRead, BufReader, Write},
    os::windows::{
        io::{AsRawHandle, FromRawHandle, OwnedHandle},
        process::CommandExt,
    },
    process::{Child, Command, Stdio},
    sync::mpsc,
    thread,
    time::{Duration, Instant},
};
use tauri::{webview::NewWindowResponse, Manager, Url, WebviewUrl, WebviewWindowBuilder};
use windows_sys::Win32::System::JobObjects::*;

const DESKTOP: bool = cfg!(feature = "desktop");

struct Backend {
    child: Child,
    normal_exit: bool,
    // Closing the last handle also cleans up on an unexpected shell exit.
    _job: OwnedHandle,
}

fn job() -> io::Result<OwnedHandle> {
    // SAFETY: the handle is newly created and owned exactly once. The Windows
    // API copies the correctly sized limits structure before returning.
    unsafe {
        let handle = CreateJobObjectW(std::ptr::null(), std::ptr::null());
        if handle.is_null() {
            return Err(io::Error::last_os_error());
        }
        let owner = OwnedHandle::from_raw_handle(handle);
        let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        if SetInformationJobObject(
            handle,
            JobObjectExtendedLimitInformation,
            (&info as *const JOBOBJECT_EXTENDED_LIMIT_INFORMATION).cast(),
            std::mem::size_of_val(&info) as u32,
        ) == 0
        {
            return Err(io::Error::last_os_error());
        }
        Ok(owner)
    }
}

fn parse_launch(line: &str) -> io::Result<Url> {
    let bad = || io::Error::other("Invalid local preview handshake");
    let msg: serde_json::Value = serde_json::from_str(line).map_err(|_| bad())?;
    let url = Url::parse(msg["launch"].as_str().ok_or_else(bad)?).map_err(|_| bad())?;
    if msg["protocol"] != 1
        || url.scheme() != "http"
        || url.host_str() != Some("127.0.0.1")
        || url.port().unwrap_or(0) < 1024
        || url.path() != "/launch"
        || url.query().is_some()
        || !url.username().is_empty()
        || url.password().is_some()
        || url.fragment().unwrap_or_default().is_empty()
    {
        return Err(bad());
    }
    Ok(url)
}

impl Backend {
    fn start() -> io::Result<(Self, Url)> {
        let folder = std::env::current_exe()?.parent().unwrap().join(if DESKTOP {
            "runtime"
        } else {
            "preview-server"
        });
        let group = job()?;
        let name = if DESKTOP {
            "runtime.exe"
        } else {
            "preview-server.exe"
        };
        let mut child = Command::new(folder.join(name))
            .current_dir(folder)
            .creation_flags(0x08000000)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .spawn()?;
        // SAFETY: both handles remain valid for the duration of this call.
        if unsafe { AssignProcessToJobObject(group.as_raw_handle(), child.as_raw_handle()) } == 0 {
            let error = io::Error::last_os_error();
            let _ = child.kill();
            let _ = child.wait();
            return Err(error);
        }
        let mut backend = Backend {
            child,
            normal_exit: false,
            _job: group,
        };
        let output = backend.child.stdout.take().unwrap();
        let pid = backend.child.id();
        let (tx, rx) = mpsc::channel();
        thread::spawn(move || {
            let mut reader = BufReader::new(output);
            let mut line = String::new();
            let result = (|| {
                reader.read_line(&mut line)?;
                if DESKTOP && line.trim() == "SETUP" {
                    let _ = tx.send(Ok(None));
                    line.clear();
                    reader.read_line(&mut line)?;
                }
                if DESKTOP {
                    let msg: serde_json::Value = serde_json::from_str(&line)?;
                    if msg["pid"] != pid {
                        return Err(io::Error::other("Unexpected service process"));
                    }
                }
                parse_launch(&line).map(Some)
            })();
            let _ = tx.send(result);
            let _ = io::copy(&mut reader, &mut io::sink());
        });
        backend
            .child
            .stdin
            .as_mut()
            .unwrap()
            .write_all(b"START\n")?;
        let receive = |seconds| {
            rx.recv_timeout(Duration::from_secs(seconds))
                .map_err(|_| io::Error::other("Backend startup timeout"))?
        };
        let url = match receive(45)? {
            Some(url) => url,
            None => receive(1800)?.ok_or_else(|| io::Error::other("Setup cancelled"))?,
        };
        Ok((backend, url))
    }
}

impl Drop for Backend {
    fn drop(&mut self) {
        if DESKTOP && self.normal_exit {
            if let Some(mut input) = self.child.stdin.take() {
                let _ = input.write_all(b"QUIT\n");
            }
        }
        drop(self.child.stdin.take());
        let deadline = Instant::now() + Duration::from_secs(3);
        while Instant::now() < deadline {
            if let Ok(Some(status)) = self.child.try_wait() {
                // Spawn outside the backend kill-on-close job. No network-supplied path or args.
                if DESKTOP && self.normal_exit && status.code() == Some(42) {
                    if let Ok(exe) = std::env::current_exe() {
                        if let Some(dir) = exe.parent() {
                            let runtime = dir.join("runtime");
                            let _ = Command::new(runtime.join("runtime.exe"))
                                .current_dir(runtime)
                                .arg("--install-approved")
                                .creation_flags(0x08000000)
                                .stdin(Stdio::null())
                                .stdout(Stdio::null())
                                .stderr(Stdio::null())
                                .spawn();
                        }
                    }
                }
                return;
            }
            thread::sleep(Duration::from_millis(40));
        }
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

fn external(url: &Url) -> bool {
    url.scheme() == "https"
        && url.username().is_empty()
        && url.password().is_none()
        && url
            .domain()
            .is_some_and(|host| host.contains('.') && !host.ends_with(".localhost"))
}

#[cfg(feature = "desktop")]
fn localized(ru: &'static str, en: &'static str) -> &'static str {
    let Some(base) = std::env::var_os("LOCALAPPDATA") else {
        return ru;
    };
    let path = std::path::PathBuf::from(base).join("CareerOS/workspace/language.json");
    match std::fs::read_to_string(path) {
        Ok(value) if value.trim() == "\"en\"" => en,
        _ => ru,
    }
}

#[cfg(feature = "desktop")]
fn tray(app: &tauri::App) -> tauri::Result<()> {
    use tauri::menu::MenuBuilder;
    let menu = MenuBuilder::new(app)
        .text("show", localized("Открыть CareerOS", "Open CareerOS"))
        .separator()
        .text("quit", localized("Завершить работу…", "Quit…"))
        .build()?;
    tauri::tray::TrayIconBuilder::with_id("status")
        .icon(app.default_window_icon().expect("application icon").clone())
        .menu(&menu)
        .tooltip(localized(
            "CareerOS · окно открыто",
            "CareerOS · window open",
        ))
        .on_menu_event(|app, event| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.show();
                let _ = window.unminimize();
                let _ = window.set_focus();
                if let Some(icon) = app.tray_by_id("status") {
                    let _ = icon.set_tooltip(Some(localized(
                        "CareerOS · окно открыто",
                        "CareerOS · window open",
                    )));
                }
                if event.id().as_ref() == "quit" {
                    let _ = window.close();
                }
            }
        })
        .build(app)?;
    Ok(())
}

#[cfg(feature = "desktop")]
fn close_choice(window: &tauri::Window) -> i32 {
    use windows_sys::Win32::UI::WindowsAndMessaging::*;
    let text: Vec<u16> = localized(concat!(
        "Завершить работу CareerOS?\n\n",
        "Да — выйти. Активные операции могут прерваться. Перед повторной отправкой сверьте историю.\n",
        "Нет — свернуть в трей и продолжить работу.\n",
        "Отмена — вернуться в окно.\0"
    ), concat!(
        "Quit CareerOS?\n\n",
        "Yes — quit. Active operations may be interrupted. Check history before resubmitting.\n",
        "No — minimize to the tray and keep running.\n",
        "Cancel — return to the window.\0"
    )).encode_utf16().collect();
    let title: Vec<u16> = localized("CareerOS · Выход\0", "CareerOS · Quit\0")
        .encode_utf16()
        .collect();
    let Ok(handle) = window.hwnd() else {
        return IDCANCEL;
    };
    // SAFETY: the owner and both nul-terminated buffers outlive this modal call.
    unsafe {
        MessageBoxW(
            handle.0,
            text.as_ptr(),
            title.as_ptr(),
            MB_YESNOCANCEL | MB_ICONWARNING | MB_DEFBUTTON3,
        )
    }
}

// The plugin derives its mutex AND its activation window from the identifier.
// A shared interactive session (Run as) can contain different Windows accounts.
#[cfg(feature = "desktop")]
fn account_suffix() -> io::Result<String> {
    use windows_sys::Win32::{
        Security::{GetLengthSid, GetTokenInformation, TokenUser, TOKEN_QUERY, TOKEN_USER},
        System::Threading::{GetCurrentProcess, OpenProcessToken},
    };
    // SAFETY: the token is owned until this scope ends. TOKEN_USER and its SID
    // are read only after success, while the aligned backing buffer is alive.
    unsafe {
        let mut handle = std::ptr::null_mut();
        if OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &mut handle) == 0 {
            return Err(io::Error::last_os_error());
        }
        let token = OwnedHandle::from_raw_handle(handle);
        let mut storage = [0usize; 32];
        let mut size = 0;
        if GetTokenInformation(
            token.as_raw_handle(),
            TokenUser,
            storage.as_mut_ptr().cast(),
            std::mem::size_of_val(&storage) as u32,
            &mut size,
        ) == 0
        {
            return Err(io::Error::last_os_error());
        }
        let sid = (*storage.as_ptr().cast::<TOKEN_USER>()).User.Sid;
        let bytes = std::slice::from_raw_parts(sid.cast::<u8>(), GetLengthSid(sid) as usize);
        Ok(bytes.iter().map(|b| format!("{b:02x}")).collect())
    }
}

fn allowed_navigation(origin: Option<&tauri::Url>, url: &Url) -> bool {
    match origin {
        None => url.as_str() == "about:blank",
        Some(base) => url.origin() == base.origin() && matches!(url.path(), "/" | "/launch"),
    }
}

fn main() {
    let context = tauri::generate_context!();
    let storage_id = context.config().identifier.clone();
    #[cfg(feature = "desktop")]
    let context = {
        let mut context = context;
        let suffix = account_suffix().expect("Cannot identify Windows account");
        context
            .config_mut()
            .identifier
            .push_str(&format!(".u{suffix}"));
        context
    };
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.show();
                let _ = window.unminimize();
                let _ = window.set_focus();
                #[cfg(feature = "desktop")]
                if let Some(icon) = app.tray_by_id("status") {
                    let _ = icon.set_tooltip(Some(localized(
                        "CareerOS · окно открыто",
                        "CareerOS · window open",
                    )));
                }
            }
        }))
        .setup(move |app| {
            // Bootstrap WebView2 before the backend issues its 60-second ticket.
            // No app data or credentials are loaded in the blank document.
            let origin = std::sync::Arc::new(std::sync::OnceLock::<Url>::new());
            let policy = origin.clone();
            let window = WebviewWindowBuilder::new(
                app,
                "main",
                WebviewUrl::External(Url::parse("about:blank")?),
            )
            // Preserve the existing per-user WebView profile across upgrades.
            .data_directory(app.path().local_data_dir()?.join(storage_id))
            .visible(false)
            .title(if DESKTOP {
                "CareerOS"
            } else {
                "CareerOS Preview · Demo"
            })
            .inner_size(1280.0, 840.0)
            .min_inner_size(if DESKTOP { 480.0 } else { 800.0 }, 540.0)
            .zoom_hotkeys_enabled(DESKTOP)
            .on_navigation(move |url| allowed_navigation(policy.get(), url))
            .on_new_window(|url, _| {
                if external(&url) {
                    let _ = open::that_detached(url.as_str());
                }
                NewWindowResponse::Deny
            })
            .build()?;
            let (backend, launch) = Backend::start()?;
            origin
                .set(launch.join("/")?)
                .expect("Origin already pinned");
            app.manage(std::sync::Mutex::new(Some(backend)));
            #[cfg(feature = "desktop")]
            tray(app)?;
            window.navigate(launch)?;
            window.show()?;
            Ok(())
        })
        .on_window_event(|window, event| {
            #[cfg(feature = "desktop")]
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                use windows_sys::Win32::UI::WindowsAndMessaging::{IDNO, IDYES};
                match close_choice(window) {
                    IDYES => {
                        let state = window.state::<std::sync::Mutex<Option<Backend>>>();
                        if let Some(backend) = state.lock().unwrap().as_mut() {
                            backend.normal_exit = true;
                        };
                    }
                    IDNO => {
                        api.prevent_close();
                        if window.hide().is_ok() {
                            if let Some(icon) = window.app_handle().tray_by_id("status") {
                                let _ = icon.set_tooltip(Some(localized(
                                    "CareerOS · работает в фоне",
                                    "CareerOS · running in background",
                                )));
                            }
                        }
                    }
                    _ => api.prevent_close(),
                }
            }
            if matches!(event, tauri::WindowEvent::Destroyed) && window.label() == "main" {
                let state = window.state::<std::sync::Mutex<Option<Backend>>>();
                let _ = state.lock().unwrap().take();
            }
        })
        .run(context)
        .expect("CareerOS failed to start");
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn bootstrap_navigation_is_one_way() {
        let base = Url::parse("http://127.0.0.1:53121/").unwrap();
        let blank = Url::parse("about:blank").unwrap();
        assert!(allowed_navigation(None, &blank));
        assert!(!allowed_navigation(None, &base));
        assert!(!allowed_navigation(Some(&base), &blank));
        assert!(allowed_navigation(
            Some(&base),
            &base.join("launch#ticket").unwrap()
        ));
        assert!(!allowed_navigation(
            Some(&base),
            &Url::parse("http://127.0.0.1:53122/").unwrap()
        ));
        assert!(!allowed_navigation(
            Some(&base),
            &base.join("api/state").unwrap()
        ));
    }

    #[cfg(feature = "desktop")]
    #[test]
    fn stable_account_scope() {
        let suffix = account_suffix().unwrap();
        assert!(!suffix.is_empty() && suffix.bytes().all(|b| b.is_ascii_hexdigit()));
        assert_eq!(suffix, account_suffix().unwrap());
    }

    #[test]
    fn only_child_loopback_launch_is_accepted() {
        for (addr, valid) in [
            ("http://127.0.0.1:53121/launch#ticket", true),
            ("http://127.0.0.1:53121/launch", false),
            ("http://127.0.0.1:53121/launch?secret=x#ticket", false),
            ("http://127.0.0.1.example.org:53121/launch#ticket", false),
        ] {
            let msg = serde_json::json!({"protocol":1,"launch":addr});
            assert_eq!(parse_launch(&msg.to_string()).is_ok(), valid);
        }
    }

    #[test]
    fn no_external_handlers_for_local_or_privileged_schemes() {
        for address in [
            "file:///C:/test",
            "javascript:alert(0)",
            "http://localhost",
            "https://127.0.0.1",
            "tauri://localhost",
        ] {
            assert!(!external(&Url::parse(address).unwrap()));
        }
        assert!(external(&Url::parse("https://example.org").unwrap()));
    }
}
