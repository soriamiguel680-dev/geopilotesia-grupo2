/* GeoPilotesIA Frontend — 100% conectado al motor Python (PyWebView js_api o HTTP --web) */

const apiCall = async (fn, ...args) => {
  if (window.pywebview && window.pywebview.api) {
    return await window.pywebview.api[fn](...args);
  }
  const resp = await fetch(`/api/${fn}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(args)
  });
  return await resp.json();
};

const PL_CFG = { responsive: true, displaylogo: false };
let appState = { proy: null, eval: null, ia_pred: null, ia_info: null, ia_obsoleta: false, regimen: "sismico" };
let activePane = 3; // Arranque visual inmediato en 04 Corte y Carga Axial
let evalTimer = null, plotTimer = null, mcTimer = null, simTimer = null;
let evalSeq = 0, plotSeq = 0, mcSeq = 0;
let hoverBoxes = [];
let trainPoller = null;

// ---------------- NOTIFICACIONES TOAST ----------------
function showToast(msg, type = "info", ms = 3200) {
  const box = document.getElementById("toastBox");
  const el = document.createElement("div");
  el.className = "toast " + type;
  el.textContent = msg;
  box.appendChild(el);
  setTimeout(() => { el.remove(); }, ms);
}

// ---------------- INICIALIZACION ----------------
async function init() {
  try {
    const res = await apiCall("get_estado_inicial");
    applyBackendState(res);
  } catch (err) {
    showToast("Error al conectar con el motor Python: " + err, "err", 5000);
  }
}

window.addEventListener("pywebviewready", init);
window.addEventListener("DOMContentLoaded", () => {
  setTimeout(() => { if (!appState.proy) init(); }, 180);
});
window.addEventListener("resize", () => {
  if (activePane === 2) drawPlanta();
  if (activePane === 3) drawCorte();
});

function applyBackendState(res) {
  appState.proy = res.proyecto;
  appState.eval = res.eval;
  appState.ia_pred = res.ia_pred;
  appState.regimen = res.regimen;
  appState.ia_obsoleta = !!res.ia_obsoleta;
  if (res.ia_info) appState.ia_info = res.ia_info;
  if (res.archivo) document.getElementById("fileBadge").textContent = res.archivo;
  if (res.logs) renderLogs(res.logs);
  syncInputsFromProject();
  updateInspectorAndStatus();
  renderCurrentPane();
}

function syncInputsFromProject() {
  const d = appState.proy.diseno, m = appState.proy.meta, n = appState.proy.normativa;
  document.getElementById("sNF").value = d.NF; document.getElementById("vNF").textContent = (+d.NF).toFixed(2);
  document.getElementById("sa_max").value = d.a_max; document.getElementById("vA").textContent = (+d.a_max).toFixed(2);
  document.getElementById("sP_col").value = d.P_col; document.getElementById("vP").textContent = (+d.P_col).toFixed(2);
  document.getElementById("sB").value = d.B; document.getElementById("vB").textContent = (+d.B).toFixed(2);
  document.getElementById("sE_s").value = d.E_s; document.getElementById("vE").textContent = Math.round(d.E_s);
  document.querySelectorAll("#grpSeg button").forEach(b => b.classList.toggle("active", +b.dataset.g === +d.n_pil));
  document.getElementById("regStatic").classList.toggle("active", appState.regimen === "estatico");
  document.getElementById("regSeismic").classList.toggle("active", appState.regimen === "sismico");

  // Pane 01 inputs
  document.getElementById("mNombre").value = m.nombre || "";
  document.getElementById("mUbicacion").value = m.ubicacion || "";
  document.getElementById("mCurso").value = m.curso || "";
  document.getElementById("mDocente").value = m.docente || "";
  document.getElementById("nZona").value = n.zona_e030 || "Z4";
  document.getElementById("nPerfil").value = n.perfil_e030 || "S3";
  document.getElementById("nAlpha").value = String(n.alpha_adm_den || 500);
  document.getElementById("nLluz").value = n.L_luz_m || 6.06;
  document.getElementById("nFsEst").value = n.FS_est;
  document.getElementById("nFsSis").value = n.FS_sis;
  document.getElementById("nFslLim").value = n.FSL_lim;
  document.getElementById("nRhoLim").value = n.rho_lim_mm;
  document.getElementById("nCE").value = n.CE;
  document.getElementById("nCNmax").value = n.CN_max;
  document.getElementById("nVolado").value = n.volado_cab;
  document.getElementById("nHcab").value = n.h_cab;
  document.getElementById("nGammaC").value = n.gamma_c;
  document.getElementById("nFc").value = n.fc_kgcm2;
  document.getElementById("nMu").value = n.mu;
  document.getElementById("nLong").value = d.L;
}

function updateInspectorAndStatus() {
  const r = appState.eval.resumen, c = appState.eval.cap, ia = appState.ia_pred;
  const aud = appState.eval.normativa_audit;
  document.getElementById("vG").textContent = `${c.m}×${c.n} (η=${r.eta.toFixed(3)})`;
  document.getElementById("iQfis").textContent = `${r.Q_adm_activo_grupo.toFixed(2)} tnf`;
  document.getElementById("iQia").textContent = ia ? `${ia.Q_adm_sis_grupo.toFixed(2)} tnf` : "Sin modelo";
  document.getElementById("iRfis").textContent = `${r.rho_t_mm.toFixed(2)} mm`;
  document.getElementById("iRia").textContent = ia ? `${ia.rho_t_mm.toFixed(2)} mm` : "Sin modelo";
  document.getElementById("iFSL").textContent = `${r.fsl_min.toFixed(3)} · ${r.n_licuables}/16`;
  document.getElementById("iAlpha").textContent = `1/${Math.round(r.alpha_den)} (≤ 1/${r.alpha_adm_den})`;
  document.getElementById("iMargen").textContent = `${r.margen_axial.toFixed(2)}×`;

  const b = document.getElementById("badgeCumple");
  b.textContent = r.cumple ? "CUMPLE RNE" : "NO CUMPLE";
  b.className = "badge " + (r.cumple ? "ok" : "bad");

  document.getElementById("iaBanner").style.display = appState.ia_obsoleta ? "flex" : "none";
  document.getElementById("sbRNE").textContent = `RNE E.030: ${aud.zona} · ${aud.perfil} (${aud.S ? "S=" + aud.S.toFixed(2) : "Estudio Sitio"})`;

  if (appState.ia_info) {
    const mBest = appState.ia_info.metricas.filter(x => x.Modelo === appState.ia_info.nombre);
    const r2q = mBest[0] ? mBest[0].R2.toFixed(4) : "—";
    const r2r = mBest[1] ? mBest[1].R2.toFixed(4) : "—";
    document.getElementById("sbIA").textContent = `IA activa: ${appState.ia_info.nombre} (R² Q=${r2q}, ρ=${r2r})${appState.ia_obsoleta ? " [desactualizada]" : ""}`;
  }
}

// ---------------- NAVEGACION Y CONTROLES ----------------
function stopSimIfRunning() {
  if (simTimer) {
    clearInterval(simTimer);
    simTimer = null;
    document.getElementById("btnSimSismo").textContent = "Simular sismo (onda S)";
    document.getElementById("simStatus").textContent = "Calculado por Python";
  }
}

function navTo(idx) {
  stopSimIfRunning();
  activePane = idx;
  document.querySelectorAll(".nav-item").forEach(b => b.classList.toggle("active", +b.dataset.step === idx));
  document.querySelectorAll(".pane").forEach((p, i) => p.classList.toggle("active", i === idx));
  renderCurrentPane();
}

function toggleInspector() {
  document.getElementById("workarea").classList.toggle("no-insp");
  setTimeout(() => renderCurrentPane(), 40);
}

function toggleConsole() {
  document.getElementById("consoleDrawer").classList.toggle("open");
}

function renderLogs(logs) {
  const el = document.getElementById("consoleLogs");
  el.textContent = logs.join("\n");
  el.scrollTop = el.scrollHeight;
}

function onSlider(key, val) {
  stopSimIfRunning();
  const num = parseFloat(val);
  appState.proy.diseno[key] = num;
  if (key === "NF") document.getElementById("vNF").textContent = num.toFixed(2);
  if (key === "a_max") document.getElementById("vA").textContent = num.toFixed(2);
  if (key === "P_col") document.getElementById("vP").textContent = num.toFixed(2);
  if (key === "B") document.getElementById("vB").textContent = num.toFixed(2);
  if (key === "E_s") document.getElementById("vE").textContent = Math.round(num);
  scheduleEval(35);
}

function setGrupo(g) {
  stopSimIfRunning();
  appState.proy.diseno.n_pil = g;
  document.querySelectorAll("#grpSeg button").forEach(b => b.classList.toggle("active", +b.dataset.g === g));
  scheduleEval(0);
}

function setRegime(reg) {
  stopSimIfRunning();
  appState.regimen = reg;
  document.getElementById("regStatic").classList.toggle("active", reg === "estatico");
  document.getElementById("regSeismic").classList.toggle("active", reg === "sismico");
  scheduleEval(0);
}

function applyPreset(nf, a, p, b, np, es) {
  stopSimIfRunning();
  Object.assign(appState.proy.diseno, { NF: nf, a_max: a, P_col: p, B: b, n_pil: np, E_s: es });
  syncInputsFromProject();
  scheduleEval(0);
}

function scheduleEval(delay = 35) {
  clearTimeout(evalTimer);
  const mySeq = ++evalSeq;
  evalTimer = setTimeout(async () => {
    const d = appState.proy.diseno;
    const res = await apiCall("evaluar", d.NF, d.a_max, d.P_col, d.B, d.n_pil, d.E_s, appState.regimen);
    if (mySeq !== evalSeq) return; // Descarta respuestas obsoletas si el usuario siguió moviendo
    if (!res.ok) { showToast(res.error, "err"); return; }
    appState.eval = res.eval;
    appState.ia_pred = res.ia_pred;
    appState.ia_obsoleta = !!res.ia_obsoleta;
    if (res.logs) renderLogs(res.logs);
    updateInspectorAndStatus();
    renderCurrentPane(true);
  }, delay);
}

function renderCurrentPane(fromSlider = false) {
  if (!appState.eval) return;
  if (activePane === 0) renderAuditTables();
  else if (activePane === 1) renderPane1Tables();
  else if (activePane === 2) renderPane2Grupo();
  else if (activePane === 3) drawCorte();
  else if (activePane === 4) {
    if (fromSlider) {
      clearTimeout(plotTimer);
      plotTimer = setTimeout(() => cargarTab4Plots(), 200);
    } else cargarTab4Plots();
  }
  else if (activePane === 5) renderPane5IA();
  else if (activePane === 6) {
    if (fromSlider) {
      clearTimeout(mcTimer);
      mcTimer = setTimeout(() => correrMC(), 350);
    } else correrMC();
  }
  else if (activePane === 7) renderPane7Memoria();
}

// ---------------- PANE 01 & 02: NORMATIVA Y EDICION ----------------
function renderAuditTableHtml(verifs) {
  const cls = e => e === "CUMPLE" ? "ok" : (e === "ADVERTENCIA" ? "warn" : "bad");
  return verifs.map(v => `<tr>
    <td><b>${v.codigo}</b></td>
    <td class="left">${v.norma}</td>
    <td class="left">${v.criterio}</td>
    <td>${v.calculado}</td>
    <td>${v.limite}</td>
    <td><span class="badge ${cls(v.estado)}">${v.estado}</span></td>
  </tr>`).join("");
}

function renderAuditTables() {
  const verifs = appState.eval.normativa_audit.verificaciones;
  document.getElementById("rneAudit01").innerHTML = renderAuditTableHtml(verifs);
}

async function guardarNormativa() {
  stopSimIfRunning();
  const patch = {
    meta: {
      nombre: document.getElementById("mNombre").value,
      ubicacion: document.getElementById("mUbicacion").value,
      curso: document.getElementById("mCurso").value,
      docente: document.getElementById("mDocente").value,
    },
    normativa: {
      zona_e030: document.getElementById("nZona").value,
      perfil_e030: document.getElementById("nPerfil").value,
      alpha_adm_den: +document.getElementById("nAlpha").value,
      L_luz_m: +document.getElementById("nLluz").value,
      FS_est: +document.getElementById("nFsEst").value,
      FS_sis: +document.getElementById("nFsSis").value,
      FSL_lim: +document.getElementById("nFslLim").value,
      rho_lim_mm: +document.getElementById("nRhoLim").value,
      CE: +document.getElementById("nCE").value,
      CN_max: +document.getElementById("nCNmax").value,
      volado_cab: +document.getElementById("nVolado").value,
      h_cab: +document.getElementById("nHcab").value,
      gamma_c: +document.getElementById("nGammaC").value,
      fc_kgcm2: +document.getElementById("nFc").value,
      mu: +document.getElementById("nMu").value,
    },
    diseno: { ...appState.proy.diseno, L: +document.getElementById("nLong").value }
  };
  const res = await apiCall("actualizar_proyecto", patch);
  if (res.ok) { applyBackendState(res); showToast("Normativa y parámetros actualizados.", "ok"); }
  else showToast(res.error, "err", 4500);
}

function renderPane1Tables() {
  document.getElementById("editEstratos").innerHTML = appState.proy.estratos.map((e, i) => `
    <tr>
      <td>E-${i + 1}</td>
      <td><input data-t="e" data-i="${i}" data-k="z_ini" type="number" step="0.5" value="${e.z_ini}"></td>
      <td><input data-t="e" data-i="${i}" data-k="z_fin" type="number" step="0.5" value="${e.z_fin}"></td>
      <td><select data-t="e" data-i="${i}" data-k="sucs"><option ${e.sucs==="SM"?"selected":""}>SM</option><option ${e.sucs==="SP"?"selected":""}>SP</option></select></td>
      <td><input data-t="e" data-i="${i}" data-k="g_nat" type="number" step="0.02" value="${e.g_nat}"></td>
      <td><input data-t="e" data-i="${i}" data-k="g_sat" type="number" step="0.02" value="${e.g_sat}"></td>
      <td><input data-t="e" data-i="${i}" data-k="fc" type="number" step="0.5" value="${e.fc}"></td>
    </tr>`).join("");

  const sptEval = appState.eval.lic.spt;
  document.getElementById("editSPT").innerHTML = appState.proy.spt.map((s, i) => {
    const ev = sptEval[i] || {};
    return `<tr class="${ev.licua ? "lic-row" : ""}">
      <td>${s.id}</td>
      <td><input data-t="s" data-i="${i}" data-k="z" type="number" step="0.1" value="${s.z}"></td>
      <td><input data-t="s" data-i="${i}" data-k="N" type="number" step="1" value="${s.N}"></td>
      <td><input data-t="s" data-i="${i}" data-k="fc" type="number" step="0.5" value="${s.fc}"></td>
      <td>${ev.N60 ? ev.N60.toFixed(2) : "—"}</td>
      <td>${ev.sigma_vp ? ev.sigma_vp.toFixed(3) : "—"}</td>
      <td><b>${ev.FSL ? ev.FSL.toFixed(3) : "—"}</b></td>
      <td>${ev.estado || "—"}</td>
    </tr>`;
  }).join("");
}

async function aplicarTablasSuelo() {
  stopSimIfRunning();
  const estratos = appState.proy.estratos.map(e => ({ ...e }));
  const spt = appState.proy.spt.map(s => ({ ...s }));
  document.querySelectorAll("[data-t]").forEach(el => {
    const idx = +el.dataset.i, k = el.dataset.k;
    const val = el.tagName === "SELECT" ? el.value : parseFloat(el.value);
    if (el.dataset.t === "e") estratos[idx][k] = val;
    else spt[idx][k] = val;
  });
  const res = await apiCall("actualizar_proyecto", { estratos, spt });
  if (res.ok) { applyBackendState(res); showToast("Perfil y sondeo SPT actualizados.", "ok"); }
  else showToast(res.error, "err", 4500);
}

async function restablecerBase() {
  stopSimIfRunning();
  const res = await apiCall("restablecer_proyecto");
  if (res.ok) { applyBackendState(res); showToast("Restablecido al caso base Chimbote DD1.", "info"); }
}

async function cmdAbrir() { const r = await apiCall("abrir_archivo"); if (r.ok) { applyBackendState(r); showToast("Proyecto abierto.", "ok"); } else if (!r.cancelado && r.error) showToast(r.error, "err"); }
async function cmdGuardar() { const r = await apiCall("guardar_archivo"); if (r.ok) { document.getElementById("fileBadge").textContent = r.archivo; renderLogs(r.logs); showToast("Proyecto guardado.", "ok"); } else if (!r.cancelado && r.error) showToast(r.error, "err"); }
async function cmdImportarSPT() { const r = await apiCall("importar_spt"); if (r.ok) { applyBackendState(r); showToast("Sondeo SPT importado.", "ok"); } else if (!r.cancelado && r.error) showToast(r.error, "err"); }

// ---------------- PANE 03: PLANTA ENCEPADO ----------------
function renderPane2Grupo() {
  const c = appState.eval.cap, a = appState.eval.aset, d = appState.proy.diseno;
  document.getElementById("grpTable03").innerHTML = [
    ["Configuración", `${c.m} fila(s) × ${c.n} col. (${c.n_pil} pilotes)`],
    ["Lado B × Longitud L", `${(+d.B).toFixed(2)} m × ${(+d.L).toFixed(2)} m`],
    ["Espaciamiento s = 4B", `${a.s.toFixed(2)} m`],
    ["Eficiencia Converse–Labarre (η)", `${c.eta.toFixed(4)}`],
    ["Encepado L<sub>e</sub> × B<sub>e</sub> × h", `${a.Le.toFixed(2)} × ${a.Be.toFixed(2)} × ${appState.proy.normativa.h_cab} m`],
    ["Peso propio del encepado (W<sub>cab</sub>)", `${a.Wcab.toFixed(2)} tnf`],
    ["Carga de servicio grupo (Q<sub>serv</sub>)", `${a.Qserv.toFixed(2)} tnf (${a.Qw.toFixed(2)} tnf/pilote)`],
    ["Zapata equivalente (B<sub>G</sub> × L<sub>G</sub>)", `${a.BG.toFixed(2)} × ${a.LG.toFixed(2)} m`],
    ["Módulo confinado M", `${a.M_mod.toFixed(2)} tnf/m² (E<sub>s</sub> = ${d.E_s} MPa)`],
  ].map(([k, v]) => `<tr><td class="left"><b>${k}</b></td><td>${v}</td></tr>`).join("");
  drawPlanta();
}

function drawPlanta() {
  const cv = document.getElementById("planCanvas");
  const rect = cv.getBoundingClientRect();
  if (rect.width < 40) return;
  const dpr = window.devicePixelRatio || 1;
  cv.width = Math.round(rect.width * dpr); cv.height = Math.round(rect.height * dpr);
  const ctx = cv.getContext("2d"); ctx.scale(dpr, dpr);
  const W = rect.width, H = rect.height;
  ctx.clearRect(0, 0, W, H);

  const c = appState.eval.cap, a = appState.eval.aset, B = +appState.proy.diseno.B;
  const scale = Math.min((W - 90) / Math.max(a.Le, 2.2), (H - 80) / Math.max(a.Be, 2.2), 68);
  const cx = W / 2, cy = H / 2;
  const px = x => cx + x * scale, py = y => cy + y * scale;

  const wCab = a.Le * scale, hCab = a.Be * scale;
  ctx.fillStyle = "#F1F5F9"; ctx.strokeStyle = "#0F3D6E"; ctx.lineWidth = 1.6;
  ctx.fillRect(cx - wCab / 2, cy - hCab / 2, wCab, hCab);
  ctx.strokeRect(cx - wCab / 2, cy - hCab / 2, wCab, hCab);

  ctx.strokeStyle = "#64748B"; ctx.lineWidth = 1; ctx.setLineDash([4, 3]);
  ctx.strokeRect(cx - a.BG * scale / 2, cy - a.LG * scale / 2, a.BG * scale, a.LG * scale);
  ctx.setLineDash([]);

  for (let row = 0; row < c.m; row++) {
    for (let col = 0; col < c.n; col++) {
      const xp = (col - (c.n - 1) / 2) * a.s, yp = (row - (c.m - 1) / 2) * a.s;
      const bw = B * scale;
      ctx.fillStyle = "#CBD5E1"; ctx.strokeStyle = "#111827"; ctx.lineWidth = 1.4;
      ctx.fillRect(px(xp) - bw / 2, py(yp) - bw / 2, bw, bw);
      ctx.strokeRect(px(xp) - bw / 2, py(yp) - bw / 2, bw, bw);
      ctx.beginPath(); ctx.arc(px(xp), py(yp), 2.5, 0, Math.PI * 2); ctx.fillStyle = "#0F3D6E"; ctx.fill();
    }
  }
  ctx.fillStyle = "#111827"; ctx.font = "600 11.5px 'Segoe UI', Arial"; ctx.textAlign = "center";
  ctx.fillText(`Le = ${a.Le.toFixed(2)} m`, cx, cy - hCab / 2 - 10);
  ctx.fillText(`Be = ${a.Be.toFixed(2)} m`, cx, cy + hCab / 2 + 18);
}

// ---------------- PANE 04: CORTE SUELO-PILOTES + Q(z) + FSL + Qf ----------------
async function toggleSim() {
  if (simTimer) { stopSimIfRunning(); drawCorte(); return; }
  if (appState.regimen === "estatico") setRegime("sismico");
  const seq = await apiCall("simular_onda_sismica", 18);
  let idx = 0, phase = 0;
  document.getElementById("btnSimSismo").textContent = "Pausar sismo";
  simTimer = setInterval(() => {
    const step = seq[Math.min(idx, seq.length - 1)];
    phase += 0.45;
    document.getElementById("simStatus").textContent = `Onda sísmica en Python: a = ${step.a_eff.toFixed(2)} g`;
    drawCorte(step.eval, phase, step.frac);
    if (idx < seq.length - 1) idx++;
  }, 90);
}

function resetSim() {
  stopSimIfRunning();
  drawCorte();
}

function drawCorte(evOverride = null, wavePhase = 0, quakeFrac = 0) {
  const cv = document.getElementById("geoCanvas");
  const rect = cv.getBoundingClientRect();
  if (rect.width < 50) return;
  const dpr = window.devicePixelRatio || 1;
  cv.width = Math.round(rect.width * dpr); cv.height = Math.round(rect.height * dpr);
  const ctx = cv.getContext("2d"); ctx.scale(dpr, dpr);
  const W = rect.width, H = rect.height;
  ctx.clearRect(0, 0, W, H);

  const ev = evOverride || appState.eval;
  const d = ev.inputs, c = ev.cap, a = ev.aset;
  const NF = d.NF, B = d.B, L = d.L, P_col = d.P_col;
  const exag = parseFloat(document.getElementById("sExag").value) || 40;

  const padT = 30, padB = 26, padL = 46, padR = 14;
  const zMin = -2.2, zMax = Math.max(19.0, appState.proy.estratos[appState.proy.estratos.length - 1].z_fin);
  const yOf = z => padT + ((z - zMin) / (zMax - zMin)) * (H - padT - padB);

  const uw = W - padL - padR;
  const p1 = { x: padL, w: uw * 0.42 };
  const p2 = { x: p1.x + p1.w + 16, w: uw * 0.19 };
  const p3 = { x: p2.x + p2.w + 16, w: uw * 0.17 };
  const p4 = { x: p3.x + p3.w + 16, w: W - padR - (p3.x + p3.w + 16) };
  hoverBoxes = [];

  ctx.font = "700 10.5px 'Segoe UI', Arial"; ctx.fillStyle = "#111827"; ctx.textAlign = "center";
  ctx.fillText(p1.w < 260 ? `Corte ${c.m}×${c.n} (B=${B.toFixed(2)} m)` : `Corte Suelo–Pilotes ${c.m}×${c.n} (B=${B.toFixed(2)} m)`, p1.x + p1.w / 2, 18);
  ctx.fillText(p2.w < 105 ? "Q(z) [tnf]" : "Carga Q(z) [tnf]", p2.x + p2.w / 2, 18);
  ctx.fillText("FSL(z)", p3.x + p3.w / 2, 18);
  ctx.fillText(p4.w < 90 ? "Qf [tnf]" : "Fricción Qf", p4.x + p4.w / 2, 18);

  ctx.strokeStyle = "#CBD5E1"; ctx.font = "10.5px 'Segoe UI', Arial"; ctx.fillStyle = "#5B6472"; ctx.textAlign = "right";
  for (let z = 0; z <= zMax - 1; z += 2.5) {
    const yy = yOf(z);
    ctx.beginPath(); ctx.moveTo(p1.x - 4, yy); ctx.lineTo(p1.x, yy); ctx.stroke();
    ctx.fillText(z.toFixed(1), p1.x - 6, yy + 3);
  }

  const xSpan = Math.max(3.4, a.Le * 0.72);
  const xOf = x => p1.x + ((x + xSpan) / (2 * xSpan)) * p1.w;
  const pxPerM = p1.w / (2 * xSpan);

  ctx.save();
  ctx.beginPath(); ctx.rect(p1.x, padT, p1.w, H - padT - padB); ctx.clip();

  const colsSucs = { SM: "#E7DDD0", SP: "#F3EAD8" };
  appState.proy.estratos.forEach((e, idx) => {
    const y0 = yOf(e.z_ini), y1 = yOf(e.z_fin);
    const waveX = simTimer ? Math.sin(wavePhase - e.z_ini * 0.45) * 4.0 * quakeFrac : 0;
    ctx.fillStyle = colsSucs[e.sucs] || "#EAE2D6";
    ctx.fillRect(p1.x - 10 + waveX, y0, p1.w + 20, y1 - y0);
    ctx.strokeStyle = "#C7BFA9"; ctx.lineWidth = 0.7;
    ctx.beginPath(); ctx.moveTo(p1.x, y1); ctx.lineTo(p1.x + p1.w, y1); ctx.stroke();
    ctx.fillStyle = "#4B4237"; ctx.font = "600 9px 'Segoe UI', Arial"; ctx.textAlign = "left";
    ctx.fillText(`E${idx + 1} ${e.sucs} (${e.fc}%)`, p1.x + 4, (y0 + y1) / 2 + 3);
    hoverBoxes.push({ x: p1.x, y: y0, w: p1.w, h: y1 - y0,
      txt: `<b>E-${idx + 1} ${e.sucs} (${e.z_ini}–${e.z_fin} m)</b><br>γnat=${e.g_nat} · γsat=${e.g_sat} tnf/m³ · FC=${e.fc}%` });
  });

  const yNF = yOf(NF);
  ctx.fillStyle = "rgba(2, 132, 199, 0.12)";
  ctx.fillRect(p1.x, yNF, p1.w, yOf(zMax) - yNF);

  c.tramos.forEach(t => {
    if (!t.licua) return;
    const y0 = yOf(t.z_ini), y1 = yOf(t.z_fin);
    ctx.fillStyle = "rgba(185, 28, 28, 0.16)";
    ctx.fillRect(p1.x, y0, p1.w, y1 - y0);
    ctx.strokeStyle = "rgba(185, 28, 28, 0.38)"; ctx.lineWidth = 0.8;
    ctx.beginPath();
    for (let hx = p1.x - (y1 - y0); hx < p1.x + p1.w; hx += 9) {
      ctx.moveTo(hx, y1); ctx.lineTo(hx + (y1 - y0), y0);
    }
    ctx.stroke();
  });

  a.subcapas.forEach(sc => {
    const w0 = (a.BG + (sc.z_ini - L)) / 2, w1 = (a.BG + (sc.z_fin - L)) / 2;
    ctx.fillStyle = `rgba(17, 24, 39, ${Math.min(0.38, 0.11 + sc.delta_q / 55)})`;
    ctx.beginPath();
    ctx.moveTo(xOf(-w0), yOf(sc.z_ini)); ctx.lineTo(xOf(w0), yOf(sc.z_ini));
    ctx.lineTo(xOf(w1), yOf(sc.z_fin)); ctx.lineTo(xOf(-w1), yOf(sc.z_fin));
    ctx.closePath(); ctx.fill();
  });

  ctx.strokeStyle = "#0284C7"; ctx.lineWidth = 1.6; ctx.setLineDash([6, 4]);
  ctx.beginPath(); ctx.moveTo(p1.x, yNF); ctx.lineTo(p1.x + p1.w, yNF); ctx.stroke(); ctx.setLineDash([]);
  const nfLbl = `NF=${NF.toFixed(2)} m`;
  ctx.font = "700 9.5px 'Segoe UI', Arial";
  const nfW = ctx.measureText(nfLbl).width + 6;
  ctx.fillStyle = "rgba(255,255,255,0.85)"; ctx.fillRect(p1.x + p1.w - nfW - 3, yNF - 14, nfW, 12);
  ctx.fillStyle = "#0284C7"; ctx.textAlign = "right";
  ctx.fillText(nfLbl, p1.x + p1.w - 6, yNF - 4);

  ctx.strokeStyle = "#334155"; ctx.lineWidth = 1.1;
  ctx.beginPath(); ctx.moveTo(p1.x, yOf(0)); ctx.lineTo(p1.x + p1.w, yOf(0)); ctx.stroke();

  const dz = (a.rho_grupo_mm / 1000) * exag;
  const sway = simTimer ? Math.sin(wavePhase) * 2.5 * quakeFrac : 0;
  const hCab = appState.proy.normativa.h_cab;

  ctx.strokeStyle = "#94A3B8"; ctx.lineWidth = 0.9; ctx.setLineDash([4, 3]);
  ctx.strokeRect(xOf(-a.Le / 2), yOf(-hCab), a.Le * pxPerM, yOf(0) - yOf(-hCab));
  ctx.setLineDash([]);

  const xsPil = [];
  for (let i = 0; i < c.n; i++) xsPil.push((i - (c.n - 1) / 2) * a.s);
  const wPil = B * pxPerM;
  xsPil.forEach(xp => {
    const px = xOf(xp) - wPil / 2 + sway * 0.4, py = yOf(dz), ph = yOf(L + dz) - py;
    ctx.fillStyle = "#CBD5E1"; ctx.strokeStyle = "#111827"; ctx.lineWidth = 1.2;
    ctx.fillRect(px, py, wPil, ph); ctx.strokeRect(px, py, wPil, ph);
    drawArrow(ctx, xOf(xp) + sway * 0.4, yOf(L + dz) + 20, xOf(xp) + sway * 0.4, yOf(L + dz) + 2, "#15803D", 1.8);
  });

  const xL = xsPil[0] - B / 2 - 0.16, xR = xsPil[xsPil.length - 1] + B / 2 + 0.16;
  c.tramos.forEach(t => {
    const ym = yOf(0.5 * (t.z_ini + t.z_fin) + dz);
    [xOf(xL), xOf(xR)].forEach(xs => {
      if (t.licua) {
        ctx.strokeStyle = "#B91C1C"; ctx.lineWidth = 1.4;
        ctx.beginPath(); ctx.moveTo(xs - 3.5, ym - 3.5); ctx.lineTo(xs + 3.5, ym + 3.5);
        ctx.moveTo(xs + 3.5, ym - 3.5); ctx.lineTo(xs - 3.5, ym + 3.5); ctx.stroke();
      } else {
        drawArrow(ctx, xs, ym + 5, xs, ym - 5, "#15803D", 1.2);
      }
    });
  });

  const cx0 = xOf(-a.Le / 2) + sway * 0.5, cy0 = yOf(-hCab + dz), cw = a.Le * pxPerM, ch = yOf(dz) - cy0;
  ctx.fillStyle = "#475569"; ctx.strokeStyle = "#0F172A"; ctx.lineWidth = 1.2;
  ctx.fillRect(cx0, cy0, cw, ch); ctx.strokeRect(cx0, cy0, cw, ch);
  ctx.fillStyle = "#FFFFFF"; ctx.font = "700 10px 'Segoe UI', Arial"; ctx.textAlign = "center";
  ctx.fillText(cw < 110 ? `${a.Le.toFixed(2)}×${a.Be.toFixed(2)} m` : `Encepado ${a.Le.toFixed(2)}×${a.Be.toFixed(2)} m`, cx0 + cw / 2, cy0 + ch / 2 + 3.5);

  drawArrow(ctx, xOf(0) + sway * 0.5, yOf(-2.0), xOf(0) + sway * 0.5, cy0 - 2, "#111827", 2.2);
  ctx.fillStyle = "#111827"; ctx.textAlign = "left"; ctx.font = "700 9.5px 'Segoe UI', Arial";
  ctx.fillText(`P=${P_col.toFixed(1)} tnf`, xOf(0) + 7, yOf(-1.25));
  ctx.fillStyle = "#0284C7";
  ctx.fillText(`ρt=${a.rho_grupo_mm.toFixed(2)} mm (${exag}×)`, p1.x + 5, yOf(-1.82));
  ctx.restore();
  ctx.strokeStyle = "#CBD5E1"; ctx.strokeRect(p1.x, padT, p1.w, H - padT - padB);

  const qMax = Math.max(a.Qw * 1.12, 10);
  const xQ = q => p2.x + 8 + (q / qMax) * (p2.w - 16);
  ctx.strokeStyle = "#CBD5E1"; ctx.strokeRect(p2.x, padT, p2.w, H - padT - padB);
  ctx.strokeStyle = "#64748B"; ctx.lineWidth = 1.5; ctx.setLineDash([4, 3]);
  ctx.beginPath();
  ev.q_axial.estatico.forEach((pt, i) => i ? ctx.lineTo(xQ(pt.Q), yOf(pt.z)) : ctx.moveTo(xQ(pt.Q), yOf(pt.z)));
  ctx.stroke(); ctx.setLineDash([]);

  const ptsS = ev.q_axial.sismico;
  for (let i = 1; i < ptsS.length; i++) {
    ctx.strokeStyle = (d.regimen === "sismico" && ptsS[i].licua) ? "#B91C1C" : "#0F3D6E";
    ctx.lineWidth = 2.2;
    ctx.beginPath(); ctx.moveTo(xQ(ptsS[i - 1].Q), yOf(ptsS[i - 1].z)); ctx.lineTo(xQ(ptsS[i].Q), yOf(ptsS[i].z)); ctx.stroke();
  }
  ctx.fillStyle = "#111827"; ctx.font = "600 10px 'Segoe UI', Arial"; ctx.textAlign = "center";
  ctx.fillText(`Qw=${a.Qw.toFixed(1)}`, xQ(a.Qw), yOf(0) - 5);
  ctx.fillText("0", xQ(0), H - padB + 13); ctx.fillText(a.Qw.toFixed(0), xQ(a.Qw), H - padB + 13);

  const fLim = appState.proy.normativa.FSL_lim;
  const xF = f => p3.x + 6 + (Math.min(f, 3.0) / 3.0) * (p3.w - 12);
  ctx.strokeStyle = "#CBD5E1"; ctx.strokeRect(p3.x, padT, p3.w, H - padT - padB);
  ctx.fillStyle = "rgba(185, 28, 28, 0.08)";
  ctx.fillRect(p3.x, padT, xF(fLim) - p3.x, H - padT - padB);
  ctx.strokeStyle = "#B91C1C"; ctx.lineWidth = 1.1; ctx.setLineDash([4, 3]);
  ctx.beginPath(); ctx.moveTo(xF(fLim), padT); ctx.lineTo(xF(fLim), H - padB); ctx.stroke(); ctx.setLineDash([]);
  ctx.strokeStyle = "#0284C7"; ctx.setLineDash([5, 3]);
  ctx.beginPath(); ctx.moveTo(p3.x, yNF); ctx.lineTo(p3.x + p3.w, yNF); ctx.stroke(); ctx.setLineDash([]);

  ctx.strokeStyle = "#475569"; ctx.lineWidth = 1.1;
  ctx.beginPath();
  ev.lic.spt.forEach((r, i) => i ? ctx.lineTo(xF(r.FSL), yOf(r.z)) : ctx.moveTo(xF(r.FSL), yOf(r.z)));
  ctx.stroke();
  ev.lic.spt.forEach(r => {
    const cx = xF(r.FSL), cy = yOf(r.z);
    ctx.fillStyle = r.licua ? "#B91C1C" : (r.bajo_nf ? "#15803D" : "#94A3B8");
    ctx.beginPath(); ctx.arc(cx, cy, 4, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = "#111827"; ctx.lineWidth = 0.6; ctx.stroke();
    hoverBoxes.push({ x: cx - 7, y: cy - 7, w: 14, h: 14,
      txt: `<b>SPT #${r.id} (z=${r.z} m)</b><br>N=${r.N} · FC=${r.fc}%<br>CSR=${r.CSR.toFixed(3)} · CRR=${r.CRR75.toFixed(3)} · <b>FSL=${r.FSL.toFixed(3)}</b>` });
  });
  ctx.fillStyle = "#5B6472"; [0, 1, 2, 3].forEach(v => ctx.fillText(v.toString(), xF(v), H - padB + 13));

  const qfMax = Math.max(...c.tramos.map(t => t.Qf_mey_est), 10) * 1.1;
  const xB = q => p4.x + 4 + (q / qfMax) * (p4.w - 10);
  ctx.strokeStyle = "#CBD5E1"; ctx.strokeRect(p4.x, padT, p4.w, H - padT - padB);
  c.tramos.forEach(t => {
    const y0 = yOf(t.z_ini) + 1.5, bh = Math.max(2, yOf(t.z_fin) - yOf(t.z_ini) - 3), bw = xB(t.Qf_mey_est) - p4.x - 4;
    ctx.fillStyle = t.licua ? "rgba(185, 28, 28, 0.22)" : "rgba(15, 61, 110, 0.78)";
    ctx.strokeStyle = t.licua ? "#B91C1C" : "#0F3D6E";
    ctx.fillRect(p4.x + 4, y0, bw, bh); ctx.strokeRect(p4.x + 4, y0, bw, bh);
  });
  ctx.fillStyle = "#5B6472"; ctx.fillText("0", xB(0), H - padB + 13); ctx.fillText(Math.round(qfMax).toString(), xB(qfMax * 0.9), H - padB + 13);
}

