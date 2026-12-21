/*
 * Démo statique pour GitHub Pages : remplace l'API FastAPI par des calculs dans le navigateur.
 * - Recherche sémantique : all-MiniLM-L6-v2 (transformers.js) sur les embeddings exportés
 * - Mots-clés : co-occurrence calculée sur les articles les plus proches
 * - RAG : réponses pré-générées par l'agent LangGraph + LLM local pour les questions d'exemple
 *         (étapes de l'agent, sources et relations du graphe de connaissances rejouées)
 * Chargé uniquement par docs/index.html (généré par scripts/build_demo.py).
 */
(function () {
  const REPO = "https://github.com/ThiHangNguyen/searchprojet";
  const TRANSFORMERS = "https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.5.1";
  const MODEL = "Xenova/all-MiniLM-L6-v2";

  let articles = [], vectors = null, dim = 384;
  let answers = [], answerByQuestion = new Map();
  let embedder = null, modelState = "loading";   // loading | ready | error
  const kgEdges = new Map();                        // graphe de connaissances du corpus
  let dataReady = null;

  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const normalize = s => String(s).toLowerCase().normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "").replace(/[^\w\s]/g, " ").replace(/\s+/g, " ").trim();

  // ---------------------------------------------------------------- données
  async function loadData() {
    const [data, ans] = await Promise.all([
      fetch("assets/articles.json").then(r => r.json()),
      fetch("assets/answers.json").then(r => r.json()).catch(() => [])
    ]);
    dim = data.dim;
    articles = data.articles;
    vectors = new Float32Array(articles.length * dim);
    articles.forEach((a, i) => { vectors.set(a.embedding, i * dim); delete a.embedding; });
    answers = ans;
    answers.forEach(a => answerByQuestion.set(normalize(a.question), a));
    // graphe de connaissances : co-occurrence des concepts sur tout le corpus (comme le serveur)
    for (const a of articles) {
      const kws = [...new Set(a.keywords)].sort();
      for (let x = 0; x < kws.length; x++)
        for (let y = x + 1; y < kws.length; y++) {
          const key = kws[x] + "|" + kws[y];
          kgEdges.set(key, (kgEdges.get(key) || 0) + 1);
        }
    }
  }

  function relationsAmong(concepts, limit = 10) {
    return [...kgEdges]
      .map(([key, weight]) => { const [source, target] = key.split("|"); return { source, target, weight }; })
      .filter(r => concepts.has(r.source) && concepts.has(r.target))
      .sort((a, b) => b.weight - a.weight)
      .slice(0, limit);
  }

  // ---------------------------------------------------------------- modèle
  function loadModel() {
    import(TRANSFORMERS)
      .then(async ({ pipeline }) => {
        embedder = await pipeline("feature-extraction", MODEL);
        modelState = "ready";
      })
      .catch(err => { console.warn("Modèle indisponible, recherche simplifiée :", err); modelState = "error"; });
  }

  async function embed(text) {
    const t0 = Date.now();
    while (modelState === "loading" && Date.now() - t0 < 90000) await sleep(200);
    if (modelState !== "ready") return null;
    const out = await embedder(text, { pooling: "mean", normalize: true });
    return out.data;
  }

  // recherche simplifiée (si le modèle ne se charge pas) : mots en commun
  function lexicalScores(query) {
    const terms = normalize(query).split(" ").filter(t => t.length > 2);
    const scores = articles.map(a => {
      const title = normalize(a.title), abs = normalize(a.abstract || "");
      return terms.reduce((s, t) => s + (title.includes(t) ? 2 : 0) + (abs.includes(t) ? 1 : 0), 0);
    });
    const max = Math.max(1, ...scores);
    return scores.map(s => s / max);
  }

  async function rank(query) {
    await dataReady;
    const q = await embed(query);
    let scores;
    if (q) {
      scores = new Array(articles.length);
      for (let i = 0; i < articles.length; i++) {
        let dot = 0;
        const off = i * dim;
        for (let j = 0; j < dim; j++) dot += q[j] * vectors[off + j];
        scores[i] = dot;
      }
    } else {
      scores = lexicalScores(query);
    }
    return scores.map((score, i) => ({ i, score })).sort((a, b) => b.score - a.score);
  }

  const toResult = ({ i, score }) => {
    const a = articles[i];
    return { title: a.title, abstract: a.abstract, year: a.year, links: a.links, keywords: a.keywords, score };
  };

  // ---------------------------------------------------------------- backend
  window.AIXR_BACKEND = {
    demo: true,

    async init(MODES) {
      dataReady = loadData();
      loadModel();
      await dataReady;
      if (answers.length) MODES.ask.examples = answers.map(a => a.question);
      MODES.ask.desc = "Démo : la recherche des sources est calculée dans votre navigateur ; "
        + "pour les questions d'exemple, la réponse a été générée à l'avance par le LLM local du projet.";
      MODES.articles.desc = "Recherche sémantique calculée dans votre navigateur (modèle all-MiniLM-L6-v2).";
      document.getElementById("topbar").innerHTML =
        `Démo en ligne, rien à installer : les réponses du LLM sont pré-générées pour les questions d'exemple.
         Code source et version complète :
         <a href="${REPO}" target="_blank" rel="noopener">github.com/ThiHangNguyen/searchprojet</a>`;
      document.querySelector("footer").insertAdjacentHTML("beforeend",
        ` · <a href="${REPO}" target="_blank" rel="noopener">GitHub</a>`);
    },

    async search(query, k) {
      const results = (await rank(query)).slice(0, k).map(toResult);
      return { query, top_k: k, results_count: results.length, results };
    },

    async keywords(query, k) {
      const top = (await rank(query)).slice(0, k);
      const freq = new Map(), cooc = new Map();
      for (const { i } of top) {
        const kws = [...new Set(articles[i].keywords)].sort();
        kws.forEach(x => freq.set(x, (freq.get(x) || 0) + 1));
        for (let a = 0; a < kws.length; a++)
          for (let b = a + 1; b < kws.length; b++) {
            const key = kws[a] + "|" + kws[b];
            cooc.set(key, (cooc.get(key) || 0) + 1);
          }
      }
      return {
        query, articles_used: top.length,
        keywords: [...freq].sort((a, b) => b[1] - a[1]).map(([id, count]) => ({ id, count })),
        relations: [...cooc].map(([key, weight]) => {
          const [source, target] = key.split("|");
          return { source, target, weight };
        })
      };
    },

    async ask(question, k, onEvent) {
      await dataReady;
      const pre = answerByQuestion.get(normalize(question));

      if (pre) {
        // exécution réelle de l'agent (étapes, sources, réponse), enregistrée à l'avance et rejouée
        for (const ev of pre.events) {
          await sleep(ev.type === "step" ? 450 : 250);
          onEvent(ev.type === "sources" ? { ...ev, model: `${pre.model} (réponse pré-générée)` } : ev);
        }
        await sleep(600);
        const text = pre.answer;
        for (let pos = 0; pos < text.length; ) {
          const n = 2 + Math.floor(Math.random() * 4);
          onEvent({ type: "token", text: text.slice(pos, pos + n) });
          pos += n;
          await sleep(22);
        }
        onEvent({ type: "done" });
        return;
      }

      // question libre : vraies sources + graphe de connaissances, pas de génération sans serveur
      const sources = (await rank(question)).slice(0, k).map((r, idx) => ({ id: idx + 1, ...toResult(r) }));
      onEvent({ type: "step", node: "retrieve", detail: `${sources.length} articles récupérés` });
      await sleep(300);
      const best = sources.length ? sources[0].score : 0;
      onEvent({ type: "step", node: "grade", detail: `meilleur score ${best.toFixed(2)}` });
      await sleep(300);
      const relations = relationsAmong(new Set(sources.flatMap(s => s.keywords)));
      onEvent({ type: "step", node: "enrich", detail: `${relations.length} relations du graphe de connaissances` });
      onEvent({ type: "sources", sources, kg_relations: relations, model: "Démo" });
      onEvent({
        type: "notice",
        html: `<p><strong>Les sources ci-dessous viennent d'être trouvées dans votre navigateur.</strong></p>
               <p>La rédaction de la réponse par le LLM nécessite un serveur. Dans cette démo en ligne,
               elle est disponible pour les <strong>questions d'exemple</strong> (boutons sous la barre de recherche).</p>
               <p>Pour poser n'importe quelle question, installez la
               <a href="${REPO}#readme" target="_blank" rel="noopener">version complète</a> (100 % locale).</p>`
      });
    },

    async status() {
      const search = modelState === "ready" ? ["ok", "Recherche prête"]
        : modelState === "error" ? ["warn", "Recherche simplifiée"]
        : ["warn", "Chargement du modèle…"];
      const model = answers[0] ? answers[0].model : "LLM";
      return {
        api: search,
        db: [articles.length ? "ok" : "warn", `${articles.length} articles`],
        llm: ["ok", `${model} · pré-généré`]
      };
    }
  };
})();
