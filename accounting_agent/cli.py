"""Executa o AccountingAgent em um documento fiscal e grava a evidencia."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .brain import CerebroLLM, cerebro_do_ambiente
from .ledger import Razao
from .loop import LIMITE_ITERACOES_PADRAO, executar, montar_mensagens_iniciais
from .tools import Ambiente
from .trace import Trilha


def carregar_documento(caminho: str) -> tuple[dict, str]:
    dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    if "documento" in dados:
        return dados["documento"], dados.get("instrucao", "Registre este documento.")
    return dados, "Registre este documento."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AccountingAgent: agente contabil com loop e ferramentas")
    parser.add_argument("--documento", default="data/operacao_exemplo.json", help="JSON com o documento fiscal")
    parser.add_argument("--plano", default="data/plano_de_contas.json", help="JSON do plano de contas")
    parser.add_argument("--evidencia", default="evidence/execucao.jsonl", help="Arquivo JSONL da trilha")
    parser.add_argument("--relatorio", default=None, help="Onde gravar o relatorio final em JSON")
    parser.add_argument("--max-iter", type=int, default=LIMITE_ITERACOES_PADRAO)
    parser.add_argument("--aprovador", default="Renan Bezerra dos Santos")
    parser.add_argument(
        "--aprovacao-interativa",
        action="store_true",
        help="Pergunta ao humano no terminal quando um lancamento passar do limite.",
    )
    args = parser.parse_args(argv)

    cerebro: CerebroLLM = cerebro_do_ambiente()
    razao = Razao.carregar(args.plano)
    ambiente = Ambiente(razao, aprovador=args.aprovador, aprovacao_interativa=args.aprovacao_interativa)
    trilha = Trilha(Path(args.evidencia))
    documento, instrucao = carregar_documento(args.documento)
    mensagens = montar_mensagens_iniciais(documento, instrucao)

    print(f"Modelo: {cerebro.modelo} ({cerebro.base_url})")
    print(f"Documento: {documento.get('numero') or documento.get('descricao') or args.documento}")
    resultado = executar(
        cerebro=cerebro,
        ambiente=ambiente,
        mensagens=mensagens,
        trilha=trilha,
        limite_iteracoes=args.max_iter,
    )
    saida = resultado.como_dicionario()
    saida["decisoes_humanas"] = ambiente.decisoes_humanas
    trilha.encerrar(saida)

    print("\n=== RESULTADO ===")
    print(f"Motivo de encerramento: {saida['motivo_encerramento']}")
    print(f"Iteracoes: {saida['iteracoes']}")
    if saida.get("resumo_final"):
        print(f"Resumo do agente: {saida['resumo_final']}")
    razao_resumo = saida["razao"]
    print(f"Lancamentos efetivados: {razao_resumo['lancamentos_efetivados']} | pendentes: {razao_resumo['pendentes_de_aprovacao']}")
    for lanc in razao_resumo["lancamentos"]:
        print(f"  #{lanc['id']} {lanc['data']} D {lanc['debito']} / C {lanc['credito']} R$ {lanc['valor']:.2f} [{lanc['status']}]")
    print(f"Evidencia: {args.evidencia} ({len(trilha.eventos)} eventos)")

    if args.relatorio:
        Path(args.relatorio).parent.mkdir(parents=True, exist_ok=True)
        Path(args.relatorio).write_text(json.dumps(saida, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Relatorio JSON: {args.relatorio}")

    return 0 if saida["motivo_encerramento"] == "concluido" else 1


if __name__ == "__main__":
    sys.exit(main())
