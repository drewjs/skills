const list = document.getElementById("list");
const loading = document.getElementById("loading");
const empty = document.getElementById("empty");
const error = document.getElementById("error");
const detail = document.getElementById("detail");
const filter = document.getElementById("filter");

function money(value) {
  return "$" + Number(value).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
function params() { return new URLSearchParams(location.search); }
function setQuery(value) {
  const next = params();
  if (value) next.set("q", value); else next.delete("q");
  const search = next.toString();
  history.replaceState(null, "", search ? "?" + search : location.pathname);
}
function render(rows) {
  list.innerHTML = "";
  rows.forEach(function (row) {
    const item = document.createElement("li");
    item.className = "row";
    item.tabIndex = 0;
    item.innerHTML =
      "<div><strong>" + row.guest + "</strong>" +
      (row.status === "Late" ? " <span class='late'>Late</span>" : "") +
      "<div>" + row.date + " · " + row.room + "</div></div>" +
      "<div class='amount'>" + money(row.amount) + "</div>" +
      "<button type='button' class='btn-quiet cancel'>Cancel stay</button>";
    item.addEventListener("click", function (event) {
      if (event.target.closest("button")) return;
      detail.hidden = false;
      detail.textContent = row.guest + " · " + row.room;
    });
    item.addEventListener("keydown", function (event) {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        detail.hidden = false;
        detail.textContent = row.guest + " · " + row.room;
      }
    });
    item.querySelector(".cancel").addEventListener("click", function (event) {
      event.stopPropagation();
      item.querySelector("strong").textContent = row.guest + " Cancelled";
    });
    list.appendChild(item);
  });
}
async function load() {
  const query = params();
  if (query.get("fail") === "1") {
    loading.hidden = true;
    error.hidden = false;
    return;
  }
  const delay = query.get("delay") === "1" ? 400 : 40;
  await new Promise(function (resolve) { setTimeout(resolve, delay); });
  const rows = await (await fetch("bookings.json")).json();
  const q = (filter.value || query.get("q") || "").toLowerCase();
  filter.value = filter.value || query.get("q") || "";
  const shown = rows.filter(function (row) { return !q || row.guest.toLowerCase().includes(q); });
  loading.hidden = true;
  empty.hidden = shown.length !== 0;
  render(shown);
}
filter.addEventListener("input", function () { setQuery(filter.value); load(); });
load();
