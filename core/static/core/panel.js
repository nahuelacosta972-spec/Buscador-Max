"use strict";
const $ = (s) => document.querySelector(s),
  esc = (v) =>
    String(v ?? "").replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );
const paths = {
  home: "M3 10l9-7 9 7v10H3z M9 20v-7h6v7",
  users:
    "M16 21v-3a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v3 M8.5 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M20 8a3 3 0 0 1 0 6 M23 21v-3a4 4 0 0 0-3-4",
  layers: "M12 3L2 8l10 5 10-5z M2 12l10 5 10-5 M2 16l10 5 10-5",
  source: "M6 3v6 M18 3v6 M4 9h16v4a8 8 0 0 1-16 0z M12 21v3",
  search: "M21 21l-6-6 M10 18a8 8 0 1 0 0-16 8 8 0 0 0 0 16",
  image: "M3 3h18v18H3z M3 16l6-6 5 5 3-3 4 4 M16 7h.01",
  key: "M15 14a7 7 0 1 0-5-5L2 17v5h5v-3h3v-3z M17 7h.01",
  clock: "M12 8v5l4 2 M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20",
  chart: "M4 21v-7 M10 21V9 M16 21V3 M22 21v-12",
  settings:
    "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8 M9 3l1-2h4l1 2 3 2 2 1v4l2 2-2 2v4l-2 1-3 2-1 2h-4l-1-2-3-2-2-1v-4l-2-2 2-2V6l2-1z",
  check: "M5 12l4 4L20 5",
  globe:
    "M2 12h20 M12 2c7 7 7 13 0 20-7-7-7-13 0-20 M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20",
  tool: "M14 6l4 4 4-4c2 6-3 10-8 8l-8 8-4-4 8-8c-2-5 2-10 8-8z",
  flask: "M9 2h6 M10 2v7L4 20h16L14 9V2 M8 14h8",
  database:
    "M3 6c0-5 18-5 18 0s-18 5-18 0v12c0 5 18 5 18 0V6 M3 12c0 5 18 5 18 0",
};
const icon = (n) =>
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[n] || paths.layers}"/></svg>`;
const sections = [
  ["summary", "Resumen", "home"],
  ["clients", "Clientes", "users"],
  ["profiles", "Perfiles", "layers"],
  ["sources", "Fuentes", "source"],
  ["search", "Buscador de prueba", "search"],
  ["library", "Biblioteca", "image"],
  ["credentials", "Credenciales", "key"],
  ["audit", "Auditoría", "clock"],
  ["limits", "Límites", "chart"],
  ["configuration", "Configuración", "settings"],
];
const descriptions = {
  summary: "Tu servicio universal de búsqueda, en un solo lugar.",
  clients: "Acceso, perfiles y permisos independientes para cada sistema.",
  profiles: "Reglas adaptables a cada rubro y cada búsqueda.",
  sources: "Catálogos autorizados y motores de búsqueda bajo control.",
  search: "Probá el motor y revisá por qué se clasifica cada resultado.",
  library: "Imágenes con procedencia, derechos y revisión humana.",
  credentials: "Claves individuales. Se muestran completas una sola vez.",
  audit: "Un registro de las acciones realizadas en el servicio.",
  limits: "Consultas, almacenamiento y concurrencia por cliente.",
  configuration:
    "Estado de la instalación y preferencias del buscador de prueba.",
};
let current = "summary",
  generation = 0,
  libraryPage = 1,
  auditPage = 1;
const csrf = () =>
  decodeURIComponent(
    document.cookie
      .split("; ")
      .find((x) => x.startsWith("csrftoken="))
      ?.split("=")[1] || "",
  );
