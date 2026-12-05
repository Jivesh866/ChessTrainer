const $ = (id) => document.getElementById(id);
let drill = null, state = null, selected = null, flipped = false, explorerRequest = 0;

async function api(url, data) {
  const options = data === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
  };
  const response = await fetch(url, options);
  const json = await response.json();
  if (!response.ok) throw new Error(json.error || "Request failed");
  return json;
}

async function run(task) {
  $("message").textContent = "";
  try { await task(); } catch (error) { $("message").textContent = error.message; }
}

function show(next) {
  state = next;
  selected = null;
  drawBoard();
  $("info").textContent = `Repertoire for ${state.color}. ${state.turn} to move.`;
  $("line").textContent = state.line.map((m, i) => (i % 2 ? "" : `${i / 2 + 1}. `) + m.san).join(" ");
  $("pgn").textContent = state.pgn;
  $("children").replaceChildren(...state.children.map((child) => {
    const button = document.createElement("button");
    button.textContent = child.san;
    button.onclick = () => play(child.uci);
    return button;
  }));
  if (!state.children.length) $("children").textContent = "No moves saved here yet.";
  if (!drill) explore();
}

function coordinate(kind, text) {
  const label = document.createElement("span");
  label.className = `coord coord-${kind}`;
  label.textContent = text;
  label.setAttribute("aria-hidden", "true");
  return label;
}

function drawBoard() {
  const files = flipped ? "hgfedcba" : "abcdefgh";
  const ranks = flipped ? "12345678" : "87654321";
  const squares = [];
  for (const rank of ranks) {
    for (const file of files) {
      const name = file + rank;
      const button = document.createElement("button");
      const dark = (file.charCodeAt(0) - 97 + Number(rank)) % 2 === 1;
      button.className = `sq ${dark ? "dark" : "light"}`;
      button.setAttribute("aria-label", name);
      const piece = state.pieces[name];
      if (piece) {
        const image = document.createElement("img");
        const white = piece === piece.toUpperCase();
        image.src = `/pieces/${white ? "w" : "b"}${piece.toLowerCase()}.svg`;
        image.alt = "";
        image.draggable = false;
        button.append(image);
      }
      // Rank numbers down the left edge, file letters along the bottom.
      if (file === files[0]) button.append(coordinate("rank", rank));
      if (rank === ranks[7]) button.append(coordinate("file", file));
      if (name === selected) button.classList.add("selected");
      if (selected && state.legal.some((m) => m.startsWith(selected + name))) {
        // Ring for captures (including en passant), dot for quiet moves.
        const enPassant = state.pieces[selected].toLowerCase() === "p" && selected[0] !== file;
        button.classList.add(piece || enPassant ? "capture" : "target");
      }
      button.onclick = () => clickSquare(name);
      squares.push(button);
    }
  }
  $("board").replaceChildren(...squares);
}

function clickSquare(name) {
  const matches = selected ? state.legal.filter((m) => m.startsWith(selected + name)) : [];
  if (matches.length && !(drill && drill.busy)) {
    if (matches.length > 1) choosePromotion(name, matches);
    else submitMove(matches[0]);
    return;
  }
  selected = state.legal.some((m) => m.startsWith(name)) ? name : null;
  drawBoard();
}

function submitMove(uci) {
  if (drill) run(() => answer(uci));
  else play(uci);
}

// A column of pieces opening from the promotion square towards the middle of the board.
function choosePromotion(target, moves) {
  const column = (flipped ? "hgfedcba" : "abcdefgh").indexOf(target[0]);
  const fromTop = (target[1] === "8") !== flipped;
  const color = target[1] === "8" ? "w" : "b";
  const overlay = document.createElement("div");
  overlay.className = "promotion";
  overlay.onclick = () => { selected = null; drawBoard(); };
  const menu = document.createElement("div");
  menu.className = `choices ${fromTop ? "from-top" : "from-bottom"}`;
  menu.style.left = `${column * 12.5}%`;
  for (const [kind, label] of [["q", "queen"], ["n", "knight"], ["r", "rook"], ["b", "bishop"]]) {
    const button = document.createElement("button");
    button.setAttribute("aria-label", `Promote to ${label}`);
    const image = document.createElement("img");
    image.src = `/pieces/${color}${kind}.svg`;
    image.alt = "";
    button.append(image);
    button.onclick = (event) => {
      event.stopPropagation();
      overlay.remove();
      selected = null;
      drawBoard();
      submitMove(moves.find((m) => m.endsWith(kind)));
    };
    menu.append(button);
  }
  const cancel = document.createElement("button");
  cancel.textContent = "×";
  cancel.setAttribute("aria-label", "Cancel promotion");
  menu.append(cancel); // its click bubbles to the overlay
  overlay.append(menu);
  $("board").append(overlay);
  menu.firstChild.focus();
}

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && document.querySelector(".promotion")) {
    selected = null;
    drawBoard();
  }
});

const play = (uci) => run(async () => show(await api("/api/move", { path: state.path, uci })));
const goTo = (path) => run(async () => show(await api("/api/state", { path })));

function resultBar(move) {
  const bar = document.createElement("div");
  bar.className = "results";
  bar.title = `White ${move.white}%, draw ${move.draws}%, Black ${move.black}%`;
  bar.setAttribute("role", "img");
  bar.setAttribute("aria-label", bar.title);
  for (const key of ["white", "draws", "black"]) {
    const part = document.createElement("span");
    part.className = key;
    part.style.width = `${move[key]}%`;
    // Narrow segments stay unlabelled; the tooltip still has the number.
    if (move[key] >= 12) part.textContent = `${Math.round(move[key])}%`;
    bar.append(part);
  }
  return bar;
}

