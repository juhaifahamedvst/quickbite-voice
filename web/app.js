const $ = (id) => document.getElementById(id);
let line = null;

async function ask(path, options = {}) {
  const reply = await fetch(path, options);
  if (!reply.ok) throw new Error((await reply.json()).detail ?? reply.statusText);
  return reply.json();
}

// Words from outside only go in as text, never as HTML.
function add(list, className, ...parts) {
  const row = document.createElement("li");
  row.className = className;
  row.append(...parts);
  $(list).append(row);
  row.scrollIntoView({ block: "nearest" });
  return row;
}

async function dial() {
  // the browser takes our own voice out of the microphone: no echo, no self-interruption.
  // But it must not "clean" the sound. Our ear was tested with real noise, and hears that better
  const microphone = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: false, autoGainControl: true },
  });
  const sound = new AudioContext();
  await sound.audioWorklet.addModule("worklet.js");
  const node = new AudioWorkletNode(sound, "line", { outputChannelCount: [1] });
  sound.createMediaStreamSource(microphone).connect(node).connect(sound.destination);

  const socket = new WebSocket(`${location.origin.replace("http", "ws")}/call`);
  socket.binaryType = "arraybuffer";
  node.port.onmessage = ({ data }) => {
    if (socket.readyState === WebSocket.OPEN && socket.bufferedAmount < 64000) socket.send(data);
  };
  socket.onmessage = ({ data }) => {
    if (typeof data !== "string") return node.port.postMessage(data, [data]);
    hear(JSON.parse(data), node);
  };
  const hangUp = () => {
    microphone.getTracks().forEach((track) => track.stop());
    socket.close();
    sound.close();
    line = null;
    $("call").textContent = "Call";
  };
  socket.onclose = () => {
    if (line) hangUp();
  };
  return hangUp;
}

function hear(letter, node) {
  if (letter.stop) node.port.postMessage("stop");
  if (letter.problem) $("state").textContent = `No call: ${letter.problem}.`;
  if (letter.end) $("state").textContent = "The call is over.";
  if (letter.who) {
    add("talk", letter.who, letter.text);
    $("slip").hidden = !letter.slip;
    $("slip").textContent = `On your slip: ${letter.slip}`;
  }
}

$("call").onclick = async () => {
  if (line) {
    line();
    $("state").textContent = "You've hung up.";
    return;
  }
  $("talk").replaceChildren();
  $("state").textContent = "Calling…";
  try {
    line = await dial();
    $("call").textContent = "Hang up";
    $("state").textContent = "Just speak.";
  } catch (problem) {
    $("state").textContent = `No call: ${problem.message}`;
  }
};

function button(text, path) {
  const one = document.createElement("button");
  one.textContent = text;
  one.onclick = () => fetch(path, { method: "POST" }).then(cook);
  return one;
}

async function cook() {
  const [orders, notes] = await Promise.all([ask("orders"), ask("notes")]);
  $("orders").replaceChildren();
  $("notes").replaceChildren();
  for (const one of orders) {
    const price = `${(one.cents / 100).toFixed(2)} at the door`;
    const row = add("orders", one.state, `QB-${one.number}: ${one.slip}. ${one.address}, ${price}. `);
    if (one.state === "on its way") row.append("On its way.");
    else row.append(button(one.state === "new" ? "Start cooking" : "Send it", `orders/${one.number}/next`));
  }
  for (const one of notes)
    add("notes", "", `${one.customer}, ${one.kind}: “${one.words}” `, button("Done", `notes/${one.id}/done`));
}

async function show() {
  const me = await ask("me").catch(() => null);
  $("login").hidden = Boolean(me);
  $("logout").hidden = !me;
  $("phone").hidden = me?.role !== "customer";
  $("kitchen").hidden = me?.role !== "kitchen";
  if (me?.role === "kitchen") {
    await cook();
    setInterval(cook, 3000);
  }
}

$("login").onsubmit = async (event) => {
  event.preventDefault();
  try {
    await ask("login", { method: "POST", body: new FormData(event.target) });
    await show();
  } catch (problem) {
    alert(problem.message);
  }
};
$("logout").onclick = async () => {
  await fetch("logout", { method: "POST" });
  location.reload();
};
show();
