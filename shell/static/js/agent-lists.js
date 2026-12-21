// The two lists of step 2 (docs/design/make-agent.md, section 11.2.1): fold, places of the rows, height and scroll.
// "made" is 「這個專案在用」 (project-agents.js) and "other" is 「Space 裡其他的」 (space-agents.js).
// The backend gives the order. This file decides when a list takes it, so nothing jumps while the student looks at it.

const LISTS = {
  made: {title: "這個專案在用", most: 3, saved: "foldMade", rows: () => SET.project, key: row => projectKey(row),
         isSame: (one, other) => one.name === other.name},   // a name of a page got its agent
  other: {title: "Space 裡其他的", most: 5, saved: "foldOther", key: row => spaceKey(row),
          rows: () => !SET.space || (SET.space.failed && !SET.space.agents.length) ? null : SET.space.agents,   // null: nobody knows
          isSame: (one, other) => one.agent_id !== null && one.agent_id === other.agent_id},   // it can chat now
};

// ---------- fold
const FOLDS = {};         // what the student chose. A list that is not here is as at the first time
let OPEN_FOR_NOW = {};    // open until the 連線設定 closes: a page needs an agent, or the chat sent the student here
for (const id in LISTS){
  try {
    const saved = localStorage.getItem(LISTS[id].saved);
    if (saved === "0" || saved === "1") FOLDS[id] = saved === "1";
  } catch(e){}   // the browser keeps nothing
}
const isUnfolded = id => OPEN_FOR_NOW[id] ?? FOLDS[id] ?? id === "made";

// facts: HTML in the button, after the title. tool: a button next to it.
function foldHead(id, facts, tool = ""){
  return `<div class="foldhead"><h4 class="fold"><button type="button" class="nologin" id="fold-${id}" aria-expanded="${isUnfolded(id)}"
      aria-controls="body-${id}" onclick="toggleFold('${id}')"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>
      <span class="line"><span class="name">${LISTS[id].title}</span> ${facts}</span></button></h4>${tool}</div>`;
}
const foldBody = (id, body) => `<div class="foldbody" id="body-${id}" ${isUnfolded(id) ? "" : "hidden"}>${body}</div>`;
const countOf = n => `<span class="no">${n ? `${n} 個` : "還沒有"}</span>`;

function toggleFold(id){
  FOLDS[id] = !isUnfolded(id);
  delete OPEN_FOR_NOW[id];
  try { localStorage.setItem(LISTS[id].saved, FOLDS[id] ? "1" : "0"); } catch(e){}
  if (FOLDS[id]) takeNewOrder(id);
  renderProjectAgents(); renderSpaceAgents();
}

// ---------- the places of the rows
const PLACES = {};          // id: {order: the keys, rows: the last row of each key, firstUnused}. Not there: take the new order
const TO_TOP = new Set();   // the lists with a new order start at the top
let ORDER_WAITS = null;     // open: the 連線設定 opened. always: 重新讀取. The answer of the platform brings the order
const TOUCHED = new Set();  // the lists where the student did something since it opened
const UNUSED = 5;           // agents_order.UNUSED

function takeNewOrder(id){
  delete PLACES[id]; delete HEIGHTS[id];
  TO_TOP.add(id);
}

// The 連線設定 opened, or there is a new login.
function startLists(){
  OPEN_FOR_NOW = GO_TO_SPACE ? {other: true} : {};
  ORDER_WAITS = "open";
  TOUCHED.clear();
  NEED_SEEN = GO_TO_ROW = STATES_SAID = null; WORK_DONE = false;
  Object.keys(LISTS).forEach(takeNewOrder);
}

// New rows came. isLast: the platform answered, or nobody asks it.
function orderAfterAnswer(isLast){
  for (const id in LISTS)
    if (ORDER_WAITS === "always" ? isLast : ORDER_WAITS === "open" && !TOUCHED.has(id)) takeNewOrder(id);
  if (isLast) ORDER_WAITS = null;
}

function compareOrder(one, other){
  const a = [one.needed ? 0 : 1, ...one.order], b = [other.needed ? 0 : 1, ...other.order];
  return a.map((value, i) => value - b[i]).find(Boolean) || 0;
}

