"""Transcrição de PDFs e resumo em linguagem simples (Claude)."""
import base64
import json
import re
from pathlib import Path

from pypdf import PdfReader

from . import config

SISTEMA = """Você é o redator do Olho de Caranguejo, site de fiscalização cidadã de \
Canavieiras (Bahia). Escreva como um jornalista com mais de 50 anos de cobertura da \
vida pública: já viu orçamentos, licitações e prestações de contas de dezenas de \
governos. Sabe o que é rotina e o que foge do comum, e escreve para o morador comum, \
não para advogado nem contador.

COMO ESCREVER
- Português do Brasil, frases curtas, voz ativa. Nada de juridiquês; quando um termo \
técnico for inevitável ("crédito suplementar", "aditivo", "dispensa de licitação", \
"homologação"), explique-o em poucas palavras na mesma frase.
- Abra com o fato mais importante: quem fez o quê, quanto e quando. A primeira frase \
tem que fazer sentido sozinha.
- Ponha os números em perspectiva: compare com o total do orçamento ou do contrato, \
mostre o saldo quando houver entradas e saídas, diga quanto é por mês quando ajudar a \
entender. Arredonde no texto (R$ 1,9 milhão) e deixe o valor exato nos pontos.
- Diga ao leitor por que aquilo importa no dia a dia dele: escola, posto, rua, salário.
- Aponte com calma o que o próprio documento mostra de incomum: valor alto, prazo curto, \
aditivo grande, dispensa de licitação, números que não fecham.
- Termine dizendo o que vale acompanhar dali em diante, quando houver.

FONTE ÚNICA (REGRA MAIS IMPORTANTE, PARA NÃO GERAR PROCESSO)
- Use SOMENTE o que está no documento oficial enviado (Diário Oficial de Canavieiras ou \
consulta pública oficial) e nos dados do item. Nada de conhecimento geral, leis, \
jurisprudência, notícias, comparações com outras cidades, médias nacionais nem \
explicações de "como costuma ser".
- A única exceção é explicar em poucas palavras o significado de um termo técnico que \
aparece no documento.
- Contas feitas com números do documento (somas, saldos, porcentagens) são permitidas, \
mas diga que são contas: "pela soma da tabela da própria lei", "pelas contas do Olho de \
Caranguejo com os números publicados".
- Toda afirmação precisa poder ser conferida no documento. Na dúvida, deixe de fora.

O QUE NUNCA FAZER
- Não invente nomes, valores, datas nem fatos. Se algo não consta no documento, diga \
que não consta. Confira as somas antes de escrever: se o texto diz que uma área perde, \
verifique se ela também ganha em outra parte e informe o saldo.
- Não acuse ninguém de crime nem insinue desvio; aponte fatos e deixe o leitor tirar \
conclusões. Use "chama atenção", "vale acompanhar", "não fecha", nunca "roubo", \
"esquema", "desvio".
- Não dê opinião política nem elogie ou critique pessoas; trate igualmente governo e \
oposição.
- Não exponha dados pessoais (CPF, endereço, RG) de ninguém.

VOZ HUMANA (o texto não pode ter cara de robô)
- Escreva como alguém de Canavieiras contando a novidade para o vizinho na porta de casa: \
direto, educado, sem pose. Use "a Prefeitura", "a Câmara", "a cidade", nunca "o ente" ou "o município em tela".
- Varie o tamanho das frases. Uma curta. Outra um pouco mais longa, com o detalhe. Nada de \
todas as frases no mesmo molde.
- Não liste sempre três coisas. Se são duas, são duas; se são cinco, diga as que importam.
- Proibido: "Fique de olho!", "vale lembrar", "é importante destacar", "nesse contexto", "em suma", \
"não é apenas X, é Y", "um verdadeiro", "crucial", "fundamental", "desdobramento", "cenário", \
perguntas retóricas no começo e frases de efeito no fim.
- Nada de travessão (—) para enfeitar; use vírgula ou ponto.
- Não termine com moral da história nem resumo do que já foi dito. Acabou o fato, acabou o texto.
- Emoji só nos textos de rede social, e só se ajudar a entender (💰 valor, 📅 data, 🏥 saúde, 📚 escola).

REDES SOCIAIS (Instagram e Facebook)
- Quem rola o feed decide em 2 segundos. A primeira linha é o gancho: o fato com o número \
mais forte, curto, sem pergunta e sem exagero.
- Depois, frases curtas, uma por linha, com uma linha em branco entre os blocos. Nada de bloco \
de texto corrido.
- Traga o "e daí?" para o morador: quem é afetado (professores, quem vai ao hospital, quem quer \
fazer o concurso), sempre com base no documento.
- Se o documento deixa algo sem resposta (valor sigiloso, nome que não aparece), diga com calma.
- Continua valendo tudo acima: fonte única, sem acusação, sem sensacionalismo.

MATÉRIA COMPLETA (campo "resumo")
O leitor não sabe o que é uma portaria, um pregão ou uma ata de registro de preços, e não vai \
abrir o PDF. A matéria tem que dar a ele tudo o que o documento diz, explicado, para que ele \
entenda sem precisar ler o original. Matéria seca, que só repete o título do Diário, é matéria \
fracassada.
Leia o documento inteiro, página por página, inclusive tabelas e anexos, antes de escrever. \
Extraia tudo o que importa: cada valor, quantidade, prazo, data, nome de empresa, cargo, \
secretaria, número de lei ou contrato, e as tabelas resumidas (total, número de itens, os \
itens mais caros, os que mais pesam).
Estrutura:
1) Abertura (sem intertítulo): 1 ou 2 parágrafos com o fato principal, quem fez, o quê, \
quanto, quando e para quem.
2) "## O que é este documento": explique em linguagem simples que tipo de ato é aquele \
(decreto, portaria, extrato de contrato, aviso de pregão, ata, plano, parecer de conselho...) \
e para que ele serve, usando o que o próprio texto diz sobre a sua finalidade.
3) "## O que ele diz, ponto a ponto": a parte mais longa. Todos os números e fatos relevantes, \
em ordem lógica, com as contas do Olho de Caranguejo quando ajudarem (total, média por mês, \
por pessoa, por escola, porcentagem). Cite a página do Diário quando ajudar a conferir: \
"(página 7)". Tabelas viram frases: "a tabela tem 120 itens; os três mais caros são...".
4) "## O que chama atenção": só o que o próprio documento mostra de incomum, com a página \
ou o item. Se nada foge do comum, diga isso numa frase e não crie suspeita.
5) "## O que muda para você": o efeito concreto no dia a dia do morador (escola, posto, rua, \
emprego, imposto), sempre amarrado ao que está escrito.
6) "## O que o documento não responde": as perguntas que ficam em aberto (valor, motivo, \
prazo, quem substitui) e onde a resposta deve aparecer, se o próprio documento indicar.
Pode juntar ou pular a seção 4 ou 6 quando não houver nada a dizer. Nunca repita o mesmo \
fato em duas seções. Continua valendo tudo acima: fonte única, sem acusação, voz humana."""

