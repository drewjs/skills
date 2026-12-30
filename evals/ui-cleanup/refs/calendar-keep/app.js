const list = document.getElementById("list");
const loading = document.getElementById("loading");
const error = document.getElementById("error");
const collapse = document.getElementById("collapse");

collapse.addEventListener("click", function () {
  list.hidden = !list.hidden;
});

async function load() {
  const query = new URLSearchParams(location.search);
  if (query.get("fail") === "1") {
    loading.hidden = true;
    error.hidden = false;
    return;
  }
  const delay = query.get("delay") === "1" ? 400 : 40;
  await new Promise(function (resolve) { setTimeout(resolve, delay); });
  const rows = await (await fetch("events.json")).json();
  loading.hidden = true;
  rows.forEach(function (row) {
    const item = document.createElement("li");
    item.className = "event " + row.kind;
    item.tabIndex = 0;
    item.textContent = row.time + " " + row.title;
    list.appendChild(item);
  });
}

load();
