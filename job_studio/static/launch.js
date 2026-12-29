(async () => {
  const ticket = location.hash.slice(1);
  history.replaceState(null, "", "/launch");
  try {
    const response = await fetch("/api/recovery/login", {
      method: "POST", redirect: "error", credentials: "omit", cache: "no-store",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ticket})
    });
    if (!response.ok) throw Error();
    const {session} = await response.json();
    if (!session) throw Error();
    sessionStorage.setItem("studioToken", session);
    location.replace("/");
  } catch {
    document.body.textContent = navigator.language.startsWith("ru")
      ? "Не удалось открыть сессию. Полностью закройте CareerOS и запустите снова."
      : "Could not open the session. Quit CareerOS completely and start it again.";
  }
})();
