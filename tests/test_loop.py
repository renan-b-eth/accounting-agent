"""Testes de plumbing do loop, com cerebro roteirizado (sem rede).

Rode com: python3 tests/test_loop.py   (ou pytest)
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from accounting_agent.brain import CerebroRoteirizado  # noqa: E402
from accounting_agent.ledger import Razao  # noqa: E402
from accounting_agent.loop import executar, montar_mensagens_iniciais  # noqa: E402
from accounting_agent.tools import Ambiente  # noqa: E402
from accounting_agent.trace import Trilha  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]


def _preparar(roteiro):
    razao = Razao.carregar(RAIZ / "data" / "plano_de_contas.json")
    ambiente = Ambiente(razao, aprovador="Teste")
    tmp = Path(tempfile.mkdtemp()) / "trilha.jsonl"
    trilha = Trilha(tmp)
    doc, instr = json.loads((RAIZ / "data" / "operacao_exemplo.json").read_text()), "Registre."
    return CerebroRoteirizado(roteiro), ambiente, montar_mensagens_iniciais(doc, instr), trilha


def _chamada(nome, **args):
    return {"id": f"c_{nome}_{abs(hash(json.dumps(args, sort_keys=True))) % 10000}", "name": nome, "arguments": args}


def teste_caminho_feliz():
    roteiro = [
        {"tool_calls": [_chamada("consultar_plano_de_contas", termo="internet")]},
        {"tool_calls": [_chamada("registrar_lancamento", data="2026-12-28", conta_debito="4.1.2",
                                 conta_credito="2.1.1", valor=1500.0, historico="Internet dez/2026 NF 999")]},
        {"tool_calls": [_chamada("finalizar", resumo="Despesa de internet registrada.")]},
    ]
    cerebro, ambiente, mensagens, trilha = _preparar(roteiro)
    res = executar(cerebro, ambiente, mensagens, trilha)
    assert res.motivo == "concluido", res.motivo
    assert ambiente.razao.resumo()["lancamentos_efetivados"] == 1
    assert trilha.eventos[-1]["tipo"] in ("parada", "fim")
    assert trilha.eventos[-1]["motivo"] == "concluido"


def teste_aprovacao_humana():
    roteiro = [
        {"tool_calls": [_chamada("registrar_lancamento", data="2026-12-28", conta_debito="4.1.2",
                                 conta_credito="2.1.1", valor=11800.0, historico="Link dedicado NF 000123")]},
        {"tool_calls": [_chamada("finalizar", resumo="Tentando finalizar com pendencia.")]},
        {"tool_calls": [_chamada("aprovar_lancamento", lancamento_id=1, aprovador="Teste")]},
        {"tool_calls": [_chamada("finalizar", resumo="Lancamento aprovado e efetivado.")]},
    ]
    cerebro, ambiente, mensagens, trilha = _preparar(roteiro)
    res = executar(cerebro, ambiente, mensagens, trilha)
    assert res.motivo == "concluido", res.motivo
    assert ambiente.razao.resumo()["pendentes_de_aprovacao"] == 0
    tipos = [e["tipo"] for e in trilha.eventos]
    assert "ferramenta" in tipos


def teste_guarda_finalizar_sem_lancamento():
    roteiro = [{"tool_calls": [_chamada("finalizar", resumo="Nada feito.")]}]
    cerebro, ambiente, mensagens, trilha = _preparar(roteiro)
    res = executar(cerebro, ambiente, mensagens, trilha, limite_iteracoes=2)
    assert res.motivo == "limite_iteracoes", res.motivo
    assert ambiente.razao.resumo()["lancamentos_efetivados"] == 0


def teste_parada_por_erros_repetidos():
    roteiro = [{"conteudo": "Nao vou usar ferramentas."} for _ in range(5)]
    cerebro, ambiente, mensagens, trilha = _preparar(roteiro)
    res = executar(cerebro, ambiente, mensagens, trilha)
    assert res.motivo == "erros_repetidos", res.motivo


def teste_conta_sintetica_rejeitada():
    roteiro = [
        {"tool_calls": [_chamada("registrar_lancamento", data="2026-12-28", conta_debito="4.1",
                                 conta_credito="2.1", valor=100.0, historico="Teste conta sintetica")]},
        {"tool_calls": [_chamada("registrar_lancamento", data="2026-12-28", conta_debito="4.1.2",
                                 conta_credito="2.1.1", valor=100.0, historico="Corrigido")]},
        {"tool_calls": [_chamada("finalizar", resumo="Registrado apos correcao.")]},
    ]
    cerebro, ambiente, mensagens, trilha = _preparar(roteiro)
    res = executar(cerebro, ambiente, mensagens, trilha)
    assert res.motivo == "concluido", res.motivo
    assert ambiente.razao.resumo()["lancamentos_efetivados"] == 1


if __name__ == "__main__":
    testes = [v for k, v in sorted(globals().items()) if k.startswith("teste_")]
    falhas = 0
    for t in testes:
        try:
            t()
            print(f"PASS {t.__name__}")
        except AssertionError as exc:
            falhas += 1
            print(f"FAIL {t.__name__}: {exc}")
    print(f"\n{len(testes) - falhas}/{len(testes)} testes passaram")
    sys.exit(1 if falhas else 0)
