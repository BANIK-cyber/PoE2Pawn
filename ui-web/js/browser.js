export function reloadPage() {
  location.reload();
}

export function readClipboardText() {
  return navigator.clipboard.readText();
}

export function setHash(value) {
  location.hash = value;
}

export function getHash() {
  return location.hash;
}

export function getSearch() {
  return location.search;
}

export function later(fn, ms) {
  setTimeout(fn, ms);
}
