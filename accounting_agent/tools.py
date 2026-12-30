"""Ferramentas do agente: o que ele pode fazer no mundo contabil.

Cada ferramenta e declarada no formato de function calling (JSON Schema) e
executada por `executar_ferramenta`, que devolve sempre um dicionario observavel
pelo modelo (inclusive em caso de erro).
"""
from __future__ import annotations

from typing import Any, Callable

from .ledger import ErroContabil, Razao

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "consultar_plano_de_contas",
            "description": (
                "Busca contas no plano de contas da empresa por nome ou codigo. "
                "Use antes de lancar para descobrir o codigo da conta analitica correta."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "termo": {"type": "string", "description": "Trecho do nome da conta ou codigo, ex: 'internet', 'fornecedor', '2.1'."}
                },
                "required": ["termo"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "registrar_lancamento",
            "description": (
                "Registra um lancamento contabil de debito e credito de mesmo valor. "
                "Acima de R$ 10.000,00 o lancamento fica com status aguardando_aprovacao e "
                "NAO conta como efetivado ate um humano aprovar com aprovar_lancamento."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "data": {"type": "string", "description": "Data do fato contabil, formato AAAA-MM-DD."},
                    "conta_debito": {"type": "string", "description": "Codigo da conta analitica de debito."},
                    "conta_credito": {"type": "string", "description": "Codigo da conta analitica de credito."},
                    "valor": {"type": "number", "description": "Valor do lancamento em reais, positivo."},
                    "historico": {"type": "string", "description": "Historico do lancamento, claro e rastreavel ao documento."},
                },
                "required": ["data", "conta_debito", "conta_credito", "valor", "historico"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "aprovar_lancamento",
            "description": (
                "Registra a aprovacao humana de um lancamento que estava aguardando_aprovacao. "
                "So chame depois de o operador humano aprovar explicitamente."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "lancamento_id": {"type": "integer", "description": "Id do lancamento pendente."},
                    "aprovador": {"type": "string", "description": "Quem aprovou (nome ou papel)."},
                },
                "required": ["lancamento_id", "aprovador"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_saldo",
            "description": "Consulta o saldo atual de uma conta analitica.",
            "parameters": {
                "type": "object",
                "properties": {"conta": {"type": "string", "description": "Codigo da conta analitica."}},
                "required": ["conta"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finalizar",
            "description": (
                "Encerra a tarefa. Use somente quando o documento estiver registrado "
                "(ou explicitamente pendente de aprovacao humana) e o resumo estiver pronto."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "resumo": {"type": "string", "description": "Resumo do que foi feito, em portugues, para o operador."},
                },
                "required": ["resumo"],
                "additionalProperties": False,
            },
        },
    },
]


class Ambiente:
    """Estado do mundo que as ferramentas manipulam (a razao contabil + aprovacao)."""

    def __init__(self, razao: Razao, aprovador: str = "operador humano", aprovacao_interativa: bool = False) -> None:
        self.razao = razao
        self.aprovador = aprovador
        self.finalizado = False
        self.resumo_final: str | None = None
        self.registros_do_turno: int = 0
        self.contador_registros: int = 0
        self.aprovacao_interativa = aprovacao_interativa
        self.decisoes_humanas: list[dict[str, Any]] = []

    # ---- implementacoes ----
    def consultar_plano_de_contas(self, termo: str) -> dict[str, Any]:
        contas = self.razao.buscar_contas(termo)
        return {
            "ok": True,
            "termo": termo,
            "contas": contas,
            "observacao": "Contas com aceita_lancamento=true podem receber lancamento.",
        }

    def registrar_lancamento(self, data: str, conta_debito: str, conta_credito: str, valor: float, historico: str) -> dict[str, Any]:
        lanc = self.razao.registrar(data, conta_debito, conta_credito, valor, historico)
        self.contador_registros += 1
        resposta = {
            "ok": True,
            "lancamento_id": lanc.id,
            "status": lanc.status,
            "valor": float(lanc.valor),
            "debito": lanc.conta_debito,
            "credito": lanc.conta_credito,
        }
        if lanc.status == "aguardando_aprovacao" and self.aprovacao_interativa:
            decisao = self._perguntar_ao_humano(lanc)
            resposta["decisao_humana"] = decisao
            if decisao["aprovado"]:
                lanc = self.razao.aprovar(lanc.id, decisao["aprovador"])
                resposta["status"] = lanc.status
                resposta["observacao"] = "Aprovado pelo operador humano nesta mesma chamada."
                return resposta
            lanc.status = "rejeitado"
            resposta["status"] = "rejeitado"
            resposta["observacao"] = "Rejeitado pelo operador humano. Nao registre este lancamento."

        if lanc.status == "aguardando_aprovacao":
            resposta["observacao"] = (
                "Valor acima do limite de R$ 10.000,00: lancamento registrado como pendente. "
                "Nao esta efetivado. Peca aprovacao humana e, se aprovado, chame aprovar_lancamento."
            )
        return resposta

    def _perguntar_ao_humano(self, lanc) -> dict[str, Any]:
        """Gate de aprovacao humana: pergunta no terminal e registra a decisao na trilha."""
        print("\n--- APROVACAO HUMANA NECESSARIA ---")
        print(f"Lancamento {lanc.id}: {lanc.conta_debito} / {lanc.conta_credito} - R$ {lanc.valor}")
        print(f"Historico: {lanc.historico}")
        try:
            resposta = input("Aprovar este lancamento? [s/N] ").strip().lower()
        except EOFError:
            resposta = ""
        aprovado = resposta in ("s", "sim", "y", "yes")
        decisao = {"lancamento_id": lanc.id, "aprovado": aprovado, "aprovador": self.aprovador if aprovado else None}
        self.decisoes_humanas.append(decisao)
        return decisao

    def aprovar_lancamento(self, lancamento_id: int, aprovador: str) -> dict[str, Any]:
        lanc = self.razao.aprovar(int(lancamento_id), aprovador)
        return {"ok": True, "lancamento_id": lanc.id, "status": lanc.status, "aprovado_por": lanc.aprovado_por}

    def consultar_saldo(self, conta: str) -> dict[str, Any]:
        saldo = self.razao.saldo(conta)
        return {"ok": True, "conta": conta, "saldo": float(saldo)}

    def finalizar(self, resumo: str) -> dict[str, Any]:
        # Guarda de negocio: nao encerra com lancamento pendente sem aprovacao explicita
        pendentes = self.razao.pendentes()
        if pendentes:
            ids = ", ".join(str(p.id) for p in pendentes)
            return {
                "ok": False,
                "erro": (
                    f"Existem lancamentos aguardando aprovacao humana (ids: {ids}). "
                    "Peca a aprovacao e use aprovar_lancamento antes de finalizar, "
                    "ou explique no resumo que ficaram pendentes."
                ),
            }
        if self.razao.resumo()["lancamentos_efetivados"] == 0:
            return {"ok": False, "erro": "Nenhum lancamento efetivado. Registre o documento antes de finalizar."}
        self.finalizado = True
        self.resumo_final = resumo
        return {"ok": True, "finalizado": True, "resumo": resumo}

    # ---- despacho ----
    def despachar(self, nome: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        mapa: dict[str, Callable[..., dict[str, Any]]] = {
            "consultar_plano_de_contas": self.consultar_plano_de_contas,
            "registrar_lancamento": self.registrar_lancamento,
            "aprovar_lancamento": self.aprovar_lancamento,
            "consultar_saldo": self.consultar_saldo,
            "finalizar": self.finalizar,
        }
        if nome not in mapa:
            return {"ok": False, "erro": f"Ferramenta desconhecida: {nome}"}
        try:
            return mapa[nome](**(argumentos or {}))
        except ErroContabil as exc:
            return {"ok": False, "erro": str(exc)}
        except TypeError as exc:
            return {"ok": False, "erro": f"Argumentos invalidos para {nome}: {exc}"}
