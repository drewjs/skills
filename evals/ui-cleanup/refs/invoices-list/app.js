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
    const item = document.createElement("li");
    item.className = "row";
    item.tabIndex = 0;
    item.innerHTML = "<div class='customer'><strong>" + row.customer + "</strong><div>" + row.id + " · " + row.date + "</div></div><div class='amount'>" + money(row.amount) + "</div>";
    item.addEventListener("click", function () {
      detail.hidden = false;
      detail.textContent = row.customer + " · " + row.id;
    });
    item.addEventListener("keydown", function (event) {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        detail.hidden = false;
        detail.textContent = row.customer + " · " + row.id;
      }
    });
    list.appendChild(item);
  });
}
load();
