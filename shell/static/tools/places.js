// 對照: the things in the left column and their places in the program light up together (docs/design/my-tools-page.md,
// section 2). An element of one thing has its key in data-item: "title", "tool_name", "purpose", "result", or
// "value:name" for one value. A piece of the program can belong to more than one thing: its keys have spaces between.

// [[key, place], ...] from tool.places of /api/tools. A broken tool has no places.
function placeList(places){
  if (!places) return [];
  return [
    ...["title", "tool_name", "purpose", "result"].flatMap(key => places[key].map(place => [key, place])),
    ...Object.entries(places.values).flatMap(([name, {parameter, label}]) =>
      [parameter, label].filter(Boolean).map(place => [`value:${name}`, place])),
  ];
}

// The text of one line of the program, cut where a place starts or ends. number: of the line, from 1.
function linePieces(line, number, list){
  const here = list.filter(([, place]) => place.line <= number && number <= place.end_line)
    .map(([key, place]) => ({key, first: place.line === number,
      from: place.line === number ? place.column : line.search(/\S|$/),   // not the spaces before the text
      to: place.end_line === number ? place.end_column : line.length}))
    .filter(part => part.from < part.to);
  const cuts = [...new Set([0, line.length, ...here.flatMap(part => [part.from, part.to])])].sort((a, b) => a - b);
  return cuts.slice(1).map((to, i) => {
    const from = cuts[i], text = line.slice(from, to);
    const parts = here.filter(part => part.from <= from && to <= part.to);
    if (!parts.length) return text;
    const keys = [...new Set(parts.map(part => part.key))].join(" ");
    // the keyboard stops one time at each place, at its start
    const stop = parts.some(part => part.first && part.from === from) ? {tabindex: "0"} : {};
    return el("span", {class: "place", "data-item": keys, ...stop}, text);
  });
}

let POINTED = null, FOCUSED = null;   // the element with data-item under the pointer, and the one of the keyboard

function lightUp(){
  const from = [POINTED, FOCUSED].find(element => element && element.isConnected);
  const keys = from ? from.dataset.item.split(" ") : [];
  for (const element of document.querySelectorAll("#tool [data-item]"))
    element.classList.toggle("lit", element.dataset.item.split(" ").some(key => keys.includes(key)));
}

const itemOf = target => target instanceof Element ? target.closest("[data-item]") : null;

function wirePlaces(){
  const both = document.getElementById("tool");
  both.addEventListener("pointerover", event => { POINTED = itemOf(event.target); lightUp(); });
  both.addEventListener("pointerleave", () => { POINTED = null; lightUp(); });
  both.addEventListener("focusin", event => {
    FOCUSED = itemOf(event.target);
    POINTED = null;   // the last action wins: a pointer that rests on the page must not hide the keyboard
    lightUp();
  });
  both.addEventListener("focusout", () => { FOCUSED = null; lightUp(); });
}
wirePlaces();