function drawArrow(ctx, x1, y1, x2, y2, col, lw) {
  const ang = Math.atan2(y2 - y1, x2 - x1), hl = 5.5;
  ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = lw;
  ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(x2, y2);
  ctx.lineTo(x2 - hl * Math.cos(ang - 0.45), y2 - hl * Math.sin(ang - 0.45));
  ctx.lineTo(x2 - hl * Math.cos(ang + 0.45), y2 - hl * Math.sin(ang + 0.45));
  ctx.closePath(); ctx.fill();
}

document.getElementById("geoCanvas").addEventListener("mousemove", e => {
  const r = e.target.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
  const hit = [...hoverBoxes].reverse().find(b => mx >= b.x && mx <= b.x + b.w && my >= b.y && my <= b.y + b.h);
  const tip = document.getElementById("tooltip");
  if (hit) { tip.innerHTML = hit.txt; tip.style.display = "block"; tip.style.left = Math.min(mx + 12, r.width - 230) + "px"; tip.style.top = Math.max(8, my - 26) + "px"; }
  else tip.style.display = "none";
});
document.getElementById("geoCanvas").addEventListener("mouseleave", () => { document.getElementById("tooltip").style.display = "none"; });

// ---------------- PANE 05: CURVAS Q-RHO, METODOS, 2D Y 3D DESDE PYTHON ----------------
async function cargarTab4Plots() {
  const mySeq = ++plotSeq;
  const ev = appState.eval, qr = ev.q_rho, r = ev.resumen;
  const rhoLim = r.rho_lim_mm;
  Plotly.react("plotQrho", [
    { x: qr.estatico.rho, y: qr.estatico.Q, name: `Estático (Qu=${qr.estatico.Qu_grp.toFixed(0)} tnf)`, line: { color: "#64748B", dash: "dash", width: 2 } },
    { x: qr.sismico.rho, y: qr.sismico.Q, name: `Sísmico (Qu=${qr.sismico.Qu_grp.toFixed(0)} tnf)`, line: { color: "#0F3D6E", width: 2.4 } },
    { x: [r.rho_t_mm], y: [r.Qserv], mode: "markers", name: "Servicio actual", marker: { size: 9, color: "#15803D" } },
    { x: [rhoLim, rhoLim], y: [0, qr.estatico.Qu_grp * 0.9], mode: "lines", name: `Límite ${rhoLim} mm`, line: { color: "#B91C1C", dash: "dot" } }
  ], {
    margin: { t: 16, r: 16, b: 42, l: 55 }, paper_bgcolor: "#fff", plot_bgcolor: "#fff",
    xaxis: { title: "Asentamiento ρ (mm)", range: [0, Math.max(36, r.rho_t_mm * 2.5)], gridcolor: "#E5E7EB" },
    yaxis: { title: "Carga sobre grupo Q (tnf)", gridcolor: "#E5E7EB" },
    legend: { orientation: "h", y: -0.22 }
  }, PL_CFG);

  const mets = ev.cap.metodos;
  const nomCorto = { "Meyerhof (1976)": "Meyerhof", "Aoki y Velloso (1975)": "Aoki–Velloso", "Décourt y Quaresma (1978)": "Décourt–Q." };
  Plotly.react("plotMetodos", [
    { x: mets.map(m => nomCorto[m.metodo] || m.metodo), y: mets.map(m => m.Qadm_est_ind), name: "Estático (ind)", type: "bar", marker: { color: "#94A3B8" } },
    { x: mets.map(m => nomCorto[m.metodo] || m.metodo), y: mets.map(m => m.Qadm_sis_ind), name: "Sísmico (ind)", type: "bar", marker: { color: "#0284C7" } },
    { x: mets.map(m => nomCorto[m.metodo] || m.metodo), y: mets.map(m => m.Qadm_sis_grp), name: `Grupo (${ev.cap.m}×${ev.cap.n})`, type: "bar", marker: { color: "#0F3D6E" } }
  ], {
    barmode: "group", margin: { t: 16, r: 12, b: 48, l: 52 }, paper_bgcolor: "#fff", plot_bgcolor: "#fff",
    xaxis: { tickangle: 0 },
    yaxis: { title: "Capacidad admisible (tnf)", gridcolor: "#E5E7EB" },
    legend: { orientation: "h", y: -0.20 }
  }, PL_CFG);

  const vk = document.getElementById("selVar2D").value, outIdx = +document.getElementById("selOut2D").value;
  const varTitles = { NF: "Nivel freático NF (m)", a_max: "Aceleración sísmica amax (g)", P_col: "Carga de columna Pcol (tnf)",
                      B: "Lado del pilote B (m)", n_pil: "Número de pilotes del grupo", E_s: "Módulo elástico Es (MPa)" };
  const s2 = await apiCall("sensibilidad_2d", vk, outIdx);
  if (mySeq !== plotSeq || !s2.ok) return;
  const tr2 = [
    { x: s2.xs, y: s2.y_fis, name: "Modelo Físico (Python)", mode: vk === "n_pil" ? "lines+markers" : "lines", line: { color: "#111827", width: 2 } },
    { x: s2.y_ia.length ? s2.xs : [], y: s2.y_ia, name: "IA scikit-learn", mode: vk === "n_pil" ? "lines+markers" : "lines", line: { color: "#0284C7", dash: "dash", width: 2 } }
  ];
  if (outIdx === 1) tr2.push({ x: [s2.xs[0], s2.xs[s2.xs.length - 1]], y: [s2.rho_lim, s2.rho_lim], name: "Límite E.050", line: { color: "#B91C1C", dash: "dot" } });
  Plotly.react("plotSens2D", tr2, {
    margin: { t: 10, r: 16, b: 38, l: 55 }, paper_bgcolor: "#fff", plot_bgcolor: "#fff",
    xaxis: { title: varTitles[vk] || vk, gridcolor: "#E5E7EB" },
    yaxis: { title: outIdx === 0 ? "Qadm,sís,grupo (tnf)" : "ρt (mm)", gridcolor: "#E5E7EB" },
    shapes: [{ type: "line", x0: s2.val_actual, x1: s2.val_actual, y0: 0, y1: 1, yref: "paper", line: { color: "#B91C1C", dash: "dot" } }],
    legend: { orientation: "h", y: 1.15 }
  }, PL_CFG);

  const modeR = document.getElementById("sel3DR").value;
  const s3 = await apiCall("superficies_3d", modeR);
  if (mySeq !== plotSeq || !s3.ok) return;
  Plotly.react("plot3DQ", [
    { type: "surface", x: s3.q.x, y: s3.q.y, z: s3.q.z, colorscale: "Greys", showscale: false, opacity: 0.92 },
    { type: "scatter3d", x: [s3.q.pt[0]], y: [s3.q.pt[1]], z: [s3.q.pt[2]], mode: "markers", marker: { size: 6, color: "#B91C1C", line: { color: "#000", width: 1.2 } } }
  ], {
    margin: { t: 5, r: 5, b: 18, l: 5 },
    scene: { camera: { eye: { x: 1.65, y: -1.65, z: 1.05 } }, xaxis: { title: "NF (m)" }, yaxis: { title: "amax (g)" }, zaxis: { title: "Qadm (tnf)" } }
  }, PL_CFG);

  Plotly.react("plot3DR", [
    { type: "surface", x: s3.r.x, y: s3.r.y, z: s3.r.z, colorscale: "Greys", showscale: false, opacity: 0.92 },
    { type: "scatter3d", x: [s3.r.pt[0]], y: [s3.r.pt[1]], z: [s3.r.pt[2]], mode: "markers", marker: { size: 6, color: "#B91C1C", line: { color: "#000", width: 1.2 } } }
  ], {
    margin: { t: 5, r: 5, b: 18, l: 5 },
    scene: { camera: { eye: { x: 1.65, y: -1.65, z: 1.05 } }, xaxis: { title: "Pcol (tnf)" }, yaxis: { title: s3.r.y_title }, zaxis: { title: "ρt (mm)" } }
  }, PL_CFG);
}