async function explore() {
  const request = ++explorerRequest;
  $("explorer").replaceChildren();
  $("opening").textContent = "Loading...";
  const query = new URLSearchParams({ fen: state.fen, db: $("db").value, ratings: $("ratings").value });
  try {
    const data = await api(`/api/explorer?${query}`);
    if (request !== explorerRequest) return;
    $("opening").textContent = data.opening || (data.moves.length ? "" : "No games found.");
    $("explorer").replaceChildren(...data.moves.map((move) => {
      const row = document.createElement("tr");
      row.insertCell().textContent = move.san;
      row.insertCell().textContent = move.games.toLocaleString();
      row.insertCell().append(resultBar(move));
      row.onclick = () => play(move.uci);
      return row;
    }));
  } catch (error) {
    if (request === explorerRequest) $("opening").textContent = error.message;
  }
}

async function refreshSaved(list) {
  const names = list || (await api("/api/saved")).saved;
  $("saved").replaceChildren(...names.map((n) => new Option(n, n)));
}

for (const color of ["white", "black"]) {
  $(`new-${color}`).onclick = () => run(async () => {
    if (!confirm("Start a new repertoire? Unsaved changes will be lost.")) return;
    flipped = color === "black";
    $("name").value = "";
    show(await api("/api/new", { color }));
  });
}
$("save").onclick = () => run(async () => {
  const name = $("name").value.trim();
  const { saved } = await api("/api/save", { name });
  await refreshSaved(saved);
  $("saved").value = name;
  $("message").textContent = `Saved "${name}".`;
});
$("load").onclick = () => run(async () => {
  const name = $("saved").value;
  if (!name || !confirm(`Load "${name}"? Unsaved changes will be lost.`)) return;
  const next = await api("/api/load", { name });
  flipped = next.color === "black";
  $("name").value = name;
  show(next);
});
$("start").onclick = () => goTo([]);
$("back").onclick = () => goTo(state.path.slice(0, -1));
$("flip").onclick = () => { flipped = !flipped; drawBoard(); };
$("delete").onclick = () => run(async () => {
  if (state.path.length && confirm("Delete this move and everything after it?")) {
    show(await api("/api/delete", { path: state.path }));
  }
});
// Drill mode: the app plays the other side, you recall your own moves.
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function setDrillView(on) {
  $("drill-panel").hidden = !on;
  $("study-panel").hidden = on;
  for (const id of ["new-white", "new-black", "name", "save", "saved", "load", "start", "back", "delete"]) {
    $(id).disabled = on;
  }
  $("drill").textContent = on ? "Stop drill" : "Start drill";
}

async function startDrill() {
  const { color, lines } = await api("/api/lines");
  if (!lines.length) throw new Error("Add at least one move for your side before drilling.");
  for (let i = lines.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [lines[i], lines[j]] = [lines[j], lines[i]];
  }
  drill = { color, queue: lines, total: lines.length, done: 0, clean: 0, returnTo: state.path };
  flipped = color === "black";
  setDrillView(true);
  await startLine();
}

async function startLine() {
  const session = drill;
  session.line = session.queue.shift();
  session.missed = false;
  session.busy = true;
  $("progress").textContent = `Line ${session.done + 1} of ${session.total}`;
  const next = await api("/api/state", { path: [] });
  if (drill !== session) return;
  show(next);
  await advance();
}

// Play opponent moves until it is your turn.
async function advance() {
  const session = drill;
  session.busy = true;
  while (drill === session && state.turn !== session.color) {
    await pause(500);
    const next = await api("/api/state", { path: session.line.slice(0, state.path.length + 1) });
    if (drill === session) show(next);
  }
  session.busy = false;
}

async function answer(uci) {
  const session = drill;
  const expected = session.line[state.path.length];
  if (uci !== expected) {
    const saved = state.children.some((child) => child.uci === uci);
    if (!saved) session.missed = true;
    $("feedback").textContent = saved
      ? "That move is in your repertoire, but this line uses another one."
      : "Not in your repertoire. Try again.";
    selected = null;
    drawBoard();
    return;
  }
  session.busy = true;
  $("feedback").textContent = "Correct.";
  const next = await api("/api/state", { path: session.line.slice(0, state.path.length + 1) });
  if (drill !== session) return;
  show(next);
  if (state.path.length < session.line.length) return advance();

  session.done++;
  // A line with mistakes comes back at the end of the queue.
  if (session.missed) {
    session.queue.push(session.line);
    session.total++;
  } else {
    session.clean++;
  }
  await pause(900);
  if (drill !== session) return;
  if (session.queue.length) {
    $("feedback").textContent = "Next line.";
    return startLine();
  }
  $("progress").textContent = `Finished: ${session.clean} clean out of ${session.done} attempts.`;
  $("feedback").textContent = "Press Stop drill to go back to editing.";
}

async function stopDrill() {
  const path = drill.returnTo;
  drill = null;
  setDrillView(false);
  $("feedback").textContent = "";
  show(await api("/api/state", { path }));
}

$("drill").onclick = () => run(() => (drill ? stopDrill() : startDrill()));
$("hint").onclick = () => {
  if (!drill || drill.busy || state.path.length >= drill.line.length) return;
  const move = state.children.find((child) => child.uci === drill.line[state.path.length]);
  drill.missed = true;
  $("feedback").textContent = `Answer: ${move.san}`;
};
$("db").onchange = $("ratings").onchange = explore;

run(async () => { await refreshSaved(); show(await api("/api/state", { path: [] })); });