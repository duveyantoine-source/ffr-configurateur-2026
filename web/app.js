/* soft FFR — interface (vanilla JS, sans build) */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const nb = (x, d = 0) => (x == null || x === "" || isNaN(x)) ? "" : Number(x).toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d });
const eur = (x) => x == null ? "—" : nb(x, 2) + " €";

let CAT = null;
let MODE_NAVIGATEUR = false;   // true : pas de serveur, le Python tourne dans le navigateur (GitHub Pages)
const memo = {   // préférences d'affichage par onglet du navigateur (peut être indisponible : navigation privée…)
  get(k) { try { return sessionStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { sessionStorage.setItem(k, v); } catch { /* sans effet */ } },
};
const etat = { affaire: null, synthese: null, edition: null, calc: null, onglet: "positions", sale: false };

async function api(chemin, opts = {}) {
  if (MODE_NAVIGATEUR) {
    const [ch, qs] = chemin.split("?");
    const r = await FFR_PY.requete(opts.method || "GET", "/api" + ch, Object.fromEntries(new URLSearchParams(qs || "")), opts.body ?? null);
    if (r.statut === 204) return null;
    const d = typeof r.contenu === "string" ? JSON.parse(r.contenu) : r.contenu;
    if (r.statut >= 400) throw new Error(d.erreur || "erreur " + r.statut);
    return d;
  }
  const r = await fetch("/api" + chemin, {
    headers: { "Content-Type": "application/json" }, ...opts,
    body: opts.body && typeof opts.body !== "string" ? JSON.stringify(opts.body) : opts.body,
  });
  if (r.status === 204) return null;
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.erreur || r.statusText);
  return d;
}

function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => (t.hidden = true), 2500);
}

function lienRef(ref, avecSection = false) {
  if (!ref) return "";
  const img = avecSection && CAT.sections ? (CAT.sections[ref] || CAT.sections[CAT.articles[ref]?.ref]) : null;
  if (img) return `<span class="ref-section"><img src="${esc(img)}" alt="" loading="lazy" title="Section ${esc(ref)}">${lienRef(ref)}</span>`;
  return `<a class="ref" href="${esc(CAT.docuportal_base + ref)}" target="_blank" rel="noopener" title="Ouvrir dans Docu Portal">${esc(ref)}</a>`;
}

/* ------------------------------------------------------------------ mode navigateur : documents */
async function interceptionDocuments(e) {
  const a = e.target.closest("a[href^='/api/']");
  if (!a) return;
  e.preventDefault();
  const url = new URL(a.getAttribute("href"), location.origin);
  const pdfOnglet = !url.searchParams.has("telecharger") && /\/documents\/(offre|matiere|bons|debit|plans)$/.test(url.pathname);
  const fen = pdfOnglet ? window.open("", "_blank") : null;
  if (fen) fen.document.write("<p style='font:16px Arial;padding:24px'>Génération du document…</p>");
  toast("Génération en cours…");
  try {
    const r = await FFR_PY.requete("GET", url.pathname, Object.fromEntries(url.searchParams));
    if (r.statut >= 400) throw new Error(JSON.parse(r.contenu).erreur);
    const blob = new Blob([r.contenu], { type: r.type });
    const lien = URL.createObjectURL(blob);
    if (fen) { fen.location.href = lien; }
    else { const t = document.createElement("a"); t.href = lien; t.download = r.nom || "document"; document.body.appendChild(t); t.click(); t.remove(); }
    setTimeout(() => URL.revokeObjectURL(lien), 120000);
    toast("Document prêt");
  } catch (err) { if (fen) fen.close(); toast("Erreur : " + err.message); }
}

async function vignettes(racine) {
  for (const img of $$("img[data-gid]", racine)) {
    if (!MODE_NAVIGATEUR) { img.src = `/api/bibliotheque/${img.dataset.gid}.svg`; continue; }
    const r = await FFR_PY.requete("GET", `/api/bibliotheque/${img.dataset.gid}.svg`);
    if (!img.isConnected) return;
    img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(r.contenu);
  }
}

/* ------------------------------------------------------------------ routeur */
window.addEventListener("hashchange", route);
window.addEventListener("beforeunload", (e) => { if (etat.sale) { e.preventDefault(); e.returnValue = ""; } });

async function demarrer() {
  try {
    const r = await fetch("/api/catalogue");
    if (!r.ok) throw new Error();
    CAT = await r.json();
  } catch {
    MODE_NAVIGATEUR = true;
    $("#vue").innerHTML = `<div class="carte vide"><h2>Démarrage de soft FFR</h2><p id="progres">…</p>
      <p class="aide">Version navigateur : le moteur Python s'exécute dans cette page (≈ 15 à 30 s au premier lancement, ensuite en cache).
      Les affaires sont enregistrées dans ce navigateur.</p></div>`;
    try { await FFR_PY.demarrer((m) => { const e = $("#progres"); if (e) e.textContent = m; }); }
    catch (e) { $("#vue").innerHTML = `<div class="carte"><h2>Démarrage impossible</h2><p>${esc(e.message)}</p></div>`; return; }
    CAT = await api("/catalogue");
    document.addEventListener("click", interceptionDocuments, true);
  }
  const logo = await fetch("assets/logo-forster.svg").then((r) => r.text()).catch(() => "forster");
  $("#logo").innerHTML = logo.replace(/<\?xml[^>]*>|<!--[\s\S]*?-->/g, "");
  route();
}

