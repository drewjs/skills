const list = document.getElementById("list");
const loading = document.getElementById("loading");
const error = document.getElementById("error");
const detail = document.getElementById("detail");
function money(value) {
  return "$" + Number(value).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
async function load() {
  const query = new URLSearchParams(location.search);
  if (query.get("fail") === "1") {
    loading.hidden = true;
    error.hidden = false;
    return;
  }
  const delay = query.get("delay") === "1" ? 400 : 40;
  await new Promise(function (resolve) { setTimeout(resolve, delay); });
  const rows = await (await fetch("invoices.json")).json();
  loading.hidden = true;
  rows.forEach(function (row) {
    const tr = document.createElement("tr");
    tr.tabIndex = 0;
    tr.innerHTML = "<td>" + row.id + "</td><td>" + row.customer + "</td><td>" + row.date + "</td><td class='amount'>" + money(row.amount) + "</td>";
    tr.addEventListener("click", function () {
      detail.hidden = false;
      detail.textContent = row.customer + " · " + row.id;
    });
    tr.addEventListener("keydown", function (event) {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        detail.hidden = false;
        detail.textContent = row.customer + " · " + row.id;
      }
    });
    list.appendChild(tr);
  });
}
load();
