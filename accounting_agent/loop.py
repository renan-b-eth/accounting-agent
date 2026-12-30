"""O loop do agente: perceber -> raciocinar -> agir -> observar, com estado.

Regras de parada:
  * finalizar() aceito pela ferramenta (motivo: concluido)
  * limite de iteracoes (motivo: limite_iteracoes)
  * erros repetidos do modelo/ferramenta (motivo: erros_repetidos)
  * erro fatal da API do modelo (motivo: erro_api)
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from .brain import Cerebro
from .tools import TOOLS, Ambiente
from .trace import Trilha, hash_conteudo

LIMITE_ITERACOES_PADRAO = 12
LIMITE_ERROS_REPETIDOS = 3

SISTEMA = """Voce e o AccountingAgent, um agente contabil que trabalha dentro de uma empresa.

Sua tarefa e receber um documento fiscal e registra-lo corretamente no plano de contas,
usando as ferramentas disponiveis. Trabalhe em passos curtos e verificaveis:

1. Leia o documento e identifique a natureza da operacao (receita, despesa, compra, etc.).
2. Consulte o plano de contas para achar as contas analiticas corretas (nunca use conta sintetica).
3. Registre o lancamento com data, conta de debito, conta de credito, valor e historico rastreavel.
4. Se o lancamento ficar aguardando aprovacao (valor acima de R$ 10.000,00), peca a aprovacao
   humana de forma explicita e so use aprovar_lancamento depois que o operador aprovar.
5. Finalize com um resumo em portugues, dizendo o que foi registrado e o que ficou pendente.

Nunca invente valores nem contas: use o que esta no documento e no plano de contas.
Se faltar informacao, diga o que falta no resumo final.
"""


@dataclass
class ResultadoExecucao:
    motivo: str
    iteracoes: int
    resumo: str | None
    ambiente: Ambiente
    trilha: Trilha
    mensagens: list[dict[str, Any]] = field(default_factory=list)

    def como_dicionario(self) -> dict[str, Any]:
        return {
            "motivo_encerramento": self.motivo,
            "iteracoes": self.iteracoes,
            "resumo_final": self.resumo,
            "razao": self.ambiente.razao.resumo(),
        }


def montar_mensagens_iniciais(documento: dict[str, Any], instrucao: str) -> list[dict[str, Any]]:
    return [
        {"role": "system", "content": SISTEMA},
        {
            "role": "user",
            "content": (
                "Documento a processar (JSON):\n"
                + json.dumps(documento, ensure_ascii=False, indent=2)
                + f"\n\nInstrucao do operador: {instrucao}"
            ),
        },
    ]


def executar(
    cerebro: Cerebro,
    ambiente: Ambiente,
    mensagens: list[dict[str, Any]],
    trilha: Trilha,
    limite_iteracoes: int = LIMITE_ITERACOES_PADRAO,
    aprovacao_automatica: bool = False,
) -> ResultadoExecucao:
    erros_seguidos = 0
    iteracao = 0

    trilha.registrar(
        "inicio",
        cerebro=cerebro.nome,
        limite_iteracoes=limite_iteracoes,
        mensagens_iniciais=[{"role": m["role"], "hash": hash_conteudo(str(m.get("content") or ""))} for m in mensagens],
    )

    while iteracao < limite_iteracoes:
        iteracao += 1

        # --- raciocinar ---
        try:
            resposta = cerebro.responder(mensagens, TOOLS)
        except Exception as exc:  # noqa: BLE001
            trilha.registrar("erro_api", iteracao=iteracao, erro=str(exc)[:400])
            return ResultadoExecucao("erro_api", iteracao, None, ambiente, trilha, mensagens)

        conteudo = resposta.get("conteudo")
        chamadas = resposta.get("tool_calls") or []
        trilha.registrar(
            "pensamento",
            iteracao=iteracao,
            conteudo=conteudo,
            chamadas=[{"name": c["name"], "arguments": c["arguments"]} for c in chamadas],
            uso=resposta.get("uso"),
            motivo_parada=resposta.get("motivo_parada"),
        )

        if not chamadas:
            # Modelo respondeu sem ferramenta: registra e segue (ele pode estar explicando)
            mensagens.append({"role": "assistant", "content": conteudo or ""})
            erros_seguidos += 1
            if erros_seguidos >= LIMITE_ERROS_REPETIDOS:
                trilha.registrar("parada", motivo="erros_repetidos", iteracao=iteracao)
                return ResultadoExecucao("erros_repetidos", iteracao, conteudo, ambiente, trilha, mensagens)
            mensagens.append(
                {
                    "role": "user",
                    "content": "Voce nao chamou nenhuma ferramenta. Continue a tarefa usando as ferramentas disponiveis.",
                }
            )
            continue

        mensagens.append(
            {
                "role": "assistant",
                "content": conteudo,
                "tool_calls": [
                    {
                        "id": c["id"],
                        "type": "function",
                        "function": {"name": c["name"], "arguments": json.dumps(c["arguments"], ensure_ascii=False)},
                    }
                    for c in chamadas
                ],
            }
        )

        # --- agir + observar ---
        for chamada in chamadas:
            argumentos = dict(chamada.get("arguments") or {})
            if aprovacao_automatica and chamada["name"] == "aprovar_lancamento":
                argumentos.setdefault("aprovador", ambiente.aprovador)
            resultado = ambiente.despachar(chamada["name"], argumentos)
            trilha.registrar(
                "ferramenta",
                iteracao=iteracao,
                nome=chamada["name"],
                argumentos=argumentos,
                resultado=resultado,
                estado=ambiente.razao.resumo() if chamada["name"] != "consultar_plano_de_contas" else None,
            )
            mensagens.append(
                {
                    "role": "tool",
                    "tool_call_id": chamada["id"],
                    "name": chamada["name"],
                    "content": json.dumps(resultado, ensure_ascii=False),
                }
            )

            if resultado.get("ok") is False:
                erros_seguidos += 1
            else:
                erros_seguidos = 0

            if ambiente.finalizado:
                trilha.registrar("parada", motivo="concluido", iteracao=iteracao)
                return ResultadoExecucao("concluido", iteracao, ambiente.resumo_final, ambiente, trilha, mensagens)

        if erros_seguidos >= LIMITE_ERROS_REPETIDOS:
            trilha.registrar("parada", motivo="erros_repetidos", iteracao=iteracao)
            return ResultadoExecucao("erros_repetidos", iteracao, None, ambiente, trilha, mensagens)

    trilha.registrar("parada", motivo="limite_iteracoes", iteracao=iteracao)
    return ResultadoExecucao("limite_iteracoes", iteracao, None, ambiente, trilha, mensagens)
