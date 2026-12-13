// Desativada: os posts do Olho do Admin vão para a tabela public.posts e quem publica é o robô do GitHub
// (robo/posts_admin.py), onde ficam as chaves do Instagram e do Facebook.
Deno.serve(() => new Response(JSON.stringify({ erro: "desativada" }), { status: 410, headers: { "Content-Type": "application/json" } }));
