// Contador de visitas do Olho de Caranguejo: sem cookies, sem guardar nada no aparelho.
// Cada página vista vai para o Supabase (função "visita"); quando a pessoa sai ou troca de aba,
// manda quanto tempo ficou olhando.
(() => {
  const URL = "https://wuzrxxdvlksqjndkayym.supabase.co/functions/v1/visita";
  if (!/olhodecaranguejo\.com\.br$/.test(location.hostname) || navigator.webdriver) return;
  const p = new URLSearchParams(location.search);
  let ref = document.referrer;
  let utm = p.get("utm_source") || (p.get("fbclid") ? "Facebook" : p.get("igshid") ? "Instagram" : null);
  let atual = null, visto = 0, desde = 0, espera;

  const segundos = () => Math.round((visto + (desde ? performance.now() - desde : 0)) / 1000);
  function tempo(){
    if (atual?.id && segundos() > 0) navigator.sendBeacon(URL, JSON.stringify({id: atual.id, t: atual.t, duracao: segundos()}));
  }
  function enviar(pagina, materia){
    tempo();
    const eu = atual = {}; visto = 0; desde = document.hidden ? 0 : performance.now();
    fetch(URL, {method: "POST", keepalive: true,
      body: JSON.stringify({pagina, materia, ref, utm, tela: screen.width, idioma: navigator.language})})
      .then(r => r.json()).then(d => Object.assign(eu, d)).catch(() => {});
    ref = location.href; utm = null;   // as próximas páginas vêm de dentro do site
  }
  // o site chama contarVisita("publicacoes") ou contarVisita("materia", id);
  // espera um instante para contar só a última quando várias trocas acontecem juntas
  window.contarVisita = (pagina, materia) => {
    clearTimeout(espera); espera = setTimeout(() => enviar(pagina, materia || null), 700);
  };
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) { if (desde) visto += performance.now() - desde; desde = 0; tempo(); }
    else desde = performance.now();
  });
})();
