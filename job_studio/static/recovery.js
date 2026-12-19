// Load before disconnection. Never fetch code from a port after losing trust in it.
const bytes = hex => Uint8Array.from(hex.match(/../g), pair => parseInt(pair, 16));
const hex = data => Array.from(data, b => b.toString(16).padStart(2, "0")).join("");

async function local(action, body) {
  const response = await fetch("/api/recovery/" + action, {
    method: "POST", mode: "same-origin", credentials: "omit", redirect: "error",
    cache: "no-store", headers: {"Content-Type": "application/json",
      "X-Studio-Token": sessionStorage.getItem("studioToken") || ""},
    body: JSON.stringify(body)
  });
  if (!response.ok) throw Error("Confirmation expired or unavailable");
  return response.json();
}

export const issue = () => local("issue", {});
export const take = id => local("take", {id});

// Only called on explicit confirmation in the disconnected tab.
export async function deposit(code, {owner, tab, filters, drafts}) {
  const match = /^C1\.([1-9]\d{0,4})\.([a-f0-9]{32})\.([a-f0-9]{64})\.([a-f0-9]{128})$/.exec(code.trim());
  if (!match || Number(match[1]) > 65535) throw Error("Invalid code");
  const [, port, id, secret, signature] = match;
  const encoder = new TextEncoder();
  const identity = await crypto.subtle.importKey("raw", bytes("__PUBLIC_KEY__"), "Ed25519", false, ["verify"]);
  const message = encoder.encode("C1." + port + "." + id + "." + secret);
  if (!await crypto.subtle.verify("Ed25519", identity, bytes(signature), message))
    throw Error("Different CareerOS installation");
  const data = encoder.encode(JSON.stringify({owner, tab, filters, drafts}));
  if (data.length > 99000) throw Error("Snapshot exceeds 99000 bytes");
  const key = await crypto.subtle.importKey("raw", bytes(secret), "AES-GCM", false, ["encrypt"]);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const additionalData = encoder.encode("C1." + port + "." + id + "." + location.origin);
  const encrypted = await crypto.subtle.encrypt({name: "AES-GCM", iv, additionalData}, key, data);
  const box = hex(iv) + hex(new Uint8Array(encrypted));
  await fetch("http://127.0.0.1:" + port + "/api/recovery/deposit", {
    method: "POST", mode: "no-cors", credentials: "omit",
    referrerPolicy: "no-referrer", body: JSON.stringify({id, box})
  });
  // Opaque response. Only the new tab can confirm receipt.
}