// ---------------- PANE 06: ENTRENAMIENTO IA ----------------
function renderPane5IA() {
  const info = appState.ia_info;
  if (!info) return;
  const nomSal = { Q_adm_sis_grupo_tnf: "Capacidad sísmica grupo (tnf)", rho_t_mm: "Asentamiento grupo ρt (mm)" };
  const nomVar = { NF: "NF (m)", a_max: "amax (g)", P_col: "Pcol (tnf)", B: "B (m)", n_pil: "Grupo (n)", E_s: "Es (MPa)" };
  document.getElementById("metBody").innerHTML = info.metricas.map(m =>
    `<tr><td class="left"><b>${m.Modelo}</b></td><td class="left">${nomSal[m.Salida] || m.Salida}</td><td>${m.R2.toFixed(4)}</td><td>${m.RMSE.toFixed(4)}</td><td>${m.MAE.toFixed(4)}</td><td>${m.R2_cv5.toFixed(4)}</td></tr>`
  ).join("");

  const yt = info.test_sample.Y_true.map(r => r[0]), yp = info.test_sample.Y_pred.map(r => r[0]);
  const qMin = Math.min(...yt), qMax = Math.max(...yt);
  Plotly.react("plotVal", [
    { x: yt, y: yp, mode: "markers", name: "Prueba (20%)", marker: { size: 4, color: "#0F3D6E", opacity: 0.7 } },
    { x: [qMin, qMax], y: [qMin, qMax], mode: "lines", name: "Línea 1:1", line: { color: "#111827", dash: "dash" } }
  ], { margin: { t: 10, r: 10, b: 40, l: 55 }, xaxis: { title: "Qadm físico (tnf)", gridcolor: "#E5E7EB" }, yaxis: { title: "Qadm IA (tnf)", gridcolor: "#E5E7EB" }, legend: { orientation: "h", y: 1.12 } }, PL_CFG);

  const vars = info.importancia.map(r => nomVar[r.Variable] || r.Variable);
  Plotly.react("plotImp", [
    { y: vars, x: info.importancia.map(r => r.Imp_Q_adm_sis_grupo), name: "Qadm,sís,grupo", type: "bar", orientation: "h", marker: { color: "#0F3D6E" } },
    { y: vars, x: info.importancia.map(r => r.Imp_rho_t), name: "ρt (mm)", type: "bar", orientation: "h", marker: { color: "#94A3B8" } }
  ], { barmode: "group", margin: { t: 10, r: 10, b: 40, l: 75 }, xaxis: { title: "Pérdida de R²", gridcolor: "#E5E7EB" }, yaxis: { autorange: "reversed" }, legend: { orientation: "h", y: 1.12 } }, PL_CFG);
}