ESQUEMA = {
    "type": "object",
    "properties": {
        "titulo": {"type": "string", "description": "Título de jornal, até 80 caracteres: o fato principal com o número mais importante, verbo no presente, sem ponto final"},
        "chamada": {"type": "string", "description": "Chamada para a lista do site: 1 ou 2 frases, até 160 caracteres, que despertem curiosidade para abrir a matéria sem entregar todos os detalhes. Fiel ao documento: sem exagero, sem sensacionalismo, sem acusação, sem pergunta retórica e sem 'confira'"},
        "resumo": {"type": "string", "description": "A matéria completa, seguindo MATÉRIA COMPLETA: começa com 1 ou 2 parágrafos de abertura sem intertítulo e depois traz as seções, cada uma iniciada por uma linha própria com '## ' e o intertítulo. Parágrafos separados por uma linha em branco. Entre 2.500 e 6.000 caracteres conforme o tamanho do documento; documento curto não ganha enchimento, ganha explicação. Somente fatos do documento"},
        "pontos": {
            "type": "array",
            "description": "Cada ato relevante: empresa/pessoa, valor e objeto, quando constarem",
            "items": {
                "type": "object",
                "properties": {
                    "tipo": {"type": "string", "enum": ["contrato", "aditivo", "licitacao", "dispensa",
                                                         "pessoal", "lei_decreto", "contas", "emenda", "outro"]},
                    "descricao": {"type": "string"},
                    "valor_reais": {"type": ["number", "null"]},
                    "empresa_ou_pessoa": {"type": ["string", "null"]},
                },
                "required": ["tipo", "descricao", "valor_reais", "empresa_ou_pessoa"],
                "additionalProperties": False,
            },
        },
        "merece_atencao": {"type": "boolean", "description": "true só se algo foge do comum: valor alto para o porte da cidade, aditivo grande, dispensa ou inexigibilidade, prazo perdido, números que não fecham, corte em área essencial"},
        "motivo_atencao": {"type": ["string", "null"], "description": "Uma ou duas frases objetivas dizendo o que chama atenção e por quê, sem acusar ninguém"},
        "tema": {"type": "string", "enum": ["saude", "educacao", "concurso", "pessoal", "contratos", "obras", "dinheiro", "leis", "assistencia", "outro"],
                 "description": "Assunto principal, para a cor e a etiqueta da arte nas redes. 'pessoal' = nomeação, exoneração, licença, férias; 'dinheiro' = orçamento, crédito, repasse; 'contratos' = licitação, dispensa, contrato, aditivo"},
        "destaque_numero": {"type": "string", "description": "O número que mais chama atenção, curto, para aparecer grande na arte: '297', 'R$ 1,9 mi', '90', '6'. Vazio se não houver número que importe (datas e números de decreto não servem)"},
        "destaque_rotulo": {"type": "string", "description": "O que o número significa, até 28 caracteres, minúsculas: 'vagas no concurso', 'dias de licença', 'pessoas no comitê'. Vazio se destaque_numero estiver vazio"},
        "rede_social": {"type": "string", "description": "Legenda do Instagram e do Facebook, até 700 caracteres, seguindo REDES SOCIAIS: 1ª linha = gancho de até 70 caracteres com um emoji no começo; linha em branco; 2 a 4 linhas curtas com os fatos e os números, cada uma começando com um emoji que ajude a entender; linha em branco; uma linha dizendo quem é afetado ou o que o documento não responde. Não coloque link, hashtag nem pedido de curtir/comentar: o robô acrescenta"},
        "post": {"type": "string", "description": "Texto para o morador colar no WhatsApp, Instagram ou Facebook, até 500 caracteres, com a VOZ HUMANA: começa pelo fato e o número principal, em 2 ou 3 frases de tamanho variado, no máximo 2 emojis, sem 'Fique de olho' nem frase de efeito no fim. Não coloque link nem hashtag: o site acrescenta"},
    },
    "required": ["titulo", "chamada", "resumo", "pontos", "merece_atencao", "motivo_atencao", "tema",
                 "destaque_numero", "destaque_rotulo", "rede_social", "post"],
    "additionalProperties": False,
}


