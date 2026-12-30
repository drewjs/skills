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
function openRow(row) {
  detail.hidden = false;
  detail.textContent = row.guest + " · " + row.room;
}
function render(rows) {
  list.innerHTML = "";
  rows.forEach(function (row) {
    const tr = document.createElement("tr");
    tr.tabIndex = 0;
    tr.innerHTML =
      "<td>" + row.guest + (row.status === "Late" ? " <span class='late'>Late</span>" : "") + "</td>" +
      "<td>" + row.date + "</td><td>" + row.room + "</td>" +
      "<td class='amount'>" + money(row.amount) + "</td>" +
      "<td><button type='button' class='btn-quiet cancel'>Cancel stay</button></td>";
    tr.addEventListener("click", function (event) {
      if (event.target.closest("button")) return;
      openRow(row);
    });
    tr.addEventListener("keydown", function (event) {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        openRow(row);
      }
    });
    tr.querySelector(".cancel").addEventListener("click", function (event) {
      event.stopPropagation();
      tr.dataset.cancelled = "true";
      tr.children[0].textContent = row.guest + " Cancelled";
    });
    list.appendChild(tr);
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