async function lanzarEntrenamiento() {
  const n = +document.getElementById("trN").value, mlp = document.getElementById("trMlp").value;
  const rf = +document.getElementById("trRf").value, seed = +document.getElementById("trSeed").value;
  const r = await apiCall("iniciar_entrenamiento", n, mlp, rf, seed);
  if (!r.ok) { showToast(r.error, "err"); return; }
  document.getElementById("btnTrain").disabled = true;
  clearInterval(trainPoller);
  trainPoller = setInterval(async () => {
    const st = await apiCall("estado_entrenamiento");
    const ts = st.train_state;
    document.getElementById("trFill").style.width = ts.pct + "%";
    document.getElementById("trMsg").textContent = ts.msg;
    if (st.logs) renderLogs(st.logs);
    if (!ts.running) {
      clearInterval(trainPoller);
      document.getElementById("btnTrain").disabled = false;
      appState.ia_obsoleta = !!st.ia_obsoleta;
      if (ts.error) { showToast(ts.error, "err"); return; }
      if (st.ia_info) {
        appState.ia_info = st.ia_info;
        showToast("Entrenamiento completado (" + st.ia_info.nombre + ").", "ok");
        await scheduleEval(0);
        renderPane5IA();
      }
    }
  }, 350);
}

// ---------------- PANE 07: MONTE CARLO PYTHON ----------------
async function correrMC() {
  const mySeq = ++mcSeq;
  const btn = document.getElementById("btnMC");
  btn.disabled = true;
  try {
    const sdNF = +document.getElementById("mcNF").value;
    const covA = +document.getElementById("mcA").value / 100;
    const covP = +document.getElementById("mcP").value / 100;
    const covE = +document.getElementById("mcE").value / 100;
    const res = await apiCall("ejecutar_montecarlo", sdNF, covA, covP, covE, 10000);
    if (mySeq !== mcSeq) return;
    if (!res.ok) { showToast(res.error, "err"); return; }
    if (res.logs) renderLogs(res.logs);
    document.getElementById("mcSummary").textContent =
      `10 000 corridas Python (scikit-learn) · P5(Qadm)=${res.p5_q.toFixed(1)} tnf · P95(ρt)=${res.p95_rho.toFixed(2)} mm · P(falla Q)=${(res.pf_q*100).toFixed(2)}% · P(ρt>${appState.proy.normativa.rho_lim_mm})=${(res.pf_r*100).toFixed(2)}%`;

    Plotly.react("plotMC", [
      { x: res.ratios, type: "histogram", xaxis: "x", yaxis: "y", marker: { color: "#0284C7" }, nbinsx: 40 },
      { x: res.rhos, type: "histogram", xaxis: "x2", yaxis: "y2", marker: { color: "#0F3D6E" }, nbinsx: 40 }
    ], {
      grid: { rows: 1, columns: 2, pattern: "independent" },
      margin: { t: 16, r: 16, b: 42, l: 55 }, paper_bgcolor: "#fff", plot_bgcolor: "#fff",
      xaxis: { title: "Reserva Qadm,sís,grupo / Qserv", gridcolor: "#E5E7EB" }, yaxis: { title: "Frecuencia", gridcolor: "#E5E7EB" },
      xaxis2: { title: "Asentamiento ρt (mm)", gridcolor: "#E5E7EB" }, yaxis2: { gridcolor: "#E5E7EB" },
      shapes: [
        { type: "line", x0: 1, x1: 1, y0: 0, y1: 1, yref: "paper", xref: "x", line: { color: "#B91C1C", dash: "dash", width: 2 } },
        { type: "line", x0: res.p95_rho, x1: res.p95_rho, y0: 0, y1: 1, yref: "paper", xref: "x2", line: { color: "#111827", dash: "dash", width: 1.5 } }
      ], showlegend: false
    }, PL_CFG);
  } finally {
    btn.disabled = false;
  }
}