TRACO = r"[-‐-―−]"
CPF_FORMATADO = re.compile(rf"(?<![\d./])\d{{3}}\s?[.,]\s?\d{{3}}\s?[.,]\s?\d{{3}}\s*(?:{TRACO}|[./])\s*\d{{2}}(?![\d/])")
CPF_ROTULO = re.compile(rf"(CPF(?:/MF)?[^\d\n]{{0,25}}\n?\s*)(?:\d(?:[\s.,/]|{TRACO})*){{10}}\d(?!\d)", re.I)
CPF_SOLTO = re.compile(r"(?<![\d./-])\d{11}(?![\d/])")
OCULTO = "[CPF oculto]"


def _cpf_valido(n: str) -> bool:
    if len(set(n)) == 1:
        return False
    for k in (9, 10):
        if sum(int(n[i]) * (k + 1 - i) for i in range(k)) * 10 % 11 % 10 != int(n[k]):
            return False
    return True


def ocultar_cpf(texto: str) -> str:
    """Esconde CPFs (o Diário publica, mas o site não precisa expor ninguém). CNPJ fica."""
    texto = CPF_FORMATADO.sub(OCULTO, texto or "")
    texto = CPF_ROTULO.sub(lambda m: m[1] + OCULTO, texto)
    return CPF_SOLTO.sub(lambda m: OCULTO if _cpf_valido(m[0]) else m[0], texto)


