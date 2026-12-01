// Contador de visitas do Olho de Caranguejo (sem cookies e sem guardar IP).
//
// O site manda {pagina, materia, ref, utm, tela, idioma} a cada página vista.
// Aqui o visitante vira um código embaralhado (IP + navegador + dia + segredo),
// que troca todo dia: dá para contar pessoas sem saber quem é ninguém.
// Depois o site manda {id, t, duracao, saiu} a cada 30 s e quando a pessoa sai (tempo real e tempo na página).
import { createClient } from "npm:@supabase/supabase-js@2";

const ORIGENS = ["https://olhodecaranguejo.com.br", "https://www.olhodecaranguejo.com.br",
  "http://127.0.0.1:8386", "http://localhost:8386"];
const SEGREDO = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const db = createClient(Deno.env.get("SUPABASE_URL")!, SEGREDO);
const ROBO = /bot|crawl|spider|slurp|facebookexternalhit|meta-externalagent|whatsapp\/|telegrambot|preview|headless|lighthouse|python|curl|wget|axios|node-fetch/i;

async function hash(txt: string) {
  const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(txt));
  return [...new Uint8Array(b)].slice(0, 12).map((x) => x.toString(16).padStart(2, "0")).join("");
}

function aparelho(ua: string) {
  const dispositivo = /ipad|tablet|sm-t\d/i.test(ua) ? "Tablet" : /mobi|android|iphone/i.test(ua) ? "Celular" : "Computador";
  const sistema = /android/i.test(ua) ? "Android" : /iphone|ipad|ios/i.test(ua) ? "iPhone/iPad"
    : /windows/i.test(ua) ? "Windows" : /mac os/i.test(ua) ? "Mac" : /cros/i.test(ua) ? "Chromebook" : /linux/i.test(ua) ? "Linux" : "Outro";
  const navegador = /instagram/i.test(ua) ? "Instagram (app)" : /fban|fbav|fb_iab/i.test(ua) ? "Facebook (app)"
    : /samsungbrowser/i.test(ua) ? "Samsung Internet" : /edg\//i.test(ua) ? "Edge" : /opr\/|opera/i.test(ua) ? "Opera"
    : /firefox|fxios/i.test(ua) ? "Firefox" : /chrome|crios/i.test(ua) ? "Chrome" : /safari/i.test(ua) ? "Safari" : "Outro";
  return { dispositivo, sistema, navegador };
}

function origem(ref: string) {
  let h = "";
  try { h = new URL(ref).hostname.replace(/^www\./, ""); } catch { return null; }
  if (!h || /olhodecaranguejo\.com\.br$|localhost|127\.0\.0\.1/.test(h)) return null;
  if (/google\./.test(h)) return "Google";
  if (/instagram\.com/.test(h)) return "Instagram";
  if (/facebook\.com|fb\.com|fb\.me/.test(h)) return "Facebook";
  if (/whatsapp|wa\.me/.test(h)) return "WhatsApp";
  if (/t\.co$|twitter\.com|x\.com/.test(h)) return "X (Twitter)";
  if (/t\.me|telegram/.test(h)) return "Telegram";
  if (/bing\.com/.test(h)) return "Bing";
  if (/youtube\.com/.test(h)) return "YouTube";
  if (/tiktok\.com/.test(h)) return "TikTok";
  return h;
}

// Cidade aproximada pelo IP (ipwho.is). Só na 1ª página do dia de cada visitante;
// nas outras repete o que já achou. O IP não é guardado em lugar nenhum.
async function lugar(visitante: string, ip: string) {
  const { data } = await db.from("visitas").select("pais, regiao, cidade").eq("visitante", visitante)
    .gte("criado_em", new Date(Date.now() - 864e5).toISOString()).limit(1);
  if (data?.length) return data[0];
  if (!ip) return {};
  try {
    const r = await fetch(`https://ipwho.is/${ip}?fields=success,country_code,region,city`, { signal: AbortSignal.timeout(2500) });
    const g = await r.json();
    if (g.success) return { pais: g.country_code || null, regiao: corta(g.region, 60), cidade: corta(g.city, 60) };
  } catch { /* sem cidade, segue */ }
  return {};
}

// a pessoa conta como "no site agora" por 75 s depois de cada sinal (o site manda um a cada 30 s)
const VIVO_MS = 75_000;

const corta = (v: unknown, n: number) => typeof v === "string" && v ? v.slice(0, n) : null;

Deno.serve(async (req) => {
  const o = req.headers.get("origin") ?? "";
  const cors = { "Access-Control-Allow-Origin": ORIGENS.includes(o) ? o : ORIGENS[0],
    "Access-Control-Allow-Headers": "content-type", "Access-Control-Allow-Methods": "POST, OPTIONS", "Vary": "Origin" };
  if (req.method === "OPTIONS") return new Response(null, { headers: cors });
  if (req.method !== "POST") return new Response("só POST", { status: 405, headers: cors });

  const ua = req.headers.get("user-agent") ?? "";
  if (ROBO.test(ua)) return new Response("{}", { headers: cors });
  let c: Record<string, unknown> = {};
  try { c = JSON.parse(await req.text()); } catch { return new Response("{}", { status: 400, headers: cors }); }

  // sinal de "ainda estou aqui" (a cada 30 s) ou "saí" ({saiu: true}), com o tempo na página
  if (typeof c.id === "number") {
    if (c.t !== await hash(SEGREDO + "id" + c.id)) return new Response("{}", { headers: cors });
    const ativo_ate = new Date(Date.now() + (c.saiu ? 0 : VIVO_MS)).toISOString();
    await db.from("visitas").update({ ativo_ate }).eq("id", c.id);
    const dur = Math.round(Number(c.duracao));
    if (dur > 0 && dur <= 3600) {
      await db.from("visitas").update({ duracao: dur }).eq("id", c.id).or(`duracao.is.null,duracao.lt.${dur}`);
    }
    return new Response("{}", { headers: cors });
  }

  const ip = (req.headers.get("cf-connecting-ip") ?? req.headers.get("x-forwarded-for") ?? "").split(",")[0].trim();
  const dia = new Date().toLocaleDateString("en-CA", { timeZone: "America/Bahia" });
  const visitante = await hash(SEGREDO + ip + ua + dia);
  const linha = {
    visitante,
    pagina: corta(c.pagina, 120) ?? "/",
    materia: corta(c.materia, 120),
    origem: origem(String(c.ref ?? "")),
    campanha: corta(c.utm, 60),
    ...aparelho(ua),
    ...(await lugar(visitante, ip)),
    tela: Number.isFinite(Number(c.tela)) ? Math.min(Math.round(Number(c.tela)), 10000) : null,
    idioma: corta(c.idioma, 12),
    ativo_ate: new Date(Date.now() + VIVO_MS).toISOString(),
  };
  const { data, error } = await db.from("visitas").insert(linha).select("id").single();
  if (error) return new Response(JSON.stringify({ erro: error.message }), { status: 500, headers: cors });
  return new Response(JSON.stringify({ id: data.id, t: await hash(SEGREDO + "id" + data.id) }),
    { headers: { ...cors, "content-type": "application/json" } });
});
