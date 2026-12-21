// The right column 「Python 函式」: the file name and the whole program, one element for each line.
// While the student changes the program, edit.js has this column.

function showCodeSide(tool){
  if (EDIT) return;
  document.getElementById("code-side").replaceChildren(
    el("h2", {}, "Python 函式"),
    el("p", {class: "file"}, tool.file),
    ...(tool.text === null ? [programRow(tool), el("p", {class: "note"}, `不能在這裡顯示和修改程式：${tool.reason}`)]
      : [programRow(tool), codeLines(tool.text, tool.usable ? null : tool.line, placeList(tool.places))]));
}

// Python and this split count the lines in the same way. The number is only in CSS, so a copy of the text has no numbers.
function codeLines(text, brokenLine, places){
  const lines = text.split(/\r\n|\r|\n/);
  if (lines.length > 1 && lines.at(-1) === "") lines.pop();   // the end of the last line is not one more line
  return el("div", {class: "program", tabindex: "0", role: "region", "aria-label": "程式"},
    ...lines.map((line, i) => el("div", {class: i + 1 === brokenLine ? "line bad" : "line", "data-line": i + 1},
      el("span", {class: "text"}, ...linePieces(line, i + 1, places)))));
}
