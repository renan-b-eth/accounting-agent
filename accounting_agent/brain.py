"""Cerebros do agente.

`CerebroLLM` fala com qualquer endpoint compativel com a API de chat completions
da OpenAI (OpenAI, Groq, NVIDIA NIM, DeepSeek, Azure OpenAI, Ollama...).
`CerebroRoteirizado` e um cerebro deterministico usado apenas nos testes de
plumbing, para rodar o loop sem rede. A evidencia oficial do desafio e gerada
com `CerebroLLM`.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Protocol


class Cerebro(Protocol):
    nome: str

    def responder(self, mensagens: list[dict[str, Any]], ferramentas: list[dict[str, Any]]) -> dict[str, Any]:
        """Devolve {'conteudo': str|None, 'tool_calls': [{'id','name','arguments'}], 'uso': {...}}."""


@dataclass
class CerebroLLM:
    modelo: str
    api_key: str
    base_url: str = "https://api.openai.com/v1"
    temperatura: float = 0.0
    timeout: int = 120

    nome: str = "llm"

    def __post_init__(self) -> None:
        self.nome = f"llm:{self.modelo}"

    def responder(self, mensagens: list[dict[str, Any]], ferramentas: list[dict[str, Any]]) -> dict[str, Any]:
        import urllib.error
        import urllib.request

        payload = {
            "model": self.modelo,
            "messages": mensagens,
            "tools": ferramentas,
            "tool_choice": "auto",
            "temperature": self.temperatura,
        }
        req = urllib.request.Request(
            f"{self.base_url.rstrip('/')}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                corpo = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:  # pragma: no cover - depende de rede
            detalhe = exc.read().decode("utf-8", "replace")[:500]
            raise RuntimeError(f"Falha na API do modelo ({exc.code}): {detalhe}") from exc

        escolha = (corpo.get("choices") or [{}])[0]
        msg = escolha.get("message") or {}
        chamadas = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            bruto = fn.get("arguments") or "{}"
            try:
                args = json.loads(bruto) if isinstance(bruto, str) else dict(bruto)
            except json.JSONDecodeError:
                args = {"__argumentos_invalidos__": bruto}
            chamadas.append({"id": tc.get("id") or f"call_{len(chamadas)}", "name": fn.get("name"), "arguments": args})
        return {
            "conteudo": msg.get("content"),
            "tool_calls": chamadas,
            "uso": corpo.get("usage") or {},
            "motivo_parada": escolha.get("finish_reason"),
        }


class CerebroRoteirizado:
    """Cerebro de teste: segue um roteiro fixo de chamadas de ferramenta."""

    nome = "roteirizado(teste)"

    def __init__(self, roteiro: list[dict[str, Any]]) -> None:
        self.roteiro = list(roteiro)
        self.i = 0

    def responder(self, mensagens: list[dict[str, Any]], ferramentas: list[dict[str, Any]]) -> dict[str, Any]:
        if self.i >= len(self.roteiro):
            return {"conteudo": "Fim do roteiro.", "tool_calls": [], "uso": {}, "motivo_parada": "stop"}
        passo = self.roteiro[self.i]
        self.i += 1
        return {
            "conteudo": passo.get("conteudo"),
            "tool_calls": passo.get("tool_calls", []),
            "uso": {"total_tokens": 0},
            "motivo_parada": "tool_calls",
        }


def cerebro_do_ambiente() -> CerebroLLM:
    """Monta o cerebro a partir de variaveis de ambiente (nada de chave no codigo)."""
    api_key = os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise SystemExit(
            "Defina LLM_API_KEY (ou OPENAI_API_KEY) no ambiente. "
            "Copie .env.example para .env e preencha, ou exporte a variavel."
        )
    return CerebroLLM(
        modelo=os.environ.get("LLM_MODEL", "gpt-4o-mini"),
        api_key=api_key,
        base_url=os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1"),
        temperatura=float(os.environ.get("LLM_TEMPERATURE", "0")),
    )
