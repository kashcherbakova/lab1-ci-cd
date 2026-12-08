// Relative URL: in Kubernetes the browser talks to the Ingress host of the current
// environment (/api -> backend); with port-forward nginx proxies /api to the backend.
const API = "/api/items";

const form = document.getElementById("item-form");
const idInput = document.getElementById("item-id");
const nameInput = document.getElementById("item-name");
const descInput = document.getElementById("item-description");
const submitBtn = document.getElementById("submit-btn");
const cancelBtn = document.getElementById("cancel-btn");
const statusEl = document.getElementById("status");
const tbody = document.getElementById("items");

async function request(url, options = {}) {
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
  return response.status === 204 ? null : response.json();
}

function resetForm() {
  form.reset();
  idInput.value = "";
  submitBtn.textContent = "Додати";
  cancelBtn.hidden = true;
}

function render(items) {
  tbody.replaceChildren(...items.map((item) => {
    const row = document.createElement("tr");
    for (const value of [item.id, item.name, item.description]) {
      const cell = document.createElement("td");
      cell.textContent = value;
      row.append(cell);
    }
    const actions = document.createElement("td");
    const edit = document.createElement("button");
    edit.textContent = "Редагувати";
    edit.onclick = () => {
      idInput.value = item.id;
      nameInput.value = item.name;
      descInput.value = item.description;
      submitBtn.textContent = "Зберегти";
      cancelBtn.hidden = false;
    };
    const remove = document.createElement("button");
    remove.textContent = "Видалити";
    remove.className = "danger";
    remove.onclick = async () => {
      await request(`${API}/${item.id}`, { method: "DELETE" });
      load(`Об’єкт ${item.id} видалено`);
    };
    actions.append(edit, remove);
    row.append(actions);
    return row;
  }));
}

async function load(message = "") {
  try {
    const items = await request(API);
    render(items);
    statusEl.textContent = message || `Отримано об’єктів: ${items.length}`;
  } catch (error) {
    statusEl.textContent = `Помилка: ${error.message}`;
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const body = JSON.stringify({ name: nameInput.value, description: descInput.value });
  const id = idInput.value;
  try {
    if (id) await request(`${API}/${id}`, { method: "PUT", body });
    else await request(API, { method: "POST", body });
    resetForm();
    load(id ? `Об’єкт ${id} оновлено` : "Об’єкт додано");
  } catch (error) {
    statusEl.textContent = `Помилка: ${error.message}`;
  }
});

cancelBtn.addEventListener("click", resetForm);
load();
