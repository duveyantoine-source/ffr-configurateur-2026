/* soft FFR — mode navigateur (GitHub Pages) : le code Python de l'application tourne dans Pyodide.
   Activé automatiquement quand aucun serveur /api ne répond. */
"use strict";

const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.27.2/full/";
const FICHIERS = [
  "src/ffr/__init__.py", "src/ffr/observations.py", "src/ffr/moteur.py", "src/ffr/catalogue.py", "src/ffr/config.py",
  "src/ffr/position.py", "src/ffr/debit.py", "src/ffr/matiere.py", "src/ffr/projet.py", "src/ffr/documents.py",
  "src/ffr/elevation.py", "src/ffr/excel.py", "src/ffr/routeur.py", "src/ffr/navigateur.py", "src/ffr/connaissances.py", "src/ffr/demande.py", "src/ffr/coupes.py", "src/ffr/plans.py",
  "docs/base_connaissances_dossiers_fabrication.md",
  "regles/gabarits.json", "regles/joints.json", "regles/boutons.json", "regles/figures.json",
  "data/articles.json", "data/packs_quincaillerie.json", "data/vitrages.json", "data/parclosage.json", "data/coupes.json", "data/plans.json", "web/assets/logo-forster.png",
  // images de section des profilés (outils/sections_dxf.py)
  "web/assets/profils/index.json", "web/assets/profils/032800.png", "web/assets/profils/032803.png", "web/assets/profils/032805.png", "web/assets/profils/032851.png", "web/assets/profils/032852.png", "web/assets/profils/032855.png", "web/assets/profils/531751.png", "web/assets/profils/531752.png", "web/assets/profils/533751.png", "web/assets/profils/533752.png", "web/assets/profils/533753.png", "web/assets/profils/901335.png", "web/assets/profils/963302.png", "web/assets/profils/984800.png",
];
// fichiers facultatifs : chargés s'ils sont présents dans le dépôt (règles chiffrées des affaires)
const FICHIERS_OPTIONNELS = ["regles/regles_affaires.json", "data/affaires/controle_affaires.json"];

window.FFR_PY = {
  pret: null,
  async demarrer(progres = () => {}) {
    if (this.pret) return this.pret;
    this.pret = (async () => {
      progres("Chargement de Python dans le navigateur…");
      await new Promise((ok, ko) => {
        const s = document.createElement("script"); s.src = PYODIDE + "pyodide.js"; s.onload = ok; s.onerror = () => ko(new Error("Pyodide inaccessible (réseau ?)"));
        document.head.appendChild(s);
      });
      const py = await loadPyodide({ indexURL: PYODIDE });
      progres("Installation de reportlab et openpyxl…");
      await py.loadPackage(["micropip", "pillow"]);
      await py.runPythonAsync("import micropip\nawait micropip.install(['reportlab==4.2.5', 'openpyxl'])");
      progres("Chargement du moteur de calcul et des données…");
      const base = new URL("../", location.href);  // racine du dépôt publiée par GitHub Pages
      const ver = "?v=" + Date.now().toString(36).slice(0, -3);
      this.base = base; this.ver = ver;
      await Promise.all([...FICHIERS, ...FICHIERS_OPTIONNELS].map(async (f) => {
        const r = await fetch(new URL(f, base) + ver);
        if (!r.ok && FICHIERS_OPTIONNELS.includes(f)) return;
        if (!r.ok) throw new Error(`fichier manquant : ${f}`);
        const buf = new Uint8Array(await r.arrayBuffer());
        const chemin = "/home/pyodide/ffr/" + f;
        py.FS.mkdirTree(chemin.slice(0, chemin.lastIndexOf("/")));
        py.FS.writeFile(chemin, buf);
      }));
      py.runPython("import sys; sys.path.insert(0, '/home/pyodide/ffr/src')\nfrom ffr.navigateur import requete");
      this.py = py;
      this.fn = py.globals.get("requete");
      return py;
    })();
    return this.pret;
  },
  // images des coupes : chargées au premier document qui les utilise (coupes catalogue : plans, bons d'atelier,
  // dossier ; coupes des plans LogiKal : plans, dossier)
  coupes: {},
  chargerCoupes(plans = false) {
    const cle = plans ? "plans" : "coupes";
    if (this.coupes[cle]) return this.coupes[cle];
    this.coupes[cle] = (async () => {
      const py = this.py;
      const idx = JSON.parse(new TextDecoder().decode(py.FS.readFile(`/home/pyodide/ffr/data/${cle}.json`)));
      const series = Object.entries(idx).filter(([k]) => !k.startsWith("_")).map(([, s]) => s);
      const fichiers = plans
        ? series.flatMap((s) => Object.values(s.gabarits || {}).flatMap((g) => g.coupes.map((c) => c.png)))
        : series.flatMap((s) => Object.values(s.coupes || {}).map((c) => c.png));
      await Promise.all(fichiers.map(async (f) => {
        const r = await fetch(new URL(f, this.base) + this.ver);
        if (!r.ok) return;                       // dessin absent : le PDF l'indique, sans bloquer
        const chemin = "/home/pyodide/ffr/" + f;
        py.FS.mkdirTree(chemin.slice(0, chemin.lastIndexOf("/")));
        py.FS.writeFile(chemin, new Uint8Array(await r.arrayBuffer()));
      }));
    })().catch((e) => { this.coupes[cle] = null; throw e; });
    return this.coupes[cle];
  },
  async requete(methode, chemin, requete = {}, corps = null) {
    await this.demarrer();
    if (/\/documents\/(bons|plans|dossier)$/.test(chemin)) await this.chargerCoupes();
    if (/\/documents\/(plans|dossier)$/.test(chemin)) await this.chargerCoupes(true);
    const r = this.fn(methode, chemin, JSON.stringify(requete), corps == null ? null : JSON.stringify(corps));
    const [statut, type, contenu, nom, telecharger] = r.toJs();
    r.destroy?.();
    let donnees = contenu;
    if (contenu && typeof contenu !== "string" && contenu.toJs) { donnees = contenu.toJs(); contenu.destroy?.(); }
    return { statut, type, contenu: donnees, nom, telecharger };
  },
};
