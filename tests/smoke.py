"""Smoke test ponta a ponta do CLI, com cerebro roteirizado (sem rede).

Gera evidence/exemplo-smoke.jsonl para mostrar o formato da evidencia.
NAO e a evidencia oficial do desafio: a oficial sai com modelo real (cli.py).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from accounting_agent.brain import CerebroRoteirizado
from accounting_agent.ledger import Razao
from accounting_agent.loop import executar, montar_mensagens_iniciais
from accounting_agent.tools import Ambiente
from accounting_agent.trace import Trilha

RAIZ = Path(__file__).resolve().parents[1]


def c(nome, **args):
    return {"id": f"smoke_{nome}", "name": nome, "arguments": args}


roteiro = [
    {"tool_calls": [c("consultar_plano_de_contas", termo="internet")]},
    {"tool_calls": [c("registrar_lancamento", data="2026-12-28", conta_debito="4.1.2",
                      conta_credito="2.1.1", valor=11800.0,
                      historico="Servico de internet dedicada dez/2026 - NF 000123 Nuvem Fibra Telecom")]},
    {"tool_calls": [c("finalizar", resumo="Lancamento registrado, aguardando aprovacao humana.")]},
    {"tool_calls": [c("aprovar_lancamento", lancamento_id=1, aprovador="Renan Bezerra dos Santos")]},
    {"tool_calls": [c("finalizar", resumo="Despesa de internet (R$ 11.800,00) registrada e aprovada.")]},
]

razao = Razao.carregar(RAIZ / "data" / "plano_de_contas.json")
ambiente = Ambiente(razao, aprovador="Renan Bezerra dos Santos")
trilha = Trilha(RAIZ / "evidence" / "exemplo-smoke.jsonl")
doc = json.loads((RAIZ / "data" / "operacao_exemplo.json").read_text(encoding="utf-8"))
res = executar(
    CerebroRoteirizado(roteiro),
    ambiente,
    montar_mensagens_iniciais(doc["documento"], doc["instrucao"]),
    trilha,
)
saida = res.como_dicionario()
trilha.encerrar(saida)
print(json.dumps(saida, ensure_ascii=False, indent=2))
print(f"\nEventos: {len(trilha.eventos)} -> {trilha.caminho}")