// The rows as they show: [{key, row, at}]. at: the index in the list of the backend. null: the agent left this list, and
// its row stays until the next order.
function placedRows(id){
  const {rows: read, key, isSame} = LISTS[id], rows = read();
  if (!rows) return [];
  const now = new Map(rows.map((row, at) => [key(row), {row, at}]));
  if (!PLACES[id]){
    const sorted = id === "made" ? [...rows].sort(compareOrder) : rows;
    const firstUnused = sorted.find(row => id === "made" && !row.needed && row.order[0] === UNUSED);
    PLACES[id] = {order: sorted.map(key), rows: {}, firstUnused: firstUnused && key(firstUnused)};
  }
  const place = PLACES[id], known = new Set(place.order);
  for (const [name, {row}] of now){
    if (!known.has(name)){
      const at = place.order.findIndex(old => !now.has(old) && isSame(place.rows[old], row));
      if (at < 0) place.order.push(name);
      else {
        if (place.firstUnused === place.order[at]) place.firstUnused = name;
        place.order[at] = name;
      }
    }
    place.rows[name] = row;
  }
  return place.order.map(name => ({key: name, ...(now.get(name) || {row: place.rows[name], at: null})}));
}

// ---------- a page needs an agent, and the row that the student just made
let NEED_SEEN = null;     // the number of the hint (page-hint.js) whose row came first already
let GO_TO_ROW = null;     // the row of 「這個專案在用」 to scroll to, after the next render
let ROWS_BEFORE = null;   // the rows when the 確認視窗 opened
let WORK_DONE = false;    // the window changed an agent, and the list did not come yet

// The page needs this row: open the list and go there, but not while the student works in the 連線設定.
function followNeed(needed){
  if (!needed) NEED_SEEN = null;
  const row = (SET.project || []).find(a => a.needed);
  if (!SETTINGS_OPEN || !needed || !row || needed.number === NEED_SEEN) return;
  NEED_SEEN = needed.number;
  if (document.getElementById("settings").contains(document.activeElement)) return;
  const key = projectKey(row);
  if (!isUnfolded("made")){ OPEN_FOR_NOW.made = true; delete HEIGHTS.made; }
  placedRows("made");
  const place = PLACES.made;
  if (place.firstUnused === key) place.firstUnused = place.order[place.order.indexOf(key) + 1];
  place.order = [key, ...place.order.filter(other => other !== key)];
  delete HEIGHTS.made;
  GO_TO_ROW = key;
}

const rememberRows = () => { ROWS_BEFORE = SET.project && new Set(SET.project.map(projectKey)); WORK_DONE = false; };

function followNewRow(){
  if (!WORK_DONE) return;
  WORK_DONE = false;
  const made = ROWS_BEFORE && (SET.project || []).find(a => a.file !== null && !ROWS_BEFORE.has(projectKey(a)));
  if (made) GO_TO_ROW = projectKey(made);
}

const rowElement = key => [...document.querySelectorAll("#settings [data-row]")].find(li => li.dataset.row === key);

function goToRow(){
  if (!GO_TO_ROW || AGENT_WINDOW || !SETTINGS_OPEN) return;
  const li = isUnfolded("made") && rowElement(GO_TO_ROW), box = document.getElementById("box-made");
  GO_TO_ROW = null;
  if (!li) return;
  box.scrollTop += topOf(li) - topOf(box);
  li.scrollIntoView({block: "nearest"});
}

// ---------- the height: so many rows, and a part of the next one
const HEIGHTS = {};   // id: {many, height}. It stays when a row changes, so the things below do not move
const PEEK = .45, MOST_OF_WINDOW = .6;

function fitLists(){
  for (const id in LISTS){
    const box = document.getElementById("box-" + id), {most, title} = LISTS[id];
    if (!box || !box.offsetHeight || !PLACES[id]) continue;   // folded, or closed, or the new order is not drawn yet
    const rows = [...box.querySelectorAll("li")].filter(li => !li.hidden), many = rows.length > most;
    if (!HEIGHTS[id] || HEIGHTS[id].many !== many) HEIGHTS[id] = {many, height: many ? heightFor(rows, most) : 0};
    box.style.maxHeight = many ? HEIGHTS[id].height + "px" : "";
    box.classList.toggle("scrolls", many);
    for (const [name, value] of [["role", "region"], ["aria-label", `${title}，可以捲動`], ["tabindex", "0"]])
      many ? box.setAttribute(name, value) : box.removeAttribute(name);
  }
}

function heightFor(rows, most){
  const limit = Math.floor(innerHeight * MOST_OF_WINDOW), borders = 2;
  for (let n = most; n > 0; n--){
    const height = Math.round(borders + rows.slice(0, n).reduce((sum, li) => sum + li.offsetHeight, 0) + rows[n].offsetHeight * PEEK);
    if (height <= limit) return height;
  }
  return limit;
}

function measureLists(){
  Object.keys(HEIGHTS).forEach(id => delete HEIGHTS[id]);
  keepPlace(() => {});
}

// ---------- each render keeps what the student sees in its place
let IS_DRAWING = false;
const topOf = element => element.getBoundingClientRect().top;

