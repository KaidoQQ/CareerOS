(async () => {
  const wait = async fn => {
    for (let i = 0; i < 300; i++) {
      const result = fn();
      if (result) return result;
      await new Promise(resolve => setTimeout(resolve, 100));
    }
    throw Error("Preview element missing");
  };
  const card = await wait(() => Array.from(document.querySelectorAll(".job"))
    .find(el => el.textContent.includes("Python Engineer")));
  card.click();
  const field = await wait(() => document.querySelector('.detail textarea[aria-label="Черновик письма"]'));
  const reloaded = sessionStorage.getItem("test-reload") === "yes";
  if (reloaded) await wait(() => field.value === "Preview draft");
  const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set;
  setter.call(field, reloaded ? "Verified after reload" : "Preview draft");
  field.dispatchEvent(new Event("input", { bubbles: true }));
  await new Promise(resolve => setTimeout(resolve, 100));
  const save = await wait(() => Array.from(document.querySelectorAll(".detail button"))
    .find(el => !el.disabled && el.textContent.trim() === "Сохранить"));
  save.click();
  if (!reloaded) {
    await wait(() => document.body.innerText.includes("Сохранено"));
    sessionStorage.setItem("test-reload", "yes");
    location.reload();
  }
})();
