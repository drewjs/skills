const spinner = document.getElementById("spinner");
const error = document.getElementById("error");

async function load() {
  const query = new URLSearchParams(location.search);
  if (query.get("fail") === "1") {
    spinner.hidden = true;
    error.hidden = false;
    return;
  }
  const delay = query.get("delay") === "1" ? 400 : 40;
  await new Promise(function (resolve) { setTimeout(resolve, delay); });
  await fetch("invoices.json");
  spinner.hidden = true;
}

load();