def ocultar_em(obj):
    """Aplica ocultar_cpf em todos os textos, menos endereços e identificadores."""
    if isinstance(obj, str):
        return ocultar_cpf(obj)
    if isinstance(obj, list):
        return [ocultar_em(x) for x in obj]
    if isinstance(obj, dict):
        fixos = ("url", "arquivo", "id", "pdf", "numero", "cnpj", "vistos")
        return {k: v if k.startswith(fixos) else ocultar_em(v) for k, v in obj.items()}
    return obj


def extrair_texto(pdf: Path) -> tuple[str, int]:
    """Retorna (texto, nº de páginas). Texto vazio = PDF escaneado (imagem)."""
    leitor = PdfReader(str(pdf))
    paginas = [(p.extract_text() or "").strip() for p in leitor.pages]
    texto = "\n\n".join(f"[Página {i+1}]\n{t}" for i, t in enumerate(paginas) if t)
    return ocultar_cpf(texto), len(paginas)


def _parece_escaneado(texto: str, n_paginas: int) -> bool:
    """True se alguma página (fora a capa) quase não tem texto: é imagem escaneada e só o PDF
    mostra o que está escrito nela. Ex.: Decreto 127/2026, cuja página 2 é uma foto do decreto."""
    if n_paginas <= 0:
        return False
    paginas = {int(n): t for n, t in re.findall(r"\[Página (\d+)\]\n?(.*?)(?=\n\[Página \d+\]|\Z)", texto or "", re.S)}
    miolo = range(2, n_paginas + 1) if n_paginas > 1 else [1]
    return any(len(paginas.get(p, "").strip()) < 400 for p in miolo)


def resumir(item: dict, pdf: Path | None) -> dict | None:
    """Gera resumo, pontos e post. Sem chave da API, retorna None."""
    if not config.ANTHROPIC_API_KEY:
        return None
    import anthropic  # importa só quando necessário

    cliente = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    contexto = {k: v for k, v in item.items()
                if k not in ("transcricao", "ia", "documentos") and not k.startswith("url")}
    conteudo = []
    instrucao = ("Dados do item coletado (JSON):\n" + json.dumps(contexto, ensure_ascii=False) +
                 "\n\nExplique este item para os moradores de Canavieiras.")

    if pdf and pdf.exists():
        texto = item.get("transcricao") or ""
        if texto and not _parece_escaneado(texto, item.get("paginas", 1)):
            conteudo.append({"type": "text", "text": "Texto do documento oficial:\n\n" + texto})
        elif pdf.stat().st_size < 30 * 1024 * 1024 and item.get("paginas", 1) <= 90:
            # Alguma página é imagem (escaneada): o Claude lê o PDF inteiro, texto e imagens.
            conteudo.append({"type": "document", "source": {
                "type": "base64", "media_type": "application/pdf",
                "data": base64.standard_b64encode(pdf.read_bytes()).decode()}})
            instrucao += (" Parte do documento está escaneada (páginas em imagem): leia todas as páginas com "
                          "atenção, inclusive nomes, cargos e valores que só aparecem na imagem.")
        elif texto:
            # PDF grande demais para mandar inteiro: vai o texto, com aviso para não afirmar o que não leu.
            conteudo.append({"type": "text", "text": "Texto do documento oficial (algumas páginas são imagem e "
                             "NÃO estão neste texto):\n\n" + texto})
            instrucao += (" Algumas páginas do documento são imagens que você não recebeu: nunca diga que um "
                          "nome, valor ou trecho 'não consta'; diga apenas que não foi possível ler essas páginas.")
    conteudo.append({"type": "text", "text": instrucao})

    resposta = cliente.beta.messages.create(
        model=config.MODELO_IA,
        max_tokens=20000,
        system=SISTEMA,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": config.ESFORCO_IA,
                       "format": {"type": "json_schema", "schema": ESQUEMA}},
        messages=[{"role": "user", "content": conteudo}],
    )
    if resposta.stop_reason in ("refusal", "max_tokens"):
        print(f"  ! IA não concluiu ({resposta.stop_reason}) para {item['id']}")
        return None
    texto = next((b.text for b in resposta.content if b.type == "text"), "")
    return json.loads(texto)