// ---------------- PANE 08: MEMORIA Y EXPORTACION ----------------
function renderPane7Memoria() {
  const a = appState.eval.aset, c = appState.eval.cap;
  document.getElementById("rneAudit08").innerHTML = renderAuditTableHtml(appState.eval.normativa_audit.verificaciones);
  document.getElementById("subBody").innerHTML = [
    ["Vesic compresión elástica (ρ<sub>ce</sub>)", `${a.rho_ce.toFixed(2)} mm`],
    ["Vesic punta (ρ<sub>p</sub>)", `${a.rho_p.toFixed(2)} mm`],
    ["Vesic fuste (ρ<sub>s</sub>)", `${a.rho_s.toFixed(2)} mm`],
    ["<b>Vesic individual total</b>", `<b>${a.rho_vesic_mm.toFixed(2)} mm</b>`],
    ...a.subcapas.map(sc => [`Subcapa ${sc.capa} (${sc.z_ini}–${sc.z_fin} m)`, `Δq=${sc.delta_q.toFixed(2)} tnf/m² → ${sc.rho_mm.toFixed(2)} mm`]),
    ["<b>Grupo zapata equivalente (ρ<sub>t</sub>)</b>", `<b>${a.rho_grupo_mm.toFixed(2)} mm</b>`]
  ].map(([k, v]) => `<tr><td class="left">${k}</td><td>${v}</td></tr>`).join("");

  document.getElementById("met3Body").innerHTML = c.metodos.map(m =>
    `<tr><td class="left"><b>${m.metodo}</b></td><td>${m.Qp.toFixed(2)}</td><td>${m.Qf_est.toFixed(2)}</td><td>${m.Qf_sis.toFixed(2)}</td><td><b>${m.Qadm_sis_grp.toFixed(2)}</b></td></tr>`
  ).join("");

  document.getElementById("tramoBody").innerHTML = c.tramos.map(t =>
    `<tr class="${t.licua ? "lic-row" : ""}"><td>${t.z_ini.toFixed(1)}–${t.z_fin.toFixed(1)}</td><td>${t.sucs}</td><td>${t.N}</td><td>${t.As.toFixed(2)}</td><td>${t.licua ? "Sí" : "No"}</td><td>${t.Qf_mey_est.toFixed(2)}</td><td>${t.Qf_mey_sis.toFixed(2)}</td><td>${t.Qf_aoki_est.toFixed(2)}</td><td>${t.Qf_aoki_sis.toFixed(2)}</td><td>${t.Qf_dec_est.toFixed(2)}</td><td>${t.Qf_dec_sis.toFixed(2)}</td></tr>`
  ).join("");
}

