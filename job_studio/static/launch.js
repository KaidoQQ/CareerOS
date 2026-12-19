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
    document.body.textContent = "Launch expired. Run start_job_studio.bat again.";
  }
})();