async function route() {
  const h = location.hash.replace(/^#\/?/, "").split("/");
  try {
    if (h[0] === "affaire" && h[2] === "position") return await vueEditeur(h[1], h[3]);
    if (h[0] === "affaire") return await vueAffaire(h[1]);
    if (h[0] === "connaissances") return await vueConnaissances();
    return await vueAffaires();
  } catch (e) {
    $("#vue").innerHTML = `<div class="carte"><h2>Erreur</h2><p>${esc(e.message)}</p><a class="btn" href="#/">Retour aux affaires</a></div>`;
  }
}

function navAffaire(pr) {
  $("#nav-affaire").innerHTML = pr ? `
    <a class="nav__lien actif" href="#/affaire/${pr.id}">${esc(pr.nom)}</a>
    ${pr.positions.map((p) => `<a class="nav__lien nav__sous" href="#/affaire/${pr.id}/position/${p.id}">${esc(p.repere)}</a>`).join("")}` : "";
  const ici = location.hash.startsWith("#/connaissances") ? "connaissances" : "affaires";
  $$("[data-nav]").forEach((a) => a.classList.toggle("actif", !pr && a.dataset.nav === ici));
}

/* ------------------------------------------------------------------ affaires */
async function vueAffaires() {
  etat.affaire = null; navAffaire(null);
  const tous = await api("/projets");
  const voirArch = memo.get("ffr:archives") === "1";
  const nbArch = tous.filter((a) => a.archive).length;
  const lst = tous.filter((a) => voirArch || !a.archive);
  $("#vue").innerHTML = `
    <div class="entete"><div><div class="overline">soft FFR</div><h1>Affaires</h1>
      <div class="muted">Créez une affaire, ajoutez des positions depuis la bibliothèque de figures, puis éditez les documents de l'affaire.</div></div>
      <div class="barre"><button class="btn btn--off" id="import-dem" title="Fichier JSON produit par le skill Claude d'extraction des demandes de devis">Importer une demande (mail analysé)</button>
        <label class="btn btn--off" for="import-aff">Importer une affaire (.json)</label>
        <input type="file" id="import-aff" accept=".json,application/json" hidden>
        <button class="btn" id="nouvelle">+ Nouvelle affaire</button></div></div>
    ${MODE_NAVIGATEUR ? `<div class="alerte" style="margin-bottom:16px">Version navigateur (test) : les affaires sont enregistrées dans ce navigateur uniquement. Utilisez Exporter / Importer pour les échanger.</div>` : ""}
    <div class="barre" style="margin-bottom:12px"><label class="case"><input type="checkbox" id="voir-arch" ${voirArch ? "checked" : ""}> Afficher les archives (${nbArch})</label></div>
    ${lst.length ? `<div class="grille grille--affaires">${lst.map((a) => `
      <div class="carte affaire${a.archive ? " affaire--archive" : ""}" data-id="${a.id}">
        <h3>${esc(a.nom)}${a.archive ? ' <span class="badge">archivée</span>' : ""}</h3>
        <div class="muted">${esc(a.client || "—")}${a.reference ? " · " + esc(a.reference) : ""}</div>
        <div style="margin-top:10px" class="barre"><span class="badge">${a.nb_positions} position${a.nb_positions > 1 ? "s" : ""}</span>
        <span class="aide">modifiée le ${esc((a.modifie_le || "").replace("T", " à ").slice(0, 18))}</span>
        <button class="btn btn--off btn--petit" data-arch="${a.archive ? 0 : 1}" style="margin-left:auto">${a.archive ? "Désarchiver" : "Archiver"}</button></div>
      </div>`).join("")}</div>` : `<div class="carte vide">${tous.length ? "Toutes les affaires sont archivées." : "Aucune affaire pour l'instant."}</div>`}`;
  $("#voir-arch").onchange = (e) => { memo.set("ffr:archives", e.target.checked ? "1" : "0"); vueAffaires(); };
  $$("[data-arch]").forEach((b) => b.onclick = async (e) => {
    e.stopPropagation();
    const id = b.closest(".affaire").dataset.id;
    await api(`/projets/${id}`, { method: "PUT", body: { archive: b.dataset.arch === "1" } });
    toast(b.dataset.arch === "1" ? "Affaire archivée" : "Affaire désarchivée"); vueAffaires();
  });
  $$(".affaire").forEach((el) => el.onclick = () => (location.hash = `#/affaire/${el.dataset.id}`));
  $("#nouvelle").onclick = () => modaleAffaire();
  $("#import-dem").onclick = () => modaleDemande();
  $("#import-aff").onchange = async (e) => {
    const f = e.target.files[0]; if (!f) return;
    try { const n = await api("/projets/import", { method: "POST", body: JSON.parse(await f.text()) }); location.hash = `#/affaire/${n.id}`; }
    catch (err) { toast("Import impossible : " + err.message); }
  };
}

/* ------------------------------------------------------------------ demande de chiffrage (mail analysé par Claude) */
function modaleDemande() {
  const m = $("#modale"); m.className = "modale"; m.hidden = false;
  m.innerHTML = `<div class="modale__boite"><div class="modale__tete"><h3 style="margin:0">Importer une demande de chiffrage</h3>
      <button class="btn btn--off" id="annuler">Fermer</button></div>
    <div class="modale__corps">
      <p class="aide">Collez le JSON produit par le skill Claude « extraction-demande-ffr » (ou choisissez le fichier .json), puis analysez :
        les règles Forster (cases du formulaire → système, cotes, DIN) sont appliquées ici, avant toute création.</p>
      <div class="barre" style="margin-bottom:8px"><label class="btn btn--off" for="dem-fichier">Choisir un fichier .json</label>
        <input type="file" id="dem-fichier" accept=".json,application/json" hidden>
        <button class="btn" id="dem-analyser">Analyser</button></div>
      <textarea id="dem-json" rows="8" style="width:100%;font-family:monospace;font-size:12px" placeholder='{"format": "ffr-demande-chiffrage", ...}'></textarea>
      <div id="dem-rapport" style="margin-top:12px"></div>
    </div></div>`;
  $("#annuler").onclick = fermerModale;
  $("#dem-fichier").onchange = async (e) => { const f = e.target.files[0]; if (f) { $("#dem-json").value = await f.text(); analyserDemande(); } };
  $("#dem-analyser").onclick = analyserDemande;
  $("#dem-json").focus();
}

function lireDemande() {
  const t = $("#dem-json").value.trim().replace(/^```(json)?/, "").replace(/```$/, "");
  return JSON.parse(t);
}

async function analyserDemande() {
  const z = $("#dem-rapport");
  let d;
  try { d = lireDemande(); } catch (err) { z.innerHTML = `<div class="alerte">JSON illisible : ${esc(err.message)}</div>`; return; }
  let r;
  try { r = await api("/demandes/analyse", { method: "POST", body: d }); }
  catch (err) { z.innerHTML = `<div class="alerte">${esc(err.message)}</div>`; return; }
  const cl = r.client || {}, af = r.affaire || {};
  const ligne = (l) => `<tr><td><b>${esc(l.repere)}</b></td><td class="n">${l.quantite}</td><td>${esc(l.systeme_libelle)}</td>
      <td>${esc(l.figure || "—")}${l.sens ? " · " + (l.sens === "int" ? "int." : "ext.") : ""}</td>
      <td>${l.W ? `${nb(l.W)} × ${nb(l.H)}` : (l.cotes || []).map((x) => nb(x)).join(" × ")}</td>
      <td>${l.din ? "DIN " + (l.din === "D" ? "droite" : "gauche") : "—"}${l.classement?.effraction ? " · " + esc(l.classement.effraction) : ""}${l.classement?.feu ? " · " + esc(l.classement.feu) : ""}</td>
      <td class="aide">${[...(l.notes_regles || []), ...(l.alertes || []), l.motif].filter(Boolean).map(esc).join("<br>")}
        ${l.citation ? `<div style="font-style:italic">« ${esc(l.citation)} »</div>` : ""}</td>
      <td>${l.confiance ? `<span class="badge${l.confiance === "basse" ? " badge--warn" : ""}">${esc(l.confiance)}</span>` : ""}</td></tr>`;
  const tete = `<thead><tr><th>Repère</th><th class="n">Qté</th><th>Système</th><th>Figure</th><th>Cotes</th><th>Options</th><th>Règles, alertes, source</th><th>Confiance</th></tr></thead>`;
  z.innerHTML = `
    <div class="carte" style="margin-bottom:12px"><b>${esc(af.reference_chantier || r.source?.objet || "Demande")}</b>
      <div class="muted">${esc(cl.societe || "client ?")}${cl.interlocuteur ? " · " + esc(cl.interlocuteur) : ""}${cl.ville ? " · " + esc(cl.ville) : ""}
        ${af.date_reponse_souhaitee ? " · réponse souhaitée le " + esc(af.date_reponse_souhaitee) : ""}</div>
      ${(r.remarques || []).map((x) => `<div class="aide">${esc(x)}</div>`).join("")}</div>
    ${r.retenues.length ? `<h4>Positions créées dans le configurateur (${r.retenues.length})</h4><table class="t">${tete}<tbody>${r.retenues.map(ligne).join("")}</tbody></table>` : ""}
    ${r.manuelles.length ? `<h4>À chiffrer à la main (${r.manuelles.length})</h4><table class="t">${tete}<tbody>${r.manuelles.map(ligne).join("")}</tbody></table>` : ""}
    ${r.manquant.length ? `<h4>Questions au client</h4>${r.manquant.map((x) => `<div class="alerte">${esc(x)}</div>`).join("")}` : ""}
    ${r.hypotheses.length ? `<h4>Hypothèses retenues</h4>${r.hypotheses.map((x) => `<div class="ok" style="margin:4px 0">${esc(x)}</div>`).join("")}` : ""}
    <div class="barre" style="justify-content:flex-end;margin-top:12px">
      <span class="aide" style="margin-right:auto">Les positions sont créées au statut brouillon : vérifiez-les et choisissez les packs dans l'éditeur.</span>
      <button class="btn" id="dem-creer">Créer l'affaire</button></div>`;
  $("#dem-creer").onclick = async () => {
    try { const n = await api("/demandes/import", { method: "POST", body: d }); fermerModale(); location.hash = `#/affaire/${n.id}`; }
    catch (err) { toast("Création impossible : " + err.message); }
  };
}

function panneauDemande(pr) {
  const d = pr.demande; if (!d) return "";
  const nbq = (d.manquant || []).length, nbm = (d.chiffrage_manuel || []).length;
  return `<details class="carte" style="margin-bottom:12px" ${nbm && !pr.positions.length ? "open" : ""}>
    <summary><b>Demande d'origine</b> <span class="aide">${esc(d.source?.objet || "")}</span>
      ${nbm ? `<span class="badge badge--warn">${nbm} position${nbm > 1 ? "s" : ""} à chiffrer à la main</span>` : ""}
      ${nbq ? `<span class="badge badge--warn">${nbq} question${nbq > 1 ? "s" : ""} au client</span>` : ""}</summary>
    <div style="margin-top:10px">
      <div class="muted">${esc(d.client?.societe || "")}${d.client?.interlocuteur ? " · " + esc(d.client.interlocuteur) : ""}${d.client?.email ? " · " + esc(d.client.email) : ""}${d.client?.telephone ? " · " + esc(d.client.telephone) : ""}</div>
      ${nbm ? `<h4>À chiffrer à la main</h4><table class="t"><thead><tr><th>Repère</th><th class="n">Qté</th><th>Système</th><th>Cotes</th><th>Motif</th></tr></thead><tbody>
        ${d.chiffrage_manuel.map((l) => `<tr><td><b>${esc(l.repere)}</b></td><td class="n">${l.quantite}</td><td>${esc(l.systeme_libelle)}</td>
          <td>${(l.cotes || []).map((x) => nb(x)).join(" × ")}</td><td class="aide">${esc(l.motif)}${l.citation ? `<div style="font-style:italic">« ${esc(l.citation)} »</div>` : ""}</td></tr>`).join("")}</tbody></table>` : ""}
      ${(d.alertes || []).length ? `<h4>Alertes de l'import</h4>${d.alertes.map((a) => `<div class="alerte"><b>${esc(a.repere)}</b> : ${[...a.notes, ...a.alertes].map(esc).join(" · ")}</div>`).join("")}` : ""}
      ${nbq ? `<h4>Questions au client</h4>${d.manquant.map((x) => `<div class="alerte">${esc(x)}</div>`).join("")}` : ""}
      ${(d.hypotheses || []).length ? `<h4>Hypothèses</h4>${d.hypotheses.map((x) => `<div class="ok" style="margin:4px 0">${esc(x)}</div>`).join("")}` : ""}
    </div></details>`;
}

function modaleAffaire(pr) {
  const m = $("#modale"); m.className = "modale modale--petite"; m.hidden = false;
  m.innerHTML = `<div class="modale__boite"><div class="modale__tete"><h3 style="margin:0">${pr ? "Informations de l'affaire" : "Nouvelle affaire"}</h3></div>
    <form class="modale__corps champs" id="f-aff">
      <label class="c large">Nom de l'affaire<input name="nom" required value="${esc(pr?.nom || "")}"></label>
      <label class="c">Client<input name="client" value="${esc(pr?.client || "")}"></label>
      <label class="c">Référence<input name="reference" value="${esc(pr?.reference || "")}"></label>
      <label class="c large">Chargé d'études<input name="charge_etudes" value="${esc(pr?.charge_etudes || "")}"></label>
      <div class="barre large" style="grid-column:1/-1;justify-content:flex-end">
        <button type="button" class="btn btn--off" id="annuler">Annuler</button><button class="btn">${pr ? "Enregistrer" : "Créer"}</button></div>
    </form></div>`;
  $("#annuler").onclick = fermerModale;
  $("#f-aff").onsubmit = async (e) => {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target));
    if (pr) { await api(`/projets/${pr.id}`, { method: "PUT", body: d }); fermerModale(); route(); }
    else { const n = await api("/projets", { method: "POST", body: d }); fermerModale(); location.hash = `#/affaire/${n.id}`; }
  };
  $("input", m).focus();
}
function fermerModale() { $("#modale").hidden = true; $("#modale").innerHTML = ""; }
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#modale").hidden) fermerModale(); });

/* ------------------------------------------------------------------ affaire */
async function vueAffaire(id) {
  etat.sale = false;
  const s = await api(`/projets/${id}/synthese`);
  etat.affaire = s.projet; etat.synthese = s; navAffaire(s.projet);
  const pr = s.projet;
  $("#vue").innerHTML = `
    <div class="entete"><div><div class="overline">Affaire${pr.reference ? " · " + esc(pr.reference) : ""}</div>
      <h1>${esc(pr.nom)}</h1><div class="muted">${esc(pr.client || "Client non renseigné")}${pr.charge_etudes ? " · " + esc(pr.charge_etudes) : ""}</div></div>
      <div class="barre"><button class="btn btn--off" id="infos">Modifier les informations</button>
        <button class="btn btn--off" id="dupl-aff">Dupliquer</button>
        <button class="btn btn--off" id="arch-aff">${pr.archive ? "Désarchiver" : "Archiver"}</button>
        <a class="btn btn--off" href="/api/projets/${pr.id}/documents/json" title="Fichier .json réimportable dans soft FFR">Exporter (.json)</a>
        <button class="btn btn--danger" id="suppr-aff">Supprimer</button>
        <button class="btn" id="ajout">+ Ajouter une position</button></div></div>
    <div class="onglets">${["positions:Positions", "documents:Documents", "matiere:Besoin matière", "debit:Débit", "parametres:Paramètres"]
      .map((o) => { const [k, l] = o.split(":"); return `<button data-o="${k}" class="${etat.onglet === k ? "actif" : ""}">${l}</button>`; }).join("")}</div>
    ${panneauDemande(pr)}
    <div id="contenu"></div>`;
  $("#infos").onclick = () => modaleAffaire(pr);
  $("#ajout").onclick = () => modaleBibliotheque(pr.id);
  $("#arch-aff").onclick = async () => {
    await api(`/projets/${pr.id}`, { method: "PUT", body: { archive: !pr.archive } });
    toast(pr.archive ? "Affaire désarchivée" : "Affaire archivée"); vueAffaire(pr.id);
  };
  $("#dupl-aff").onclick = async () => { const n = await api(`/projets/${pr.id}/dupliquer`, { method: "POST" }); location.hash = `#/affaire/${n.id}`; };
  $("#suppr-aff").onclick = async () => {
    if (!confirm(`Supprimer définitivement l'affaire « ${pr.nom} » et ses ${pr.positions.length} positions ?`)) return;
    await api(`/projets/${pr.id}`, { method: "DELETE" }); location.hash = "#/";
  };
  $$(".onglets button").forEach((b) => b.onclick = () => { etat.onglet = b.dataset.o; vueAffaire(id); });
  ({ positions: ongletPositions, documents: ongletDocuments, matiere: ongletMatiere, debit: ongletDebit, parametres: ongletParametres })[etat.onglet](s);
}

function resumeOptions(p, c) {
  const pk = p.pack && p.pack !== "standard" ? (CAT.packs.find((x) => x.id === p.pack)?.titre || p.pack) : "quincaillerie standard";
  return `DIN ${p.din === "D" ? "droite" : "gauche"} · ${p.paumelles} paumelles · ${esc(pk)} · remplissage ${p.vitrage.epaisseur} mm`;
}