async function cmdExportarCSV() {
  const b = document.getElementById("btnExpCsv"); b.disabled = true;
  try {
    const r = await apiCall("exportar_csv_escenario");
    if (r.ok) { renderLogs(r.logs); showToast("Escenario exportado: " + r.ruta, "ok"); }
    else if (!r.cancelado && r.error) showToast(r.error, "err");
  } finally { b.disabled = false; }
}
async function cmdExportarFiguras() {
  const b = document.getElementById("btnExpFig"); b.disabled = true;
  try {
    const r = await apiCall("exportar_figuras");
    if (r.ok) { renderLogs(r.logs); showToast("Figuras 300 dpi generadas en salidas/figuras/", "ok"); }
    else if (r.error) showToast(r.error, "err");
  } finally { b.disabled = false; }
}

// Firma oculta de compilación (Ctrl+Shift+Alt+M o 7 clics rápidos en Unidades)
async function _showBuildTag() {
  try {
    const r = await apiCall("meta_build");
    if (r && r.id) showToast("Build · " + r.id, "info", 3000);
  } catch (_) {}
}
window.addEventListener("keydown", e => {
  if (e.ctrlKey && e.shiftKey && e.altKey && (e.key === "M" || e.key === "m")) _showBuildTag();
});
let _uClicks = 0, _uTimer = null;
document.getElementById("sbUnits").addEventListener("click", () => {
  _uClicks++;
  clearTimeout(_uTimer);
  _uTimer = setTimeout(() => { _uClicks = 0; }, 2500);
  if (_uClicks >= 7) { _uClicks = 0; _showBuildTag(); }
});