async function api(path, method = "GET", body) {
  const response = await fetch("/api/v1/" + path, {
    method,
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
  let result;
  try {
    result = await response.json();
  } catch {
    throw Error("El servicio no respondió correctamente.");
  }
  if (!response.ok) {
    if (response.status === 401) {
      location.href = "/login/";
      throw Error("Sesión vencida.");
    }
    throw Error(
      result.error?.message ||
        result.detail ||
        "No se pudo completar la operación.",
    );
  }
  return result;
}
function toast(message) {
  $("#toast").textContent = message;
  $("#toast").hidden = false;
  setTimeout(() => ($("#toast").hidden = true), 4500);
}
function pill(value) {
  const map = {
    active: ["Activo", "green"],
    inactive: ["Suspendido", "red"],
    disabled: ["Deshabilitada", "red"],
    revoked: ["Revocada", "red"],
    operational: ["Operativo", "green"],
    degraded: ["Degradado", "orange"],
    unchecked: ["Sin comprobar", ""],
    approved: ["Aprobada", "green"],
    pending: ["Pendiente", "orange"],
    rejected: ["Rechazada", "red"],
    preferred: ["Preferente", "green"],
    review: ["Revisión", "orange"],
    excluded: ["Excluido", "red"],
  };
  const [label, color] = map[value] || [value, ""];
  return `<span class="pill ${color}">${esc(label)}</span>`;
}
const bytes = (n) => {
  if (!n) return "0 B";
  const i = Math.min(3, Math.floor(Math.log(n) / Math.log(1024)));
  return (
    (n / 1024 ** i).toLocaleString("es-AR", {
      maximumFractionDigits: i === 0 ? 0 : 1,
    }) +
    " " +
    ["B", "KiB", "MiB", "GiB"][i]
  );
};
const num = (n) => Number(n || 0).toLocaleString("es-AR");
const when = (v) =>
  new Date(v).toLocaleString("es-AR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
const empty = (title, text = "") =>
  `<div class="empty"><strong>${esc(title)}</strong>${esc(text)}</div>`;
const card = (title, type, body, link = "", span = "") =>
  `<section class="card ${span}"><div class="card-head">${icon(type)}<h2>${title}</h2>${link}</div>${body}</section>`;
const goLink = (id, text = "Ver todos") =>
  `<button class="text-link" data-go="${id}">${text} →</button>`;
function table(headers, rows) {
  return `<div class="table-wrap"><table><thead><tr>${headers.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
}
function showDialog(title, html) {
  $("#dialog-title").textContent = title;
  $("#dialog-content").innerHTML = html;
  $("#editor").showModal();
}
function closeDialog() {
  $("#editor").close();
  $("#dialog-content").replaceChildren();
}
$("#close-dialog").onclick = closeDialog;
$("#editor").addEventListener("cancel", () => {
  setTimeout(() => $("#dialog-content").replaceChildren(), 0);
});
$("#menu-toggle").onclick = () => document.body.classList.toggle("menu-open");
$("#navigation").innerHTML = sections
  .map(
    ([id, name, ico]) => `<button data-go="${id}">${icon(ico)}${name}</button>`,
  )
  .join("");
document.addEventListener("click", (e) => {
  const go = e.target.closest("[data-go]");
  if (go) navigate(go.dataset.go);
});
$("#global-search").addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    const query = e.target.value.toLocaleLowerCase("es");
    const found = sections.find((x) =>
      x[1].toLocaleLowerCase("es").includes(query),
    );
    if (found) {
      navigate(found[0]);
      e.target.value = "";
    } else toast("No se encontró esa sección.");
  }
});
document.addEventListener("keydown", (e) => {
  if (
    e.key === "/" &&
    !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)
  ) {
    e.preventDefault();
    $("#global-search").focus();
  }
});
window.addEventListener("hashchange", () =>
  navigate(location.hash.slice(1) || "summary", false),
);
async function navigate(id, update = true) {
  if (!sections.some((x) => x[0] === id)) id = "summary";
  current = id;
  const stamp = ++generation;
  if (update && location.hash !== "#" + id)
    history.replaceState(null, "", "#" + id);
  document.body.classList.remove("menu-open");
  document
    .querySelectorAll("nav button")
    .forEach((b) => b.classList.toggle("active", b.dataset.go === id));
  const name = sections.find((x) => x[0] === id)[1];
  $("#breadcrumb").textContent = name.toLocaleUpperCase("es");
  $("#page-title").textContent =
    id === "summary" ? "Panel de administración" : name;
  $("#page-description").textContent = descriptions[id];
  $("#page-actions").innerHTML = "";
  $("#content").innerHTML = empty("Cargando información…");
  try {
    const html = await views[id]();
    if (stamp !== generation) return;
    $("#content").innerHTML = html;
    document
      .querySelectorAll("[data-width]")
      .forEach((el) => (el.style.width = el.dataset.width + "%"));
    bind[id]?.();
  } catch (error) {
    if (stamp === generation)
      $("#content").innerHTML =
        `<div class="notice error">${esc(error.message)}</div><button id="retry">Reintentar</button>`;
    $("#retry")?.addEventListener("click", () => navigate(current));
  }
}
const views = {},
  bind = {};
views.summary = async () => {
  const [{ data: s }, { data: keys }, { data: assets }] = await Promise.all([
    api("admin/summary"),
    api("admin/credentials"),
    api("library"),
  ]);
  const metrics = [
    [
      "Clientes activos",
      s.active_clients,
      "users",
      "",
      "Sistemas con acceso habilitado",
    ],
    [
      "Consultas hoy",
      s.queries_today,
      "search",
      "green",
      s.average_ms + " ms de respuesta media",
    ],
    [
      "Imágenes verificadas",
      s.verified_images,
      "image",
      "purple",
      "Revisadas y aprobadas",
    ],
    [
      "Fuentes activas",
      s.active_sources,
      "layers",
      "orange",
      s.degraded_today + " búsquedas degradadas hoy",
    ],
  ];
  const clients = s.clients.length
    ? table(
        ["Cliente", "Perfil", "Estado"],
        s.clients.map(
          (c) =>
            `<tr><td><strong>${esc(c.name)}</strong></td><td>${c.profiles.map((x) => `<span class="pill">${esc(x)}</span>`).join(" ")}</td><td>${pill(c.active ? "active" : "inactive")}</td></tr>`,
        ),
      )
    : empty(
        "Tu primer cliente te está esperando",
        "Crealo para conectar un sistema externo.",
      );
  const profiles = `<div class="profile-cards">${s.profiles
    .slice(0, 3)
    .map(
      (p, i) =>
        `<div class="profile-card">${icon(["globe", "tool", "flask"][i])}<strong>${esc(p.name)}</strong><p>${esc(p.description)}</p></div>`,
    )
    .join("")}</div>`;
  const sources =
    `<div class="source-line">${icon("database")}<strong>Base de datos</strong>${pill("operational")}</div>` +
    s.sources
      .slice(0, 4)
      .map(
        (x) =>
          `<div class="source-line">${icon("source")}<strong>${esc(x.name)}</strong>${pill(x.enabled ? x.state : "disabled")}</div>`,
      )
      .join("") +
    `<div class="source-line">${icon("image")}<strong>Biblioteca</strong>${s.storage.available ? '<span class="pill green">Disponible</span>' : '<span class="pill orange">Sin montar</span>'}</div>`;
  const credentials = keys.length
    ? keys
        .slice(0, 3)
        .map(
          (k) =>
            `<div class="credential-preview"><div><strong>${esc(k.client_name)}</strong><div class="sub muted">${esc(k.label)}</div></div><code>${esc(k.prefix)}••••••</code>${pill(k.revoked ? "revoked" : "active")}</div>`,
        )
        .join("")
    : empty(
        "Cada cliente, su propia clave",
        "Generá una credencial después de crear el cliente.",
      );
  const activity = s.recent_activity.length
    ? s.recent_activity
        .slice(0, 5)
        .map(
          (a) =>
            `<div class="activity"><span class="activity-icon">${icon("check")}</span><div>${esc(actionName(a.action))}<div class="sub">${esc(a.actor)}</div></div><time>${when(a.created_at)}</time></div>`,
        )
        .join("")
    : empty("Todo listo para empezar", "Las acciones aparecerán acá.");
  const library = assets.length
    ? `<div class="library-strip">${assets
        .slice(0, 8)
        .map(
          (a) =>
            `<img src="${esc(a.preview_url)}" alt="${esc(a.title)}" loading="lazy">`,
        )
        .join("")}</div>`
    : empty(
        "Una biblioteca con identidad propia",
        "Importá imágenes permitidas desde el buscador de prueba.",
      );
  const storage = s.storage;
  const max = Math.max(...s.usage.map((x) => x.count), 1);
  const usage = s.usage.length
    ? s.usage
        .slice(0, 4)
        .map(
          (u) =>
            `<div class="usage"><span>${esc(u.client__name)}</span><div class="bar"><span data-width="${Math.round((u.count / max) * 100)}"></span></div><b>${num(u.count)}</b></div>`,
        )
        .join("")
    : '<p class="muted">Todavía no hay consultas hoy.</p>';
  return `<div class="cards">${metrics.map(([label, value, ico, color, sub]) => `<div class="metric"><div class="metric-icon ${color}">${icon(ico)}</div><div><div class="metric-label">${label}</div><div class="metric-value">${num(value)}</div><small>${sub}</small></div></div>`).join("")}</div><div class="dashboard-grid">${card("Clientes conectados", "users", clients, goLink("clients"))}${card("Perfiles de búsqueda", "layers", profiles, goLink("profiles", "Configurar"))}${card("Estado de fuentes", "source", sources, goLink("sources", "Administrar"))}${card("Credenciales y acceso", "key", credentials, goLink("credentials", "Gestionar"), "span2")}${card("Actividad reciente", "clock", activity, goLink("audit", "Ver auditoría"))}${card("Biblioteca de imágenes", "image", library, goLink("library", "Ver biblioteca"))}${card("Almacenamiento y uso", "chart", `<div class="storage-grid"><div><h3>Biblioteca</h3><div class="storage-number">${bytes(storage.library_used)}</div><div class="muted">de ${bytes(storage.limit)} permitidos</div><div class="bar"><span data-width="${Math.min(100, Math.round((storage.library_used / storage.limit) * 100))}"></span></div><p class="muted">${storage.available ? bytes(storage.free) + " libres en el volumen" : "Esperando almacenamiento disponible"}</p></div><div><h3>Consultas por cliente · hoy</h3>${usage}</div></div>`, "", "span2")}</div>`;
};
function actionName(action) {
  const names = {
    "search.products": "Búsqueda de productos",
    "search.images": "Búsqueda de imágenes",
    "client.create": "Cliente creado",
    "client.update": "Cliente actualizado",
    "credential.create": "Credencial generada",
    "credential.rotate": "Credencial rotada",
    "credential.revoke": "Credencial revocada",
    "profile.create": "Perfil creado",
    "profile.update": "Reglas actualizadas",
    "source.create": "Fuente creada",
    "source.update": "Fuente actualizada",
    "source.check": "Fuente comprobada",
    "image.import": "Imagen importada",
    "image.approved": "Imagen aprobada",
    "image.rejected": "Imagen rechazada",
    "image.pending": "Imagen pendiente",
    "image.share": "Acceso compartido actualizado",
    "image.duplicate": "Imagen duplicada detectada",
    "operator.sources": "Fuentes de prueba actualizadas",
    "product.index": "Producto indexado",
    "batch.create": "Lote encolado",
    "catalog.index": "Catálogo indexado",
    "error.internal": "Error interno registrado",
  };
  return names[action] || action;
}
let clientRows = [],
  profileRows = [],
  sourceRows = [],
  keyRows = [],
  assetRows = [];
views.clients = async () => {
  const [{ data: c }, { data: p }, { data: s }] = await Promise.all([
    api("admin/clients"),
    api("admin/profiles"),
    api("admin/sources"),
  ]);
  clientRows = c;
  profileRows = p;
  sourceRows = s;
  $("#page-actions").innerHTML =
    '<button class="primary" id="new-client">+ Nuevo cliente</button>';
  return card(
    "Sistemas conectados",
    "users",
    c.length
      ? table(
          ["Cliente", "Perfiles", "Permisos", "Consultas hoy", "Estado", ""],
          c.map(
            (x) =>
              `<tr><td><strong>${esc(x.name)}</strong><div class="sub">${esc(x.id.slice(0, 12))}</div></td><td>${x.profiles.map((p) => `<span class="pill">${esc(p)}</span>`).join(" ")}</td><td>${esc(x.permissions.join(", "))}</td><td>${num(x.day_count)} / ${num(x.per_day)}</td><td>${pill(x.active ? "active" : "inactive")}</td><td><button class="small" data-edit-client="${x.id}">Administrar</button></td></tr>`,
          ),
        )
      : empty(
          "Todavía no hay clientes",
          "Creá el primero para asignar perfiles y generar una clave.",
        ),
  );
};
bind.clients = () => {
  $("#new-client").onclick = () => clientEditor();
  document
    .querySelectorAll("[data-edit-client]")
    .forEach(
      (b) =>
        (b.onclick = () =>
          clientEditor(clientRows.find((c) => c.id === b.dataset.editClient))),
    );
};
const input = (label, name, value = "", type = "text", extra = "") =>
  `<label>${esc(label)}<input name="${name}" type="${type}" value="${esc(value)}" ${extra}></label>`;
const checks = (label, name, options, selected = []) =>
  `<label class="full">${esc(label)}</label><div class="check-group full">${options.map(([value, text]) => `<label><input type="checkbox" name="${name}" value="${esc(value)}" ${selected.includes(value) ? "checked" : ""}>${esc(text)}</label>`).join("")}</div>`;
function formDialog(title, content, onSave) {
  showDialog(
    title,
    `<form id="edit-form"><div class="form-grid">${content}</div><div id="form-error"></div><div class="form-actions"><button type="button" id="cancel-edit">Cancelar</button><button class="primary" type="submit">Guardar cambios</button></div></form>`,
  );
  $("#cancel-edit").onclick = closeDialog;
  $("#edit-form").onsubmit = async (e) => {
    e.preventDefault();
    const button = e.submitter;
    button.disabled = true;
    try {
      await onSave(new FormData(e.target), e.target);
      closeDialog();
      toast("Cambios guardados");
      navigate(current);
    } catch (error) {
      $("#form-error").innerHTML =
        `<div class="notice error">${esc(error.message)}</div>`;
    } finally {
      button.disabled = false;
    }
  };
}
const permissions = [
  ["search", "Buscar"],
  ["library", "Consultar biblioteca"],
  ["import", "Importar imágenes"],
  ["approve", "Aprobar imágenes"],
  ["batch", "Procesar lotes"],
  ["deliver", "Entregar original autorizado"],
];
function clientEditor(c) {
  const x = c || {
    name: "",
    active: true,
    profiles: ["universal"],
    sources: [],
    permissions: ["search", "library"],
    per_minute: 30,
    per_day: 1000,
    storage_limit: 1024 ** 3,
    max_concurrent: 1,
    configuration: {},
  };
  formDialog(
    c ? "Administrar cliente" : "Nuevo cliente",
    input("Nombre", "name", x.name, "text", 'required maxlength="120"') +
      `<label>Estado<select name="active"><option value="true" ${x.active ? "selected" : ""}>Activo</option><option value="false" ${!x.active ? "selected" : ""}>Suspendido</option></select></label>` +
      checks(
        "Perfiles autorizados",
        "profiles",
        profileRows.map((p) => [p.slug, p.name]),
        x.profiles,
      ) +
      checks(
        "Fuentes autorizadas · hasta 4",
        "sources",
        sourceRows.map((s) => [String(s.id), s.name]),
        x.sources.map(String),
      ) +
      checks("Permisos", "permissions", permissions, x.permissions) +
      input(
        "Consultas por minuto",
        "per_minute",
        x.per_minute,
        "number",
        'min="0" max="10000" required',
      ) +
      input(
        "Consultas por día",
        "per_day",
        x.per_day,
        "number",
        'min="0" max="1000000" required',
      ) +
      input(
        "Almacenamiento · MiB",
        "storage_mib",
        x.storage_limit / 1024 ** 2,
        "number",
        'min="0" max="1048576" required',
      ) +
      input(
        "Búsquedas simultáneas",
        "max_concurrent",
        x.max_concurrent,
        "number",
        'min="1" max="4" required',
      ),
    async (f) =>
      api("admin/clients" + (c ? "/" + c.id : ""), c ? "PUT" : "POST", {
        name: f.get("name"),
        active: f.get("active") === "true",
        profiles: f.getAll("profiles"),
        sources: f.getAll("sources").map(Number),
        permissions: f.getAll("permissions"),
        per_minute: Number(f.get("per_minute")),
        per_day: Number(f.get("per_day")),
        storage_limit: Math.round(Number(f.get("storage_mib")) * 1024 ** 2),
        max_concurrent: Number(f.get("max_concurrent")),
        configuration: x.configuration,
      }),
  );
}
views.credentials = async () => {
  const [{ data: k }, { data: c }] = await Promise.all([
    api("admin/credentials"),
    api("admin/clients"),
  ]);
  keyRows = k;
  clientRows = c;
  $("#page-actions").innerHTML =
    '<button class="primary" id="new-key">+ Generar credencial</button>';
  return (
    '<div class="notice">Las claves completas se muestran al generarlas. Después solo se conserva un verificador seguro. La rotación revoca inmediatamente la clave anterior.</div>' +
    card(
      "Credenciales por cliente",
      "key",
      k.length
        ? table(
            [
              "Cliente / etiqueta",
              "Identificador visible",
              "Permisos",
              "Estado",
              "Acciones",
            ],
            k.map(
              (x) =>
                `<tr><td><strong>${esc(x.client_name)}</strong><div class="sub">${esc(x.label)}</div></td><td><code>${esc(x.prefix)}••••••</code></td><td>${esc(x.permissions.join(", "))}</td><td>${pill(x.revoked ? "revoked" : "active")}</td><td>${x.revoked ? "—" : `<div class="actions-inline"><button class="small" data-rotate="${x.id}">Rotar</button><button class="small danger" data-revoke="${x.id}">Revocar</button></div>`}</td></tr>`,
            ),
          )
        : empty(
            "Sin credenciales",
            "Cada sistema externo usa su propia clave.",
          ),
    )
  );
};
function keyOnce(data) {
  showDialog(
    "Guardá esta clave ahora",
    `<div class="notice">Se muestra una sola vez. Guardala en el sistema autorizado o en un gestor de contraseñas.</div><div class="key-once">${esc(data.key_once)}</div><div class="form-actions"><button class="primary" id="key-done">Ya la guardé</button></div>`,
  );
  $("#key-done").onclick = () => {
    closeDialog();
    navigate("credentials");
  };
}
bind.credentials = () => {
  $("#new-key").onclick = () => {
    if (!clientRows.some((c) => c.active)) {
      toast("Primero creá un cliente activo.");
      return;
    }
    formDialog(
      "Generar credencial",
      `<label>Cliente<select name="client_id">${clientRows
        .filter((c) => c.active)
        .map((c) => `<option value="${c.id}">${esc(c.name)}</option>`)
        .join("")}</select></label>` +
        input("Etiqueta", "label", "", "text", "required") +
        checks(
          "Permisos · deben estar habilitados en el cliente",
          "permissions",
          permissions,
          ["search", "library"],
        ),
      async (f) => {
        const { data } = await api("admin/credentials", "POST", {
          client_id: f.get("client_id"),
          label: f.get("label"),
          permissions: f.getAll("permissions"),
        });
        setTimeout(() => keyOnce(data), 10);
      },
    );
  };
  document.querySelectorAll("[data-rotate]").forEach(
    (b) =>
      (b.onclick = () =>
        confirmAction(
          "Rotar credencial",
          "El sistema que usa la clave actual deberá recibir la nueva.",
          async () => {
            const { data } = await api(
              "admin/credentials/" + b.dataset.rotate + "/rotate",
              "POST",
            );
            keyOnce(data);
          },
        )),
  );
  document.querySelectorAll("[data-revoke]").forEach(
    (b) =>
      (b.onclick = () =>
        confirmAction(
          "Revocar credencial",
          "La clave dejará de funcionar inmediatamente.",
          async () => {
            await api(
              "admin/credentials/" + b.dataset.revoke + "/revoke",
              "POST",
            );
            navigate("credentials");
            toast("Credencial revocada");
          },
        )),
  );
};
function confirmAction(title, text, action) {
  showDialog(
    title,
    `<p class="muted">${esc(text)}</p><div id="confirm-error"></div><div class="form-actions"><button id="confirm-cancel">Cancelar</button><button class="primary" id="confirm-ok">Confirmar</button></div>`,
  );
  $("#confirm-cancel").onclick = closeDialog;
  $("#confirm-ok").onclick = async () => {
    closeDialog();
    try {
      await action();
    } catch (e) {
      toast(e.message);
    }
  };
}
views.profiles = async () => {
  const { data } = await api("admin/profiles");
  profileRows = data;
  $("#page-actions").innerHTML =
    '<button id="new-profile" class="primary">+ Nuevo perfil</button>';
  return `<div class="settings-grid">${data.map((p) => card(esc(p.name), "layers", `<p class="muted">${esc(p.description)}</p><div class="setting-value">${Object.keys(p.rules.attributes || {}).length}</div><p class="muted">atributos configurables</p><button class="small" data-edit-profile="${esc(p.slug)}">Editar reglas →</button>`)).join("")}</div>`;
};
bind.profiles = () => {
  $("#new-profile").onclick = () => profileEditor();
  document
    .querySelectorAll("[data-edit-profile]")
    .forEach(
      (b) =>
        (b.onclick = () =>
          profileEditor(
            profileRows.find((p) => p.slug === b.dataset.editProfile),
          )),
    );
};
function ruleRow(key = "", r = {}) {
  return `<div class="rule-row"> <input class="rule-key" aria-label="Identificador del atributo" placeholder="volumen" value="${esc(key)}" pattern="[a-z][a-z0-9_]{0,39}" required><select class="rule-type" aria-label="Tipo"><option value="text" ${r.type === "text" ? "selected" : ""}>Texto</option><option value="measure" ${r.type === "measure" ? "selected" : ""}>Medida</option></select><select class="rule-dimension" aria-label="Unidad">${[
    ["", "Sin unidad"],
    ["volume", "Volumen"],
    ["weight", "Peso"],
    ["length", "Longitud"],
    ["power", "Potencia"],
    ["voltage", "Voltaje"],
  ]
    .map(
      ([v, l]) =>
        `<option value="${v}" ${r.dimension === v ? "selected" : ""}>${l}</option>`,
    )
    .join(
      "",
    )}</select><input class="rule-weight" aria-label="Peso de la regla" type="number" min="1" max="100" value="${r.weight || 1}"><label><input class="rule-required" type="checkbox" ${r.required ? "checked" : ""}>Oblig.</label><button class="icon-button remove-rule" type="button" aria-label="Eliminar atributo">×</button><label class="full">Equivalencias · una por línea, alternativa=valor<textarea class="rule-aliases" rows="2">${esc(
    Object.entries(r.equivalences || {})
      .map(([k, v]) => k + "=" + v)
      .join("\n"),
  )}</textarea></label></div>`;
}
function profileEditor(p) {
  const x = p || {
    slug: "",
    name: "",
    description: "",
    rules: { attributes: {}, threshold: 0.8, exclusions: [] },
  };
  formDialog(
    p ? "Editar perfil" : "Nuevo perfil",
    input("Nombre", "name", x.name, "text", "required") +
      input(
        "Identificador",
        "slug",
        x.slug,
        "text",
        `required pattern="[a-z0-9_-]{1,50}" ${p ? "readonly" : ""}`,
      ) +
      `<label class="full">Descripción<input name="description" value="${esc(x.description)}" maxlength="300"></label>` +
      input(
        "Umbral de coincidencia textual · 0 a 1",
        "threshold",
        x.rules.threshold ?? 0.8,
        "number",
        'min="0" max="1" step="0.05" required',
      ) +
      input(
        "Excluir términos · separados por coma",
        "exclusions",
        (x.rules.exclusions || []).join(", "),
      ) +
      `<div class="full"><h3>Atributos y reglas</h3><p class="muted">Las medidas equivalentes se comparan sin redondeos. Una coincidencia textual nunca aprueba la imagen.</p><div id="rules-editor">${Object.entries(
        x.rules.attributes || {},
      )
        .map(([k, v]) => ruleRow(k, v))
        .join(
          "",
        )}</div><button class="small" type="button" id="add-rule">+ Agregar atributo</button></div>`,
    async (f, form) => {
      const attributes = {};
      form.querySelectorAll(".rule-row").forEach((row) => {
        const key = row.querySelector(".rule-key").value;
        if (attributes[key]) throw Error("Hay atributos repetidos.");
        const aliases = {};
        row
          .querySelector(".rule-aliases")
          .value.split("\n")
          .filter(Boolean)
          .forEach((line) => {
            const i = line.indexOf("=");
            if (i < 1)
              throw Error("Usá alternativa=valor en las equivalencias.");
            aliases[line.slice(0, i).trim()] = line.slice(i + 1).trim();
          });
        const dim = row.querySelector(".rule-dimension").value;
        attributes[key] = {
          type: row.querySelector(".rule-type").value,
          weight: Number(row.querySelector(".rule-weight").value),
          required: row.querySelector(".rule-required").checked,
          equivalences: aliases,
          ...(dim ? { dimension: dim } : {}),
        };
      });
      await api(
        "admin/profiles" + (p ? "/" + p.slug : ""),
        p ? "PUT" : "POST",
        {
          slug: f.get("slug"),
          name: f.get("name"),
          description: f.get("description"),
          rules: {
            attributes,
            threshold: Number(f.get("threshold")),
            exclusions: f
              .get("exclusions")
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean),
          },
        },
      );
    },
  );
  $("#add-rule").onclick = () =>
    $("#rules-editor").insertAdjacentHTML("beforeend", ruleRow());
  $("#rules-editor").onclick = (e) => {
    if (e.target.closest(".remove-rule"))
      e.target.closest(".rule-row").remove();
  };
}
views.sources = async () => {
  const { data } = await api("admin/sources");
  sourceRows = data;
  $("#page-actions").innerHTML =
    '<button id="new-source" class="primary">+ Agregar fuente</button>';
  return (
    '<div class="notice">Activá únicamente fuentes autorizadas. El rastreo y las importaciones respetan robots.txt; si no puede verificarse, se bloquean.</div>' +
    card(
      "Fuentes de búsqueda",
      "source",
      data.length
        ? table(
            [
              "Fuente",
              "Tipo",
              "Autorización",
              "Estado",
              "Última comprobación",
              "Acciones",
            ],
            data.map(
              (s) =>
                `<tr><td><strong>${esc(s.name)}</strong><div class="sub">${esc(s.base_url)}</div></td><td>${s.kind === "searxng" ? "Metabúsqueda" : "Catálogo"}</td><td>${s.terms_accepted ? "Registrada" : "Pendiente"}${s.import_allowed ? '<div class="sub">Importación permitida</div>' : ""}</td><td>${pill(s.enabled ? s.state : "disabled")}${s.error_code ? `<div class="sub">${esc(s.error_code)}</div>` : ""}</td><td>${s.last_checked_at ? when(s.last_checked_at) : "—"}</td><td><div class="actions-inline"><button class="small" data-edit-source="${s.id}">Editar</button><button class="small" data-check-source="${s.id}" ${!s.enabled ? "disabled" : ""}>Comprobar</button></div></td></tr>`,
            ),
          )
        : empty(
            "Sin fuentes configuradas",
            "El índice local funciona de forma independiente.",
          ),
    )
  );
};
bind.sources = () => {
  $("#new-source").onclick = () => sourceEditor();
  document
    .querySelectorAll("[data-edit-source]")
    .forEach(
      (b) =>
        (b.onclick = () =>
          sourceEditor(
            sourceRows.find((s) => s.id === Number(b.dataset.editSource)),
          )),
    );
  document.querySelectorAll("[data-check-source]").forEach(
    (b) =>
      (b.onclick = async () => {
        b.disabled = true;
        try {
          const { data } = await api(
            "admin/sources/" + b.dataset.checkSource + "/check",
            "POST",
          );
          toast(
            data.state === "operational"
              ? "Fuente operativa"
              : "Fuente degradada: " + data.error_code,
          );
          navigate("sources");
        } catch (e) {
          toast(e.message);
          b.disabled = false;
        }
      }),
  );
};
function sourceEditor(s) {
  const x = s || {
    name: "",
    kind: "catalog",
    base_url: "",
    enabled: false,
    terms_accepted: false,
    import_allowed: false,
    trusted_internal: false,
    usage_notes: "",
    interval_seconds: 2,
  };
  formDialog(
    s ? "Administrar fuente" : "Nueva fuente",
    input("Nombre", "name", x.name, "text", "required") +
      `<label>Tipo<select name="kind"><option value="catalog" ${x.kind === "catalog" ? "selected" : ""}>Catálogo autorizado</option><option value="searxng" ${x.kind === "searxng" ? "selected" : ""}>SearXNG</option></select></label><label class="full">URL base<input name="base_url" type="url" required value="${esc(x.base_url)}"></label>` +
      input(
        "Intervalo mínimo · segundos",
        "interval_seconds",
        x.interval_seconds,
        "number",
        'min="1" max="86400" required',
      ) +
      `<label>Estado<select name="enabled"><option value="false" ${!x.enabled ? "selected" : ""}>Deshabilitada</option><option value="true" ${x.enabled ? "selected" : ""}>Habilitada</option></select></label><label class="full">Permiso y condiciones de utilización<textarea name="usage_notes" maxlength="500" placeholder="Indicá permiso, alcance y restricciones de la fuente.">${esc(x.usage_notes)}</textarea></label>` +
      checks(
        "Autorizaciones",
        "flags",
        [
          ["terms_accepted", "Permiso de consulta registrado"],
          ["import_allowed", "Permitir importación de imágenes"],
          ["trusted_internal", "Motor SearXNG interno de confianza"],
        ],
        [
          ...["terms_accepted", "import_allowed", "trusted_internal"].filter(
            (k) => x[k],
          ),
        ],
      ),
    async (f) => {
      const flags = f.getAll("flags");
      await api("admin/sources" + (s ? "/" + s.id : ""), s ? "PUT" : "POST", {
        name: f.get("name"),
        kind: f.get("kind"),
        base_url: f.get("base_url"),
        enabled: f.get("enabled") === "true",
        interval_seconds: Number(f.get("interval_seconds")),
        usage_notes: f.get("usage_notes"),
        terms_accepted: flags.includes("terms_accepted"),
        import_allowed: flags.includes("import_allowed"),
        trusted_internal: flags.includes("trusted_internal"),
      });
    },
  );
}
views.search = async () => {
  const { data } = await api("profiles");
  profileRows = data;
  return '<div class="search-layout"><form id="test-search" class="card search-form compact-search"><h2 class="full">Nueva búsqueda</h2>' +
    '<div class="full">' + input("Producto", "name", "", "text", 'required minlength="2" maxlength="300" placeholder="Ej.: producto y medida"') + '</div>' +
    '<label>Perfil<select name="profile" id="search-profile">' + data.map(p => '<option value="' + esc(p.slug) + '">' + esc(p.name) + '</option>').join("") + '</select></label>' +
    '<label>Buscar<select name="kind" id="search-kind"><option value="images">Imágenes</option><option value="products">Productos</option></select></label>' +
    '<details class="full search-advanced"><summary>Búsqueda avanzada</summary><div class="form-grid">' +
    input("Marca · opcional", "brand", "", "text", 'maxlength="120" placeholder="Marca o genérico"') +
    '<div id="search-attrs" class="full"></div>' +
    input("Código de fabricante · opcional", "manufacturer_code") +
    input("Código de barras · opcional", "barcode") +
    '</div></details><button class="primary full" type="submit">' + icon("search") + ' Buscar</button>' +
    '<div class="notice full">Las coincidencias textuales no verifican la imagen ni los derechos de uso.</div></form>' +
    '<section class="card" id="search-results">' + empty("Encontrá el producto correcto", "Escribí lo que querés buscar.") + '</section></div>';
};
bind.search = () => {
  const form = $("#test-search"), result = $("#search-results");
  const advanced = form.querySelector(".search-advanced");
  const stamp = generation;
  const active = () => stamp === generation && result.isConnected;
  const labels = {model:"Modelo",material:"Material",size:"Medida",thread:"Rosca",power:"Potencia",
    voltage:"Tensión",volume:"Volumen",presentation:"Presentación",weight:"Peso",line:"Línea",
    tone:"Tono",color:"Color",fragrance:"Fragancia",variant:"Variante"};
  function attrs() {
    const p = profileRows.find(p => p.slug === $("#search-profile").value);
    const specs = Object.entries(p?.rules.attributes || {});
    $("#search-attrs").innerHTML = '<div class="form-grid">' + specs.map(([k,s]) =>
      input((labels[k] || k) + (s.required ? " *" : " · opcional"), "attr_" + k, "", "text",
        (s.required ? "required " : "") + 'maxlength="200"')).join("") + '</div>';
    if (specs.some(([,s]) => s.required)) advanced.open = true;
  }
  $("#search-profile").onchange = attrs;
  form.addEventListener("invalid", e => { if (advanced.contains(e.target)) advanced.open = true; }, true);
  attrs();
  function origin(c) {
    try {
      const url = new URL(c.url);
      if (url.protocol === "https:" && !url.username && !url.password)
        return '<a class="button small" href="' + esc(url.href) + '" target="_blank" rel="noopener noreferrer">Ver procedencia ↗</a>';
    } catch {}
    return "";
  }
  function importButton(c) {
    return c.image_url ? '<button class="small" data-import="' + esc(c.id) + '">Importar para revisión</button>' : "";
  }
  function bindImport(root) {
    root.querySelectorAll("[data-import]").forEach(b => b.onclick = () =>
      formDialog("Importar imagen para revisión",
        '<div class="notice full">Sólo se permite importar desde fuentes autorizadas. La imagen quedará pendiente de revisión.</div><label class="full">Derecho o permiso de uso<textarea name="rights" required minlength="10" maxlength="500" placeholder="Detallá la autorización para incorporar esta imagen."></textarea></label>',
        async f => api("images/import", "POST", {candidate_id:b.dataset.import, rights:f.get("rights")})));
  }
  function meta(data) {
    return '<div class="result-meta"><span class="pill">' + data.elapsed_ms + ' ms</span><span class="pill">' +
      data.candidates.length + ' candidatos</span>' + (data.cache_hit ? '<span class="pill">Caché</span>' : "") +
      (data.degraded ? '<span class="pill orange">Servicio degradado</span>' : "") +
      '</div><p class="muted">' + data.sources.map(s => esc(s.name) + ": " + esc(s.state) +
        (s.error_code ? " (" + esc(s.error_code) + ")" : "")).join(" · ") + '</p>';
  }
  function renderProducts(data) {
    result.innerHTML = meta(data) + (data.candidates.length ? data.candidates.map(c =>
      '<article class="result-item"><div class="result-top"><h3>' + esc(c.title) + '</h3>' + pill(c.classification) +
      '</div><p>' + c.reasons.map(esc).join(" · ") + '</p><p>Coincidencia textual: ' + Math.round(c.score*100) +
      ' %. Imagen sin verificar.</p><div class="actions">' + origin(c) + importButton(c) + '</div></article>').join("") :
      empty("Sin resultados", "Revisá la consulta o las fuentes."));
    bindImport(result);
  }
  async function renderImages(data, run) {
    const candidates = data.candidates.filter(c => c.image_url);
    result.innerHTML = meta(data) +
      '<div class="gallery-controls"><label>Resolución<select id="gallery-mode"><option value="high">Igual o mayor al mínimo</option><option value="all">Todas</option><option value="low">Menor al mínimo</option></select></label>' +
      '<label>Mínimo · lado mayor (px)<input id="gallery-min" type="number" min="16" max="16000" step="1" value="800"></label></div>' +
      '<p class="muted" id="gallery-count" aria-live="polite"></p><div class="candidate-grid" id="gallery-match"></div>' +
      '<details open class="gallery-unknown"><summary>Sin resolución verificada</summary><p class="muted">No se cuentan como coincidencias del filtro.</p><div class="candidate-grid" id="gallery-pending"></div></details>' +
      '<div class="form-actions"><button id="gallery-more">Cargar más fotografías</button></div>' +
      '<p class="muted">Vista previa temporal. Se respeta el acceso autorizado y robots.txt; una fuente puede no permitir la vista. Importar no equivale a aprobar.</p>';
    const match = $("#gallery-match"), pending = $("#gallery-pending"), more = $("#gallery-more");
    const mode = $("#gallery-mode"), minimum = $("#gallery-min"), count = $("#gallery-count");
    const entries = [];
    let next = 0, loading = false;
    const alive = () => active() && run === searchRun && more.isConnected;
    const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
    function apply() {
      if (!alive()) return;
      const threshold = minimum.validity.valid && minimum.value !== "" ? Number(minimum.value) : 800;
      let shown = 0, unknown = 0, hidden = 0;
      for (const entry of entries) {
        const known = entry.width > 0 && entry.height > 0;
        const large = known && Math.max(entry.width, entry.height) >= threshold;
        if (!known) {
          pending.append(entry.el);
          entry.el.hidden = false;
          unknown++;
        } else {
          match.append(entry.el);
          entry.el.hidden = !(mode.value === "all" || (mode.value === "high" ? large : !large));
          if (entry.el.hidden) hidden++; else shown++;
        }
      }
      count.textContent = shown + " coinciden · " + unknown + " sin verificar · " + hidden + " fuera del filtro · " +
        next + " de " + candidates.length + " candidatos procesados o pendientes";
      more.hidden = next >= candidates.length;
    }
    mode.onchange = apply;
    minimum.oninput = apply;
    function makeEntry(c) {
      const el = document.createElement("article");
      el.className = "candidate-card";
      el.innerHTML = '<div class="candidate-picture"><span>Verificando…</span></div><div class="candidate-info"><h3>' +
        esc(c.title) + '</h3>' + pill(c.classification) +
        '<p class="candidate-size muted">Resolución pendiente</p><details><summary>Coincidencia textual: ' +
        Math.round(c.score*100) + ' %</summary><p>' + c.reasons.map(esc).join(" · ") +
        '</p></details><div class="candidate-actions">' + origin(c) + importButton(c) + '</div></div>';
      const entry = {el, width:0, height:0};
      pending.append(el);
      entries.push(entry);
      bindImport(el);
      return entry;
    }
    async function loadMore() {
      if (loading || !alive()) return;
      loading = true;
      more.disabled = true;
      more.textContent = "Comprobando fotografías…";
      const end = Math.min(next + 6, candidates.length);
      try {
        while (next < end && alive()) {
          const c = candidates[next++];
          const entry = makeEntry(c);
          apply();
          // The source cooldown is shared with normal searches. Pace each preview.
          await sleep(2100);
          if (!alive()) return;
          try {
            const { data: photo } = await api("candidates/" + encodeURIComponent(c.id) + "/preview", "POST", {});
            if (!alive()) return;
            entry.width = photo.width; entry.height = photo.height;
            const img = document.createElement("img");
            img.src = "data:image/webp;base64," + photo.thumbnail_base64;
            img.alt = c.title;
            const zoom = document.createElement("button");
            zoom.className = "candidate-zoom";
            zoom.type = "button";
            zoom.setAttribute("aria-label", "Ampliar vista previa");
            zoom.append(img);
            zoom.onclick = () => showDialog("Vista previa", '<img class="review-image" src="' + esc(img.src) +
              '" alt="' + esc(c.title) + '"><p>' + esc(c.title) + '</p><p>' + photo.width + ' × ' + photo.height +
              ' px · Original comprobado, identidad y derechos pendientes.</p>' + origin(c));
            entry.el.querySelector(".candidate-picture").replaceChildren(zoom);
            entry.el.querySelector(".candidate-size").textContent = photo.width + " × " + photo.height + " px";
          } catch (error) {
            if (!alive()) return;
            entry.el.querySelector(".candidate-picture").textContent = "Vista no disponible";
            entry.el.querySelector(".candidate-size").textContent = "Sin verificar: " + error.message;
          }
          apply();
        }
      } finally {
        if (alive()) {
          loading = false;
          more.disabled = false;
          more.textContent = "Cargar 6 más";
          apply();
        }
      }
    }
    more.onclick = loadMore;
    apply();
    if (candidates.length) await loadMore();
  }
  let searchRun = 0;
  form.onsubmit = async e => {
    e.preventDefault();
    const run = ++searchRun, f = new FormData(form), button = e.submitter;
    button.disabled = true;
    result.innerHTML = empty("Buscando…", "Consultando las fuentes disponibles.");
    try {
      const attributes = {};
      for (const [k,v] of f)
        if (k.startsWith("attr_") && v.trim()) attributes[k.slice(5)] = v;
      const { data } = await api(f.get("kind") + "/search", "POST", {
        name:f.get("name"), brand:f.get("brand"), profile:f.get("profile"),
        manufacturer_code:f.get("manufacturer_code"), barcode:f.get("barcode"), attributes,
        limit:f.get("kind") === "images" ? 50 : 20
      });
      if (!active() || run !== searchRun) return;
      if (f.get("kind") === "images") {
        // Load previews asynchronously so the search form remains usable.
        renderImages(data, run).catch(error => { if (active() && run === searchRun) toast(error.message); });
      } else renderProducts(data);
    } catch (error) {
      if (active() && run === searchRun) result.innerHTML = '<div class="notice error">' + esc(error.message) + '</div>';
    } finally { button.disabled = false; }
  };
};
views.library = async () => {
  const { data, meta } = await api("library?page=" + libraryPage);
  return `<div class="toolbar"><input id="library-q" placeholder="Buscar en la biblioteca…" aria-label="Buscar imagen"><select id="library-state" aria-label="Estado de revisión"><option value="">Todos los estados</option><option value="pending">Pendientes</option><option value="approved">Aprobadas</option><option value="rejected">Rechazadas</option></select><button id="library-filter">Filtrar</button><span class="count">${num(meta.total)} imágenes</span></div><div id="asset-results">${renderAssets(data)}</div><div class="pagination"><button id="library-prev" ${libraryPage === 1 ? "disabled" : ""}>← Anterior</button><span>Página ${libraryPage}</span><button id="library-next" ${meta.total <= libraryPage * 24 ? "disabled" : ""}>Siguiente →</button></div>`;
};
function renderAssets(data) {
  assetRows = data;
  return data.length
    ? `<div class="asset-grid">${data.map((a) => `<article class="asset-card"><img loading="lazy" src="${esc(a.preview_url)}" alt="${esc(a.title)}"><div class="asset-card-body"><h3>${esc(a.title)}</h3>${pill(a.state)}<p class="muted">${a.width} × ${a.height} px · ${bytes(a.size)}<br>${when(a.created_at)}<br>SHA-256: ${esc(a.sha256.slice(0, 16))}…</p><div class="actions"><button class="small" data-review="${a.id}">Revisar</button><button class="small" data-share="${a.id}">Compartir</button><a class="button small" href="${esc(a.source_url)}" rel="noopener noreferrer" target="_blank">Origen ↗</a></div></div></article>`).join("")}</div>`
    : empty(
        "Biblioteca vacía",
        "Las imágenes que importes aparecerán acá con su procedencia y estado de revisión.",
      );
}
bind.library = () => {
  const filter = async () => {
    try {
      const { data, meta } = await api(
        "library?q=" +
          encodeURIComponent($("#library-q").value) +
          "&state=" +
          $("#library-state").value,
      );
      $("#asset-results").innerHTML = renderAssets(data);
      $(".count").textContent = num(meta.total) + " imágenes";
      bindReviews();
    } catch (e) {
      toast(e.message);
    }
  };
  $("#library-filter").onclick = filter;
  $("#library-q").onkeydown = (e) => {
    if (e.key === "Enter") filter();
  };
  $("#library-prev").onclick = () => {
    libraryPage--;
    navigate("library");
  };
  $("#library-next").onclick = () => {
    libraryPage++;
    navigate("library");
  };
  bindReviews();
};
function bindReviews() {
  document.querySelectorAll("[data-review]").forEach(
    (b) =>
      (b.onclick = () => {
        const a = assetRows.find((x) => x.id === b.dataset.review);
        formDialog(
          "Revisar imagen",
          `<div class="full"><img class="review-image" src="/api/v1/library/${a.id}/file" alt="${esc(a.title)}"><h3>${esc(a.title)}</h3><p class="muted">${a.width} × ${a.height} px · ${bytes(a.size)}</p><p class="muted">Derechos declarados: ${esc(a.rights)}</p><details><summary>Huella SHA-256</summary><p class="hash-text">${esc(a.sha256)}</p></details></div><label class="full">Resultado de revisión<select name="state"><option value="pending">Mantener pendiente</option><option value="approved">Aprobar imagen</option><option value="rejected">Rechazar imagen</option></select></label>` +
            checks("Confirmaciones para aprobar", "confirm", [
              ["visual", "Verifiqué visualmente producto y variante"],
              ["rights", "Verifiqué los derechos de utilización"],
            ]),
          async (f) =>
            api("library/" + b.dataset.review + "/review", "POST", {
              state: f.get("state"),
              visual_confirmed: f.getAll("confirm").includes("visual"),
              rights_confirmed: f.getAll("confirm").includes("rights"),
            }),
        );
      }),
  );
  document.querySelectorAll("[data-share]").forEach(
    (b) =>
      (b.onclick = async () => {
        try {
          const [{ data: clients }, { data: selected }] = await Promise.all([
            api("admin/clients"),
            api("admin/library/" + b.dataset.share + "/shares"),
          ]);
          formDialog(
            "Compartir biblioteca",
            `<div class="notice full">Los clientes seleccionados podrán consultar esta imagen. Su aprobación sigue a cargo del propietario o del administrador.</div>` +
              checks(
                "Clientes con acceso de lectura",
                "clients",
                clients.map((c) => [c.id, c.name]),
                selected,
              ),
            async (f) =>
              api("admin/library/" + b.dataset.share + "/share", "POST", {
                clients: f.getAll("clients"),
              }),
          );
        } catch (e) {
          toast(e.message);
        }
      }),
  );
}

views.audit = async () => {
  const { data, meta } = await api("admin/audit?page=" + auditPage);
  return (
    card(
      "Actividad del servicio",
      "clock",
      data.length
        ? table(
            ["Fecha", "Acción", "Cliente", "Actor", "Referencia"],
            data.map(
              (a) =>
                `<tr><td>${when(a.created_at)}</td><td>${esc(actionName(a.action))}</td><td>${esc(a.client__name || "—")}</td><td><code>${esc(a.actor)}</code></td><td><code>${esc(a.object_id.slice(0, 12))}</code></td></tr>`,
            ),
          )
        : empty("Sin actividad registrada"),
    ) +
    `<div class="pagination"><button id="audit-prev" ${auditPage === 1 ? "disabled" : ""}>← Anterior</button><span>Página ${auditPage}</span><button id="audit-next" ${meta.total <= auditPage * 50 ? "disabled" : ""}>Siguiente →</button></div>`
  );
};
bind.audit = () => {
  $("#audit-prev").onclick = () => {
    auditPage--;
    navigate("audit");
  };
  $("#audit-next").onclick = () => {
    auditPage++;
    navigate("audit");
  };
};
views.limits = async () => {
  const [{ data: c }, { data: p }, { data: s }] = await Promise.all([
    api("admin/clients"),
    api("admin/profiles"),
    api("admin/sources"),
  ]);
  clientRows = c;
  profileRows = p;
  sourceRows = s;
  return card(
    "Límites por cliente",
    "chart",
    c.length
      ? table(
          [
            "Cliente",
            "Por minuto",
            "Por día",
            "Almacenamiento",
            "Simultáneas",
            "",
          ],
          c.map(
            (x) =>
              `<tr><td><strong>${esc(x.name)}</strong></td><td>${num(x.per_minute)}</td><td>${num(x.per_day)}</td><td>${bytes(x.storage_limit)}</td><td>${x.max_concurrent}</td><td><button class="small" data-limit="${x.id}">Configurar</button></td></tr>`,
          ),
        )
      : empty(
          "Primero creá un cliente",
          "Cada cliente puede tener límites independientes.",
        ),
  );
};
bind.limits = () =>
  document
    .querySelectorAll("[data-limit]")
    .forEach(
      (b) =>
        (b.onclick = () =>
          clientEditor(clientRows.find((c) => c.id === b.dataset.limit))),
    );
views.configuration = async () => {
  const [{ data: c }, { data: s }] = await Promise.all([
    api("admin/configuration"),
    api("admin/sources"),
  ]);
  sourceRows = s;
  return `<div class="settings-grid">${[
    ["Versión", c.version, "Instalación independiente"],
    ["Concurrencia global", c.concurrency, "Búsquedas simultáneas"],
    ["Caché", c.cache_seconds + " s", "Por cliente y perfil"],
    ["Descarga máxima", bytes(c.download_bytes), "Por imagen"],
    ["Límite de biblioteca", bytes(c.library_limit), "Límite de aplicación"],
    [
      "Montaje obligatorio",
      c.mount_required ? "Sí" : "No",
      "Protección del disco principal",
    ],
  ]
    .map(([title, v, sub]) =>
      card(
        title,
        "settings",
        `<div class="setting-value">${v}</div><p class="muted">${sub}</p>`,
      ),
    )
    .join(
      "",
    )}</div><section class="card spaced"><div class="card-head">${icon("source")}<h2>Fuentes del buscador de prueba</h2></div><p class="muted">El buscador del panel usa su propio espacio. Elegí hasta 4 fuentes; los clientes externos conservan sus asignaciones independientes.</p><form id="operator-form"><div class="check-group">${s.map((x) => `<label><input type="checkbox" name="sources" value="${x.id}" ${c.operator_sources.includes(x.id) ? "checked" : ""}>${esc(x.name)}</label>`).join("") || '<span class="muted">Agregá fuentes desde la sección Fuentes.</span>'}</div><div class="form-actions"><button class="primary">Guardar fuentes</button></div></form><p class="muted">Los límites globales de instalación se administran mediante configuración protegida y requieren un reinicio controlado del servicio.</p></section>`;
};
bind.configuration = () => {
  $("#operator-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await api("admin/operator-sources", "PUT", {
        clients: new FormData(e.target).getAll("sources"),
      });
      toast("Fuentes de prueba actualizadas");
    } catch (error) {
      toast(error.message);
    }
  };
};
navigate(location.hash.slice(1) || "summary", false);