function ongletPositions(s) {
  const pr = s.projet;
  if (!s.positions.length && !s.erreurs.length) {
    $("#contenu").innerHTML = `<div class="carte vide"><p>Aucune position.</p><button class="btn" id="ajout2">+ Ajouter une position depuis la bibliothèque</button></div>`;
    $("#ajout2").onclick = () => modaleBibliotheque(pr.id); return;
  }
  $("#contenu").innerHTML = `
    ${s.erreurs.map((e) => `<div class="alerte">Position ${esc(e.repere)} non calculable : ${esc(e.erreur)}</div>`).join("")}
    <table class="t"><thead><tr><th title="Prendre en compte dans la génération des documents">Doc.</th><th></th><th>Repère</th><th class="n">Qté</th><th>Série / figure</th><th>Dimensions L × H</th><th>Ferrures et remplissage</th>
      <th>Statut</th><th class="n">Coût de revient unit.</th><th class="n">Prix de vente unit.</th><th class="n">Total</th><th></th></tr></thead>
    <tbody>${s.positions.map((c) => { const p = c.position; return `
      <tr class="cliquable${p.documents === false ? " exclue" : ""}" data-id="${p.id}">
        <td><input type="checkbox" class="chk-doc" data-a="doc" ${p.documents === false ? "" : "checked"} title="Prendre en compte dans la génération des documents"></td>
        <td><div class="vignette">${c.svg}</div></td>
        <td><b>${esc(p.repere)}</b></td><td class="n">${p.quantite}</td>
        <td>${esc(p.serie)} · ${p.sens === "int" ? "ouverture intérieure" : "ouverture extérieure"} · figure ${esc(p.figure)}<div class="aide">${esc(c.figure.libelle)}</div></td>
        <td>${nb(p.W)} × ${nb(p.H)}<div class="aide">passage libre ${nb(c.passage_libre.largeur)} × ${nb(c.passage_libre.hauteur)}</div></td>
        <td class="aide">${resumeOptions(p, c)}</td>
        <td>${p.statut === "validée" ? '<span class="badge badge--ok">validée</span>' : '<span class="badge">brouillon</span>'}
          ${c.alertes.length ? `<span class="badge badge--warn" title="${esc(c.alertes.join("\n"))}">${c.alertes.length} alerte${c.alertes.length > 1 ? "s" : ""}</span>` : ""}</td>
        <td class="n">${eur(c.cout.cout_revient)}</td><td class="n">${eur(c.cout.prix_unitaire)}</td><td class="n"><b>${eur(c.cout.prix_total)}</b></td>
        <td><div class="barre" style="flex-wrap:nowrap">
          <button class="btn btn--off btn--petit" data-a="haut" title="Monter">↑</button>
          <button class="btn btn--off btn--petit" data-a="dupl" title="Dupliquer">Dupliquer</button>
          <button class="btn btn--danger btn--petit" data-a="suppr" title="Supprimer">✕</button></div></td>
      </tr>`; }).join("")}</tbody>
    <tfoot><tr><td colspan="8">Total affaire (${s.positions.reduce((a, c) => a + c.position.quantite, 0)} châssis)</td>
      <td class="n">${eur(s.total_cout_revient)}</td><td></td><td class="n">${eur(s.total_offre)}</td><td></td></tr></tfoot></table>
    <p class="aide">Cliquez sur une position pour l'ouvrir. Colonne « Doc. » : décochez une position pour l'exclure des documents (PDF, Excel, DXF, dossier) ; elle reste dans l'affaire et dans les totaux ci-dessus. Le coût de revient intègre le taux de chute du débit optimisé global de l'affaire.</p>`;
  $$("tr.cliquable").forEach((tr) => tr.onclick = async (e) => {
    const a = e.target.closest("[data-a]")?.dataset.a; const id = tr.dataset.id;
    if (!a) return (location.hash = `#/affaire/${pr.id}/position/${id}`);
    e.stopPropagation();
    if (a === "doc") {
      await api(`/projets/${pr.id}/positions/${id}`, { method: "PUT", body: { documents: e.target.checked } });
      tr.classList.toggle("exclue", !e.target.checked); return;
    }
    if (a === "dupl") { await api(`/projets/${pr.id}/positions/${id}/dupliquer`, { method: "POST" }); toast("Position dupliquée"); }
    if (a === "suppr") { if (!confirm("Supprimer cette position ?")) return; await api(`/projets/${pr.id}/positions/${id}`, { method: "DELETE" }); }
    if (a === "haut") {
      const ids = pr.positions.map((p) => p.id); const i = ids.indexOf(id); if (i <= 0) return;
      [ids[i - 1], ids[i]] = [ids[i], ids[i - 1]]; await api(`/projets/${pr.id}`, { method: "PUT", body: { ordre: ids } });
    }
    vueAffaire(pr.id);
  });
}

function ongletDocuments(s) {
  const id = s.projet.id;
  const docs = [
    ["offre", "Offre de prix", "Positions, vues extérieures, descriptions et prix. Annexe interne : coût de revient détaillé."],
    ["offre&interne=0", "Offre client (sans annexe)", "Même offre sans l'analyse du coût de revient."],
    ["matiere", "Besoin matière", "Quantités à commander : profilés en barres (débit optimisé), joints en rouleaux, quincaillerie à l'unité de vente, avec prix."],
    ["bons", "Bons d'atelier", "Par position et par champ : profilés, coupes, parcloses, vitrages, ferrures, joints."],
    ["debit", "Débit optimisé", "Plan de coupe des barres optimisé sur l'ensemble des châssis de l'affaire, avec les chutes réutilisables."],
    ["plans", "Plans — élévations", "Élévation vue extérieure cotée, ferrures et remplissages, une page par position."],
    ["parclosage_unico", "Parclosage Unico", "Composants de parclosage des positions Unico, regroupés par épaisseur de vitrage : récapitulatif, liste de coupe, détail par champ."],
    ["parclosage_presto", "Parclosage Presto", "Composants de parclosage des positions Presto, regroupés par épaisseur de vitrage : récapitulatif, liste de coupe, détail par champ."],
  ];
  const blocs = docs.map(([k, t, d]) => {
    const [doc, q] = k.split("&");
    return `<div class="doc"><b>${t}</b><span>${d}</span><div class="barre">
      <a class="btn btn--petit" target="_blank" href="/api/projets/${id}/documents/${doc}${q ? "?" + q : ""}">Ouvrir le PDF</a>
      <a class="btn btn--off btn--petit" href="/api/projets/${id}/documents/${doc}?telecharger=1${q ? "&" + q : ""}">Télécharger</a></div></div>`;
  }).join("");
  const exclues = s.positions.filter((c) => c.position.documents === false);
  $("#contenu").innerHTML = `
    ${exclues.length ? `<div class="alerte">${exclues.length} position${exclues.length > 1 ? "s" : ""} décochée${exclues.length > 1 ? "s" : ""}, exclue${exclues.length > 1 ? "s" : ""} des documents : ${exclues.map((c) => esc(c.position.repere)).join(", ")}.</div>` : ""}
    ${s.positions.some((c) => c.position.statut !== "validée" && c.position.documents !== false) ? `<div class="alerte">Certaines positions ne sont pas validées : les documents les incluent quand même.</div>` : ""}
    <div class="docs">${blocs}
      <div class="doc"><b>Excel de l'affaire</b><span>Positions, nomenclature, besoin matière et débit (mise en page provisoire, en attendant le modèle Excel Forster).</span>
        <div class="barre"><a class="btn btn--petit" href="/api/projets/${id}/documents/excel">Télécharger .xlsx</a></div></div>
      <div class="doc"><b>Élévations DXF</b><span>Toutes les positions côte à côte, pour un logiciel de DAO, un calque par élément (dormant, vantail, vitrage, cotes…).</span>
        <div class="barre"><a class="btn btn--petit" href="/api/projets/${id}/documents/dxf">Télécharger .dxf</a></div></div>
      <div class="doc" style="border-color:var(--brand-blue)"><b>Dossier complet</b><span>Les PDF (dont parclosage Unico / Presto selon les séries présentes) + Excel + DXF dans une archive.</span>
        <div class="barre"><a class="btn btn--petit" href="/api/projets/${id}/documents/dossier">Télécharger .zip</a></div></div>
    </div>`;
}

function ongletMatiere(s) {
  const m = s.matiere;
  const sec = Object.entries(m.sections).filter(([, v]) => v.length).map(([k, v]) => `
    <h3>${k}</h3><table class="t"><thead><tr><th>Conditionnement</th><th>Référence</th><th>Désignation</th><th class="n">Quantité nécessaire</th><th class="n">Prix unitaire</th><th class="n">Total</th></tr></thead>
    <tbody>${v.map((x) => `<tr><td>${esc(x.conditionnement)}</td><td>${lienRef(x.ref, k === "Profilés")}</td><td>${esc(x.designation)}</td>
      <td class="n">${nb(x.necessaire, 2)} ${x.unite}</td><td class="n">${eur(x.prix_unitaire)}</td><td class="n">${eur(x.total)}</td></tr>`).join("")}</tbody>
    <tfoot><tr><td colspan="5">Total ${k.toLowerCase()}</td><td class="n">${eur(m.totaux[k])}</td></tr></tfoot></table>`).join("");
  $("#contenu").innerHTML = `${m.alertes.map((a) => `<div class="alerte">${esc(a)}</div>`).join("")}
    <div class="kpis" style="grid-template-columns:repeat(3,1fr);margin:0 0 8px"><div class="kpi"><b>${eur(m.total)}</b><span>achat matière HT (barres, rouleaux, unités de vente)</span></div>
    <div class="kpi"><b>${nb(m.surface_vitrage, 2)} m²</b><span>surface de remplissage</span></div><div class="kpi"><b>${eur(s.total_offre)}</b><span>total offre HT</span></div></div>${sec}`;
}

function ongletDebit(s) {
  $("#contenu").innerHTML = `<table class="t"><thead><tr><th>Référence</th><th>Désignation</th><th class="n">Barres</th><th class="n">Pièces</th>
    <th class="n">Longueur utile</th><th class="n">Taux de chute</th><th>Chutes réutilisables (mm)</th></tr></thead>
    <tbody>${s.debit.map((d) => `<tr><td>${lienRef(d.ref, true)}</td><td>${esc(d.designation)}</td><td class="n">${d.nb_barres} × ${nb(d.longueur_barre)}</td>
      <td class="n">${d.nb_pieces}</td><td class="n">${nb(d.metres_necessaires, 2)} m</td><td class="n">${nb(d.taux_chute * 100, 1)} %</td>
      <td class="aide">${d.chutes_restantes.map((x) => nb(x)).join(", ") || "—"}</td></tr>`).join("")}</tbody></table>
    <p class="aide">Plan de coupe détaillé : onglet Documents → Débit optimisé. Réglages (trait de scie, chutes) : onglet Paramètres.</p>`;
}