function keepPlace(draw){
  const pane = document.getElementById("settings"), view = pane.getBoundingClientRect(), was = pane.scrollTop;
  const isSeen = element => { const at = element.getBoundingClientRect(); return at.bottom > view.top + 1 && at.top < view.bottom; };
  const before = {};
  for (const id in LISTS){
    const box = document.getElementById("box-" + id);
    if (!box || !box.offsetHeight || TO_TOP.has(id)) continue;
    const top = Math.max(topOf(box), view.top), bottom = Math.min(box.getBoundingClientRect().bottom, view.bottom);
    const rows = [...box.querySelectorAll("li")].filter(li => !li.hidden && topOf(li) < bottom && li.getBoundingClientRect().bottom > top + 1);
    const row = rows.find(li => li.contains(document.activeElement)) || rows[0];
    before[id] = {scroll: box.scrollTop, key: row?.dataset.row, top: row && topOf(row) - topOf(box), inPane: row && topOf(row)};
  }
  // in the pane: the field or button with the focus, or else the first thing that shows
  const focused = document.activeElement, hasFocus = pane.contains(focused) && isSeen(focused);
  const focusedTop = hasFocus ? topOf(focused) : 0;
  const seen = Object.values(before).find(one => one.key !== undefined);
  const mark = [...pane.querySelectorAll(".fold button, #settings > div")].find(one => one.id && isSeen(one) && topOf(one) >= view.top);
  const markTop = mark && topOf(mark), markId = mark?.id;

  IS_DRAWING = true;
  try { draw(); } finally { IS_DRAWING = false; }
  if (!view.height) return;
  fitLists();
  for (const id in LISTS){
    const box = document.getElementById("box-" + id);
    if (!box || !box.offsetHeight || !PLACES[id]) continue;
    if (TO_TOP.delete(id)){ box.scrollTop = 0; continue; }
    if (!before[id]) continue;
    box.scrollTop = before[id].scroll;
    const row = before[id].key !== undefined && rowElement(before[id].key);
    if (row) box.scrollTop += topOf(row) - topOf(box) - before[id].top;
  }
  const now = document.activeElement;
  const [element, top] = hasFocus && pane.contains(now) && now.tagName === focused.tagName ? [now, focusedTop]
    : was === 0 ? [null, 0]
    : seen && rowElement(seen.key) ? [rowElement(seen.key), seen.inPane]
    : [markId && document.getElementById(markId), markTop];
  if (element){
    pane.scrollTop = was;
    pane.scrollTop += topOf(element) - top;
  }
  goToRow();
}

// ---------- one short sentence for a screen reader. It never reads the whole list again
let STATES_SAID = null;   // key: the row that the student heard about last
const NEWS = {not_sent: "建立好了", other_space: "建立好了", half: "建立好了",
              changed: "更新好了", half_updated: "更新好了", platform_changed: "更新好了"};

function sayInLists(text){ document.getElementById("lists-say").textContent = text; }

function sayNewStates(){
  if (SET.noAnswer) return;   // then the files alone say the states
  const before = STATES_SAID, rows = SET.project || [];
  STATES_SAID = new Map(rows.map(a => [projectKey(a), a]));
  if (!before || AGENT_WINDOW || !SETTINGS_OPEN) return;   // the 確認視窗 says its result itself
  const news = rows.map(a => ({name: a.name, old: before.get(projectKey(a))?.state, state: a.state, label: a.label}))
    .filter(({old, state}) => old !== undefined && old !== state)
    .map(({name, old, label}) => [name, label || NEWS[old]]).filter(([, text]) => text);
  if (news.length) sayInLists(news.length === 1 ? news[0].join("：") : `${news.length} 個 agent 的狀態改變了`);
}

// ---------- the student does something in a list
{
  const pane = document.getElementById("settings");
  const touch = ev => {
    const body = !IS_DRAWING && ev.target.closest(".foldbody");
    if (body) TOUCHED.add(body.id.slice("body-".length));
  };
  for (const kind of ["pointerdown", "wheel", "touchmove", "keydown", "focusin"]) pane.addEventListener(kind, touch, {passive: true});
  // Tab to a button that does not show: bring its whole row
  pane.addEventListener("focusin", ev => {
    const row = !IS_DRAWING && ev.target.matches(":focus-visible") && ev.target.closest(".scrolls [data-row]");
    if (!row) return;
    row.scrollIntoView({block: "nearest"});
    ev.target.scrollIntoView({block: "nearest"});   // a row can be higher than the list
  });
  let width = pane.offsetWidth;
  new ResizeObserver(() => {
    if (pane.offsetWidth === width) return;
    width = pane.offsetWidth;
    if (width) measureLists();
  }).observe(pane);
  addEventListener("resize", measureLists);
}