function ongletParametres(s) {
  const pr = s.projet, c = { ...CAT.couts_defaut, ...pr.couts }, d = pr.debit || {};
  const actif = !!pr.chiffrage_mo, rg = pr.remises_groupes || {};
  const champ = (grp, k, l, pas = "0.01") => `<label class="c">${l}<input type="number" step="${pas}" data-g="${grp}" name="${k}" value="${grp === "couts" ? c[k] : d[k]}"${grp === "couts" && !actif ? " disabled" : ""}></label>`;
  const groupes = s.groupes_remise || [];
  $("#contenu").innerHTML = `<form id="f-param" style="max-width:860px">
    <fieldset><legend>Chiffrage main d'œuvre, coefficient et vitrage</legend>
      <label class="case" style="margin-bottom:10px"><input type="checkbox" id="mo-actif" ${actif ? "checked" : ""}> Activer le chiffrage main d'œuvre / coefficient / vitrage</label>
      <div class="champs champs--3 ${actif ? "" : "grise"}" id="bloc-mo">
      ${champ("couts", "taux_horaire", "Taux horaire atelier (€/h)")}${champ("couts", "coef_vente", "Coefficient de vente")}
      ${champ("couts", "remise_matiere_pct", "Remise matière globale (%)")}${champ("couts", "heures_base_position", "Heures fixes par position")}
      ${champ("couts", "heures_par_vantail", "Heures par vantail")}${champ("couts", "heures_par_champ_fixe", "Heures par fixe")}
      ${champ("couts", "vitrage_eur_m2", "Prix du vitrage (€/m², 0 = non fourni)")}</div>
      <p class="aide">${actif ? "Valeurs appliquées au coût de revient et au prix de vente." : "Désactivé : le calcul se fait comme si ces valeurs valaient 0 (coefficient de vente 1, remise matière 0). Les valeurs saisies sont conservées."}
      Prix matière : Masterlist FR 2026, puis tarif complémentaire FFR 06/2026.</p></fieldset>
    <fieldset><legend>Remises par groupe d'articles</legend>
      ${groupes.length ? `<table class="t" id="t-groupes"><thead><tr><th>Groupe de remise</th><th class="n">Articles</th><th class="n">Montant brut</th><th class="n">Remise (%)</th><th class="n">Montant net</th></tr></thead>
      <tbody>${groupes.map((g) => `<tr><td><b>${esc(g.groupe)}</b><div class="aide" title="${esc(g.articles.join(", "))}">${esc(g.articles.slice(0, 4).join(", "))}${g.articles.length > 4 ? "…" : ""}</div></td>
        <td class="n">${g.nb_articles}</td><td class="n">${eur(g.brut)}</td>
        <td class="n"><input type="number" class="remise-grp" data-grp="${esc(g.groupe)}" min="0" max="100" step="0.5" value="${rg[g.groupe] ?? 0}" style="width:90px;text-align:right"></td>
        <td class="n" data-net="${esc(g.groupe)}">${eur(g.net)}</td></tr>`).join("")}</tbody>
      <tfoot><tr><td>Total matière des positions</td><td></td><td class="n">${eur(groupes.reduce((a, g) => a + g.brut, 0))}</td><td></td><td class="n" id="net-total">${eur(groupes.reduce((a, g) => a + g.net, 0))}</td></tr></tfoot></table>
      <p class="aide">Groupes des articles réellement utilisés dans les positions de l'affaire. La remise s'applique ligne par ligne au prix de chaque article (coût de revient, offre, Excel, besoin matière)${actif ? ", après la remise matière globale" : ""}. Montants bruts : matière des positions × quantités, chute de débit incluse.</p>`
      : `<p class="aide">Aucun article utilisé pour l'instant : ajoutez des positions.</p>`}</fieldset>
    <fieldset><legend>Débit des barres</legend><div class="champs champs--3">
      ${champ("debit", "trait_scie", "Trait de scie (mm)", "0.5")}${champ("debit", "chute_extremite", "Chute en bout de barre (mm)", "1")}
      ${champ("debit", "chute_reutilisable", "Chute réutilisable à partir de (mm)", "10")}</div></fieldset>
    <div class="barre"><button class="btn">Enregistrer les paramètres</button></div></form>`;
  $("#mo-actif").onchange = (e) => {
    $$("#bloc-mo input").forEach((i) => (i.disabled = !e.target.checked));
    $("#bloc-mo").classList.toggle("grise", !e.target.checked);
  };
  $$(".remise-grp").forEach((i) => i.oninput = () => {
    const g = groupes.find((x) => x.groupe === i.dataset.grp), r = Math.min(100, Math.max(0, Number(i.value) || 0));
    // aperçu : net = brut × (1 - remise globale) × (1 - remise groupe)
    const glob = $("#mo-actif").checked ? Number($("#bloc-mo [name=remise_matiere_pct]").value) || 0 : 0;
    $(`[data-net="${CSS.escape(g.groupe)}"]`).textContent = eur(g.brut * (1 - glob / 100) * (1 - r / 100));
  });
  $("#f-param").onsubmit = async (e) => {
    e.preventDefault();
    const body = { couts: {}, debit: {}, chiffrage_mo: $("#mo-actif").checked, remises_groupes: { ...rg } };
    $$("input[data-g]", e.target).forEach((i) => (body[i.dataset.g][i.name] = i.value));
    $$(".remise-grp", e.target).forEach((i) => (body.remises_groupes[i.dataset.grp] = Number(i.value) || 0));
    await api(`/projets/${pr.id}`, { method: "PUT", body }); toast("Paramètres enregistrés"); vueAffaire(pr.id);
  };
}

/* ------------------------------------------------------------------ base de connaissances */
// mise en forme en ligne du markdown de la base (gras, italique, code) + statuts des règles en couleur
const enLigne = (t) => esc(t)
  .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`(.+?)`/g, "<code>$1</code>")
  .replace(/(^|[\s(;])\*([^*]+?)\*/g, "$1<i>$2</i>")
  .replace(/(confirmée|observée|variable)/g, (m) => `<span class="statut statut--${m.normalize("NFD").replace(/[\u0300-\u036f]/g, "")}">${m}</span>`)
  .replace(/\n/g, "<br>");

let BASE = null;
async function vueConnaissances() {
  etat.affaire = null; navAffaire(null);
  BASE = BASE || await api("/connaissances");
  const b = BASE, intro = b.intro.map((x) => x.texte || "").join(" ");
  const kpi = (re, l) => { const m = intro.match(re); return m ? `<div class="kpi"><b>${m[1]}</b><span>${l}</span></div>` : ""; };
  const ancre = (i) => "sec-" + i;
  $("#vue").innerHTML = `
    <div class="entete"><div><div class="overline">soft FFR</div><h1>Base de connaissances</h1>
      <div class="muted">Règles relevées dans les dossiers de fabrication LogiKal des affaires réelles (noms des affaires et des clients retirés), et comparaison avec ce que le configurateur applique. Ces données complètent les exports LogiKal de référence, qui restent la base du configurateur.</div></div></div>
    <div class="kpis" style="grid-template-columns:repeat(4,1fr);margin:0 0 16px">
      ${kpi(/(\d+) dossiers exploités/, "affaires exploitées")}${kpi(/(\d+) châssis/, "châssis analysés")}
      ${kpi(/(\d+) positions extraites/, "plans exploités")}<div class="kpi"><b>${b.comparaison.filter((l) => l.verdict === "écart").length}</b><span>écarts avec le configurateur</span></div></div>
    <div class="barre filtres-base">
      <input type="search" id="kb-cherche" placeholder="Rechercher : famille, référence, raccord…" value="${esc(memo.get("ffr:kb") || "")}" style="flex:1;min-width:220px">
      <select id="kb-statut"><option value="">Tous les statuts</option><option>confirmée</option><option>observée</option><option>variable</option></select></div>
    <nav class="sommaire">${["Comparaison avec le configurateur", ...b.sections.map((s) => s.titre), ...(b.regles_chiffrees ? ["Règles chiffrées"] : []), ...(b.controle ? ["Contrôle sur affaires réelles"] : [])]
      .map((t, i) => `<a href="#${ancre(i)}" data-ancre="${ancre(i)}">${enLigne(t)}</a>`).join("")}</nav>
    <div id="kb-corps"></div>`;
  const rendre = () => {
    const q = $("#kb-cherche").value.trim().toLowerCase(), st = $("#kb-statut").value;
    const garde = (txt) => (!q || txt.toLowerCase().includes(q)) && (!st || txt.includes(st));
    const bloc = (x) => {
      if (x.type === "titre") return `<h4>${enLigne(x.texte)}</h4>`;
      if (x.type === "para") return garde(x.texte) ? `<p>${enLigne(x.texte)}</p>` : "";
      if (x.type === "liste") {
        const it = x.items.filter((i) => garde(i.texte + " " + i.sous.join(" ")));
        return it.length ? `<${x.ordonnee ? "ol" : "ul"}>${it.map((i) => `<li>${enLigne(i.texte)}${i.sous.length ? `<ul>${i.sous.map((s) => `<li>${enLigne(s)}</li>`).join("")}</ul>` : ""}</li>`).join("")}</${x.ordonnee ? "ol" : "ul"}>` : "";
      }
      const lg = x.lignes.filter((l) => garde(l.join(" ")));
      return lg.length ? `<div class="t-defile"><table class="t"><thead><tr>${x.colonnes.map((c) => `<th>${enLigne(c)}</th>`).join("")}</tr></thead>
        <tbody>${lg.map((l) => `<tr>${l.map((c) => `<td>${enLigne(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>` : "";
    };
    const section = (i, titre, html) => html.replace(/<h4>.*?<\/h4>/g, "").trim() || /id="kb-/.test(html) ? `<section class="carte kb-section" id="${ancre(i)}"><h2>${enLigne(titre)}</h2>${html}</section>` : "";
    // titres ### gardés seulement s'ils précèdent un contenu visible
    const blocs = (lst) => { const out = []; let t = null;
      lst.forEach((x) => { if (x.type === "titre") { t = bloc(x); return; } const h = bloc(x); if (h) { if (t) out.push(t); t = null; out.push(h); } });
      return out.join(""); };
    const cmp = b.comparaison.filter((l) => garde(Object.values(l).join(" ")));
    const html = [
      section(0, "Comparaison avec le configurateur", (!q && !st ? `<div class="aide kb-intro">${b.intro.map((x) => bloc(x)).join("")}</div>` : "")
        + (cmp.length ? `<div class="t-defile"><table class="t"><thead><tr><th>Règle</th><th>Famille / cas</th><th class="n">Dossiers</th><th>Statut</th><th class="n">Configurateur</th><th>Verdict</th></tr></thead>
        <tbody>${cmp.map((l) => `<tr><td>${esc(l.sujet)}</td><td>${esc(l.famille)}${l.note ? `<div class="aide">${esc(l.note)}</div>` : ""}</td>
          <td class="n">${esc(l.dossiers)}</td><td>${enLigne(l.statut)}</td><td class="n">${esc(l.configurateur)}</td>
          <td><span class="badge ${l.verdict === "conforme" ? "badge--ok" : "badge--warn"}">${esc(l.verdict)}</span></td></tr>`).join("")}</tbody></table></div>
        <p class="aide">Valeurs « configurateur » lues dans le moteur de calcul (bibliothèque, liens de cotes, passage libre) : la table suit le moteur quand il est corrigé.</p>` : "")),
      ...b.sections.map((s, i) => section(i + 1, s.titre, blocs(s.blocs))),
      b.regles_chiffrees ? section(b.sections.length + 1, "Règles chiffrées", `<div id="kb-regles"></div>`) : "",
      b.controle ? section(b.sections.length + (b.regles_chiffrees ? 2 : 1), "Contrôle sur affaires réelles", `<div id="kb-controle"></div>`) : "",
    ].join("");
    $("#kb-corps").innerHTML = html || `<div class="carte vide">Aucun résultat pour cette recherche.</div>`;
    if (b.regles_chiffrees) rendreRegles(b, garde);
    if (b.controle) rendreControle(b, garde);
    if (!b.regles_chiffrees && !q && !st) $("#kb-corps").insertAdjacentHTML("beforeend",
      `<p class="aide">Règles chiffrées détaillées (${esc(b.regles_source)}) : fichier absent du dépôt pour l'instant. Une fois ajouté, il s'affiche ici.</p>`);
    $$(".sommaire a").forEach((a) => a.classList.toggle("vide", !document.getElementById(a.dataset.ancre)));
  };
  $("#kb-cherche").oninput = () => { memo.set("ffr:kb", $("#kb-cherche").value); rendre(); };
  $("#kb-statut").onchange = rendre;
  $$(".sommaire a").forEach((a) => a.onclick = (e) => { e.preventDefault(); document.getElementById(a.dataset.ancre)?.scrollIntoView({ behavior: "smooth", block: "start" }); });
  rendre();
}

// règles chiffrées (regles/regles_affaires.json) : une catégorie à la fois, filtre par famille
function rendreRegles(b, garde) {
  const r = b.regles_chiffrees, el = $("#kb-regles"); if (!el) return;
  const id = memo.get("ffr:kb-cat") || r.categories[0].id;
  const cat = r.categories.find((c) => c.id === id) || r.categories[0];
  const iFam = cat.colonnes.findIndex(([k]) => k === "famille" || k === "serie");
  const familles = iFam < 0 ? [] : [...new Set(cat.lignes.map((l) => l[iFam]).filter(Boolean))].sort();
  const fam = familles.includes(memo.get("ffr:kb-fam")) ? memo.get("ffr:kb-fam") : "";
  const lg = cat.lignes.filter((l) => (!fam || l[iFam] === fam) && garde(l.join(" ")));
  const MAX = 300;
  el.innerHTML = `<p class="aide">${r.nb_affaires} affaires, ${r.nb_positions} châssis, règles générées le ${esc(r.genere_le || "?")}.
      Convention : ${esc(r.convention || "")}. Fichier ${esc(b.regles_source)}.</p>
    <div class="barre filtres-base">
      <select id="kb-cat">${r.categories.map((c) => `<option value="${esc(c.id)}" ${c === cat ? "selected" : ""}>${esc(c.titre)} (${c.lignes.length})</option>`).join("")}</select>
      ${familles.length ? `<select id="kb-fam"><option value="">Toutes les familles</option>${familles.map((f) => `<option ${f === fam ? "selected" : ""}>${esc(f)}</option>`).join("")}</select>` : ""}
      <span class="aide">${lg.length} ligne${lg.length > 1 ? "s" : ""}${lg.length > MAX ? ` (${MAX} premières affichées, affinez la recherche)` : ""}</span></div>
    ${lg.length ? `<div class="t-defile"><table class="t t--serre"><thead><tr>${cat.colonnes.map(([k, l]) => `<th class="${["constante", "n", "part_mode", "L", "H", "poids_kg"].includes(k) ? "n" : ""}">${esc(l)}</th>`).join("")}</tr></thead>
      <tbody>${lg.slice(0, MAX).map((l) => `<tr>${l.map((x, i) => {
        const k = cat.colonnes[i][0];
        if (k === "exemples") return `<td class="aide" title="${esc(x)}">${esc(x.split(" : ")[0])} affaire(s)</td>`;
        return `<td class="${["constante", "n", "part_mode", "L", "H", "poids_kg"].includes(k) ? "n" : ""}${["autres_valeurs", "coupes", "articles_qte_cumulee", "parcloses", "profils_bas", "etendue"].includes(k) ? " aide" : ""}">${k === "statut" ? enLigne(x) : esc(x)}</td>`;
      }).join("")}</tr>`).join("")}</tbody></table></div>` : `<p class="aide">Aucune ligne pour ces filtres.</p>`}
    ${cat.id === "debit_optimise.barres" && r.parametres_debit ? `<p class="aide">Réglages de débit observés : ${esc(r.parametres_debit)}.</p>` : ""}
    <p class="aide">Constante : valeur la plus fréquente de « cote débitée − portée ». Part identique : part des observations égales à la constante (± 0,5 mm). Survolez « Exemples » pour voir les affaires.</p>`;
  $("#kb-cat").onchange = (e) => { memo.set("ffr:kb-cat", e.target.value); memo.set("ffr:kb-fam", ""); rendreRegles(b, garde); };
  if ($("#kb-fam")) $("#kb-fam").onchange = (e) => { memo.set("ffr:kb-fam", e.target.value); rendreRegles(b, garde); };
}

// contrôle du moteur sur affaires réelles (data/affaires/controle_affaires.json)
function rendreControle(b, garde) {
  const c = b.controle, el = $("#kb-controle"); if (!el) return;
  const coul = { conforme: "badge--ok", "écart": "badge--warn", "coupe différente": "badge--warn" };
  const bilan = (o) => Object.entries(o || {}).sort((x, y) => y[1] - x[1]).map(([k, n]) => `<span class="badge ${coul[k] || ""}">${n} ${esc(k)}</span>`).join(" ");
  const lien = (k, l) => l ? `<div class="aide">${k} : règle ${esc(l.regle)}, observé ${esc(l.observe)}${l.raccord_sol ? ` (raccord ${esc(l.raccord_sol)})` : ""} ${l.conforme ? "✔" : "<b style='color:var(--warn)'>✘</b>"}</div>` : "";
  const pos = c.positions.filter((p) => garde([p.affaire, p.position, p.figure, p.serie, Object.keys(p.bilan || {}).join(" ")].join(" ")));
  el.innerHTML = `<p class="aide">Le moteur recalcule chaque châssis d'affaire qui correspond à une figure du catalogue (porte 1 vantail = 001, porte 2 vantaux = 007, presto / unico standard) avec ses cotes réelles, puis compare pièce par pièce (article, position, coupes, longueur). Fichier ${esc(b.controle_source)}, détail complet : docs/controle_affaires.md.</p>
    <div class="barre" style="margin-bottom:10px">${bilan(c.bilan)}</div>
    <div class="t-defile"><table class="t t--serre"><thead><tr><th>Affaire / position</th><th>Figure</th><th>Cotes (mm)</th><th>Liens de cotes</th><th>Bilan des pièces</th></tr></thead>
    <tbody>${pos.map((p, i) => `<tr class="cliquable" data-ctl="${c.positions.indexOf(p)}"><td><b>${esc(p.position)}</b><div class="aide">${esc(p.affaire)}</div></td>
      <td>${esc(p.figure || "")}</td><td class="aide">${p.cotes ? `W ${nb(p.cotes.W)} · H ${nb(p.cotes.H)}<br>Hv ${nb(p.cotes.Hv)} · Wvs ${nb(p.cotes.Wvs)}${p.cotes.Wvf ? " · Wvf " + nb(p.cotes.Wvf) : ""}` : ""}</td>
      <td>${lien("Hv", p.liens?.Hv)}${lien("Wv", p.liens?.Wv)}</td><td>${bilan(p.bilan)}</td></tr>`).join("")}</tbody></table></div>
    <p class="aide">Cliquez sur un châssis pour voir le détail pièce par pièce.</p>
    <details class="repliable"><summary>${c.hors_catalogue} châssis hors catalogue (familles ou figures pas encore gérées)</summary>
      <table class="t t--serre"><tbody>${c.hors_par_serie.map(([s, n]) => `<tr><td>${esc(s)}</td><td class="n">${n}</td></tr>`).join("")}</tbody></table></details>`;
  $$("tr[data-ctl]", el).forEach((tr) => tr.onclick = () => {
    const suiv = tr.nextElementSibling;
    if (suiv?.classList.contains("detail-ctl")) return suiv.remove();
    const p = c.positions[+tr.dataset.ctl];
    tr.insertAdjacentHTML("afterend", `<tr class="detail-ctl"><td colspan="5"><table class="t t--serre"><thead><tr><th>Catégorie</th><th>Référence</th><th>Position</th><th>Coupe</th><th class="n">Affaire</th><th class="n">Moteur</th><th class="n">Écart</th><th>Verdict</th></tr></thead>
      <tbody>${p.lignes.map((l) => `<tr>${l.slice(0, 7).map((x, j) => `<td class="${j >= 4 ? "n" : ""}">${esc(x ?? "")}</td>`).join("")}<td><span class="badge ${coul[l[7]] || ""}">${esc(l[7])}</span></td></tr>`).join("")}</tbody></table></td></tr>`);
  });
}

/* ------------------------------------------------------------------ bibliothèque */
function modaleBibliotheque(pid) {
  const m = $("#modale"); m.className = "modale"; m.hidden = false;
  m.innerHTML = `<div class="modale__boite"><div class="modale__tete"><h3 style="margin:0">Bibliothèque de figures</h3>
      <div class="filtres">
        <select id="b-vtx"><option value="">Tous (1 et 2 vantaux)</option><option value="1">1 vantail</option><option value="2">2 vantaux</option></select>
        <button class="btn btn--off" id="b-fermer">Fermer</button></div></div>
    <div class="modale__corps"><div class="biblio" id="b-grille"></div></div></div>`;
  // Une entrée par figure : série et sens d'ouverture se changent ensuite dans la position.
  const rendre = () => {
    const v = $("#b-vtx").value, vus = new Set();
    const lst = CAT.bibliotheque.filter((e) => (!v || e.nb_vantaux == v) && !vus.has(e.figure) && vus.add(e.figure))
      .sort((a, b) => a.figure.localeCompare(b.figure));
    $("#b-grille").innerHTML = lst.map((e) => `<div class="biblio__item" data-id="${esc(e.id)}">
      <img data-gid="${esc(e.id)}" alt="">
      <b>Figure ${esc(e.figure)}</b><span>${esc(e.libelle)}</span>
      <span class="aide">${e.nb_vantaux} vantail${e.nb_vantaux > 1 ? "x" : ""} · série, sens d'ouverture et cotes modifiables ensuite</span></div>`).join("");
    $$(".biblio__item").forEach((el) => el.onclick = async () => {
      const pos = await api(`/projets/${pid}/positions`, { method: "POST", body: { bibliotheque: el.dataset.id } });
      fermerModale(); location.hash = `#/affaire/${pid}/position/${pos.id}`;
    });
  };
  const rendre0 = rendre;
  ["#b-vtx"].forEach((s) => ($(s).onchange = () => { rendre0(); vignettes($("#b-grille")); }));
  $("#b-fermer").onclick = fermerModale;
  rendre(); vignettes($("#b-grille"));
}

/* ------------------------------------------------------------------ éditeur de position */
async function vueEditeur(pid, posid) {
  const pr = await api(`/projets/${pid}`);
  etat.affaire = pr; navAffaire(pr);
  const p = pr.positions.find((x) => x.id === posid);
  if (!p) throw new Error("position introuvable");
  etat.edition = JSON.parse(JSON.stringify(p)); etat.sale = false;
  const i = pr.positions.indexOf(p), prec = pr.positions[i - 1], suiv = pr.positions[i + 1];
  $("#vue").innerHTML = `
    <div class="entete"><div><div class="overline"><a href="#/affaire/${pid}">${esc(pr.nom)}</a> · position ${i + 1} / ${pr.positions.length}</div>
      <h1 id="titre-pos">${esc(p.repere)}</h1></div>
      <div class="barre">${prec ? `<a class="btn btn--off" href="#/affaire/${pid}/position/${prec.id}">← ${esc(prec.repere)}</a>` : ""}
        ${suiv ? `<a class="btn btn--off" href="#/affaire/${pid}/position/${suiv.id}">${esc(suiv.repere)} →</a>` : ""}</div></div>
    <div class="editeur">
      <form class="f-zone" id="f-haut" autocomplete="off"></form>
      <div class="apercu z-elev"><div class="dessin" id="dessin"></div>
        <p class="aide" style="margin:6px 0 0">Cliquez sur une cote (en bleu) pour la modifier, passage libre compris. Survolez un vitrage pour y ajouter une traverse. Cliquez sur un repère de coupe (cercle vert) pour voir la coupe.</p>
        <div class="kpis" id="kpis"></div></div>
      <form class="f-zone" id="f-pos" autocomplete="off"></form>
      <div class="z-detail">
        <div class="onglets" id="o-pos">${["controles:Contrôles", "cout:Coût", "nomenclature:Nomenclature", "coupes:Coupes", "articles:Articles (retirer / ajouter)"].map((o, j) => { const [k, l] = o.split(":"); return `<button data-o="${k}" class="${j ? "" : "actif"}">${l}</button>`; }).join("")}</div>
        <div id="detail"></div></div>
    </div>`;
  rendreFormulaire();
  $("#detail").oninput = $("#detail").onchange = surSaisie;
  $$("#o-pos button").forEach((b) => b.onclick = () => { $$("#o-pos button").forEach((x) => x.classList.toggle("actif", x === b)); rendreDetail(); });
  await recalculer();
}

function options(lst, val) {
  return lst.map((o) => { const [v, l] = Array.isArray(o) ? o : [o, o]; return `<option value="${esc(v)}" ${String(v) === String(val) ? "selected" : ""}>${esc(l)}</option>`; }).join("");
}

function packsFiltres(p) {
  const f = CAT.figures[p.figure], cl = p.classement || {};
  return CAT.packs.filter((k) => {
    const c = k.criteres;
    if (!(c["Série"] || []).includes(p.serie[0].toUpperCase() + p.serie.slice(1))) return false;
    if (f.nb_vantaux === 2 && !k.deux_vantaux) return false;
    if (cl.effraction && !(c.Classement || []).includes(cl.effraction)) return false;
    if (cl.antipanique && !(c["Type de sortie"] || []).some((s) => !s.startsWith("Sans"))) return false;
    if (cl.verrouillage && !(c["Type de verrouillage"] || []).includes(cl.verrouillage)) return false;
    if (cl.controle_acces && !(c["Contrôle d'acces"] || []).includes(cl.controle_acces)) return false;
    return true;
  });
}

function rendreFormulaire() {
  const p = etat.edition, f = CAT.figures[p.figure], vt = CAT.vitrages[p.serie];
  const lies = new Set(p.liens || []);
  const figs = Object.entries(CAT.figures).map(([k, v]) => [k, `${k} — ${v.libelle}`]);
  const pk = packsFiltres(p);
  const cl = p.classement || {};
  const ep = vt.epaisseurs.includes(Number(p.vitrage.epaisseur)) ? p.vitrage.epaisseur : "autre";
  $("#f-haut").innerHTML = `
    <fieldset class="z-ident"><legend>Identification</legend><div class="champs">
      <label class="c">Repère<input name="repere" value="${esc(p.repere)}"></label>
      <label class="c">Quantité<input name="quantite" type="number" min="1" step="1" value="${p.quantite}"></label>
      <label class="c large">Notes<textarea name="notes" rows="1">${esc(p.notes || "")}</textarea></label></div></fieldset>
    <fieldset class="z-typo"><legend>Typologie</legend><div class="champs champs--3">
      <label class="c">Série<select name="serie">${options(Object.entries(CAT.series).map(([k, v]) => [k, v]), p.serie)}</select></label>
      <label class="c">Sens d'ouverture<select name="sens">${options(Object.entries(CAT.sens), p.sens)}</select></label>
      <label class="c">Figure<select name="figure">${options(figs, p.figure)}</select></label></div>
      <p class="aide">Changer de série, de sens d'ouverture ou de figure remet les cotes standard de la bibliothèque. Les dimensions se modifient en cliquant sur les cotes de l'élévation.</p></fieldset>`;
  $("#f-pos").innerHTML = `
    <fieldset class="z-class"><legend>Classement</legend><div class="champs">
      <label class="c">Anti-effraction<select name="cl.effraction">${options(CAT.classements.effraction.map((x) => [x, x || "aucun"]), cl.effraction)}</select></label>
      <label class="c">Résistance au feu<select name="cl.feu">${options(CAT.classements.feu.map((x) => [x, x || "aucun"]), cl.feu)}</select></label>
      <label class="c">Contrôle d'accès<select name="cl.controle_acces">${options([["", "indifférent"], ["Oui", "oui"], ["Non", "non"]], cl.controle_acces || "")}</select></label>
      <label class="case large"><input type="checkbox" name="cl.antipanique" ${cl.antipanique ? "checked" : ""}> Sortie anti-panique</label>
</div>
      ${cl.feu ? `<div class="alerte">Aucun pack feu dans la base pour l'instant : la compatibilité ${esc(cl.feu)} n'est pas contrôlée.</div>` : ""}
      ${(cl.effraction || cl.antipanique) && !pk.length ? `<div class="alerte">Aucun pack ne correspond à ces critères pour cette série / figure.</div>` : ""}
      ${(cl.effraction || cl.antipanique) && p.pack === "standard" && pk.length ? `<div class="alerte">Classement demandé : choisissez un pack (${pk.length} compatible${pk.length > 1 ? "s" : ""}).</div>` : ""}
      <p class="aide">Ces critères filtrent les packs de quincaillerie proposés dans Ferrures.</p></fieldset>
    <fieldset class="z-remp"><legend>Remplissage</legend><div class="champs">
      <label class="c">Épaisseur<select name="vt.ep">${options([...vt.epaisseurs.map((e) => [e, e + " mm"]), ["autre", "autre…"]], ep)}</select></label>
      <label class="c">Autre épaisseur (mm)<input name="vt.epaisseur" type="number" step="0.5" value="${p.vitrage.epaisseur}" ${ep === "autre" ? "" : "disabled"}></label>
      <label class="c">Description du remplissage<input name="vt.description" value="${esc(p.vitrage.description || "")}"></label>
      <label class="c">Poids du remplissage (kg/m²)<input name="vt.masse_m2" type="number" step="0.5" value="${p.vitrage.masse_m2 ?? ""}" placeholder="${nb(2.5 * p.vitrage.epaisseur, 1)} (2,5 kg/m² par mm)"></label>
      <label class="c">Matière de la parclose<select name="vt.matiere">${options(Object.entries(vt.matieres), p.vitrage.matiere || vt.matiere_defaut)}</select></label>
      <label class="c">Parclose<select name="vt.parclose">${options([["", "automatique"], ...(vt.alternatives.parclose_par_matiere[p.vitrage.matiere || vt.matiere_defaut] || []).map((r) => [r, `${r} — ${CAT.articles[r]?.designation || ""}`])], p.vitrage.parclose || "")}</select></label>
      <label class="c">Joint de vitrage intérieur<select name="vt.joint_int">${options([["", "automatique"], ...vt.alternatives.joint_int.map((r) => [r, `${r} — ${CAT.articles[r]?.designation || ""}`])], p.vitrage.joint_int || "")}</select></label>
      <label class="c">Joint de vitrage extérieur<select name="vt.joint_ext">${options([["", "automatique"], ...vt.alternatives.joint_ext.map((r) => [r, `${r} — ${CAT.articles[r]?.designation || ""}`])], p.vitrage.joint_ext || "")}</select></label></div>
      <div id="parclo-sol"></div>
      <p class="aide">« Automatique » : parclose, joints et pont de feuillure tirés des tableaux Forster de vitrage à sec (épaisseur × matière). Cliquez une autre solution du tableau pour l'imposer.</p></fieldset>
    <fieldset class="z-ferr"><legend>Ferrures</legend><div class="champs champs--4">
      <label class="c">Sens DIN<select name="din">${options([["G", "DIN gauche"], ["D", "DIN droite"]], p.din)}</select></label>
      <label class="c">Paumelles par vantail<select name="paumelles">${options([[3, "3 (par défaut)"], [2, "2"]], p.paumelles)}</select></label>
      <label class="c">Verrouillage<select name="cl.verrouillage">${options([["", "indifférent"], ["Mecanique", "mécanique"], ["Automatique", "automatique"]], cl.verrouillage || "")}</select></label>
      <label class="c">Pack de quincaillerie<select name="pack">${options([["standard", "Standard (serrure prévue pour la figure)"], ...pk.map((k) => [k.id, k.titre])], p.pack)}</select></label></div>
      <div class="aide" id="pack-desc" style="margin-top:6px">${esc((CAT.packs.find((k) => k.id === p.pack)?.descriptif || []).join(" · "))}</div>
      <p class="aide">Le verrouillage et le classement filtrent la liste des packs. Pour retirer ou ajouter un article : onglet Articles sous l'élévation.</p></fieldset>
    <div class="pied-edit z-pied"><span class="aide" id="etat-sauv" style="margin-right:auto;align-self:center"></span>
      <button type="button" class="btn btn--danger" id="b-suppr">Supprimer</button>
      <button type="button" class="btn btn--off" id="b-annuler">Retour à l'affaire</button>
      <button type="button" class="btn btn--off" id="b-sauver">Enregistrer</button>
      <button type="button" class="btn btn--vert" id="b-valider">Valider la position</button></div>`;
  brancherFormulaire();
}

function brancherFormulaire() {
  const p = etat.edition;
  $("#f-haut").oninput = $("#f-haut").onchange = $("#f-pos").oninput = $("#f-pos").onchange = surSaisie;
  $("#b-sauver").onclick = () => sauver();
  $("#b-valider").onclick = async () => { p.statut = "validée"; await sauver(); location.hash = `#/affaire/${etat.affaire.id}`; };
  $("#b-annuler").onclick = () => { if (etat.sale && !confirm("Abandonner les modifications non enregistrées ?")) return; etat.sale = false; location.hash = `#/affaire/${etat.affaire.id}`; };
  $("#b-suppr").onclick = async () => {
    if (!confirm(`Supprimer la position ${p.repere} ?`)) return;
    await api(`/projets/${etat.affaire.id}/positions/${p.id}`, { method: "DELETE" }); etat.sale = false; location.hash = `#/affaire/${etat.affaire.id}`;
  };
}

// un seul gestionnaire pour la bande haute, les paramètres et l'onglet Articles
function surSaisie(e) {
  const p = etat.edition;
  const t = e.target; if (!t.name && !t.dataset.sans && !t.dataset.aj) return;
  if (e.type === "input" && t.tagName === "SELECT") return;
  const n = t.name || "";
  if (["serie", "sens", "figure"].includes(n)) {
    if (e.type !== "change") return;
    p[n] = t.value;
    const b = CAT.bibliotheque.find((x) => x.serie === p.serie && x.sens === p.sens && x.figure === p.figure);
    if (b) Object.assign(p, { W: b.W, H: b.H, Hv: b.Hv, Wvs: b.Wvs, Wvf: b.Wvf, din: null, pack: "standard" });
    p.vitrage.epaisseur = null; p.vitrage.parclose = p.vitrage.joint_int = p.vitrage.joint_ext = null;
    return marquer(true);
  }
  if (n.startsWith("cl.")) {
    p.classement = p.classement || {}; const k = n.slice(3);
    p.classement[k] = t.type === "checkbox" ? t.checked : t.value;
    if (e.type === "change") return marquer(true);
    return marquer();
  }
  if (n === "vt.ep" || n === "vt.matiere") {
    // nouvelle épaisseur ou matière : on repasse en choix automatique
    if (n === "vt.matiere") p.vitrage.matiere = t.value; else if (t.value !== "autre") p.vitrage.epaisseur = Number(t.value);
    p.vitrage.parclose = p.vitrage.joint_int = p.vitrage.joint_ext = null; return marquer(true);
  }
  if (n.startsWith("vt.")) { p.vitrage[n.slice(3)] = t.type === "number" ? (t.value === "" ? null : Number(t.value)) : (t.value || null); return marquer(e.type === "change" && t.tagName === "SELECT"); }
  if (t.dataset.sans) {
    const s = new Set(p.sans || []); t.checked ? s.delete(t.dataset.sans) : s.add(t.dataset.sans); p.sans = [...s]; return marquer();
  }
  if (t.dataset.aj) { const a = p.ajouts[+t.dataset.aj]; a[t.dataset.k] = t.dataset.k === "qte" ? Number(t.value) : t.value; return marquer(); }
  if (["W", "H", "Hv", "Wvs", "Wvf", "quantite", "paumelles"].includes(n)) p[n] = Number(t.value);
  else if (n === "pack") { p.pack = t.value; return marquer(true); }
  else if (n) p[n] = t.value;
  if (n === "repere") $("#titre-pos").textContent = t.value;
  marquer(n === "din");
}

function appliquerPL(axe, v) {
  if (!v) return;
  const p = etat.edition, f = CAT.figures[p.figure], jeu = p.serie === "unico" ? { w: 90, h: 57 } : { w: 80, h: 50 };
  const d1 = p.serie === "unico" ? 103 : 93, d2 = p.serie === "unico" ? 186 : 156, dh = p.serie === "unico" ? 25 : 20;
  const lies = new Set(p.liens || []);
  if (axe === "l") {
    if (f.nb_vantaux === 1) { const old = p.Wvs; p.Wvs = v + d1; if (lies.has("Wv")) p.W = p.Wvs + jeu.w; else p.W += p.Wvs - old; }
    else { const tot = v + d2, old = p.Wvs + p.Wvf, r = p.Wvs / old; p.Wvs = Math.round(tot * r * 2) / 2; p.Wvf = tot - p.Wvs; if (lies.has("Wv")) p.W = tot + jeu.w; else p.W += tot - old; }
  } else {
    const old = p.Hv; p.Hv = v + dh;
    if (lies.has("Hv")) p.H = p.Hv + jeu.h; else p.H += p.Hv - old;
  }
  marquer(true);
}

/* ---------------------------------------------------- cotes éditables directement sur l'élévation */
const LIB_COTES = { seg: "position de la traverse (hauteur jusqu'à son axe)", PLl: "passage libre largeur", PLh: "passage libre hauteur", W: "largeur hors tout", H: "hauteur hors tout", Hv: "hauteur vantail", Himp: "hauteur imposte",
  Wvs: "largeur vantail de service", Wvf: "largeur semi-fixe", fixe_g: "largeur fixe latéral gauche", fixe_d: "largeur fixe latéral droit" };

function brancherElevation() {
  const svg = $("#dessin svg"); if (!svg) return;
  $$("text[data-cote]", svg).forEach((t) => {
    const k = t.dataset.cote;
    t.classList.add("cote-edit"); if (t.dataset.liee) t.classList.add("cote-liee");
    const ti = document.createElementNS("http://www.w3.org/2000/svg", "title");
    ti.textContent = `${LIB_COTES[k] || LIB_COTES[k.replace(/\d+[bt]?$/, "")] || k} — cliquer pour modifier` + (t.dataset.liee ? " (cote liée : le hors tout suit)" : "")
      + (k.startsWith("fixe") && CAT.figures[etat.edition.figure].fixes_lateraux === 2 ? " (les deux fixes restent symétriques)" : "");
    t.appendChild(ti);
    t.onclick = (e) => { e.stopPropagation(); editerCote(t, k, Number(t.dataset.valeur)); };
  });
  if (typeof brancherTraverses === "function") brancherTraverses(svg);
  $$("g.repere-coupe", svg).forEach((g) => {
    svg.appendChild(g);                      // au premier plan (au-dessus des zones de traverses)
    g.onclick = (e) => { e.stopPropagation(); montrerCoupe(Number(g.dataset.coupe)); };
  });
}

/* ---------------------------------------------------- coupes (catalogue de coupe LogiKal) */
function montrerCoupe(n) {
  const b = $('#o-pos button[data-o="coupes"]'); if (!b) return;
  if (!b.classList.contains("actif")) { $$("#o-pos button").forEach((x) => x.classList.toggle("actif", x === b)); rendreDetail(); }
  surlignerCoupe(n);
  $(`#coupe-${n}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function surlignerCoupe(n) {
  $$("#dessin g.repere-coupe").forEach((g) => g.classList.toggle("actif", Number(g.dataset.coupe) === n));
  $$("#detail .coupe").forEach((f) => f.classList.toggle("actif", Number(f.dataset.coupe) === n));
}

function refsNomenclature(c) {
  const s = new Set();
  Object.values(c.champs).forEach((pcs) => pcs.forEach((x) => x.ref && s.add(x.ref)));
  return s;
}

function rendreCoupes(c) {
  const cp = c.coupes || { liste: [], notes: [], reperes: [] };
  if (!cp.liste.length) { $("#detail").innerHTML = `<div class="aide">${cp.notes.map(esc).join("<br>") || "Aucune coupe."}</div>`; return; }
  const nomen = refsNomenclature(c);
  const reps = (n) => cp.reperes.filter((r) => r.n === n).map((r) => `${r.n}${r.prime ? "’" : ""}`);
  $("#detail").innerHTML = cp.notes.map((n) => `<div class="alerte">${esc(n)}</div>`).join("")
    + `<div class="coupes">${cp.liste.map((x) => `<figure class="coupe" id="coupe-${x.n}" data-coupe="${x.n}">
        <div class="coupe__dessin"><img src="${esc(x.svg)}" alt="Coupe ${x.n}" loading="lazy"></div>
        <figcaption><b>Coupe ${x.n}</b> <span class="aide">repère${reps(x.n).length > 1 ? "s" : ""} ${reps(x.n).join(", ")}${x.symetrique ? " (’ = vue symétrique)" : ""}</span>
          <div class="coupe__refs">${x.refs.map((r) => r.ref ? `<span class="${nomen.has(r.ref) ? "dans-nomen" : ""}" title="${esc(r.designation || "")}${nomen.has(r.ref) ? " — chiffré dans la position" : " — absent de la nomenclature de la position"}">${lienRef(r.ref)}</span>` : `<span class="aide">${esc(r.code)}</span>`).join(" ")}</div>
        </figcaption></figure>`).join("")}</div>
      <p class="aide">Coupes de principe du catalogue de coupe LogiKal (cotes standard, remplissage du catalogue). Les repères sont recalés sur l'élévation de la position.
        Références en gras : articles chiffrés dans cette position. Cliquez sur un dessin pour l'agrandir.</p>`;
  $$("#detail .coupe").forEach((f) => {
    const n = Number(f.dataset.coupe);
    f.onmouseenter = () => surlignerCoupe(n);
    $(".coupe__dessin", f).onclick = () => agrandirCoupe(cp.liste.find((x) => x.n === n));
  });
}

function agrandirCoupe(x) {
  const m = $("#modale"); m.className = "modale"; m.hidden = false;
  m.innerHTML = `<div class="modale__boite"><div class="modale__tete"><h3 style="margin:0">Coupe ${x.n}</h3>
      <div class="barre"><a class="btn btn--off" href="${esc(x.svg)}" target="_blank" rel="noopener">Ouvrir le SVG</a>
      <button class="btn btn--off" id="annuler">Fermer</button></div></div>
    <div class="modale__corps coupe-grande"><img src="${esc(x.svg)}" alt="Coupe ${x.n}"></div></div>`;
  $("#annuler").onclick = fermerModale;
}

/* ---------------------------------------------------- traverses intermédiaires par champ vitré */
function brancherTraverses(svg) {
  const dessin = $("#dessin");
  $$(".btn-traverse, .suppr-traverse", dessin).forEach((x) => x.remove());
  const plus = document.createElement("button");
  plus.type = "button"; plus.className = "btn-traverse"; plus.textContent = "+ traverse"; plus.hidden = true;
  plus.title = "Ajouter une traverse horizontale au milieu de ce vitrage (cotes modifiables ensuite sur l'élévation)";
  dessin.appendChild(plus);
  const zones = $$("rect.zone-champ", svg);
  let courante = null, cible = null;
  // volumes de vitrage du champ (mm depuis le bas du champ) : retrait côté cadre, demi-jeu de part et d'autre des traverses
  const volumes = (z) => {
    const hc = Number(z.dataset.hauteur), m = Number(z.dataset.marge || 0), j = Number(z.dataset.jeu || 0);
    const cs = (etat.edition.traverses || []).filter((t) => t.champ === z.dataset.champ).map((t) => t.cote ?? hc / 2).sort((a, b) => a - b);
    const out = []; let lo = m;
    for (const c of cs) { out.push([lo, c - j]); lo = c + j; }
    out.push([lo, hc - m]); return out;
  };
  dessin.onmousemove = (e) => {
    if (e.target === plus) return;
    const z = zones.find((r) => { const b = r.getBoundingClientRect(); return e.clientX >= b.left && e.clientX <= b.right && e.clientY >= b.top && e.clientY <= b.bottom; });
    if (!z) { plus.hidden = true; courante = cible = null; return; }
    const b = z.getBoundingClientRect(), hc = Number(z.dataset.hauteur);
    const y = (b.bottom - e.clientY) / b.height * hc;
    const vols = volumes(z), v = vols.find(([lo, hi]) => y <= hi) || vols[vols.length - 1];
    if (z === courante && cible === v[0] && !plus.hidden) return;
    courante = z; cible = v[0];
    const milieu = (v[0] + v[1]) / 2, bd = dessin.getBoundingClientRect();
    plus.dataset.cote = Math.round(milieu);
    plus.style.left = (b.left - bd.left + b.width / 2) + "px";
    plus.style.top = (b.bottom - bd.top - milieu / hc * b.height - 12) + "px";
    plus.hidden = false;
  };
  dessin.onmouseleave = () => { plus.hidden = true; courante = cible = null; };
  plus.onclick = (e) => {
    e.stopPropagation(); if (!courante) return;
    const p = etat.edition, cote = Number(plus.dataset.cote);
    p.traverses = [...(p.traverses || []), { champ: courante.dataset.champ, cote }];
    plus.hidden = true; toast(`Traverse ajoutée au milieu du vitrage (cote ${cote} mm depuis le bas du champ)`); marquer(true);
  };
  // bouton × au bout de chaque traverse dessinée
  const bd = dessin.getBoundingClientRect();
  $$("rect[data-traverse]", svg).forEach((r) => {
    const b = r.getBoundingClientRect(), i = +r.dataset.traverse;
    const x = document.createElement("button");
    x.type = "button"; x.className = "suppr-traverse"; x.textContent = "×"; x.title = "Supprimer cette traverse";
    x.style.left = (b.right - bd.left - 9) + "px"; x.style.top = (b.top - bd.top + b.height / 2 - 9) + "px";
    x.onclick = (e) => { e.stopPropagation(); etat.edition.traverses.splice(i, 1); toast("Traverse supprimée"); marquer(true); };
    dessin.appendChild(x);
  });
}

function saisieSurDessin(ancre, valeur, valider, largeur = 80) {
  // champ de saisie flottant posé sur l'élément cliqué de l'élévation ; Entrée / perte de focus = validation
  const boite = $("#dessin").getBoundingClientRect(), r = ancre.getBoundingClientRect();
  $$(".saisie-cote").forEach((x) => x.remove());
  const i = document.createElement("input");
  i.type = "number"; i.step = "0.5"; i.className = "saisie-cote"; i.value = Math.round(valeur * 10) / 10;
  i.style.left = Math.max(0, r.left - boite.left + r.width / 2 - largeur / 2) + "px";
  i.style.top = Math.max(0, r.top - boite.top + r.height / 2 - 14) + "px"; i.style.width = largeur + "px";
  $("#dessin").appendChild(i); i.focus(); i.select();
  let fini = false;
  const fin = (ok) => { if (fini) return; fini = true; const v = Number(i.value); i.remove(); if (ok && i.value !== "" && !isNaN(v)) valider(v); };
  i.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); fin(true); } if (e.key === "Escape") { e.stopPropagation(); fin(false); } };
  i.onblur = () => fin(true);
}

function editerCote(t, k, actuelle) {
  saisieSurDessin(t, actuelle, (v) => { if (v > 0 && Math.abs(v - actuelle) >= 0.05) appliquerCote(k, v, actuelle); });
}

/* Règles (somme des champs = hors tout) :
   - W, H : hors tout saisi ; fixes latéraux (ou vantaux s'il n'y a pas de fixe) et imposte absorbent la différence.
   - fixe latéral : vantaux inchangés, le hors tout W suit (les 2 fixes des figures 005/006/011/012 restent symétriques).
   - imposte : vantail inchangé, H suit.
   - hauteur vantail : avec imposte, H reste fixe et l'imposte absorbe ; sans imposte (cote liée), H suit.
   - vantail de service / semi-fixe : avec fixes latéraux, W reste fixe et les fixes absorbent ; sans fixe (cote liée),
     1 vantail : W suit, 2 vantaux : W reste fixe et l'autre vantail absorbe. */
function appliquerCote(k, v, actuelle) {
  const p = etat.edition, f = CAT.figures[p.figure], lies = new Set(p.liens || []), d = v - actuelle;
  if (k === "W") p.W = v;
  else if (k === "H") p.H = v;
  else if (k === "Himp") p.H += d;
  else if (k === "fixe_g" || k === "fixe_d") p.W += d * f.fixes_lateraux;
  else if (/^seg\d+[bt]$/.test(k)) {
    // chaîne de cotes du vitrage : segment sous la traverse i (b) ou au-dessus de la dernière (t)
    const t = p.traverses[+k.slice(3, -1)];
    t.cote = Math.round(((t.cote ?? 0) + (k.endsWith("b") ? d : -d)) * 10) / 10;
    toast(`traverse : ${nb(t.cote, 1)} mm depuis le bas du champ`); return marquer(true);
  }
  else if (k === "PLl" || k === "PLh") return appliquerPL(k === "PLl" ? "l" : "h", v);
  else if (k === "Hv") { if (lies.has("Hv")) p.H += d; else p.Hv = v; }
  else if (k === "Wvs" || k === "Wvf") {
    if (lies.has("Wv") && f.nb_vantaux === 1) p.W += d;
    else if (lies.has("Wv")) { if (k === "Wvs") { p.Wvs = v; p.Wvf -= d; } else { p.Wvf = v; p.Wvs -= d; } }
    else p[k] = v;
  }
  toast(`${LIB_COTES[k] || k} : ${nb(v, 1)} mm`);
  marquer(true);
}

let _timer = null;
function marquer(rerendre = false) {
  etat.sale = true; $("#etat-sauv").textContent = "modifications non enregistrées";
  clearTimeout(_timer);
  _timer = setTimeout(async () => { await recalculer(); if (rerendre) { rendreFormulaire(); if (etat.calc) rendreParclosage(etat.calc); $("#etat-sauv").textContent = "modifications non enregistrées"; } }, rerendre ? 0 : 280);
}

function rendreParclosage(c) {
  const el = $("#parclo-sol"); if (!el || !c.parclosage) return;
  const { retenue: r, solutions: sols } = c.parclosage, p = etat.edition;
  const d = (ref) => esc(CAT.articles[ref]?.designation || "");
  el.innerHTML = r.parclose ? `<div class="ok" style="margin-top:6px"><b>Retenu${r.manuel ? " (choix manuel)" : ""} :</b>
      parclose ${lienRef(r.parclose)} ${d(r.parclose)} · joint ext. ${lienRef(r.joint_ext)}${r.a1 ? ` (a1 = ${r.a1})` : ""} · joint int. ${lienRef(r.joint_int)}${r.a2 ? ` (a2 = ${r.a2})` : ""}
      ${r.pont_feuillure ? ` · pont de feuillure ${lienRef(r.pont_feuillure)}` : ""}${r.trusquinage_mm ? ` · trusquinage ${esc(String(r.trusquinage_mm))} mm` : ""}</div>
    ${sols.length > 1 ? `<table class="t t--serre" style="margin-top:6px"><thead><tr><th>Solutions du tableau (${nb(p.vitrage.epaisseur)} mm)</th><th>Joint ext.</th><th>Joint int.</th><th></th></tr></thead><tbody>
      ${sols.map((s, i) => `<tr><td>${esc(s.parclose)} <span class="aide">b = ${s.b}</span></td><td>${esc(s.joint_ext)} <span class="aide">a1 = ${s.a1}</span></td>
        <td>${esc(s.joint_int)} <span class="aide">a2 = ${s.a2}</span></td>
        <td>${s.parclose === r.parclose && s.joint_ext === r.joint_ext && s.joint_int === r.joint_int ? '<span class="badge badge--ok">retenue</span>'
          : `<button type="button" class="btn btn--off btn--petit" data-sol="${i}">Choisir</button>`}</td></tr>`).join("")}</tbody></table>` : ""}`
    : `<div class="alerte" style="margin-top:6px">Aucune parclose ${esc((CAT.vitrages[p.serie].matieres[p.vitrage.matiere] || "").toLowerCase())} dans les tableaux Forster pour ${nb(p.vitrage.epaisseur)} mm.</div>`;
  el.querySelectorAll("[data-sol]").forEach((b) => b.onclick = () => {
    const s = sols[+b.dataset.sol];
    Object.assign(p.vitrage, { parclose: s.parclose, joint_ext: s.joint_ext, joint_int: s.joint_int }); marquer(true);
  });
}

async function recalculer() {
  try {
    const c = await api(`/projets/${etat.affaire.id}/calcul-position`, { method: "POST", body: etat.edition });
    const premier = !etat.calc || etat.calc.position.id !== c.position.id;
    etat.calc = c;
    // la normalisation serveur fait foi pour les cotes liées et les valeurs par défaut
    ["W", "H", "Hv", "Wvs", "Wvf", "din", "liens", "traverses"].forEach((k) => (etat.edition[k] = c.position[k]));
    etat.edition.vitrage.epaisseur = c.position.vitrage.epaisseur;
    etat.edition.vitrage.matiere = c.position.vitrage.matiere;
    rendreParclosage(c);
    $("#dessin").innerHTML = c.svg;
    brancherElevation();
    $("#kpis").innerHTML = `<div class="kpi"><b>${nb(c.poids.total_kg, 0)} kg</b><span>poids du châssis (remplissage ${nb(c.poids.remplissages_kg, 0)} kg)</span></div>
      <div class="kpi"><b>${eur(c.cout.cout_revient)}</b><span>coût de revient unitaire</span></div>
      <div class="kpi"><b>${eur(c.cout.prix_unitaire)}</b><span>prix de vente unitaire</span></div>
      <div class="kpi"><b style="color:${c.alertes.length ? "var(--warn)" : "var(--hl-green)"}">${c.alertes.length}</b><span>alerte${c.alertes.length > 1 ? "s" : ""}</span></div>`;
    rendreDetail();
    if (premier) { rendreFormulaire(); rendreParclosage(c); }
  } catch (e) {
    $("#detail").innerHTML = `<div class="alerte">Calcul impossible : ${esc(e.message)}</div>`;
  }
}

function rendreArticles(force) {
  // ne pas reconstruire pendant une saisie dans l'onglet (perte du curseur)
  const a = document.activeElement;
  if (!force && a && $("#detail").contains(a) && a.matches("input[data-aj]")) return;
  const p = etat.edition, c = etat.calc, sans = new Set(p.sans || []);
  const cats = { ferrure: "ferrure", accessoire: "accessoire", joint: "joint" };
  const vus = new Map();
  Object.values(c.champs).flat().filter((x) => x.ref && cats[x.cat]).forEach((x) => {
    const r = x.ref_standard || x.ref; if (!vus.has(r)) vus.set(r, x.cat);
  });
  const artOpts = Object.entries(CAT.articles).map(([k, a]) => `<option value="${esc(k)}">${esc(a.designation || "")}</option>`).join("");
  $("#detail").innerHTML = `
    <h3 style="margin-top:0">Articles calculés pour la position</h3>
    ${vus.size || sans.size ? `<table class="t"><thead><tr><th style="width:70px">Garder</th><th>Référence</th><th>Désignation</th><th>Catégorie</th></tr></thead><tbody>
      ${[...vus].map(([r, cat]) => `<tr><td><input type="checkbox" data-sans="${esc(r)}" ${sans.has(r) ? "" : "checked"}></td>
        <td>${lienRef(r)}</td><td>${esc(CAT.articles[r]?.designation || "")}</td><td class="aide">${cat}</td></tr>`).join("")}
      ${[...sans].filter((r) => !vus.has(r)).map((r) => `<tr><td><input type="checkbox" data-sans="${esc(r)}"></td>
        <td>${lienRef(r)}</td><td>${esc(CAT.articles[r]?.designation || "")}</td><td class="aide">retiré</td></tr>`).join("")}</tbody></table>
      <p class="aide">Décochez un article pour le retirer de la position (nomenclature, coût et documents). Profilés et parcloses ne sont pas concernés : ils découlent de la figure.</p>`
      : `<p class="aide">Aucune ferrure, aucun accessoire ni joint calculé.</p>`}
    <h3>Articles ajoutés à la main</h3>
    <div id="ajouts">${(p.ajouts || []).map((a, j) => `<div class="champs champs--3" style="margin-top:6px;max-width:640px">
      <input list="dl-art" data-aj="${j}" data-k="ref" value="${esc(a.ref)}" placeholder="référence de l'article" aria-label="Référence">
      <input type="number" step="1" min="0" data-aj="${j}" data-k="qte" value="${a.qte ?? 1}" aria-label="Quantité">
      <button type="button" class="btn btn--danger btn--petit" data-aj-suppr="${j}">Retirer</button></div>`).join("") || `<p class="aide">Aucun.</p>`}</div>
    <datalist id="dl-art">${artOpts}</datalist>
    <button type="button" class="btn btn--off btn--petit" id="aj-plus" style="margin-top:8px">+ Ajouter un article</button>
    <p class="aide">Référence et quantité par châssis ; l'article est chiffré au tarif et sort dans la nomenclature.</p>`;
  $("#aj-plus").onclick = () => { p.ajouts = [...(p.ajouts || []), { ref: "", qte: 1 }]; rendreArticles(true); $("#detail input[data-k=ref]:last-of-type")?.focus(); };
  $$("[data-aj-suppr]").forEach((b) => b.onclick = () => { p.ajouts.splice(+b.dataset.ajSuppr, 1); marquer(); rendreArticles(true); });
}

function rendreDetail() {
  const c = etat.calc; if (!c) return;
  const o = $("#o-pos button.actif")?.dataset.o || "controles";
  if (o === "articles") return rendreArticles(false);
  if (o === "coupes") return rendreCoupes(c);
  if (o === "controles") {
    $("#detail").innerHTML = (c.alertes.length ? c.alertes.map((a) => `<div class="alerte">${esc(a)}</div>`).join("") : `<div class="ok">Aucune alerte : charge des paumelles et taille des vitrages de fixe respectées.</div>`)
      + `<p class="aide">Contrôles effectués : poids de chaque vantail comparé à la charge admissible des paumelles 907.662 (remplissage à ${nb(c.masse_vitrage_m2, 1)} kg/m²) ; demi-périmètre (largeur + hauteur) de chaque vitrage de fixe ≤ 5 m ; nombre de paumelles prévu par le pack.</p>`;
    return;
  }
  if (o === "cout") {
    const d = c.cout.detail;
    $("#detail").innerHTML = `<table class="t"><tbody>${Object.entries(d).map(([k, v]) => `<tr><td>${esc(k)}</td><td class="n">${eur(v)}</td></tr>`).join("")}</tbody>
      <tfoot><tr><td>Coût de revient unitaire (${nb(c.cout.heures, 1)} h)</td><td class="n">${eur(c.cout.cout_revient)}</td></tr>
      <tr><td>Prix de vente unitaire</td><td class="n">${eur(c.cout.prix_unitaire)}</td></tr>
      <tr><td>Total position (× ${c.position.quantite})</td><td class="n">${eur(c.cout.prix_total)}</td></tr></tfoot></table>
      ${c.cout.prix_manquants.length ? `<div class="alerte">Prix manquants (comptés à 0) : ${c.cout.prix_manquants.map(esc).join(", ")}</div>` : ""}
      <h3>Récapitulatif chiffré par référence</h3>
      <table class="t"><thead><tr><th>Référence</th><th>Désignation</th><th>Catégorie</th><th class="n">Quantité</th><th class="n">Prix tarif</th><th class="n">Remise</th><th class="n">Total net</th></tr></thead>
      <tbody>${(c.cout.lignes || []).map((l) => `<tr><td>${lienRef(l.ref, l.poste === "profilés")}</td><td>${esc(l.designation)}</td><td class="aide">${esc(l.poste)}</td>
        <td class="n">${nb(l.quantite, l.unite === "m" ? 2 : 0)} ${l.unite}</td><td class="n">${eur(l.prix_tarif)}</td>
        <td class="n">${l.remise_pct ? nb(l.remise_pct, 1) + " %" : "—"}</td><td class="n">${eur(l.total)}</td></tr>`).join("")}
        ${d.vitrage ? `<tr><td>—</td><td>Remplissages</td><td class="aide">vitrage</td><td></td><td></td><td></td><td class="n">${eur(d.vitrage)}</td></tr>` : ""}
        ${d["main d'œuvre"] ? `<tr><td>—</td><td>Main d'œuvre (${nb(c.cout.heures, 1)} h)</td><td class="aide">main d'œuvre</td><td></td><td></td><td></td><td class="n">${eur(d["main d'œuvre"])}</td></tr>` : ""}</tbody>
      <tfoot><tr><td colspan="6">Coût de revient unitaire</td><td class="n">${eur(c.cout.cout_revient)}</td></tr></tfoot></table>
      <p class="aide">Profilés : mètres nets majorés du taux de chute du débit de l'affaire. Prix tarif : Masterlist FR 2026 / tarif complémentaire FFR.</p>`;
    return;
  }
  const titres = { dormant: "Dormant", porte: "Porte", fixe: "Fixe" };
  $("#detail").innerHTML = Object.entries(c.champs).map(([cid, pcs]) => {
    const t = c.types_champs[cid] || "", mult = Math.max(1, ...pcs.map((x) => x.mult || 1));
    return `<h3>${titres[t] || t} — ${cid.includes(",") ? "champs " + esc(cid.split(",").join(" et ")) : "champ " + esc(cid)}${mult > 1 ? ` <span class="badge">× ${mult}</span>` : ""}</h3>
      <table class="t"><thead><tr><th>Qté</th><th>Référence</th><th>Désignation</th><th class="n">Cote (mm)</th><th>Coupe / position</th></tr></thead><tbody>
      ${pcs.map((x) => {
        const q = x.cat === "joint" ? nb(x.metres, 2) + " m" : nb(x.qte || 1);
        const cote = x.cat === "vitrage" ? `${nb(x.largeur)} × ${nb(x.hauteur)}` : x.longueur != null ? nb(x.longueur, 1) : "";
        const co = x.coupe ? `${x.coupe.join("°/")}° · ${x.orientation || ""}` : (x.origine || "");
        const sub = x.ref_standard ? ` <span class="aide">(remplace ${esc(x.ref_standard)})</span>` : "";
        return `<tr><td>${q}</td><td>${lienRef(x.ref, x.cat === "profile" || x.cat === "parclose")}${sub}</td><td>${esc(x.designation)}</td><td class="n">${cote}</td><td class="aide">${esc(co)}</td></tr>`;
      }).join("")}</tbody></table>`;
  }).join("") + `<p class="aide">Cote : longueur de débit (profilés, parcloses) ou largeur × hauteur (remplissages). Position : H haut, B bas, D droite, G gauche, T traverse.</p>`;
}

async function sauver() {
  const p = etat.edition;
  const r = await api(`/projets/${etat.affaire.id}/positions/${p.id}`, { method: "PUT", body: p });
  Object.assign(p, r); etat.sale = false;   // même objet : les gestionnaires du formulaire et de l'élévation le référencent
  $("#etat-sauv").textContent = "enregistré"; toast(p.statut === "validée" ? "Position validée" : "Position enregistrée");
  const pr = await api(`/projets/${etat.affaire.id}`); etat.affaire = pr; navAffaire(pr);
}

demarrer();
